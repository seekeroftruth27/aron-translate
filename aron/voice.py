"""The voice on the channel (V3-DESIGN.md §8): captions go in, in order; their audio
comes out on the `voice` topic. No request stays open for it.

    voice.audio  {cap, i, seq, data, last?, text?, ttfb_ms?, queue_ms?, in_ms?}
    voice.done   {cap, spoke, err?}        exactly one for every caption taken

`i` counts a caption's slices, so a page that missed one knows. Audio is never kept
for a page that was away; `done` is, so nothing waits for ever.
"""
import base64
import json
import queue
import threading
import time

OPEN_MAX = 200              # captions waiting to be spoken; past that they are refused
CAP_MAX = 64
GIVE_UP_S = 300.0           # a caption still open then is ended: nothing is coming for it


def cap_id(x):
    """A caption's id from the page, or ValueError."""
    if not isinstance(x, str) or not 0 < len(x) <= CAP_MAX or not x.isprintable():
        raise ValueError("cap")
    return x


class Voice:
    def __init__(self, engine, prepare, log=print, web=None):
        """prepare(job) -> an iterator of audio lines (NDJSON text). It runs in the order
        captions came, on the intake's thread; each iterator is then read on its own."""
        self._engine, self._prepare, self._log = engine, prepare, log
        self._open = set()
        self._web = web                 # the website's audio, or None (aron/outputs/web.py)
        self.watchers = []              # fn(cap, line) for each line, fn(cap, None, spoke, err) at the end
        self._in = queue.Queue()
        engine.on("voice_open", self._opened)
        engine.on("voice_line", self._line)
        engine.on("voice_done", self._done)
        engine.snapshot("voice", lambda: {"open": sorted(self._open)})

    def start(self):
        threading.Thread(target=self._intake, daemon=True, name="voice").start()

    # ---- the engine's thread ---------------------------------------------------
    def say(self, job):
        """The voice.say command: {cap, text, ...what aron/tts.py _speak_push takes}."""
        cap = cap_id(job.get("cap"))
        if not isinstance(job.get("text"), str) or not 0 < len(job["text"]) <= 4000:
            raise ValueError("text")
        if cap in self._open:
            raise ValueError("cap is already open")
        if len(self._open) >= OPEN_MAX:
            raise ValueError("the voice is too far behind")
        self._opened(cap, job.get("seg") if job.get("web") is True else None)
        self._in.put((cap, job, time.monotonic()))

    def _opened(self, cap, seg=None):
        if self._web is not None and isinstance(seg, str) and 0 < len(seg) <= CAP_MAX:
            self._web.opened(cap, seg)
        self._open.add(cap)
        self._engine.timer("voice " + cap, GIVE_UP_S, lambda: self._done(cap, False, "never finished"))

    def _line(self, cap, i, line):
        if cap in self._open:
            line.pop("type", None)
            if self._web is not None and line.get("data"):
                self._web.slice(cap, base64.b64decode(line["data"]))
            self._engine.hub.publish("voice", "voice.audio", {"cap": cap, "i": i, **line}, keep=False)
            for fn in self.watchers:
                fn(cap, line)

    def _done(self, cap, spoke, err):
        if cap in self._open:
            self._open.discard(cap)
            self._engine.cancel("voice " + cap)
            if self._web is not None:
                self._web.done(cap)
            self._engine.hub.publish("voice", "voice.done",
                                     {"cap": cap, "spoke": spoke, **({"err": err} if err else {})})
            for fn in self.watchers:
                fn(cap, None, spoke, err)

    # ---- any thread --------------------------------------------------------------
    def out(self, cap, seg=None):
        """Where a caption's lines go when something else makes them (translate_lines)."""
        self._engine.post("voice_open", cap=cap, seg=seg)
        return Out(self._engine, cap)

    def _intake(self):
        while True:
            cap, job, at = self._in.get()
            out = Out(self._engine, cap)
            try:
                lines = self._prepare(job, at)
            except Exception as exc:                     # noqa: BLE001 -- one caption's voice
                self._log(f"[voice] ERROR: {type(exc).__name__}: {str(exc)[:120]}", flush=True)
                out.fail("voice failed")
                out.put(None)
                continue
            threading.Thread(target=self._read, args=(out, lines), daemon=True).start()

    def _read(self, out, lines):
        try:
            for line in lines:
                out.put(line)
        except Exception as exc:                         # noqa: BLE001
            self._log(f"[voice] ERROR: {type(exc).__name__}: {str(exc)[:120]}", flush=True)
            out.fail("voice failed")
        finally:
            out.put(None)


class Out:
    """One caption's lines, to the engine. put(None) ends it; only the first end counts.
    Has a queue's put and get_nowait, for translate_lines' workers."""

    def __init__(self, engine, cap):
        self._engine, self.cap = engine, cap
        self._lock = threading.Lock()
        self._i, self._err, self._ended = 0, "", False

    def fail(self, err):
        with self._lock:
            self._err = self._err or err

    def put(self, text):
        with self._lock:
            if self._ended:
                return
            if text is None:
                self._ended = True
                self._engine.post("voice_done", cap=self.cap, spoke=self._i > 0, err=self._err)
                return
            line = json.loads(text)
            if line.get("type") == "error":
                self._err = self._err or str(line.get("error"))[:160]
                return
            self._engine.post("voice_line", cap=self.cap, i=self._i, line=line)
            self._i += 1

    def get_nowait(self):
        raise queue.Empty
