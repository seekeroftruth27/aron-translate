"""The transcript on the server (V3-DESIGN.md §4, docs/v3-plan.md Phases 8c and 9c). The engine
decides what a caption is and when it is committed, and the page shows it: Soniox's own captions
("none, fast"), the Router's, and a translator's. The pipeline (aron/pipeline) says what is to be
done; this does it: Soniox's stream, the providers, the wall, the voice and the record.

A translator's call is answered line by line, as translate_lines answers (aron/translate.py). Its voice rides on
it (aron/voice.py): the page is told the voice's id as the call goes, so the voice is heard in the
order the calls went.

A page's audio socket (/stt-stream) says how the page has things, as in Phase 8b, and then carries
only the audio (aron/soniox.py). The page's first socket starts the session listening, and its Stop
ends it. A socket that closes without Stop leaves the session listening for GONE_S, for the page to
come back.

Inputs, besides the commands:
    audio {ev, src, ...}   a page's audio socket: open {hello}, page {engine}, stop {why}, close;
                           other {hello}: one the page decides (a translator's), which ends ours
    heard {src, conn, ev}  what its Soniox stream said (aron/soniox.py)
    said {gen, call, data} a provider's answer

Events, on the topic `transcript`:
    transcript.row      {row, here}          a row as the record has it; here: in the transcript as it stands
    transcript.live     {seq, text, tail}    the row being heard: its final words and the tentative tail
    transcript.held     {seq, note}          a row nothing is made of, and why
    transcript.caption  {cap, kind, text, lang, n, by?, said?, voice?, voiced?, editable?}
                                             n: its row; voice: the voice's id for it, if it is spoken;
                                             voiced: told already, with transcript.voice
    transcript.voice    {voice, cap, n, lang, t}   a translator's batch will be spoken: t, its first word
    transcript.draft    {n, text}            a translation as it comes; transcript.failed {n, text}: what went wrong
    transcript.revised  {seq, text}          a row's words as Soniox finalised them
    transcript.note     {lat: [key, ms]} | {reason} | {light: [state, text]} | {cache: [cache, model]}
    transcript.state    {listening, session, client, audio, caps, direction, auto_flip, home, router, stream, stopped?}
                                             audio: a page's audio socket is on it; caps: the newest caption's number;
                                             stopped: why it stopped ("idle" and "flat": by itself, _idle_check)
    snapshot            {state, from, rows, live, held, editable}   the rows since the last Clear, from
                                             row `from`; editable: {n: cap} of the translator's captions
Commands: transcript.clear {upto, wall?} (wall: the wall alone), direction.swap, transcript.edit
{cap, text}; and with the record's session.new, a fresh transcript. Sensor: voice.player {queued_s, held_s}, the room's
voice still to play, which its pacing reads.
"""
import collections
import copy
import re
import threading
from concurrent.futures import ThreadPoolExecutor

from .pipeline.core import Pipeline
from .pipeline.model import Config

GONE_S = 30.0                      # a listening page's audio away this long: it has stopped
IDLE_MIN = 180                     # no caption this long: listening stops (a session left running)
FLAT_MIN = 20                      # the input dead flat this long: listening stops (nothing comes in)
QUIET_WARN_MIN = 20                # no caption this long, not held: the health light says so
LONG_QUIET_MIN = 60                # Soniox ended its stream at its length limit, no caption this long: stop
IDLE_CHECK_S = 10.0
CAPS_MAX = 2 ** 53 - 1              # the page counts its captions from the time it loaded
INK_KEEP = 50                      # a translator's batches, their words' times, until their captions


def decides(hello):
    """Whether the engine decides this stream: every one whose page says how it has things."""
    return isinstance(hello, dict) and isinstance(hello.get("engine"), dict) and isinstance(hello["engine"].get("model"), str)


def _page(e):
    """The page's words for the pipeline's settings, or ValueError."""
    try:
        return {"langs": [str(x) for x in e["langs"]][:2], "model": str(e["model"]), "router": e["router"] is True,
                "auto_flip": e["auto_flip"] is True, "min_chars": int(e["min_chars"]), "pace": int(e.get("pace", 2)),
                "ears": [str(x) for x in e["ears"]][:4]}
    except (KeyError, TypeError, ValueError, AttributeError):
        raise ValueError("engine") from None


