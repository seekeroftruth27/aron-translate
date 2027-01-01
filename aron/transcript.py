"""The transcript on the server (V3-DESIGN.md §4, docs/v3-plan.md Phases 8c and 9c). The engine
decides what a caption is and when it is committed, and the page shows it: Soniox's own captions
("none, fast"), the Router's, and a translator's. The pipeline (aron/pipeline) says what is to be
done; this does it: Soniox's stream, the providers, the wall, the voice and the record.

A translator's call is answered line by line, as translate_lines answers (aron/translate.py). Its voice rides on
it (aron/voice.py): the page is told the voice's id as the call goes, so the voice is heard in the
order the calls went.

The audio socket (/stt-stream) identifies the client, session and PCM sample rate. The engine
derives all service options from Settings. The first socket starts listening and its Stop
ends it. A socket that closes without Stop leaves the session listening for GONE_S, for the page to
come back.

Inputs, besides the commands:
    audio {ev, src, ...}   a page's audio socket: open {hello}, stop {why}, close.
                           Earlier journals can also contain page and other events.
                           A page's next socket in the same session goes on with the audio of its last
                           (aron/soniox.py Tape), from the first word no caption was made of
    heard {src, conn, ev}  what its Soniox stream said (aron/soniox.py); a source with a `lane` is a
                           language's own stream, which follows the page's (aron/pipeline/sxlane.py)
    said {gen, call, data} a provider's answer
    voice_clip {parts}     the voice cut a clip from these parts of captions (aron/tts.py on_clip)

Events, on the topic `transcript`:
    transcript.row      {row, here}          a row as the record has it; here: in the transcript as it stands
    transcript.live     {seq, text, tail, at?, upto?}   the row being heard: its final words and the tentative tail;
                                             where each began, as a row has it (aron/pipeline/packets.py)
    transcript.held     {seq, note}          a row nothing is made of, and why; "": its words are heard again
    transcript.caption  {cap, kind, text, lang, n, band?, first?, by?, said?, voice?, out?, voiced?, editable?}
                                             n: its row; voice: the voice's id for it, if it is spoken, and out:
                                             on which output; voiced: told already, with transcript.voice; band:
                                             with several languages, which (0 is the row's own caption); first: is
                                             it on the first projector, where that is not band 0
    transcript.voice    {voice, out, cap, n, lang}   a translator's batch will be spoken
    transcript.draft    {n, text, lang?, band?}   a translation as it comes; transcript.failed {n, text, lang?,
                                             band?}: what went wrong; lang and band with three or more
    transcript.revised  {seq, text}          a row's words as Soniox finalised them
    transcript.note     {lat: [key, ms]} | {reason} | {light: [state, text]} | {cache: [cache, model]}
    transcript.state    {listening, session, client, audio, caps, from, direction, auto_flip, home, router, stream,
                         bands?, stopped?}
                                             from: the first row since the last Clear;
                                             audio: a page's audio socket is on it; caps: the newest caption's number;
                                             bands: with three languages or more, the language each band is in now;
                                             stopped: why it stopped ("idle" and "flat": by itself, _idle_check)
    snapshot            {state, from, rows, live, held, editable, editable_more?}   the rows since the last
                                             Clear, from row `from`; editable: {n: cap} of the translator's
                                             captions; editable_more: {n: {lang: cap}}, of a row's other languages
Commands include transcript.clear {wall?}, transcript.edit {cap, text} and session.new.
The source is always detected in a live service. Sensors: voice.player {out, queued_s, held_s}, what an
output of the voice has still to play, which its cutting reads; voice.next {cap, queued_s, rate, quiet_s},
an output's player has come to a caption, and is told when to say it: voice.turn {cap, ...} on the topic
`voice` (aron/pace.py). Each output of this computer has a voice of its own, with its own queue and pace.
"""
import collections
import copy
import re
import threading
from concurrent.futures import ThreadPoolExecutor

from .pace import Pace
from .pipeline.core import Pipeline
from .pipeline.model import MAX_LANGS, Config
from .service import turn

GONE_S = 30.0                      # a listening page's audio away this long: it has stopped
IDLE_MIN = 180                     # no caption this long: listening stops (a session left running)
FLAT_MIN = 20                      # the input dead flat this long: listening stops (nothing comes in)
QUIET_WARN_MIN = 20                # no caption this long, not held: the health light says so
LONG_QUIET_MIN = 60                # Soniox ended its stream at its length limit, no caption this long: stop
IDLE_CHECK_S = 10.0
NARROW_WAIT_S = 30.0               # fewer streams is never urgent: they wait this long at most for a real pause
LINGER_S = 60.0                    # one language spoken this long: the streams narrow to what it needs (_spoken)
CHANGE_S = 4.0                     # a change that opens a stream waits this long at most for the gap after a sentence (_page_said)
CAPS_MAX = 2 ** 53 - 1              # the page counts its captions from the time it loaded
LEADING = re.compile(r"^[\s.,;:!?…。，、！？؟،।]+")            # the end of the words before, at the front of these
INK_KEEP = 50                      # a translator's batches, their words' times, until their captions
ACCOUNT = re.compile("api key|exhausted", re.I)          # Soniox's words for a key, or an account, it refuses
CALLS_MAX = 200                    # requests out at once: one let go keeps its thread until its provider says a word, 25 s at most. With
                                   # 32 threads, five languages and a silent provider its backup waited 11 s for one, and up to 29
CAPS_KEEP = 500                              # captions whose language, and website, are remembered: a fix comes soon, an edit may not


def decides(hello):
    """A browser identifies its PCM and may ask to resume a known service."""
    return (isinstance(hello, dict) and isinstance(hello.get("client"), str) and 0 < len(hello["client"]) <= 128
            and type(hello.get("sample_rate")) is int and 8000 <= hello["sample_rate"] <= 192000)


def _page(e):
    """Pipeline fields shared by live plans and archived page configurations."""
    try:
        return {**({"targets_only": True} if e.get("targets_only") else {}),
                **({"shared_target": e["shared_target"]} if "shared_target" in e else {}),
                **({"sx_targets": e["sx_targets"]} if "sx_targets" in e else {}),
                **({"about": str(e["about"])} if "about" in e else {}),
                "langs": [str(x) for x in e["langs"]][:MAX_LANGS], "model": str(e["model"]), "router": e["router"] is True,
                "every": e.get("every") is True, "backups": {str(k): str(x) for k, x in (e.get("backups") or {}).items()},
                "auto_flip": e["auto_flip"] is True, "min_chars": int(e["min_chars"]), "pace": int(e.get("pace", 2)),
                "early": e.get("early") is True,
                "ears": [str(x) for x in e["ears"]][:4]}
    except (KeyError, TypeError, ValueError, AttributeError):
        raise ValueError("engine") from None


