"""The website: text and audio, each with its own queue, so neither waits for the other."""
from .worker import Output

import os
import queue
import re
import threading
import time

from outbound import Redirected
from synthesize import get_session as _get_http_session

# Optional external caption relay (e.g. a PHP endpoint on the church's own web
# host): when configured, the browser asks THIS server to forward each finalized
# caption there, so people can read the translation on their phones anywhere.
# Server-to-server so the token never reaches a browser and there is no CORS.
CT_PUBLISH_URL = (os.environ.get("CT_PUBLISH_URL") or "").strip()
CT_PUBLISH_TOKEN = (os.environ.get("CT_PUBLISH_TOKEN") or "").strip()
PUBLISH_CAPABLE = bool(CT_PUBLISH_URL and CT_PUBLISH_TOKEN)
# Spoken-audio companion to the caption relay: the browser sends each finalized
# sentence's mp3, and we forward it to clip.php beside publish.php on the same
# host, so phone viewers can hear the service live and past services archive with
# their audio. Derived from CT_PUBLISH_URL (one setting configures both); override
# with CT_PUBLISH_CLIP_URL only if that endpoint lives elsewhere.
CT_PUBLISH_CLIP_URL = (os.environ.get("CT_PUBLISH_CLIP_URL") or "").strip()
if not CT_PUBLISH_CLIP_URL and CT_PUBLISH_URL:
    CT_PUBLISH_CLIP_URL = re.sub(r"/[^/]*$", "/clip.php", CT_PUBLISH_URL)
# One sentence of mp3 is tens of KB; anything past a few hundred is not a clip.
try:
    CT_PUBLISH_CLIP_MAX = int(float(os.environ.get("CT_PUBLISH_CLIP_MAX_MB") or 4) * 1024 * 1024)
except ValueError:
    CT_PUBLISH_CLIP_MAX = 4 * 1024 * 1024


# The website's relay: each output posts on its own worker (aron/outputs/web.py).
# tag -> the last relay's outcome {"ok", "at", "err"}, for the page's Web light.
_RELAY_HEALTH = {}


def _relay_post(url, payload, tag, timeout):
    """One post to the website's host. True, False (it answered, and refused) or None (no
    answer, or it is unwell: worth another try)."""
    try:
        r = _get_http_session().post(
            url, json=payload,
            headers={"X-Publish-Token": CT_PUBLISH_TOKEN,
                     # Shared hosts (Bluehost mod_security) 406-reject the default
                     # python-requests UA; present as an ordinary client instead.
                     "User-Agent": "ChurchTranslate/1.0",
                     "Accept": "application/json"}, timeout=timeout)
        status, err = r.status_code, "" if r.status_code == 200 else f"HTTP {r.status_code}"
    except Redirected as exc:                # the token goes to the configured host only
        status, err = exc.status, f"HTTP {exc.status} (redirects to {exc.host}: use that address)"
    except Exception as exc:
        print(f"[{tag}] ERROR: {str(exc)[:120]}", flush=True)
        _RELAY_HEALTH[tag] = {"ok": False, "at": time.time(), "err": type(exc).__name__}
        return None
    if err:
        print(f"[{tag}] relay {err}", flush=True)
    _RELAY_HEALTH[tag] = {"ok": not err, "at": time.time(), "err": err}
    return True if not err else None if status >= 500 else False


def _relay_ask(payload, timeout=8):
    """The website's host is asked something it answers: the answer (a dict with "want"), False
    (its publish.php is from before requests: it misses a caption's id, 400, or answers something
    else) or None (no answer, or one that says nothing of its files: a wrong token, a wrong address)."""
    try:
        r = _get_http_session().post(
            CT_PUBLISH_URL, json=payload,
            headers={"X-Publish-Token": CT_PUBLISH_TOKEN, "User-Agent": "ChurchTranslate/1.0",
                     "Accept": "application/json"}, timeout=timeout)
    except Exception:                        # noqa: BLE001 -- away; the captions' own light says so
        return None
    if r.status_code not in (200, 400):
        return None
    try:
        got = r.json() if r.status_code == 200 else None
    except ValueError:
        got = None
    return got if isinstance(got, dict) and isinstance(got.get("want"), dict) else False


