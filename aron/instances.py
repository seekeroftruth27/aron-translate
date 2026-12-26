"""Other Arons: another operator page on this server, another Aron server on this computer, and
(with CT_LAN) another on the network. Each is on the light at the top of the page
(aron/health.py); two listening at once is an error -- the room may hear two voices, and the
wall and ProPresenter get two feeds.

- Pages: the hub's operator clients that hear the voice, counted as they come and go.
- This computer: every server keeps a small file in the temp folder (aron-instances/) and
  freshens it every LOOK_S; it reads the others' there. One not freshened for STALE_S is gone
  (a crash leaves its file, and so does a window closed on Windows; it is deleted once it is an
  hour old). One this server has taken the place of, on the same port, is gone at once.
- The network (CT_LAN only, where the firewall already lets this program in): every LOOK_S a
  UDP broadcast on CT_BEACON_PORT says the same, and the others' are heard.

The page is told on the status topic, part `instances`: {"pages": n, "others": [{where, listening,
version}]}, and asks before starting when another is listening. CT_INSTANCES=0 turns it off.
"""
import json
import os
import secrets
import socket
import tempfile
import threading
import time

LOOK_S = 5.0                     # how often this one says it is here, and looks for others
STALE_S = 20.0                   # not heard of for this long: gone
FORGET_S = 3600.0                # a file left this long by one that crashed is deleted
BEACON_PORT = 5099
DIR = os.path.join(tempfile.gettempdir(), "aron-instances")


def me(port, version, host=None):
    """This server, as the others are told of it."""
    return {"app": "aron", "id": secrets.token_hex(6), "pid": os.getpid(), "port": int(port),
            "host": host or socket.gethostname(), "version": str(version), "started": int(time.time() * 1000),
            "listening": False}


def _ok(d):
    return isinstance(d, dict) and d.get("app") == "aron" and isinstance(d.get("id"), str) and \
        isinstance(d.get("port"), int) and isinstance(d.get("host"), str)