def _int(x, lo=0, hi=10 ** 9):
    return x if isinstance(x, int) and not isinstance(x, bool) and lo <= x <= hi else lo



ACCOUNT = re.compile("api key|exhausted", re.I)          # Soniox's words for a key, or an account, it refuses


def _advice(why):
    """What to do about a stream that is lost. Until 2026-12-24 it was the network, also where Soniox had
    refused the key or the account."""
    if ACCOUNT.search(why):
        return ("This is the key, or the Soniox account: see console.soniox.com. For another key, put it in the .env file "
                "(SONIOX_API_KEY) and start Áron again.")
    return "Usually the network or Soniox itself. Áron keeps reconnecting by itself."

class Transcript:
    def __init__(self, engine, wall, record=None, voice=None, mic=None, providers=None, env=lambda: {},
                 can_say=lambda params, lang: True, journal=None, log=print, run=None, models=None, health=None):
        """providers: {route, quote, translate}(body, dropped) -> the answer, or None for nothing;
        dropped is an Event set when it is no longer waited for. translate_stream(body, dropped):
        a translator's answer, its lines one by one. history(body). env(): the .env's
        part of the pipeline's Config. can_say(params, lang): the voice can say it. run(fn): where
        a provider's call is made (a few threads of its own). models: the cut classifier's weights.
        health: what this says is wrong goes there (aron/health.py)."""
        self._e, self._wall, self._record, self._voice, self._mic = engine, wall, record, voice, mic
        self._providers, self._env, self._can_say, self._journal, self._log = providers or {}, env, can_say, journal, log
        self._models, self._health = models, health
        self._run = run or ThreadPoolExecutor(8, thread_name_prefix="transcript").submit
        self._said_at, self._segs, self._checked = 0.0, 0, 0.0   # the last caption (or Start, or a hold let go)
        self._failed_at = collections.deque(maxlen=20)             # a translator's failures, when
        self.pipe, self.sid, self.client, self.src, self._conn = None, None, None, None, None
        self.listening, self.stopped = False, None
        self._gen, self._calls, self._said = 0, {}, {}           # gen: which pipeline; its calls; caption -> (voice id, row)
        self._shown, self._ink = {}, {}                          # a final caption, told once its words' times are known; those times
        self._spoke, self._lag, self._voice_n = {}, 0.0, 0     # voice id -> (row n, sent, due); the player's queue
        self._announced = set()                                  # a translator's captions whose voice the page was told
        self._view, self._live, self._held = collections.OrderedDict(), None, {}
        self._mode = mic.state()["mode"] if mic is not None else "speaking"
        self._page = {"voice": {}, "out": {}}
        self._stream, self._told, self._waiting = {"state": "", "text": ""}, None, 0
        engine.on("audio", self._audio)
        engine.on("heard", self._heard)
        engine.on("said", self._answer)
        engine.command("transcript.clear", self._clear)
        engine.command("direction.swap", lambda a: self._do("swap"))
        engine.command("transcript.edit", self._edit)
        engine.also("session.new", self._fresh)
        engine.sensor("voice.player", self._player)
        engine.snapshot("transcript", self.snapshot)
        if mic is not None:
            mic.watchers.append(self._mic_moved)
        if voice is not None:
            voice.watchers.append(self._voiced)

    # ---- the page's audio sockets ------------------------------------------------------------
    def _audio(self, ev, src, **data):
        {"open": self._open, "page": self._page_said, "stop": self._stop_said, "close": self._close, "other": self._other}[ev](src, **data)
        self._tell()

    def _open(self, src, hello):
        e = hello["engine"]
        cfg = {**_page(e), **self._env()}
        self._page = {"voice": e.get("voice") if isinstance(e.get("voice"), dict) else {},
                      "out": e.get("out") if isinstance(e.get("out"), dict) else {}}
        if self.src is not None and self.src is not src:
            if str(e.get("client") or "") != (self.client or ""):
                self.src.taken_by = str(e.get("client") or "")   # its page is told, and stands down
            self.src.end()                               # the newest wins (design question 3)
        self.src, self._conn = src, None
        self._e.cancel("transcript gone")
        session = e.get("session") if isinstance(e.get("session"), str) else None
        if self.pipe is None or session != self.sid:
            self._begin(session, str(e.get("client") or ""), cfg, e)
        else:
            self.client = str(e.get("client") or self.client or "")
            self._catch_up(e)
            self._do("set", **cfg)
        if not self.listening:
            self.listening, self.stopped = True, None
            self._do("mic", mode=self._mode)
            self._do("start")
            self._said_at, self._segs = self._now(), 0
            self._say_health("stopped")
            self._idle()
        elif self.pipe.held:
            src.shut()                                   # only the newest few seconds are kept
        else:
            src.open()

    def _begin(self, session, client, cfg, e):
        """This session's pipeline, as the page and the record have things."""
        if self.listening:
            self._stop("another session")
        rows = list((self._record.get(session) or {}).get("rows") or []) if self._record is not None and session else []
        n = max(_int(e.get("rows"), 0, 50_000), len(rows))
        self._gen += 1
        self.sid, self.client, self._calls, self._said, self._spoke, self._shown = session, client, {}, {}, {}, {}
        self._ink, self._announced = {}, set()
        self._view, self._live, self._held = collections.OrderedDict(), None, {}
        self.pipe = Pipeline(Config(**cfg), str(e.get("home") or ""), _int(e.get("caps"), 0, CAPS_MAX), models=self._models)
        self.pipe.lines = [copy.deepcopy(r) for r in rows[:n]] + [{} for _ in range(n - len(rows))]
        self.pipe._seq = _int(e.get("seq"))
        if self._journal:
            self._journal("pipe_new", {"gen": self._gen, "session": session, "cfg": cfg, "home": str(e.get("home") or ""),
                                       "caps": self.pipe.caps, "seq": self.pipe._seq, "lines": self.pipe.lines,
                                       "weights": self._models is not None})     # whether it cut with the classifier

    def _catch_up(self, e):
        """Another socket in this session goes on from what the page has: the rows it decided
        meanwhile (a translator's stream), which the record has, and its count of captions, which
        begins at the time it loaded, so that one opened again counts past the last."""
        rows = list((self._record.get(self.sid) or {}).get("rows") or []) if self._record is not None else []
        p, n = self.pipe, max(_int(e.get("rows"), 0, 50_000), len(rows))
        more = [copy.deepcopy(r) for r in rows[len(p.lines):n]]
        more += [{} for _ in range(n - len(p.lines) - len(more))]
        seq, caps = max(p._seq, _int(e.get("seq"))), max(p.caps, _int(e.get("caps"), 0, CAPS_MAX))
        if more or (seq, caps) != (p._seq, p.caps):
            p.lines += more
            p._seq, p.caps = seq, caps
            if self._journal:
                self._journal("pipe_more", {"gen": self._gen, "seq": seq, "caps": caps, "lines": more})

    def _other(self, src, hello):
        """The page opened a stream it decides: this session's is over, before it writes a row."""
        if self.listening:
            self._stop("a translator's stream")
            self.src = None

    def _page_said(self, src, engine):
        """A setting changed on the page that opened no new stream."""
        if src is not self.src or self.pipe is None:
            return
        try:
            cfg = _page(engine)
        except ValueError:
            return
        self._page = {"voice": engine.get("voice") if isinstance(engine.get("voice"), dict) else self._page["voice"],
                      "out": engine.get("out") if isinstance(engine.get("out"), dict) else self._page["out"]}
        self._do("set", **cfg)

    def _stop_said(self, src, why=None):
        if src is not self.src:
            return
        if why == "stop":
            self._stop("stop")
        else:
            self._lose()

    def _close(self, src):
        src.end()
        if src is not self.src:
            return
        self.src = None
        if self.listening:
            self._lose()
            self._e.timer("transcript gone", GONE_S, lambda: (self._stop("the page went away"), self._tell()))

    def _lose(self):
        """The stream is gone with its socket; what was heard stays."""
        self._conn = None
        self._do("lost")

    def _stop(self, why):
        self._e.cancel("transcript gone")
        self._e.cancel("transcript idle")
        if self.listening:
            self.listening, self.stopped, self._conn = False, why, None
            self._do("stop")
        if self.src is not None:
            self.src.shut()
        for key in ("stream", "quiet"):
            self._say_health(key)

    # ---- a session left running ----------------------------------------------------------------
    # It stops by itself, so it cannot spend credits for days: after IDLE_MIN with no caption
    # (a held stretch is none), or FLAT_MIN with nothing coming in. A caption, not a word:
    # 2026-12-06 listened to an empty church for 15 hours, Soniox ending its stream at its
    # five-hour limit three times, while the old rule (no word of any kind) never fired. So
    # whatever it was that kept "speech" alive, captions are what count now; the check also
    # runs from Soniox's own messages, so it cannot stop running while they are paid for; and
    # Soniox's length limit, met with nothing said for LONG_QUIET_MIN, ends the session.
    def _idle(self):
        self._checked = self._now()
        self._e.timer("transcript idle", IDLE_CHECK_S, self._idle_check)

    def _quiet_ms(self):
        """How long nothing has been captioned (since Start, or a hold let go, if later): _do
        notes each caption as the pipeline makes it."""
        return self._now() - self._said_at

    def _idle_check(self):
        self._checked = self._now()
        if not self.listening or self.pipe is None:
            return
        quiet = self._quiet_ms()
        if quiet > IDLE_MIN * 60_000:
            why, said = "idle", f"nothing captioned for {IDLE_MIN // 60} h"
        elif self._mic is not None and self._mic.flat_for() > FLAT_MIN * 60:
            why, said = "flat", f"no sound for {FLAT_MIN} min"
        else:
            if quiet > QUIET_WARN_MIN * 60_000 and not self.pipe.held:
                self._say_health("quiet", "warn", f"Listening, but nothing captioned for {round(quiet / 60_000)} min",
                                 f"If the service is over, press Stop. Listening stops by itself after {IDLE_MIN // 60} h.")
            else:
                self._say_health("quiet")
            self._e.timer("transcript idle", IDLE_CHECK_S, self._idle_check)
            return
        self.auto_stop(why, said)

    def auto_stop(self, why, said):
        self._log(f"[transcript] auto-stopped — {said}", flush=True)
        self._fx_log("warn", f"listening stopped by itself: {said}")
        self._stop(why)
        self._say_health("stopped", "warn", f"Listening stopped by itself: {said}",
                         "Press Start when there is something to caption.", ttl_s=6 * 3600)
        self._tell()

    def _say_health(self, key, level=None, text="", hint="", ttl_s=None):
        if self._health is None:
            return
        if level:
            self._health.set(key, level, text, hint, ttl_s)
        else:
            self._health.clear(key)

    # ---- Soniox's stream ------------------------------------------------------------------------
    def _heard(self, src, conn, ev, **data):
        if src is not self.src:
            return
        if ev == "open":
            if self.listening and not self.pipe.held:
                self._conn = conn
                self._do("open")
                self._do("tap", tap=data["tap"])
                self._light("live", "Soniox streaming connected")
        elif conn != self._conn:
            return
        elif ev == "msg":
            self._do("soniox", msg=data["msg"], audio=data["audio"])
            if self._now() - self._checked > 3 * IDLE_CHECK_S * 1000:
                self._idle_check()                         # its timer is late: Soniox's messages cost money
        elif ev == "ear":
            self._do("ear", seq=data["seq"], name=data["name"], text=data["text"])
        elif ev == "lost":
            self._lose()
            n, why = data["tries"], data["why"]
            quiet = self._quiet_ms()
            if self.listening and "too long" in str(why).lower() and quiet > LONG_QUIET_MIN * 60_000:
                return self.auto_stop("idle", f"Soniox ended its stream at its length limit, "
                                              f"nothing captioned for {round(quiet / 60_000)} min")
            if n <= 3 or n % 12 == 0:                      # about one line a minute in a long outage
                self._fx_log("warn", f"Soniox stream lost ({why}) — reconnecting in {data['wait_ms'] / 1000:g} s (try {n})")
            self._light("reconnecting", f"Captions have stopped: {why}. Reconnecting to Soniox, try {n}")
        self._tell()

    def _light(self, state, text):
        self._stream = {"state": state, "text": text}
        if state == "reconnecting":
            self._say_health("stream", "error", text.replace("Captions have stopped: ", "No captions: Soniox stream lost: "),
                             _advice(text))
        else:
            self._say_health("stream")

    # ---- the pipeline ---------------------------------------------------------------------------
    def _now(self):
        return self._e.clock.mono() * 1000

    def _do(self, what, /, **data):
        if self.pipe is None:
            return
        now, wall = self._now(), self._e.clock.wall_ms()
        if self._journal:
            self._journal("pipe", {"gen": self._gen, "now": now, "wall": wall, "what": what, "data": data})
        for e in self.pipe.handle(now, wall, what, **data):
            getattr(self, "_fx_" + e[0])(*e[1:])
        if self.pipe is not None and self.pipe.segments != self._segs:
            self._segs, self._said_at = self.pipe.segments, now         # a caption: not idle
        waiting = len(self.pipe.pump.pending) if self.pipe is not None else 0
        if waiting != self._waiting:                      # the header's "waiting" for the translator
            self._waiting = waiting
            self._tell()

    def _fx_row(self, j, here):
        row = copy.deepcopy(j)                           # the record's rows are replaced, never changed
        if here:
            self._view[row["n"]] = row
        if self.sid and self._record is not None:
            self._record.row(self.sid, row["n"] - 1, row, self.client)
        self._e.hub.publish("transcript", "transcript.row", {"row": row, "here": here})

    def _fx_live(self, seq, text, tail):
        self._live = {"seq": seq, "text": text, "tail": tail}
        self._e.hub.publish("transcript", "transcript.live", self._live, keep=False)

    def _fx_held(self, seq, note):
        self._held[seq] = note
        self._e.hub.publish("transcript", "transcript.held", {"seq": seq, "note": note})

    def _fx_caption(self, kind, cap, text, lang, src, t, n):
        j = self.pipe.lines[n - 1] if 0 < n <= len(self.pipe.lines) else {}
        mine = j.get("why") == "translator"            # a translator's: its voice went with its call
        if not text and not (kind == "final" and mine):  # an empty translation: the page says so, the wall has none
            return
        page, out = self._page["voice"], self._page["out"]
        c = {"cap": cap, "kind": kind, "text": text, "lang": lang, "n": n}
        if kind == "final":
            if "route" in j:
                c["by"] = j.get("by")                    # the Router chose who: the page names it
            if mine:
                c["editable"], c["voiced"] = bool(text), cap in self._announced
            elif page.get("on") is True and self._voice is not None and self._can_say(page.get("params") or {}, lang):
                self._voice_n += 1
                c["voice"] = f"v{self._e.clock.wall_ms() // 1000 % 100000}.{self._voice_n}"
                self._said[cap] = (c["voice"], n)
        if text:
            self._wall.put({"cap": cap, "kind": kind, "text": text, **({"lang": lang} if lang else {}),
                            **({"src": src} if src else {}), **({"t": t} if t else {}),
                            **({"web": True} if kind != "partial" and out.get("web") is True else {}),
                            **({"project": True} if kind != "partial" and out.get("project") is True else {})})
        if kind == "partial":
            return                                       # the page shows a translation coming from transcript.draft
        if kind == "final" and cap in self._ink:         # a translator's: its words' times came with its call
            self._e.hub.publish("transcript", "transcript.caption", {**c, "said": [x for x in self._ink.pop(cap) if x is not None]})
        elif kind == "final":
            self._shown[cap] = c                         # told with its words' times, which come next
        else:
            self._e.hub.publish("transcript", "transcript.caption", c)

    def _fx_say(self, cap, text, lang, t):
        vcap, n = self._said.pop(cap, (None, None))
        if vcap is None:
            return
        page = self._page["voice"]
        due = None
        if page.get("clauses") is True and t and isinstance(page.get("delay_s"), (int, float)):
            due = round((t + page["delay_s"] * 1000 - self._e.clock.wall_ms()) / 1000, 2)
        try:
            self._voice.say({**(page.get("params") or {}), "cap": vcap, "seg": cap, "text": text, "target_lang": lang,
                             **({"web": True} if self._page["out"].get("web") is True else {}),
                             "voice_lag": round(self._lag, 2), **({"voice_due_s": due} if due is not None else {})})
        except ValueError as exc:
            self._fx_log("warn", f"voice: {exc}")
            self._e.hub.publish("voice", "voice.done", {"cap": vcap, "spoke": False, "err": str(exc)[:80]})
            return
        self._spoke[vcap] = [n, self._e.clock.wall_ms(), self._now(), due, False]

    def _fx_draft(self, n, text):
        self._e.hub.publish("transcript", "transcript.draft", {"n": n, "text": text}, keep=False)

    def _fx_failed(self, n, text):
        self._e.hub.publish("transcript", "transcript.failed", {"n": n, "text": text})
        now = self._now()
        self._failed_at.append(now)
        recent = sum(1 for t in self._failed_at if now - t < 300_000)
        if recent >= 3:
            self._say_health("translator", "warn", f"The translator failed {recent} times in 5 minutes",
                             "Those lines kept Soniox's translation. Another model in Settings may do better.", ttl_s=300)

    def _fx_revised(self, seq, text):
        self._e.hub.publish("transcript", "transcript.revised", {"seq": seq, "text": text})

    def _fx_shown(self, cap, said):
        c = self._shown.pop(cap, None)
        if c is not None:
            self._e.hub.publish("transcript", "transcript.caption", {**c, "said": [t for t in said or () if t is not None]})
        else:                                            # a translator's batch, as it goes: its caption comes later
            self._ink[cap] = list(said or ())
            while len(self._ink) > INK_KEEP:
                del self._ink[next(iter(self._ink))]

    def _fx_ask(self, call, what, body):
        if call in self.pipe.pump.calls:
            return self._ask_stream(call, body)
        dropped = threading.Event()
        self._calls[call] = dropped
        gen, fn = self._gen, self._providers.get(what)

        def run():
            try:
                data = fn(body, dropped) if fn is not None else None
            except Exception as exc:                     # noqa: BLE001 -- the provider's: nothing came
                self._log(f"[transcript] {what}: {type(exc).__name__}: {str(exc)[:120]}", flush=True)
                data = None
            self._e.post("said", gen=gen, call=call, data=data)
        self._run(run)

    def _ask_stream(self, call, body):
        """A translator's call. Its answer comes line by line. When the page speaks, the batch's
        voice rides on the call, and the page is told its id now: the voice is heard in the order
        the calls went, as the page's tickets were."""
        c, page, out = self.pipe.pump.calls[call], self._page["voice"], self._page["out"]
        vid = None
        if page.get("on") is True and self._voice is not None and self._can_say(page.get("params") or {}, c.target):
            self._voice_n += 1
            vid = f"v{self._e.clock.wall_ms() // 1000 % 100000}.{self._voice_n}"
            first = min((x for x in c.said if x is not None), default=None)
            due = None
            if page.get("clauses") is True and first and isinstance(page.get("delay_s"), (int, float)):
                due = round((first + page["delay_s"] * 1000 - self._e.clock.wall_ms()) / 1000, 2)
            body = {**body, **(page.get("params") or {}), "tts": True, "voice_lag": round(self._lag, 2),
                    **({"voice_due_s": due} if due is not None else {}), "voice_cap": vid,
                    **({"voice_seg": c.seg} if out.get("web") is True else {})}
            self._announced.add(c.seg)
            self._spoke[vid] = [c.row.j["n"], self._e.clock.wall_ms(), self._now(), due, False]
            self._e.hub.publish("transcript", "transcript.voice", {"voice": vid, "cap": c.seg, "n": c.row.j["n"], "lang": c.target,
                                                                   **({"t": first} if first else {})})
        dropped = threading.Event()
        self._calls[call] = dropped
        gen, fn = self._gen, self._providers.get("translate_stream")

        def run():
            try:
                lines = fn(body, dropped) if fn is not None else iter(())
            except Exception as exc:                     # noqa: BLE001 -- no answer, and no voice was opened for it
                self._log(f"[transcript] translate: {type(exc).__name__}: {str(exc)[:120]}", flush=True)
                self._e.post("said", gen=gen, call=call, data=None, voice=vid)
                return
            try:
                for line in lines:
                    if dropped.is_set():
                        return
                    self._e.post("said", gen=gen, call=call, data=line, kind="line")
                self._e.post("said", gen=gen, call=call, data=None, kind="end")
            except Exception as exc:                     # noqa: BLE001 -- broken on the way: as the page's network failing
                self._log(f"[transcript] translate: {type(exc).__name__}: {str(exc)[:120]}", flush=True)
                self._e.post("said", gen=gen, call=call, data=None)
            finally:
                if hasattr(lines, "close"):
                    lines.close()                        # a model still writing is no longer read; its voice ends
        self._run(run)

    def _answer(self, gen, call, data, kind="answer", voice=None):
        if voice is not None:                            # announced, and never opened: nothing will come for it
            self._e.hub.publish("voice", "voice.done", {"cap": voice, "spoke": False, "err": "no translation"})
        if gen != self._gen or call not in self._calls:
            return
        if kind == "line":
            self._do("line", call=call, line=data)
        elif kind == "end":
            self._calls.pop(call, None)
            self._do("end", call=call)
        else:
            self._calls.pop(call, None)
            self._do("answer", call=call, data=data)
        self._tell()

    def _fx_drop(self, call):
        dropped = self._calls.pop(call, None)
        if dropped is not None:
            dropped.set()

    def _fx_timer(self, name, ms):
        gen = self._gen

        def ring():
            if gen == self._gen:
                self._do("timer", name=name)
                self._tell()
        self._e.timer(f"transcript {name}", ms / 1000, ring)

    def _fx_cancel(self, name):
        self._e.cancel(f"transcript {name}")

    def _fx_history(self, body):
        fn = self._providers.get("history")
        if fn is not None:
            fn(body)

    def _fx_packet(self, seq, text, prev):
        if self.src is not None:
            self.src.packet(seq, text, prev)

    def _fx_stream(self, what):
        if what in ("close", "reopen"):
            self._conn = None                            # what it says from now on is not read
        if what == "close":
            self._light("", "held" if self.listening else "")
        if self.src is not None:
            {"open": self.src.open, "close": self.src.shut, "finalize": self.src.finalize, "reopen": self.src.reopen}[what]()

    def _fx_log(self, level, text):
        if level in ("warn", "err"):
            self._log(f"[transcript] {text}", flush=True)
        self._e.hub.publish("log", "log", {"level": level, "msg": text})

    def _fx_lat(self, key, ms):
        self._e.hub.publish("transcript", "transcript.note", {"lat": [key, ms]}, keep=False)

    def _fx_reason(self, why):
        self._e.hub.publish("transcript", "transcript.note", {"reason": why}, keep=False)

    def _fx_light(self, state, text):
        self._e.hub.publish("transcript", "transcript.note", {"light": [state, text]}, keep=False)

    def _fx_cache(self, cache, model):
        self._e.hub.publish("transcript", "transcript.note", {"cache": [cache, model]}, keep=False)

    def _fx_home(self, lang):
        pass                                             # in the state

    def _fx_direction(self, lang):
        pass                                             # in the state

    def _fx_auto_flip(self, on):
        pass                                             # in the state, and the page's settings take it

    def _fx_error(self, text):
        self._log(f"[transcript] pipeline: {text}", flush=True)

    # ---- the voice -----------------------------------------------------------------------------
    def _voiced(self, vcap, line, spoke=None, err=None, notes=None):
        """A spoken caption's audio, timed on its row as the page timed it (scorecard: voice); with
        what was decided for each of its clips: Luna's score, said shorter, left out (aron/voice.py)."""
        s = self._spoke.get(vcap)
        if s is None:
            return
        n, sent, at, due, first = s
        j = self.pipe.lines[n - 1] if 0 < n <= len(self.pipe.lines) else None
        if j is None:
            return
        v = j.setdefault("voice", {"sent": sent, **({"due_s": due} if due is not None else {})})
        if line is not None:
            if first:
                return
            s[4] = True
            v["first"] = round(self._now() - at)
            self._say_health("voice")
            if line.get("in_ms") is not None:
                v["in"] = line["in_ms"]
            if line.get("ttfb_ms") is not None:
                v["ttfb"], v["queue"] = line["ttfb_ms"], line.get("queue_ms") or 0
        else:
            del self._spoke[vcap]
            v["end"] = round(self._now() - at)
            if isinstance(notes, list) and notes:
                v["clips"] = notes
            if err:
                v["err"] = str(err)[:80]
                self._say_health("voice", "error", f"The voice is failing: {str(err)[:140]}",
                                 "Check Settings › Voice: the voice picked, and the service's key.", ttl_s=120)
        self._fx_row(j, n in self._view)

    def _player(self, d, t=None):
        """How much the room's voice has queued: the voice paces itself by it."""
        q, h = d.get("queued_s"), d.get("held_s", 0)
        if all(isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x < 3600 for x in (q, h)):
            self._lag = q + h

    # ---- the operator ----------------------------------------------------------------------------
    def _clear(self, a):
        upto, wall = a.get("upto", 0), a.get("wall") is True
        if isinstance(upto, bool) or not isinstance(upto, int) or not 0 <= upto < 2 ** 53:
            raise ValueError("upto")
        if self.pipe is not None:
            self._do("clear_wall" if wall else "clear")
            upto = max(upto, self.pipe.caps)
        if not wall:
            self._view, self._live, self._held = collections.OrderedDict(), None, {}
        self._wall.clear(upto)
        self._tell()

    def _edit(self, a):
        """The operator corrected a translator's caption."""
        cap, text = a.get("cap"), a.get("text")
        if not isinstance(cap, str) or not 0 < len(cap) <= 64 or not isinstance(text, str) or len(text) > 2000:
            raise ValueError("edit")
        self._do("edit", cap=cap, text=text)
        self._tell()

    def _fresh(self, a):
        """A new record: this session's rows go nowhere until the next Start names one."""
        if self.pipe is not None and a.get("id") == self.sid:
            self._do("fresh")
            self.sid = None
            self._view, self._live, self._held = collections.OrderedDict(), None, {}
            self._tell()

    def _mic_moved(self, state, gone):
        if state["mode"] != self._mode:
            self._mode = state["mode"]
            why = next((d.get("why") for k, d in reversed(getattr(self._mic, "did", [])) if k == "mode"), "")
            held = self.pipe is not None and self.pipe.held
            self._do("mic", mode=self._mode, why=why or "")
            if held and not self.pipe.held:
                self._said_at = self._now()                # the held stretch is not silence
            self._tell()

    # ---- what is told ------------------------------------------------------------------------------
    def state(self):
        p = self.pipe
        return {"listening": self.listening, "session": self.sid, "client": self.client, "audio": self.src is not None,
                "caps": p.caps if p else 0,
                "direction": p.direction.src if p else "", "auto_flip": p.cfg.auto_flip if p else None,
                "home": p.gate.home if p else "", "router": copy.deepcopy(p.router.tally) if p else {},
                "stream": dict(self._stream), "waiting": len(p.pump.pending) if p else 0,
                **({"stopped": self.stopped} if self.stopped else {})}

    def _tell(self):
        s = self.state()
        if s != self._told:
            self._told = s
            self._e.hub.publish("transcript", "transcript.state", s)

    def snapshot(self):
        """from: the first row of the transcript as it stands (rows since the last Clear)."""
        first = next(iter(self._view), len(self.pipe.lines) + 1 if self.pipe else 1)
        editable = {c.row.j["n"]: cap for cap, c in self.pipe.editable.items()} if self.pipe else {}
        return {"state": self.state(), "from": first, "rows": list(self._view.values()), "live": self._live, "held": dict(self._held),
                "editable": editable}