class WebAsks:
    """Languages on request (aron/asks.py): every EVERY_S the website is told what the service
    offers, menu() (None: no requests taken, and it is told so once), and answers how many
    phones read or ask for each language: heard({language: phones}), or heard(None) when its
    files are from before requests. A thread of its own: nothing waits for it, and a website
    that is away costs the captions nothing.

    apart: can the website's page show each reader one language (its files are alpha.2's or later)?
    None until it has answered. With no requests taken it is asked that alone, until it can."""

    EVERY_S, OLD_S = 5.0, 60.0

    def __init__(self, post, menu, heard, log=print):
        self._post, self._menu, self._heard, self._log = post, menu, heard, log
        self._on, self.apart = False, None
        self._stop = threading.Event()

    def start(self):
        threading.Thread(target=self._run, daemon=True, name="web asks").start()

    def stop(self):
        self._stop.set()

    def _run(self):
        while not self._stop.wait(self.once()):
            pass

    def once(self):
        """One round; the seconds to the next."""
        try:
            menu = self._menu()
        except Exception:                    # noqa: BLE001 -- read from another thread: the next round
            return self.EVERY_S
        if menu is None:
            if self._on or not self.apart:   # the phones' menu goes now, not a minute from now
                got = self._learn(self._post({"action": "menu", "off": True}))
                self._on = self._on and got is None
                return self.OLD_S if got is False else self.EVERY_S
            return self.EVERY_S
        self._on = True
        got = self._learn(self._post({"action": "menu", **menu}))
        if got is None:
            return self.EVERY_S
        if got is False:
            self._heard(None)
            return self.OLD_S
        self._heard({str(k): v for k, v in got["want"].items()})
        return self.EVERY_S

    def _learn(self, got):
        if got is False and self.apart is not False:
            self._log("[web asks] the website's files are from before v3.2: upload web/captions again. Until then "
                      "no phone can ask for a language, and with two languages it has the translations only", flush=True)
        if got is not None:
            self.apart = got is not False
        return got


class WebText:
    """post(payload) -> True, False (the host refused it) or None (no answer). A caption with no
    answer is kept until the host takes it, however long it is away: then it gets all of them, in
    order (drill D2, #226). The newest text per caption waits, 500 at most, and a Clear drops them.

    apart(): can the page there show each reader one language (WebAsks)? Where it cannot, or has not
    said, what is shown as it was said stays away while another language is there too (a["beside"]):
    a page from before 3.2 puts all it has in one list, every line in both languages (2026-12-31)."""

    def __init__(self, post, log=print, apart=lambda: True):
        self._apart = apart
        self.out = Output("web text", post, maxlen=500, coalesce=True, retry_s=float("inf"), log=log)

    def caption(self, c, a):
        if a.get("web") is True and (not a.get("beside") or self._apart()):
            self.out.put({"id": c["cap"], "text": c["text"], "done": c["kind"] != "early",      # band: three languages or more
                          **{k: c[k] for k in ("lang", "src", "t", "band") if k in c}}, key=c["cap"])

    def clear(self):
        self.out.drop_waiting()
        self.out.put({"action": "clear"}, key="clear")