def _which(lang, band):
    """A lane's translation: which language, and which band."""
    return {**({"lang": lang} if lang else {}), **({"band": band} if band is not None else {})}


def _base(data):
    """Where a stream begins in the page's audio, as its source told it."""
    return {"base": data["base"]} if data.get("base") is not None else {}


def _web(out, lang, what, before=True):
    """Does this language's `what` go to the website: "text", its captions, or "speech", its voice
    for phones? Each language says, under its tag on the page (out.text, out.speech). A page from
    before says `web` for them all, which `before` keeps: True, as it was. A phone plays a clip
    beside its caption: no captions, no voice."""
    if what == "speech" and not _web(out, lang, "text", before):
        return False
    langs = out.get(what)
    if isinstance(langs, list):
        return lang in langs
    return before and out.get("web") is True


def _int(x, lo=0, hi=10 ** 9):
    return x if isinstance(x, int) and not isinstance(x, bool) and lo <= x <= hi else lo


def _advice(why):
    """What to do about a stream that is lost."""
    if ACCOUNT.search(why):
        return ("This is the key, or the Soniox account: see console.soniox.com. For another key, put it in the .env file "
                "(SONIOX_API_KEY) and start Áron again.")
    return "Usually the network or Soniox itself. Áron keeps reconnecting by itself."


