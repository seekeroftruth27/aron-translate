"""Who may ask the server for what (V3-DESIGN.md §13, R1-R5). No Flask: the server
hands check() plain values and acts on the answer.

Áron answers the computer it runs on. With CT_LAN=1 other computers may read the
projector page and its feed, and nothing else. There are no accounts or passwords:
what keeps a website open on this computer out is its Origin and the Host it must
use to reach us.
"""
import collections
import ipaddress
import socket
import threading
import time
from urllib.parse import urlsplit

# What another computer may GET with CT_LAN=1. A new endpoint is closed to it until
# it is added here.
LAN_PATHS = {"/projector", "/caption-feed", "/caps", "/static/shared/channel.js", "/static/projector/main.js",
             "/wallpaper"}
LAN_SOCKET = "/ws"           # as a view: the wall, and no commands (aron/hub.py)
# What a link on another site may open.
PAGES = {"/", "/projector", "/help"}
SAFE = {"GET", "HEAD", "OPTIONS"}

BODY_MAX = 256 * 1024
BODY_LIMITS = {"/voice-clone": 64 * 1024 * 1024,     # up to 2 minutes of WAV
               "/caption": 64 * 1024,
               "/wallpaper": 25 * 1024 * 1024}          # the projector's picture (aron/wallpaper.py)
WS_MESSAGE_MAX = 256 * 1024                          # audio frames are 4 KB
LAN_RATE, LAN_BURST, LAN_CLIENTS = 30.0, 60.0, 64    # requests a second, at once, computers


def _ip(text):
    try:
        ip = ipaddress.ip_address((text or "").split("%")[0])
    except ValueError:
        return None
    return getattr(ip, "ipv4_mapped", None) or ip


def _host(netloc):
    """The lower-case host name of a Host header, or None if it is not one."""
    try:
        u = urlsplit("//" + (netloc or "").strip())
        u.port                                        # raises on a bad one
    except ValueError:
        return None
    if u.path or u.query or u.fragment or u.username is not None:
        return None
    return (u.hostname or "").rstrip(".") or None


def own_names():
    """This computer's own names, as a browser may spell them."""
    out = set()
    for name in (socket.gethostname(), socket.getfqdn()):
        name = (name or "").lower().rstrip(".")
        if name:
            out |= {name, name.split(".")[0], name.split(".")[0] + ".local"}
    return {n for n in out if _ip(n) is None and n != "localhost"}


class Guard:
    def __init__(self, lan=False, names=(), own=None, clock=time.monotonic):
        self.lan = lan
        self.names = {n.strip().lower().rstrip(".") for n in names if n.strip()}
        self.names |= own_names() if own is None else set(own)
        self.body = dict(BODY_LIMITS)
        self._clock = clock
        self._lock = threading.Lock()
        self._buckets = collections.OrderedDict()     # address -> [tokens, when]
        self.refused = collections.Counter()

    def is_local(self, peer, server_ip=None, forwarded=False):
        """Did this connection start on this computer? A connection to our own LAN
        address comes from that address. One passed on by a proxy or tunnel did not."""
        ip = _ip(peer)
        if ip is None or forwarded:
            return False
        return ip.is_loopback or (server_ip is not None and ip == _ip(server_ip))

    def host_ok(self, host):
        """localhost, an address, or a name of ours. Another name is how a website
        poses as us (DNS rebinding)."""
        name = _host(host)
        return name is not None and (name == "localhost" or _ip(name) is not None or name in self.names)

    def origin_ok(self, origin, host, port):
        """Our own page: this computer's loopback, the Host it asked for, or a name of
        ours, at our port."""
        try:
            u = urlsplit(origin)
            oport = u.port or {"http": 80, "https": 443}.get(u.scheme)
        except ValueError:
            return False
        name = (u.hostname or "").rstrip(".")
        if u.scheme not in ("http", "https") or not name or oport != port:
            return False
        ip = _ip(name)
        return (name == "localhost" or (ip is not None and ip.is_loopback)
                or name == _host(host) or name in self.names)

    def check(self, *, method, path, peer, host, port, origin=None, fetch_site=None, length=None,
              chunked=False, server_ip=None, forwarded=False, websocket=False):
        """(None, None) to go on, or (status, why) to refuse."""
        got = self._check(method, path, peer, host, port, origin, fetch_site, length,
                          chunked, server_ip, forwarded, websocket)
        if got[0]:
            self.refused[got[1]] += 1
        return got

    def _check(self, method, path, peer, host, port, origin, fetch_site, length, chunked,
               server_ip, forwarded, websocket):
        if not self.host_ok(host):
            return 403, "host"
        if not self.is_local(peer, server_ip, forwarded):
            if not self.lan or method not in ("GET", "HEAD") or \
                    (path != LAN_SOCKET if websocket else path not in LAN_PATHS):
                return 403, "remote"
            if not self._rate(peer):
                return 429, "rate"
        if origin is not None and not self.origin_ok(origin, host, port):
            return 403, "origin"
        # A request a browser made for another site, with no Origin to say so (an image,
        # a form GET). Opening one of our pages from a link is all it may do.
        if origin is None and fetch_site in ("cross-site", "same-site") \
                and not (method in ("GET", "HEAD") and path in PAGES):
            return 403, "site"
        if method not in SAFE:
            if chunked:
                return 411, "length"
            if length is not None and length > self.body.get(path, BODY_MAX):
                return 413, "size"
        return None, None

    def _rate(self, peer):
        now = self._clock()
        with self._lock:
            tokens, at = self._buckets.pop(peer, (LAN_BURST, now))
            tokens = min(LAN_BURST, tokens + (now - at) * LAN_RATE)
            ok = tokens >= 1
            self._buckets[peer] = [tokens - 1 if ok else tokens, now]
            while len(self._buckets) > LAN_CLIENTS:
                self._buckets.popitem(last=False)
        return ok


def headers(path):
    """Response headers for `path` (R12). The pages' script is files from this server alone:
    no inline script, no script from a blob, and WebAssembly only for the music detector."""
    out = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}
    if path in PAGES:
        frame = "'self'" if path == "/projector" else "'none'"
        out["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; "
            "worker-src 'self' blob:; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
            "media-src 'self' blob: data:; connect-src 'self' blob: data:; "
            "object-src 'none'; base-uri 'none'; form-action 'self'; "
            f"frame-ancestors {frame}")
        out["X-Frame-Options"] = "SAMEORIGIN" if path == "/projector" else "DENY"
    return out