class WebAudio:
    """A caption's clips as one mp3, in the order the captions were spoken. One that is
    not ready holds the rest back at most HOLD_S; it goes when it comes. A clip the host does not
    take is kept until it does (#226), 100 at most. A clip the room heard shorter or not at all
    comes whole, later (aron/tts.py _say_whole), into a place kept for it (hole, fill)."""

    HOLD_S = 20.0

    def __init__(self, engine, post, join, limit, log=print):
        self._engine, self._join, self._limit = engine, join, limit
        self.out = Output("web audio", post, maxlen=100, retry_s=float("inf"), log=log)
        self._line = []                         # [cap, seg, slices, done], as they were opened

    def opened(self, cap, seg):
        self._line.append([cap, seg, [], False])

    def slice(self, cap, data):
        for x in self._line:
            if x[0] == cap and not x[3]:
                x[2].append(data)

    def done(self, cap):
        for x in self._line:
            if x[0] == cap:
                x[3] = True
        self._flush()

    def hole(self, cap):
        """A place in this caption's audio for a clip that will come whole, later: fill() it."""
        for x in self._line:
            if x[0] == cap and not x[3]:
                place = [None]
                x[2].append(place)
                return place
        return None

    def fill(self, place, data):
        place[0] = data or b""
        self._flush()

    @staticmethod
    def _ready(x):
        return x[3] and all(not isinstance(p, list) or p[0] is not None for p in x[2])

    def clear(self):
        pass                                    # the host files clips under its own session

    def caption(self, c, a):
        pass

    def _flush(self):
        while self._line and self._ready(self._line[0]):
            self._send(self._line.pop(0))
        if any(self._ready(x) for x in self._line):
            self._engine.timer("web audio", self.HOLD_S, self._late)
        else:
            self._engine.cancel("web audio")

    def _late(self):
        """The first is still not ready: those behind it go on without it."""
        for x in [x for x in self._line if self._ready(x)]:
            self._line.remove(x)
            self._send(x)

    def _send(self, x):
        parts = [p[0] if isinstance(p, list) else p for p in x[2]]
        audio = self._join(b"".join(p for p in parts if p)) if any(parts) else b""
        if audio and len(audio) <= self._limit:
            self.out.put((x[1], audio))

    def whole(self, seg, audio):
        """A caption's clip made whole for the phones alone (PhoneSpeech). Any thread."""
        audio = self._join(audio) if audio else b""
        if audio and len(audio) <= self._limit:
            self.out.put((seg, audio))


class PhoneSpeech:
    """Website › Speech, for a language the room's voice is not saying (aron/transcript.py
    _for_phones): each caption made whole (make: aron/tts.py phone_clip) and sent to the website
    as its clip (send: WebAudio.whole). A language has a thread of its own, so its clips go in the
    order its captions came, and none waits for another language's. One that falls WAITING_MAX
    behind lets its oldest go: a phone is told the newest, not a sentence a minute old. AT_ONCE are
    made at a time, all languages together: Soniox takes 7 at once for an account (2026-12-13), the
    room's voice up to 4 of them."""

    WAITING_MAX, AT_ONCE = 8, 2

    def __init__(self, make, send, log=print):
        self._make, self._send, self._log = make, send, log
        self._lock = threading.Lock()
        self._q = {}                            # lang -> its captions waiting
        self._slots = threading.BoundedSemaphore(self.AT_ONCE)
        self._epoch = 0                         # a Clear: what was waiting is not made
        self.made = self.dropped = self.failed = 0

    def say(self, seg, text, lang, params):
        with self._lock:
            q = self._q.get(lang)
            if q is None:
                q = self._q[lang] = queue.Queue()
                threading.Thread(target=self._run, args=(lang, q), daemon=True, name=f"phones {lang}").start()
            while q.qsize() >= self.WAITING_MAX:
                try:
                    q.get_nowait()
                except queue.Empty:
                    break
                self.dropped += 1
                if self.dropped % 20 == 1:
                    self._log(f"[phones] {lang}: too far behind, the oldest left out ({self.dropped} so far)", flush=True)
            q.put((self._epoch, seg, text, params))

    def clear(self):
        with self._lock:
            self._epoch += 1

    def _run(self, lang, q):
        while True:
            epoch, seg, text, params = q.get()
            if epoch != self._epoch:
                continue
            try:
                with self._slots:                        # cleared while it waited its turn: not made
                    audio = self._make(text, params, lang) if epoch == self._epoch else None
            except Exception as exc:            # noqa: BLE001 -- one caption's speech; the next is tried
                self.failed += 1
                self._log(f"[phones] {lang}: {type(exc).__name__}: {str(exc)[:120]}", flush=True)
                continue
            if audio and epoch == self._epoch:
                self.made += 1
                self._send(seg, audio)