class Transcript:
    def __init__(self, engine, wall, record=None, voice=None, mic=None, providers=None, env=lambda: {},
                 can_say=lambda params, lang: True, journal=None, log=print, run=None, health=None,
                 phones=None, settings=None, metrics=None):
        """providers: {route, quote, translate}(body, dropped) -> the answer, or None for nothing;
        dropped is an Event set when it is no longer waited for. translate_stream(body, dropped):
        a translator's answer, its lines one by one, which it keeps for the next as well; what
        translate said is kept as it was shown: history(body), history_fix(body). env(): the .env's
        part of the pipeline's Config. can_say(params, lang): the voice can say it. run(fn): where
        a provider's call is made (a few threads of its own).
        health: what this says is wrong goes there (aron/health.py). phones: the website's speech for
        a language the room's voice is not saying (aron/outputs/web.py PhoneSpeech), or None."""
        self.settings, self.metrics = settings, metrics
        if metrics is not None:
            engine.sensor("caption.received", lambda d, t=None: metrics.arrived(d) if engine.by == self.client else None)
        self._e, self._wall, self._record, self._voice, self._mic = engine, wall, record, voice, mic
        self._phones = phones
        self._providers, self._env, self._can_say, self._journal, self._log = providers or {}, env, can_say, journal, log
        self._health = health
        # a translator's call holds a thread to the end of its voice, and five languages may each have
        # a check or two and a call out: with 8 threads the next waited up to 4 s (2026-12-15)
        self._run = run or ThreadPoolExecutor(CALLS_MAX, thread_name_prefix="transcript").submit
        self._said_at, self._segs, self._checked = 0.0, 0, 0.0   # the last caption (or Start, or a hold let go)
        self._failed_at = collections.deque(maxlen=20)             # a translator's failures, when
        self.pipe, self.sid, self.client, self.src, self._conn = None, None, None, None, None
        self._last_src = None                                      # a listening page's last socket, gone: its next goes on from it
        self.listening, self.stopped = False, None
        self._gen, self._calls, self._said = 0, {}, {}           # gen: which pipeline; its calls -> (dropped?, the voice on it); caption -> (voice id, row)
        self._shown, self._ink = {}, {}                          # a final caption, told once its words' times are known; those times
        self._spoke, self._voice_n = {}, 0                       # voice id -> [row n, sent, when, due, has it been heard]
        self._lag = {}                                           # output -> what its player has still to say (s)
        self.paces = {}                                          # output -> when its voice says each caption, and how fast
        self._out_of = collections.OrderedDict()                 # voice id -> its output
        self._announced = set()                                  # a translator's captions whose voice the page was told
        self._went = collections.OrderedDict()                   # caption -> {lang, web}: its language; did it go to the website
        self._view, self._live, self._held, self._cells = collections.OrderedDict(), None, {}, {}
        self._mode = mic.state()["mode"] if mic is not None else "speaking"
        self._page = {"voice": {}, "out": {}, "room": {}}
        self._say_next, self._own = {}, {}                       # a caption the voice says though it is not the pipeline's first;
        #                                                          a row shown as it was said -> (its id, language, text)
        self._stream, self._told, self._waiting = {"state": "", "text": ""}, None, 0
        self._change = None                                      # a change that waits (_page_said): (the pipeline's settings, the streams', since when, reach)
        self._rest, self._wide, self._spoken_lang = None, False, ""   # the streams' layout (_spoken)
        self._lane_conn = {}                                     # each language's own stream: the one it reads
        self._lane_ill = set()                                   # those the health light says are lost
        engine.on("audio", self._audio)
        engine.on("heard", self._heard)
        engine.on("said", self._answer)
        engine.on("voice_clip", self._clip)
        engine.command("transcript.clear", self._clear)
        if settings is None:  # archived pair sessions
            engine.command("direction.swap", self._swap)
            engine.command("direction.set", self._set_source)
        engine.command("transcript.edit", self._edit)
        engine.also("session.new", self._fresh)
        engine.sensor("voice.player", self._player)
        engine.sensor("voice.next", self._next)
        engine.snapshot("transcript", self.snapshot)
        if mic is not None:
            mic.watchers.append(self._mic_moved)
        if voice is not None:
            voice.watchers.append(self._voiced)

    # ---- the page's audio sockets ------------------------------------------------------------
    def _audio(self, ev, src, **data):
        {"open": self._open, "page": self._page_said, "stop": self._stop_said, "close": self._close, "other": self._other}[ev](src, **data)
        self._tell()

    def _plan(self):
        """The settings' plan, with the Soniox streams the language being spoken needs."""
        return self.settings.service.plan(self.settings.values, self._rest, self._wide)

    def configure(self, values):
        plan = self._plan()
        self._wall.lay(plan["room"]["screens"])
        if self.pipe:
            self._page = {"voice": plan["voice"], "out": plan["out"], "room": plan["room"]}
            if self.src and (self._change or any(getattr(self.pipe.cfg, k) != x for k, x in _page(plan).items())
                             or plan["sx_model"] != self._recognizer):
                self._recognizer = plan["sx_model"]
                self._page_said(self.src, plan, self.src.configure(plan))
        self._tell()

    def _open(self, src, hello):
        if self.settings:
            if not self.listening:
                self._unspoken()                         # a new Start: nobody has been heard yet
            plan = self._plan()
            self._recognizer = plan["sx_model"]
            streams = src.configure(plan)
            if streams[0] != src.key:
                src.tune(*streams)
            client = hello["client"]
            sid = self.sid if self.listening else hello.get("session")
            rec = self._record.begin(sid, client, self.settings)
            e = dict(plan, session=rec["id"], client=client, caps=rec["caps"], seq=rec.get("seq", 0))
        else:
            e = hello["engine"]
        cfg = {**_page(e), **self._env()}
        self._page = {k: e.get(k) if isinstance(e.get(k), dict) else {} for k in ("voice", "out", "room")}
        session = e.get("session") if isinstance(e.get("session"), str) else None
        last, self._last_src = self.src or self._last_src, None
        self._unchange()                                 # the hello says it all
        if self.src is not None and self.src is not src:
            if str(e.get("client") or "") != (self.client or ""):
                self.src.taken_by = str(e.get("client") or "")   # its page is told, and stands down
            self.src.end()                               # the newest wins (design question 3)
        if self.listening and self.pipe is not None and session == self.sid and last is not None and last is not src:
            self._lose(every=True)                       # before the new settings: what was half said is heard again, under them
            if hasattr(src, "follow"):
                src.follow(last)
        self.src, self._conn = src, None
        self._e.cancel("transcript gone")
        if self.pipe is None or session != self.sid:
            self._begin(session, str(e.get("client") or ""), cfg, e)
        else:
            self.client = str(e.get("client") or self.client or "")
            self._catch_up(e)
            self._do("set", **cfg)
        if not self.listening:
            self.listening, self.stopped = True, None
            self.paces, self._lag = {}, {}
            if self.settings:
                self._record.event(self.sid, "listen", on=True)
            self._do("mic", mode=self._mode)
            self._do("start")
            if not cfg["auto_flip"] and isinstance(e.get("source"), str):
                self._do("source", lang=e["source"][:16])    # set by hand, and with Auto off it stays so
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
        record = (self._record.get(session) or {}) if self._record is not None and session else {}
        rows = record.get("rows") or []
        if self.metrics:
            self.metrics.clear()
        n = max(_int(e.get("rows"), 0, 50_000), len(rows))
        # its captions are numbered on from the last one's, however early this page was opened: a Clear
        # has wiped everything up to there
        caps = max(_int(e.get("caps"), 0, CAPS_MAX), self.pipe.caps if self.pipe is not None else 0)
        for out, _ in self._calls.values():
            out.set()                                    # what the last one still asked for goes nowhere: nor is it spoken
        self._gen += 1
        self.sid, self.client, self._calls, self._said, self._spoke, self._shown = session, client, {}, {}, {}, {}
        self._ink, self._announced, self._went = {}, set(), collections.OrderedDict()
        self._say_next, self._own, self._own_id = {}, {}, f"r{self._e.clock.wall_ms() // 1000}"
        self._view, self._live, self._held, self._cells = collections.OrderedDict(), None, {}, {}
        self.pipe = Pipeline(Config(**cfg), str(e.get("home") or ""), caps)
        self.pipe.lines = [copy.deepcopy(r) for r in rows[:n]] + [{} for _ in range(n - len(rows))]
        if self.settings:
            first = max(record.get("cleared_rows", 0), len(rows) - 1000)
            self._view.update((r["n"], r) for r in rows[first:] if r.get("n"))
        self.pipe._seq = _int(e.get("seq"))
        if self._journal:
            self._journal("pipe_new", {"gen": self._gen, "session": session, "cfg": cfg, "home": str(e.get("home") or ""),
                                       "caps": self.pipe.caps, "seq": self.pipe._seq, "lines": self.pipe.lines,
                                       "cut": "marks"})     # its rule: before 2026-12-30 it was the v2 page's (validation/v2/v2_cut.py)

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

    # ---- a setting changed ---------------------------------------------------------------------
    # Nearly all are taken up at once. One that opens a stream (a language added or taken away, the
    # Recognizer, the ears, who writes the captions) waits for the gap after a sentence: the streams
    # hear again what was not captioned yet, and Soniox works through more than 2.6 s of that hardly
    # faster than it was said. Made in mid-sentence, the captions came late for a minute, and later
    # with each press (2026-12-15). Until it is made everything goes on as it was, the wall's bands
    # too; of several meanwhile the newest counts, and one taken back is none.
    def _page_said(self, src, engine, streams=None, reach=None, wait_s=CHANGE_S):
        """How the page has things now. streams: (key, connect, hears, lane), what Soniox is to be told
        (aron/soniox.py tune), or None: as it was. reach: a language began there that the new streams are
        for (_spoken); they hear it from there, and the change is made at once."""
        if src is not self.src or self.pipe is None:
            return
        try:
            cfg = _page(engine)
        except ValueError:
            return
        self._page = {k: engine.get(k) if isinstance(engine.get(k), dict) else self._page[k] for k in ("voice", "out", "room")}
        if self._change is None:
            self._e.timer("transcript change", wait_s, lambda: (self._make_change(), self._tell()))
        self._change = cfg, streams, self._now() if self._change is None else self._change[2], reach
        if reach is not None:
            self._make_change()
        else:
            self._change_if_due()

    def _change_if_due(self):
        """The change that waits is made, if no stream begins with it, none is open, or it is the gap after
        a sentence."""
        if self._change is None:
            return
        cfg, streams, _, _ = self._change
        new, p = self.pipe.cfg.but(**cfg), self.pipe
        begins = streams is not None and self.src is not None and streams[0] != self.src.key or set(new.own_streams()) - set(p.sx)
        if not begins or not self.listening or p.held or self._conn is None or p.due(self.src.tape.end, new):
            self._make_change()

    def _make_change(self):
        change, src = self._unchange(), self.src
        if change is None:
            return
        cfg, streams, at, reach = change
        other = streams is not None and src is not None and streams[0] != src.key
        if other:
            if self.listening:
                self._lose(every=True)                   # what was half said is heard again, as the settings are now
            src.tune(*streams)
        self._do("set", **cfg, **({"reach": reach} if reach is not None else {}))
        if other and self.listening and not self.pipe.held:
            src.reopen()
        if self._now() - at >= 100:
            self._fx_log("info", f"settings taken up in the gap after a sentence, {(self._now() - at) / 1000:.1f} s after the press")

    def _unchange(self):
        """No change waits any more. Returns the one that did."""
        change, self._change = self._change, None
        if change is not None:
            self._e.cancel("transcript change")
        return change

    def _stop_said(self, src, why=None):
        if src is not self.src:
            return
        if why == "stop":
            self._stop("stop")
        else:
            self._lose(every=True)

    def _close(self, src):
        src.end()
        if src is not self.src:
            return
        self.src = None
        if self.listening:
            self._last_src = src
            self._lose(every=True)
            self._e.timer("transcript gone", GONE_S, lambda: (self._stop("the page went away"), self._tell()))

    def _lose(self, every=False):
        """The main stream is gone. every: the page's socket is, and each language's stream with it."""
        self._conn = None
        if every:
            self._lane_conn = {}
        self._do("lost", **({"every": True} if every else {}))

    def _stop(self, why):
        self._e.cancel("transcript gone")
        self._e.cancel("transcript streams")
        self._e.cancel("transcript idle")
        self._last_src = None                            # the next Start hears nothing of this
        change = self._unchange()
        if self.listening:
            self.listening, self.stopped, self._conn = False, why, None
            self._do("stop")
            if self.settings:
                self._record.event(self.sid, "listen", on=False, why=why)
        if change is not None:
            self._do("set", **change[0])                 # what is still coming in goes by the settings as they are
        if self.src is not None:
            self.src.shut()
        for key in ("stream", "quiet", "translator.model"):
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
        if getattr(src, "lane", None):
            return self._lane_heard(src, src.lane, conn, ev, **data)
        if src is not self.src:
            return
        if ev == "open":
            if self.listening and not self.pipe.held:
                self._conn = conn
                self._do("open", **_base(data))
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
            if self.pipe.cfg.shared_target and self._lane_conn:
                name = self.pipe.cfg.name(self.pipe.cfg.shared_target)
                self._light("reconnecting", f"{name} captions interrupted ({why}). Reconnecting to Soniox, try {n}")
            else:
                self._light("reconnecting", f"Captions have stopped: {why}. Reconnecting to Soniox, try {n}")
        self._tell()

    def _lane_heard(self, src, lang, conn, ev, **data):
        """An additional target's stream under "none, fast" or the Router."""
        main = self.src
        if main is None or getattr(src, "main", None) is not main or getattr(main, "lanes", {}).get(lang) is not src:
            return
        name = self.pipe.cfg.name(lang) if self.pipe is not None else lang
        if ev == "open":
            if self.listening and self.pipe is not None and not self.pipe.held:
                self._lane_conn[lang] = conn
                self._do("lane_open", lang=lang, tap=data.get("tap"), **_base(data))
                self._lane_well([lang])
        elif conn != self._lane_conn.get(lang):
            return
        elif ev == "msg":
            self._do("lane_soniox", lang=lang, msg=data["msg"], audio=data["audio"])
        elif ev == "lost":
            self._lane_conn.pop(lang, None)
            self._do("lane_lost", lang=lang)
            n, why = data["tries"], data["why"]
            if n <= 3 or n % 12 == 0:
                self._fx_log("warn", f"{name}: its Soniox stream lost ({why}) — reconnecting in {data['wait_ms'] / 1000:g} s (try {n})")
            self._lane_ill.add(lang)
            self._say_health(f"stream {lang}", "warn", f"No {name} captions: its Soniox stream is lost ({why}), try {n}", _advice(why))
        self._tell()

    def _sync_lanes(self):
        """Each language's own stream follows the page's: made and ended as the pipeline wants them.
        And each stream's source knows where its next begins, whenever that is."""
        p, src = self.pipe, self.src
        if p is None:
            return
        want = {lang: p.sx[lang].taken for lang in p.sx_langs()}
        self._lane_well([x for x in self._lane_ill if x not in want or p.held or not self.listening])
        if src is None:
            return
        # One physical stream has two independent readers. On reconnect replay from
        # whichever reader is behind. Never open another connection for the shared target.
        shared = want.pop(p.cfg.shared_target, None)
        src.since = min(p.taken, shared) if shared is not None else p.taken
        if not hasattr(src, "set_lanes"):
            return
        if set(src.lanes) != set(want):
            for lang in [x for x in self._lane_conn if x not in want]:
                del self._lane_conn[lang]
            src.set_lanes(want)
        for lang, f in src.lanes.items():
            f.since = want[lang]

    def _lane_well(self, langs):
        """These languages' streams are back, or not wanted: the health light says no more of them."""
        for lang in langs:
            self._lane_ill.discard(lang)
            self._say_health(f"stream {lang}")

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
        if what in ("lost", "mic", "swap", "source"):
            self._make_change()                          # nothing left to wait for; or the operator goes by the settings as they are
        now, wall = self._now(), self._e.clock.wall_ms()
        if self._journal:
            self._journal("pipe", {"gen": self._gen, "now": now, "wall": wall, "what": what, "data": data})
        for e in self.pipe.handle(now, wall, what, **data):
            getattr(self, "_fx_" + e[0])(*e[1:])
        self._as_said()
        self._sync_lanes()
        if self.pipe is not None and self.pipe.segments != self._segs:
            self._segs, self._said_at = self.pipe.segments, now         # a caption: not idle
        waiting = self.pipe.waiting() if self.pipe is not None else 0
        if waiting != self._waiting:                      # the header's "waiting" for the translator
            self._waiting = waiting
            self._tell()
        self._change_if_due()

    def _fx_row(self, j, here):
        row = copy.deepcopy(j)                           # the record's rows are replaced, never changed
        if here:
            self._view[row["n"]] = row
        if self.sid and self._record is not None:
            self._record.row(self.sid, row["n"] - 1, row, self.client)
        self._e.hub.publish("transcript", "transcript.row", {"row": row, "here": here})

    def _fx_live(self, seq, text, tail, at=None):
        self._live = {"seq": seq, "text": text, "tail": tail, **(at or {})}
        self._e.hub.publish("transcript", "transcript.live", self._live, keep=False)

    def _fx_held(self, seq, note):
        if not note and self._held.pop(seq, None) is None:
            return                                       # heard again, and it was not held
        if note:
            self._held[seq] = note
        self._e.hub.publish("transcript", "transcript.held", {"seq": seq, "note": note})

    # ---- the room, and the readers of each language ------------------------------------------------
    def _place(self, cap, lang, band):
        """Where a caption goes in the room, as the operator has it in the tables: (the projectors it is shown on,
        the output it is said on, None for no voice). Each projector, and each output, has the first of its
        languages that is not being spoken (aron/service.py turn)."""
        room, c = self._page["room"], self.pipe.cfg
        screens, outs = room.get("screens"), room.get("speakers")
        if screens is None:                              # a session from before the tables: one screen, one voice
            return ["0"] if not band else [], "" if not band else None
        lang = lang or c.langs[0]                        # a partial does not say, with one language
        spoken = self.pipe.spoken_in.get(cap) or self.pipe.direction.src
        out = outs.get(lang)
        says = out is not None and turn([x for x in c.langs if outs.get(x) == out], spoken) == lang
        return [k for k, langs in screens.items() if turn(langs, spoken) == lang], out if says else None

    def _first(self, on, band):
        """Is this the row's caption for the first projector? There the delay is measured. With no language on
        any, it is the pipeline's first."""
        lead = next((k for k, langs in (self._page["room"].get("screens") or {}).items() if langs and k != "pp"), None)
        return lead in on if lead is not None else not band

    def _as_said(self):
        """The rows just finished in a language of the service, for those who read that one: on their phones, and on a
        projector page of that language alone (/projector?lang=xx), it is shown as it was said, where the others
        get a translation. Not on the room's projectors."""
        rows, self.pipe.own = self.pipe.own, []
        for j, t in rows:
            lang = j["src_lang"]
            if self._page["room"].get("screens") is None or lang not in self.pipe.cfg.langs:
                continue
            text, before = LEADING.sub("", j["src"]), self._own.get(j["n"] - 1)
            if before and before[1] == lang and text != j["src"] and before[2][-1:].isalnum():
                self._show_own(*before[:2], before[2] + j["src"][0], None)       # its full stop came with these words
            if text:
                self._own[j["n"]] = own = (f"{self._own_id}-{j['n']}", lang, text)
                self._show_own(*own, t)
        while len(self._own) > CAPS_KEEP:
            del self._own[next(iter(self._own))]

    def _show_own(self, cap, lang, text, t):
        cfg, there = self.pipe.cfg, [x for x in self.pipe.cfg.langs if _web(self._page["out"], x, "text")]
        self._wall.as_said(cap, lang, text, t and round(t), web=lang in there, several=cfg.several(), beside=len(there) > 1)

    def _fx_caption(self, kind, cap, text, lang, src, t, n, band=None, by=None):
        j = self.pipe.lines[n - 1] if 0 < n <= len(self.pipe.lines) else {}
        lane = by is not None                            # a language's own stream's (sxlane.py): voiced in the first band
        mine = not lane and (band is not None or j.get("why") == "translator")   # a translator's: its voice went with its call
        if not text and not (kind == "final" and mine):  # an empty translation: the page says so, the wall has none
            return
        page, out = self._page["voice"], self._page["out"]
        c = {"cap": cap, "kind": kind, "text": text, "lang": lang, "n": n, **({"band": band} if band is not None else {})}
        went = self._gone_out(cap, lang)                 # with one language a partial and a fix do not say theirs
        aloud = None
        if kind in ("partial", "early", "final") or "on" not in went:        # a fix goes where its caption went
            went["on"], aloud = self._place(cap, went["lang"], band)
        if kind == "final":
            if not lane:
                by = j.get("by")
            if by and not mine and (self.pipe.named(by) or not lane and "route" in j):
                c["by"] = by                             # who wrote it, where that is not always the same: the page names them
            if not mine and cap in self.pipe.editable:
                c["editable"] = True
            if mine:
                c["editable"], c["voiced"] = cap in self.pipe.editable, cap in self._announced
            elif page.get("on") is True and self._voice is not None and aloud is not None and self._can_say(page.get("params") or {}, lang):
                c["voice"], c["out"] = self._new_voice(aloud), aloud
                self._said[cap] = (c["voice"], n)
                if band:                                 # the pipeline says `say` of its first band's alone
                    self._say_next[cap] = text, lang, t
        if kind == "final" or "web" not in went:
            went["web"] = _web(out, went["lang"], "text")
        if text:
            self._wall.put({"cap": cap, "kind": kind, "text": text, **({"lang": went["lang"]} if went["lang"] else {}),
                            **({"src": src} if src else {}), **({"t": t} if t else {}), "on": went["on"],
                            **({"band": band} if band is not None else {}),                      # the website's: a choice of languages
                            **({"web": True} if kind != "partial" and went["web"] else {})})     # a fix goes where its caption went
        if kind in ("partial", "early"):
            if kind == "early" and self.metrics:
                self.metrics.caption({**c, "band": 0 if self._first_lang(c) else 1})
            return                                       # the page shows a translation coming from transcript.draft
        if kind == "final":
            self._for_phones(c, cap, text, lang, mine)
        if kind == "final" and cap in self._ink:         # a translator's: its words' times came with its call
            self._tell_caption({**c, "said": [x for x in self._ink.pop(cap) if x is not None]})
        elif kind == "final":
            self._shown[cap] = c                         # told with its words' times, which come next
        else:
            self._tell_caption(c)

    def _tell_caption(self, c):
        """To the page. A row can have two captions in a language: what its cell reads then goes too,
        for a page opened since has the row's text and cannot tell them apart."""
        first = self._first_lang(c)
        if self.metrics:
            self.metrics.caption({**c, "band": 0 if first else 1})
        if first == bool(c.get("band")):
            c = {**c, "first": first}
        cell = self._cells.setdefault((c["n"], self._gone_out(c["cap"])["lang"]), {})
        cell[c["cap"]] = c["text"]
        self._e.hub.publish("transcript", "transcript.caption",
                            {**c, "cell": " ".join(filter(None, cell.values()))} if len(cell) > 1 else c)

    def _first_lang(self, c):
        """Is it the first language's, whose captions are timed?"""
        band, on = c.get("band"), self._gone_out(c["cap"]).get("on")
        return self._first(on, band) if on is not None else not band

    def _gone_out(self, cap, lang=None):
        """What is remembered of a caption: its language, and whether it went to the website."""
        went = self._went.setdefault(cap, {"lang": None})
        while len(self._went) > CAPS_KEEP:
            self._went.popitem(last=False)
        if lang:
            went["lang"] = lang
        return went

    def _for_phones(self, c, cap, text, lang, mine):
        """Website › Speech for this language, and the room's voice is not saying this caption (it is
        off, it says another language, or the caption is another band's): made for the phones alone."""
        params = self._page["voice"].get("params") or {}
        if (text and self._phones is not None and _web(self._page["out"], lang, "speech", before=False)
                and not c.get("voice") and not (mine and cap in self._announced) and self._can_say(params, lang)):
            self._phones.say(cap, text, lang, params)

    def _fx_say(self, cap, text, lang, t):
        vcap, n = self._said.pop(cap, (None, None))
        if vcap is None:
            return
        page, out = self._page["voice"], self._out_of[vcap]
        due = None
        if page.get("clauses") is True and t and isinstance(page.get("delay_s"), (int, float)):
            due = round((t + page["delay_s"] * 1000 - self._e.clock.wall_ms()) / 1000, 2)
        try:
            self._voice.say({**(page.get("params") or {}), "cap": vcap, "seg": cap, "text": text, "target_lang": lang,
                             **({"web": True} if _web(self._page["out"], lang, "speech") else {}), "voice_out": out,
                             "voice_lag": round(self._lag.get(out, 0.0), 2), **({"voice_due_s": due} if due is not None else {})})
        except ValueError as exc:
            self._fx_log("warn", f"voice: {exc}")
            self._e.hub.publish("voice", "voice.done", {"cap": vcap, "spoke": False, "err": str(exc)[:80]})
            return
        self._spoke[vcap] = [n, self._e.clock.wall_ms(), self._now(), due, False]
        self._pace(out).caption(vcap, t)

    def _new_voice(self, out):
        """The id of a caption's voice, on an output."""
        self._voice_n += 1
        vid = f"v{self._e.clock.wall_ms() // 1000 % 100000}.{self._voice_n}"
        self._out_of[vid] = out
        while len(self._out_of) > CAPS_KEEP:
            self._out_of.popitem(last=False)
        return vid

    def _pace(self, out):
        return self.paces.setdefault(out, Pace())

    def _into(self, n):
        """The language of a row's translation, where it does not say: with one or two languages."""
        return next((w["lang"] for w in reversed(self._went.values()) if w.get("n") == n), None)

    def _fx_draft(self, n, text, lang=None, band=None):
        self._e.hub.publish("transcript", "transcript.draft", {"n": n, "text": text, **_which(lang or self._into(n), band)}, keep=False)

    def _fx_failed(self, n, text, lang=None, band=None):
        self._e.hub.publish("transcript", "transcript.failed", {"n": n, "text": text, **_which(lang or self._into(n), band)})
        now = self._now()
        self._failed_at.append(now)
        recent = sum(1 for t in self._failed_at if now - t < 300_000)
        if recent >= 3:
            self._say_health("translator", "warn", f"The translator failed {recent} times in 5 minutes",
                             "Captions may be missing." + self._other_model(), ttl_s=300)

    def _fx_trouble(self, model, why, backup):
        """A model is late with line after line, or fails them; or (no why) no longer. backup: who has them meanwhile."""
        if not why:
            self._fx_log("info", f"{model} answers in time again")
            return self._say_health("translator.model")
        says = f"{model} is " + ("too slow at the moment" if why == "late" else f"failing ({str(why)[:120]})")
        if not backup:
            self._fx_log("warn", f"{says}, and nobody stands in for it")
            return self._say_health("translator.model", "warn", f"{says}. Captions come late, or are missing", "Áron keeps asking it." + self._other_model())
        self._fx_log("warn", f"{says}: its lines are {backup}'s until it answers in time")
        self._say_health("translator.model", "warn", f"{says}. {backup} {'translates' if backup == 'Soniox' else 'writes'} its lines meanwhile",
                         "Nothing to do: it is asked with every line, and has them back once it answers in time." + (self._other_model() if backup == "Soniox" else ""))

    def _other_model(self):
        """Advice, where the page has a menu of translators (Áron Lite has none)."""
        return " Another model in Settings may do better." if self.settings and self.settings.service.menu["models"] else ""

    def _fx_revised(self, seq, text):
        self._e.hub.publish("transcript", "transcript.revised", {"seq": seq, "text": text})
        row = self.pipe.rows.get(seq)
        if row is not None and (own := self._own.get(row.j["n"])) and text:
            self._own[row.j["n"]] = own = (*own[:2], LEADING.sub("", text) or own[2])
            self._show_own(*own, None)

    def _fx_shown(self, cap, said):
        c = self._shown.pop(cap, None)
        if c is not None:
            self._tell_caption({**c, "said": [t for t in said or () if t is not None]})
            if cap in self._say_next:                    # the page knows its voice now
                text, lang, t = self._say_next.pop(cap)
                self._fx_say(cap, text, lang, t)
        else:                                            # a translator's batch, as it goes: its caption comes later
            self._ink[cap] = list(said or ())
            while len(self._ink) > INK_KEEP:
                del self._ink[next(iter(self._ink))]

    def _fx_ask(self, call, what, body):
        if call in self.pipe.pump_of(call).calls:
            return self._ask_stream(call, body)
        dropped = threading.Event()
        self._calls[call] = dropped, None
        gen, fn = self._gen, self._providers.get(what)

        def run():
            if dropped.is_set():                         # while it waited for a thread
                return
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
        c, page, out = self.pipe.pump_of(call).calls[call], self._page["voice"], self._page["out"]
        vid = None
        self._gone_out(c.seg, c.target)["n"] = c.row.j["n"]
        aloud = self._place(c.seg, c.target, c.band)[1] if page.get("on") is True and self._voice is not None else None
        if aloud is not None and self._can_say(page.get("params") or {}, c.target):
            vid = self._new_voice(aloud)
            first = min((x for x in c.said if x is not None), default=None)
            due = None
            if page.get("clauses") is True and first and isinstance(page.get("delay_s"), (int, float)):
                due = round((first + page["delay_s"] * 1000 - self._e.clock.wall_ms()) / 1000, 2)
            body = {**body, **(page.get("params") or {}), "tts": True, "voice_out": aloud, "voice_lag": round(self._lag.get(aloud, 0.0), 2),
                    **({"voice_due_s": due} if due is not None else {}), "voice_cap": vid, "voice_of": c.seg,
                    **({"voice_seg": c.seg} if _web(out, c.target, "speech") else {})}
            self._announced.add(c.seg)
            self._spoke[vid] = [c.row.j["n"], self._e.clock.wall_ms(), self._now(), due, False]
            self._pace(aloud).caption(vid, first)
            self._e.hub.publish("transcript", "transcript.voice", {"voice": vid, "out": aloud, "cap": c.seg, "n": c.row.j["n"], "lang": c.target})
        dropped = threading.Event()
        self._calls[call] = dropped, vid
        gen, fn = self._gen, self._providers.get("translate_stream")

        def run():
            if dropped.is_set():                         # while it waited for a thread: no voice was opened for it
                return self._e.post("said", gen=gen, call=call, data=None, voice=vid)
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
        dropped, voice = self._calls.pop(call, (None, None))
        if dropped is not None:
            dropped.set()
        if voice is not None and not self._spoke.get(voice, [False])[-1]:
            # It has said nothing, and will not. It would be over once its provider says a word, 25 s maybe: the next voice waits for that.
            self._e.post("voice_done", cap=voice, spoke=False, err="")

    # The pipeline's timers have names of their own. Until 2026-12-15 its "idle", which sends off the last
    # words before a pause, was also the check for a session left running: each replaced the other, and now
    # and then those words waited for the next ones, or for Stop.
    def _fx_timer(self, name, ms):
        gen = self._gen

        def ring():
            if gen == self._gen:
                self._do("timer", name=name)
                self._tell()
        self._e.timer(f"pipe {name}", ms / 1000, ring)

    def _fx_cancel(self, name):
        self._e.cancel(f"pipe {name}")

    def _fx_history(self, body, what="history"):
        fn = self._providers.get(what)
        if fn is not None:
            fn(body)

    def _fx_history_fix(self, body):
        self._fx_history(body, "history_fix")

    def _fx_packet(self, seq, text, prev):
        if self.src is not None:
            self.src.packet(seq, text, prev)

    def _fx_stream(self, what):
        if what in ("close", "reopen"):
            self._conn = None                            # what it says from now on is not read
        if what == "close":
            self._lane_conn = {}                         # every language's own stream closes with it
            self._light("", "held" if self.listening else "")
        self._sync_lanes()                               # what it opens now begins where the pipeline stands
        if self.src is not None:
            {"open": self.src.open, "close": self.src.shut, "finalize": self.src.finalize, "reopen": self.src.reopen}[what]()

    def _fx_lane_stream(self, lang, what):
        """A language's own stream stopped punctuating: finalized, then opened again."""
        f = getattr(self.src, "lanes", {}).get(lang) if self.src is not None else None
        if what == "reopen":
            self._lane_conn.pop(lang, None)
            self._sync_lanes()
        if f is not None:
            {"finalize": f.finalize, "reopen": f.reopen}[what]()

    def _fx_log(self, level, text):
        if level in ("warn", "err"):
            self._log(f"[transcript] {text}", flush=True)
        if self.settings:
            self._record.log(level, text)
        self._e.hub.publish("log", "log", {"level": level, "msg": text})

    def _fx_lat(self, key, ms):
        if self.metrics:
            return self.metrics.stage(key, ms)
        self._e.hub.publish("transcript", "transcript.note", {"lat": [key, ms]}, keep=False)

    def _fx_reason(self, why):
        if self.metrics:
            self.metrics.reasons[why] += 1
            return
        self._e.hub.publish("transcript", "transcript.note", {"reason": why}, keep=False)

    def _fx_light(self, state, text):
        self._e.hub.publish("transcript", "transcript.note", {"light": [state, text]}, keep=False)

    def _fx_cache(self, cache, model):
        if self.metrics:
            warning = self.metrics.cache.observe(cache, model)
            if warning:
                self._fx_log("warn", warning)
            return
        self._e.hub.publish("transcript", "transcript.note", {"cache": [cache, model]}, keep=False)

    def _fx_home(self, lang):
        pass                                             # in the state

    def _fx_direction(self, lang):
        pass                                             # in the state

    # ---- the Soniox streams follow the speaker ---------------------------------------------------
    # A target being spoken needs no stream of its own: two targets share one, translating both ways,
    # and of three or more the one spoken has none. Someone speaking a language not selected (a guest
    # in Greek) needs every target's: they open at once and hear the guest from the first words. The
    # streams narrow again once one language has been spoken for LINGER_S (2026-12-19).
    def _heard_targets(self):
        return self.settings.service.plan(self.settings.values, wide=True)["soniox_targets"] if self.settings else []

    def _fx_spoken(self, lang, place):
        p, heard = self.pipe, self._heard_targets()
        if p is None or len(p.cfg.langs) < 2 or len(heard) < 2:
            return
        self._spoken_lang = lang
        covered = lang in heard if len(p.cfg.langs) == 2 else self._rest is None or self._rest == lang
        if not covered and not self._wide:
            self._wide = True
            self._streams_now(f"{p.cfg.name(lang)} is being spoken", reach=place)
        self._e.timer("transcript streams", LINGER_S, self._settle)

    def _settle(self):
        """One language has been spoken for LINGER_S: only the streams it needs stay."""
        lang, heard = self._spoken_lang, self._heard_targets()
        if lang in heard and (self._wide or self._rest != lang):
            was = self._plan()
            self._wide, self._rest = False, lang
            now = self._plan()
            if (now["soniox_targets"], now["two_way"]) != (was["soniox_targets"], was["two_way"]):
                self._streams_now(f"{self.pipe.cfg.name(lang)} spoken for {LINGER_S:g} s" if self.pipe else "")
        self._tell()

    def _streams_now(self, why, reach=None):
        if self.pipe is None or self.src is None or not self.listening:
            return
        plan = self._plan()
        names = [self.pipe.cfg.name(x) for x in plan["two_way"]] if plan["two_way"] else []
        what = (f"one, translating {' ↔ '.join(names)}" if names else
                ", ".join(self.pipe.cfg.name(x) for x in plan["soniox_targets"]) or "one")
        self._fx_log("info", f"Soniox streams: {what} ({why})")
        self._page_said(self.src, plan, self.src.configure(plan), reach, CHANGE_S if reach is not None else NARROW_WAIT_S)

    def _unspoken(self):
        self._e.cancel("transcript streams")
        self._rest, self._wide, self._spoken_lang = None, False, ""

    def _fx_auto_flip(self, on):
        pass                                             # in the state, and the page's settings take it

    def _fx_error(self, text):
        self._fx_log("err", f"pipeline: {text}")

    # ---- the voice -----------------------------------------------------------------------------
    def _voiced(self, vcap, line, spoke=None, err=None, notes=None):
        """A spoken caption's audio, timed on its row as the page timed it (scorecard: voice); with
        what was decided for each of its clips: Luna's score, said shorter, left out (aron/voice.py)."""
        if line is not None:
            self._pace(self._out_of.get(vcap, "")).words(vcap, line.get("text"))
        for x in notes if isinstance(notes, list) else ():
            if x.get("left"):                            # far behind him, and it mattered little (aron/tts.py _fit)
                self._left_out("voice_left", "a sentence that mattered little", x.get("behind") or 0, imp=x.get("imp"))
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
                if self.metrics:
                    self.metrics.stage("tts", v["ttfb"])
                    self.metrics.stage("tts_queue", v["queue"])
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

    def _clip(self, parts):
        """The voice cut a clip: the operator's rows end where it does."""
        self._do("clip", parts=[list(p) for p in parts])

    def _player(self, d, t=None):
        """How much an output of the voice has queued: its clips are cut by it."""
        q, h, out = d.get("queued_s"), d.get("held_s", 0), d.get("out", "")
        if self.settings and self._e.by != self.client:
            return
        if all(isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x < 3600 for x in (q, h)) \
                and isinstance(out, str) and (out in self.paces or len(self._lag) < 2 * MAX_LANGS):
            self._lag[out] = q + h

    def _next(self, d, t=None):
        """The player has come to a caption's audio: when it is said, how fast, or not at all."""
        cap, queued, rate, quiet = (d.get(k) for k in ("cap", "queued_s", "rate", "quiet_s"))
        if not isinstance(cap, str) or not all(isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x < 3600
                                               for x in (queued, rate, quiet)):
            return
        voice, when = self._page["voice"], {"lead": 0}
        if (not self.settings or self._e.by == self.client) and isinstance(voice.get("delay_s"), (int, float)):
            when = self._pace(self._out_of.get(cap, "")).turn(cap, self._e.clock.wall_ms(), queued, rate, quiet, voice["delay_s"],
                                                              voice.get("steady") is True)
        if when.get("behind") is not None:
            self._left_out("voice_drop", "a sentence", when["behind"], "warn")
        self._e.hub.publish("voice", "voice.turn", {"cap": cap, **when}, keep=False)

    def _left_out(self, kind, what, behind, level="info", **more):
        self._fx_log(level, f"voice: left out {what}, {behind:.0f} s behind him")
        if self.settings:
            self._record.event(self.sid, kind, behind=behind, **more)

    # ---- the operator ----------------------------------------------------------------------------
    def _clear(self, a):
        """What is wiped is what the server has made. Until 2026-12-15 it was also up to the page's own
        count, which begins at the time the page was opened: cleared in a window opened after the one
        that listens, no caption of the service reached a screen or the website again."""
        wall = a.get("wall") is True
        if self.metrics:
            self.metrics.clear()
        if self.settings:
            count = len(self.pipe.lines) if self.pipe else 0
            self._record.event(self.sid, "clear", wall=wall, rows=count)
            if not wall:
                self._record.mark(self.sid, cleared_rows=count)
        if self.pipe is not None:
            self._do("clear_wall" if wall else "clear")
        self._own = {}                                   # wiped: no word of theirs is set right on a screen any more
        if not wall:
            self._view, self._live, self._held, self._cells = collections.OrderedDict(), None, {}, {}
        if self._phones is not None:
            self._phones.clear()                         # what the phones were still to be told
        self._wall.clear(self.pipe.caps if self.pipe is not None else None)
        self._tell()

    def _swap(self, a):
        self._do("swap")
        self._tell()

    def _set_source(self, a):
        """The operator: this language is being spoken (three languages or more)."""
        lang = a.get("lang")
        if not isinstance(lang, str) or not 0 < len(lang) <= 16:
            raise ValueError("lang")
        self._do("source", lang=lang)
        self._tell()

    def _edit(self, a):
        """The operator corrected a translator's caption."""
        cap, text = a.get("cap"), a.get("text")
        if not isinstance(cap, str) or not 0 < len(cap) <= 64 or not isinstance(text, str) or len(text) > 2000:
            raise ValueError("edit")
        self._do("edit", cap=cap, text=text)
        if self.settings:
            self._record.event(self.sid, "edit", cap=cap)
        self._tell()

    def _fresh(self, a):
        """A new record: this session's rows go nowhere until the next Start names one."""
        if self.pipe is not None and a.get("id") == self.sid:
            self._do("fresh")
            self.sid = None
            self._view, self._live, self._held, self._cells = collections.OrderedDict(), None, {}, {}
            self._tell()

    def _mic_moved(self, state, gone):
        if state["mode"] != self._mode:
            self._mode = state["mode"]
            why = next((d.get("why") for k, d in reversed(getattr(self._mic, "did", [])) if k == "mode"), "")
            held = self.pipe is not None and self.pipe.held
            self._do("mic", mode=self._mode, why=why or "")
            if self.settings:
                self._record.event(self.sid, "mode", mode=self._mode, why=why)
            if held and not self.pipe.held:
                self._said_at = self._now()                # the held stretch is not silence
            self._tell()

    # ---- what is told ------------------------------------------------------------------------------
    def state(self):
        p = self.pipe
        bands = p.direction.targets(p.cfg) if p and (p.cfg.several() or p.cfg.targets_only) else None
        display = {}
        if self.settings:
            plan = self.settings.plan
            applied = list(p.cfg.langs) if p and self.listening else plan["langs"]
            spoken = p.direction.src if p and self.listening else ""
            voice, outs = plan["voice"], plan["room"]["speakers"]
            says = {turn([x for x in applied if outs.get(x) == out], spoken) for out in outs.values()}       # as _place has it
            display = dict(pending=bool(self._change), applied=applied, started=self._record.started(self.sid),
                           voices=[x for x in applied if x in says and voice["on"] and self._can_say(voice["params"], x)],
                           wall=self.settings.service.wall(self.settings.values, plan))
        return {"listening": self.listening, "session": self.sid, "client": self.client, "audio": self.src is not None,
                **display,
                "caps": p.caps if p else 0, "from": self._first_row(),
                "direction": p.direction.src if p else "", "auto_flip": p.cfg.auto_flip if p else None,
                "home": p.gate.home if p else "", "router": p.router_tally() if p else {},
                "stream": dict(self._stream), "waiting": p.waiting() if p else 0,
                **({"bands": bands} if bands is not None else {}),
                **({"stopped": self.stopped} if self.stopped else {})}

    def _tell(self):
        s = self.state()
        if self.settings:
            if self.sid and self.pipe:
                self._record.mark(self.sid, caps=self.pipe.caps, seq=self.pipe._seq, router=s["router"])
            self._wall.set_pace(s["wall"])
        if s != self._told:
            self._told = s
            self._e.hub.publish("transcript", "transcript.state", s)

    def _first_row(self):
        """The first row of the transcript as it stands: since the last Clear."""
        return next(iter(self._view), len(self.pipe.lines) + 1 if self.pipe else 1)

    def snapshot(self):
        editable, more = {}, {}
        for cap, c in (self.pipe.editable.items() if self.pipe else ()):
            if self.pipe.kept(c.row, c.lang, c.band) is c.row.j:
                editable[c.row.j["n"]] = cap
            else:
                more.setdefault(c.row.j["n"], {})[c.lang] = cap
        return {"state": self.state(), **({"recovery": self._record.recovery()} if self.settings else {}),
                "from": self._first_row(), "rows": list(self._view.values()), "live": self._live, "held": dict(self._held),
                "editable": editable, **({"editable_more": more} if more else {})}