class Registry:
    """This computer's servers: a file each in `folder`."""

    def __init__(self, folder, mine, now=time.time):
        self.folder, self.me, self._now = folder, mine, now
        self.path = os.path.join(folder, f"{mine['id']}.json")

    def write(self):
        try:
            os.makedirs(self.folder, exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({**self.me, "seen": int(self._now() * 1000)}, f)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def remove(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    def _replaced(self, d):
        """The one that had this port before: closed, and Áron started again at once."""
        return d["port"] == self.me["port"] and d["seen"] < self.me["started"]

    def others(self):
        out, now = [], self._now()
        try:
            names = os.listdir(self.folder)
        except OSError:
            return out
        for n in names:
            p = os.path.join(self.folder, n)
            if not n.endswith(".json") or p == self.path:
                continue
            try:
                with open(p, encoding="utf-8") as f:
                    d = json.load(f)
                age = now - d.get("seen", 0) / 1000
            except (OSError, ValueError, TypeError, AttributeError):
                continue
            if _ok(d) and age < STALE_S and not self._replaced(d):
                out.append({**d, "here": True})
            elif age > FORGET_S:
                try:
                    os.remove(p)
                except OSError:
                    pass
        return out


class Beacon:
    """The network's servers: a UDP broadcast each LOOK_S, and the others' heard (CT_LAN)."""

    def __init__(self, mine, port=BEACON_PORT, now=time.monotonic, to="<broadcast>"):
        self.me, self.port, self._now, self._to = mine, port, now, to
        self._heard = {}                              # id -> (record, when)
        self._lock = threading.Lock()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        self.sock.bind(("", port))
        self.sock.settimeout(1.0)

    def send(self):
        try:
            self.sock.sendto(json.dumps(self.me).encode("utf-8")[:1400], (self._to, self.port))
        except OSError:
            pass

    def listen(self):
        """The receiving loop (a thread of its own)."""
        while True:
            try:
                raw, (ip, _) = self.sock.recvfrom(2048)
            except (socket.timeout, ConnectionResetError):  # Windows: an earlier datagram was refused
                continue
            except OSError:
                return                               # closed
            self.heard(raw, ip)

    def heard(self, raw, ip):
        try:
            d = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return
        if _ok(d) and d["id"] != self.me["id"]:
            with self._lock:
                self._heard[d["id"]] = ({**d, "ip": ip}, self._now())

    def others(self):
        now = self._now()
        with self._lock:
            for k in [k for k, (_, at) in self._heard.items() if now - at > STALE_S]:
                del self._heard[k]
            return [d for d, _ in self._heard.values()]


def where(d, host):
    if d.get("here") or d.get("host") == host:
        return f"on this computer (port {d['port']})"
    return f"on {d['host']} ({d['ip']})" if d.get("ip") else f"on {d['host']}"


class Instances:
    """The engine's side: pages counted on its thread, the others posted to it by the looking thread."""

    def __init__(self, engine, health, mine, registry=None, beacon=None, listening=lambda: False, tell=None):
        """tell(value): the status part `instances`; listening(): this server listens now."""
        self._e, self._health, self.me = engine, health, mine
        self._reg, self._beacon, self._listening, self._tell = registry, beacon, listening, tell
        self.pages, self.others = 0, []
        self._said = {}
        engine.coming(lambda client, hello: engine.timer("instances pages", 0.0, self._count))
        engine.gone(lambda client: self._count())
        engine.on("instances", self._seen)

    def start(self):
        if self._beacon is not None:
            threading.Thread(target=self._beacon.listen, daemon=True, name="instances-beacon").start()
        threading.Thread(target=self._loop, daemon=True, name="instances").start()

    def stop(self):
        if self._reg is not None:
            self._reg.remove()

    # ---- the looking thread ----------------------------------------------------------------
    def _loop(self):
        while True:
            self.look()
            time.sleep(LOOK_S)

    def look(self):
        self.me["listening"] = bool(self._listening())
        seen = {}
        if self._reg is not None:
            self._reg.write()
            seen.update((d["id"], d) for d in self._reg.others())
        if self._beacon is not None:
            self._beacon.send()
            for d in self._beacon.others():
                seen.setdefault(d["id"], d)
        self._e.post("instances", others=list(seen.values()), listening=self.me["listening"])

    # ---- the engine's thread ------------------------------------------------------------------
    def _count(self):
        """Operator pages: clients that hear the voice (a tool on the channel does not), one each
        however often its socket came back (a page keeps its name)."""
        self.pages = len({c.name for c in self._e.hub.clients if c.role == "operator" and "voice" in c.topics})
        self._say()

    def _seen(self, others, listening):
        self.others = sorted(others, key=lambda d: (d.get("host", ""), d.get("port", 0)))
        self.me["listening"] = listening
        self._say()

    def _say(self):
        host, listening = self.me["host"], self.me["listening"]
        others = [{"where": where(d, host), "listening": bool(d.get("listening")), "version": d.get("version", "")}
                  for d in self.others]
        value = {"pages": self.pages, "others": others}
        if self._tell is not None:
            self._tell(value)
        pages = (("warn", f"{self.pages} Aron pages are open on this computer",
                  "Only the page that is listening plays the voice and sends the microphone. Close the others.")
                 if self.pages > 1 else None)
        if not others:
            servers = None
        else:
            busy = [o for o in others if o["listening"]]
            names = ", ".join(o["where"] for o in (busy or others))
            if busy and listening:
                servers = ("error", f"Two Arons are listening: this one and the one {names}",
                           "The room may hear two voices, and the wall and ProPresenter get two feeds. "
                           "Stop the one you are not using.")
            elif busy:
                servers = ("warn", f"Another Aron is listening {names}",
                           "Starting here too would put two voices in the room.")
            else:
                servers = ("warn", f"Another Aron is running {names}",
                           "Close it if nobody is using it: two at once can both speak and both caption.")
        for key, issue in (("pages", pages), ("instances", servers)):
            if self._said.get(key) == issue:
                continue
            self._said[key] = issue
            if issue is None:
                self._health.clear(key)
            else:
                self._health.set(key, *issue)
