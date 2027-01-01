"""The channel (V3-DESIGN.md §5-6): the engine and what the server builds on it, made as
this module is imported (_channel_start). And what needs them: the push watchdog, the projectors
showing the wall, the record's files, the page that went away, the way down, and the readings
the lights are sampled from.
"""
import atexit
import base64
import json
import os
import queue
import signal
import sys
import threading
import time
from collections import deque

import costs
import languages
import ears as extra_ears
import router_gate
from aron import (engine as aron_engine, health as aron_health, hub as aron_hub, instances as aron_instances,
                  mic as aron_mic, record as aron_record, settings as aron_settings, sound as aron_sound,
                  speaker as aron_speaker, transcript as aron_transcript, tts as aron_tts, voice as aron_voice)
from aron import asks as aron_asks, first_run
from aron.clock import Clock
from aron.outputs import propresenter as aron_pp, wall as aron_wall, web as aron_web, youtube as aron_youtube
from aron.recorder import bare_frames
from translate_claude import DEFAULT_MODEL
from aron.config import _env_on, _pp_int_env, APP_VERSION, CT_LAN, HAS_OPENAI_KEY, HERE, LITE
from aron.session import (_req_summary, _settings_q, _settings_saver, _warnings_lock, _write_files, JOURNAL,
                          OP_SETTINGS, RECORDING, SERVER_WARNINGS, SESSION_SAVE, SESSION_TEMPLATE)
from aron.usage import _bump_usage, _usage, _usage_lock, _usage_now
from aron.outputs.web import (_RELAY_HEALTH, _relay_post, CT_PUBLISH_CLIP_MAX, CT_PUBLISH_CLIP_URL,
                              CT_PUBLISH_URL, PUBLISH_CAPABLE)
from aron.outputs.youtube import _youtube_put
from aron.outputs.propresenter import (_pp_clear, _pp_look_state, _pp_send_text, _pp_show, _projector_typer,
                                       CT_PROPRESENTER_FOLLOW_MIC, CT_PROPRESENTER_LOOK,
                                       CT_PROPRESENTER_QUIET_S, PROJECT_CAPABLE)
from aron.outputs.wall import CT_PROJECTOR_LINES, CT_PROJECTOR_STALE_S
from aron.tts import _speak_lines, _speak_push, _voice_can, DEFAULT_TTS_PROVIDER, TTS_CAPABLE
from aron.hearing import (_EAR_LANG, _ear_lang_latch, _open_tap, _start_packet_ears, EAR_WAIT_MS,
                          EARS_ENABLED, SONIOX_RT_CHOICES, SONIOX_RT_MODEL, SONIOX_RT_SET_ASIDE,
                          SONIOX_RT_SET_ASIDE_WHY)
from aron.translate import (_mt_p50, _pin_status, early_draft, HEARS_FALLBACK, history_add, history_fix, MT_LATENCY,
                            quote_check, route_check, ROUTER_TIMEOUT_MS, translate_lines)
from aron.attendant import _verse_status, _VerseChunker, VERSE_WATCHERS
from aron.status import _caps, _pipeline_env
from aron.lite import Lite
from aron.service import Service
from aron.metrics import Metrics
from aron.attendant import _verse_enable


# Push watchdog. Speech can keep arriving from Soniox while nothing reaches the room:
# the engine stalled, a translator stopped answering, a gate swallowed it. The server
# sees both ends -- the words Soniox finalizes on a stream (_Hears) and the captions the
# wall takes (aron/outputs/wall.py) -- so it keeps the gap between them. When at least
# CT_PUSH_WATCH_WORDS words have been finalized since the last caption and
# CT_PUSH_WATCH_S seconds have passed with none, that is an episode: logged on the
# console and by the engine in the session record. It closes when a caption arrives. The wait is well
# past normal (Soniox's last word to a stored caption took 0.3 s at the median and
# 3.7 s at the worst on 2026-11-22). Only reports; it changes nothing. Where speech was
# dropped on purpose (tongues gate, prayer gate) it can fire too; a closed stream, a
# muted or held pipeline ends the watch, because no words arrive then.
#   CT_PUSH_WATCH_S      seconds without a stored caption to call it an episode (12; 0 = off)
#   CT_PUSH_WATCH_WORDS  finalized words that must be waiting (6)
CT_PUSH_WATCH_S = _pp_int_env("CT_PUSH_WATCH_S", 12, 0, 600)
CT_PUSH_WATCH_WORDS = _pp_int_env("CT_PUSH_WATCH_WORDS", 6, 1, 1000)
_WD_LOCK = threading.Lock()
_WD = {"since": None, "words": 0, "open": None, "episodes": [], "seq": 0, "thread": False}
_WD_KEEP = 20


def _wd_speech(tokens, now=None):
    """Called by the /stt-stream reader with each batch of Soniox tokens: counts the
    finalized words of the original speech (not Soniox's own translation, not its
    <end>/<fin> markers) that have no stored caption yet."""
    if not CT_PUSH_WATCH_S:
        return
    n = 0
    for t in tokens or ():
        if not isinstance(t, dict) or not t.get("is_final") or t.get("translation_status") == "translation":
            continue
        txt = t.get("text") or ""
        if txt.startswith("<") or not any(ch.isalnum() for ch in txt):
            continue
        n += 1
    if not n:
        return
    now = time.monotonic() if now is None else now
    with _WD_LOCK:
        if _WD["since"] is None:
            _WD["since"] = now
            _WD["words"] = 0
        _WD["words"] += n
        if not _WD["thread"]:
            _WD["thread"] = True
            threading.Thread(target=_wd_loop, daemon=True).start()


def _wd_event(ep, now):
    """Queue the transition itself. Sampling status could miss a gap that just closed."""
    ENGINE.post("push_gap", sid=ep["session"], start=ep["at"], secs=round(now - ep["start"], 1),
                words=ep["words"], projectors=ep["projectors"], recovered=ep["recovered"])


def _wd_caption(now=None):
    """A caption was stored: the gap is over (and an open episode is closed)."""
    now = time.monotonic() if now is None else now
    with _WD_LOCK:
        ep = _WD["open"]
        if ep is not None:
            ep["secs"] = round(now - ep["start"], 1)
            ep["recovered"] = True
            _wd_event(ep, now)
            _WD["open"] = None
            print("[watch] captions are being stored again after %.0f s" % ep["secs"], flush=True)
        _WD["since"] = None
        _WD["words"] = 0


def _wd_stream_closed(now=None):
    """The speech stream ended (Stop, mute/hold, the page went): nothing is owed."""
    now = time.monotonic() if now is None else now
    with _WD_LOCK:
        _WD["since"] = None
        _WD["words"] = 0
        ep = _WD["open"]
        if ep is not None:
            ep["secs"] = round(now - ep["start"], 1)
            ep["recovered"] = False
            ep["ended"] = "the speech stream closed"
            _wd_event(ep, now)
            _WD["open"] = None


def _wd_check(now=None):
    """Opens an episode when speech has waited too long for a stored caption."""
    if not CT_PUSH_WATCH_S:
        return
    now = time.monotonic() if now is None else now
    with _WD_LOCK:
        since = _WD["since"]
        if since is None or _WD["open"] is not None:
            return
        if _WD["words"] < CT_PUSH_WATCH_WORDS or now - since < CT_PUSH_WATCH_S:
            return
        _WD["seq"] += 1
        pages = _projectors()
        ep = {"n": _WD["seq"], "at": int(time.time() * 1000) - int((now - since) * 1000),
              "start": since, "secs": None, "recovered": None, "words": _WD["words"],
              "projectors": pages, "session": RECORD.last}
        _wd_event(ep, now)
        _WD["open"] = ep
        _WD["episodes"].append(ep)
        del _WD["episodes"][:-_WD_KEEP]
        print("[watch] %d words spoken and no caption stored for %.0f s (%d projector page%s polling)"
              % (ep["words"], now - since, pages, "" if pages == 1 else "s"), flush=True)


def _wd_loop():
    while True:
        time.sleep(2)
        try:
            _wd_check()
        except Exception:
            pass


def _wd_report(now=None):
    """For the outputs' status: the open episode's current length and the recent episodes."""
    now = time.monotonic() if now is None else now
    with _WD_LOCK:
        eps = []
        for e in _WD["episodes"]:
            secs = e["secs"] if e["secs"] is not None else round(now - e["start"], 1)
            eps.append({"n": e["n"], "at": e["at"], "secs": secs, "words": e["words"],
                        "projectors": e["projectors"], "recovered": e["recovered"],
                        **({"ended": e["ended"]} if e.get("ended") else {})})
        return {"gap_s": round(now - _WD["open"]["start"], 1) if _WD["open"] else None,
                "episodes": eps}


class _Hears:
    """What hears one of Soniox's streams besides its captions: the audio tap (for a translator
    that hears, and the ears' packets), the extra ears, and the meters its messages count in."""

    def __init__(self, sample_rate, hints, ears):
        tap = self._tap = _open_tap(sample_rate)
        self.tap = tap.id
        # The ears' language. One hint names it. Otherwise (any -> target, or a
        # pair) it is latched from Soniox's own per-word language: an ear left to
        # guess (ElevenLabs) heard Romanian as Cyrillic. Starts from the last
        # stream's, so a restart does not begin by guessing.
        ear_lang = hints[0] if len(hints) == 1 else _EAR_LANG[0]
        # No relay: the page shows each ear's reading of a packet once it is final
        # (packet_ear, from _start_packet_ears), never the ear's running text.
        tap.ears = extra_ears.open_ears(ears, sample_rate, ear_lang, None)
        self._latch = _ear_lang_latch(tap, ear_lang) if tap.ears and len(hints) != 1 else None
        self._verse = _VerseChunker()            # hands words on only while the Attendant is on
        self._proc = 0.0

    def feed(self, pcm):
        self._tap.feed(pcm)                      # for a translator that hears
        for ear in self._tap.ears.values():
            ear.feed(pcm)                        # the extra ears (scripts/ears.py)

    def said(self, j):
        """One of its messages, and the credit meter."""
        tokens = j.get("tokens") or ()
        if self._latch is not None:
            self._latch(tokens)
        self._verse.tokens(tokens)
        _wd_speech(j.get("tokens"))
        if FOLLOW is not None and any(t.get("text") != "<fin>" for t in tokens):
            ENGINE.post("speech")
        proc = float(j.get("total_audio_proc_ms") or 0)
        if proc > self._proc:
            _bump_usage(stt_secs=(proc - self._proc) / 1000.0)
            costs.stt_seconds((proc - self._proc) / 1000.0)
            self._proc = proc
        xl = sum(1 for t in tokens if t.get("is_final") and t.get("translation_status") == "translation")
        if xl:
            costs.soniox_text_tokens(xl)

    def packet(self, seq, text, prev, send):
        """A sealed row: each ear's reading of it, to send(raw) once it is final."""
        _start_packet_ears(self._tap, int(seq), str(text or "")[:600], str(prev or "")[:600] or None, send)

    def close(self):
        _wd_stream_closed()
        for ear in self._tap.ears.values():
            ear.close()


class _LaneHears:
    """Only the credit meter needs to hear the additional targets (aron/pipeline/sxlane.py).
    The ears, the audio tap, the push watchdog and the Attendant hear the first stream."""
    tap = None

    def __init__(self):
        self._proc = 0.0

    def feed(self, pcm):
        pass

    def said(self, j):
        proc = float(j.get("total_audio_proc_ms") or 0)
        if proc > self._proc:
            _bump_usage(stt_secs=(proc - self._proc) / 1000.0)
            costs.stt_seconds((proc - self._proc) / 1000.0)
            self._proc = proc
        xl = sum(1 for t in j.get("tokens") or () if t.get("is_final") and t.get("translation_status") == "translation")
        if xl:
            costs.soniox_text_tokens(xl)

    def packet(self, seq, text, prev, send):
        pass

    def close(self):
        pass


# Projector pages seen polling /caption-feed: page id (or address) -> (what it shows, when).
_PROJ_SEEN = {}


def _screens():
    """The projector pages there are now, on the socket or polling: {window, or the language of a page that
    shows one alone: how many}."""
    now, out = time.monotonic(), {}
    for shows in [s for s, t in list(_PROJ_SEEN.values()) if now - t < 15] + \
            [c.shows for c in list(ENGINE.hub.clients) if c.role == "view"]:
        for k in shows:
            out[k] = out.get(k, 0) + 1
    return out


def _projectors():
    return sum(_screens().values())


def _pipe_status():
    now = time.monotonic()
    for k, (_, t) in list(_PROJ_SEEN.items()):
        if now - t > 30:
            _PROJ_SEEN.pop(k, None)
    return dict(projectors=_projectors(), screens=_screens(),
                   web=_RELAY_HEALTH.get("publish"),
                   watch=_wd_report(),
                   **({"queues": {k: o.out.state() for k, o in OUTPUTS.items() if hasattr(o, "out")}} if OUTPUTS else {}))

# Made at the end of this module (_channel_start).
MIC = None                  # the Mic (aron/mic.py)
FOLLOW = None               # ProPresenter's box, with that Mic
TRANSCRIPT = None           # the engine's transcript: every stream is its to decide (aron/transcript.py)
RECORD = None               # the session record (aron/record.py)
WALL = None                 # the wall (aron/outputs/wall.py)
OUTPUTS = {}                # its outputs, by name
WEB_ASKS = None             # what the website's files can do, and what its readers ask for (aron/outputs/web.py)
SETTINGS = None             # the operator's settings (aron/settings.py)
VOICE = None                # the voice on the channel (aron/voice.py), with a voice to speak in
ENGINE = None               # the engine (aron/engine.py), and the page's one socket (/ws)
HEALTH = None               # what is wrong right now, for the light at the top of the page (aron/health.py)
INSTANCES = None            # other Aron pages and servers (aron/instances.py)
PRINTS = None               # the voiceprints, each mapped to a voice (aron/speaker.py)
SPEAKER = None              # who is speaking, by them: Settings › Voice › Voiceprint match
SOUND = None                # what the page's microphone hears, measured (aron/sound.py)


# ---- the operator page went away ---------------------------------------------
# A page closing cleanly saves the recording itself (its pagehide beacon; Áron
# Lite's has none, and _keep_voice sees to it); its record is the server's
# already. A browser that crashes, is
# force-quit, or a laptop that sleeps sends nothing -- but its audio stream
# (/stt-stream) drops without the "stop" the Stop button sends. If no stream has
# reconnected PAGE_GONE_S later (the page's own reconnect, or a reload and
# Start, cancels it), save the recording and mark the session closed.
PAGE_GONE_S = 30
_stream_gen = [0]             # bumped by every /stt-stream connection
_stream_gen_lock = threading.Lock()


def _stream_opened():
    with _stream_gen_lock:
        _stream_gen[0] += 1
        return _stream_gen[0]


def _page_gone_later(gen):
    t = threading.Timer(PAGE_GONE_S, _page_gone, args=(gen,))
    t.daemon = True
    t.start()


def _page_gone(gen):
    with _stream_gen_lock:
        if _stream_gen[0] != gen:
            return                         # a stream reconnected: the page is back
    print(f"[stream] the operator page's audio stream dropped and did not come back"
          f" in {PAGE_GONE_S}s -- saving the recording and the session record", flush=True)
    _autosave("page gone")
    sid = RECORD.last
    rec = RECORD.get(sid)
    if rec is None or rec.get("closed"):
        return
    RECORD.mark(sid, closed=int(time.time() * 1000))
    rec = RECORD.get(sid)
    if SESSION_SAVE:
        try:
            _write_files(os.path.join(RECORDING.save_dir(), sid), _session_files(rec))
        except Exception as exc:           # noqa: BLE001 -- the record is still in memory
            print(f"[session] ERROR writing {sid}: {exc}", flush=True)


def _session_server_info(since=0):
    with _usage_lock:
        u = dict(_usage)
    with _warnings_lock:
        warnings = [w for w in SERVER_WARNINGS if w["at"] >= since]
    avail = {n for n, _ in extra_ears.available()} if EARS_ENABLED else set()
    return {
        "version": APP_VERSION,
        "frozen": bool(getattr(sys, "frozen", False)),
        "stt": {"provider": "Soniox", "model": SONIOX_RT_MODEL, "choices": SONIOX_RT_CHOICES},
        "ears": [{"name": n, "label": label, "model": model, "configured": n in avail}
                 for n, (label, model) in extra_ears.models().items()],
        "ears_enabled": EARS_ENABLED,
        "ear_wait_ms_default": EAR_WAIT_MS,
        "router": {"model": router_gate.MODEL, "available": HAS_OPENAI_KEY,
                   "timeout_ms": ROUTER_TIMEOUT_MS,
                   "context": {"gate": router_gate.GATE_CTX, "soundalike": router_gate.SL_CTX}},
        "translator_default": DEFAULT_MODEL,
        "hearing_fallback": HEARS_FALLBACK,
        "tts_default": DEFAULT_TTS_PROVIDER,
        "model_p50_s": {m: _mt_p50(m) for m in sorted(MT_LATENCY)},
        "model_pins": _pin_status(),
        "usage": {"stt_min": round(u["stt_secs"] / 60.0, 1), "tts_chars": u["tts_chars"],
                  "llm_calls": u["claude_calls"]},
        "cost": costs.snapshot(),
        "requests": _req_summary(since),
        "mic_moves": [m for m in MIC.moves if m["at"] >= since],
        "warnings": warnings,
    }


def _session_files(rec):
    """{filename: bytes} for one record: session.json and session.html."""
    opened = rec.get("opened")
    doc = dict(rec, server=_session_server_info(opened if isinstance(opened, (int, float)) else 0))
    data = json.dumps(doc, ensure_ascii=False, indent=1)
    with open(SESSION_TEMPLATE, encoding="utf-8") as f:
        tpl = f.read()
    # Inside <script type="application/json">: only "</" could end it early.
    html = tpl.replace("__SESSION_JSON__", data.replace("</", "<\\/"))
    return {"session.json": data.encode("utf-8"), "session.html": html.encode("utf-8")}


def _session_rec(sid=None):
    """A session's record, the newest by default, or None."""
    return RECORD.get(sid or RECORD.last)


def _session_write(rec):
    try:
        _write_files(os.path.join(RECORDING.save_dir(), rec["id"]), _session_files(rec))
    except Exception as exc:                   # noqa: BLE001 -- the record is still in memory
        print(f"[session] ERROR writing {rec['id']}: {exc}", flush=True)


_record_q = queue.Queue()


def _record_writer():
    """Coalesce writes per session so starting fresh cannot discard the last save."""
    while True:
        rec = _record_q.get()
        newest = {rec["id"]: rec}
        while not _record_q.empty():
            rec = _record_q.get()
            if rec["id"] in newest:
                _record_q.task_done()
            newest[rec["id"]] = rec
        for rec in newest.values():
            _session_write(rec)
            _record_q.task_done()


def _record_exit():
    rec = _session_rec()
    if rec is not None and SESSION_SAVE:
        _session_write(rec)


def _latest_session_files(sid=None):
    """The newest record's files, or that session's, for a speech recording's save and .zip."""
    rec = _session_rec(sid)
    return _session_files(rec) if rec else {}


RECORDING.extras = _latest_session_files


def _autosave(reason):
    """Write the buffer out on the way down, so closing the window is a save.
    Idempotent and quiet: nothing recorded means nothing written, and a failure
    here must not stop the process exiting."""
    try:
        if RECORDING.autosave and not RECORDING.empty():
            RECORDING.save(reason=reason)
    except Exception as exc:
        print(f"[rec] ERROR autosaving: {exc}", flush=True)


KEEP_S, KEEP_SOON_S = 60, 3   # how often _keep_voice writes: while a page listens, and once none does
_kept = (0, 0.0)              # the clips there were when it last did, and when that was


def _keep_voice(now):
    """Áron Lite's page has no Save, and Windows ends a program whose window is closed without a word.
    So what the voice has said is written each minute of a service, and within seconds of its end."""
    global _kept
    st = RECORDING.status()
    soon = TRANSCRIPT.src is None and st["clips"] != _kept[0]        # one that could not be written waits its minute
    if st["clips"] and not st["saved_current"] and now - _kept[1] >= (KEEP_SOON_S if soon else KEEP_S):
        _kept = st["clips"], now
        _autosave("so far")


atexit.register(_autosave, "exit")
if JOURNAL is not None:
    atexit.register(JOURNAL.close)


def _autosave_signal(signum, _frame):
    _autosave(f"signal {signum}")
    # Dying by the signal skips atexit: what the record and the journal hold is written now.
    for done in (_record_exit, JOURNAL.close if JOURNAL is not None else None):
        try:
            if done:
                done()
        except Exception as exc:                          # noqa: BLE001 -- it dies anyway
            print(f"[exit] {str(exc)[:160]}", flush=True)
    # Restore the default and re-raise, so Ctrl-C still reads as Ctrl-C to
    # whatever started us and we do not change how the process dies.
    signal.signal(signum, signal.SIG_DFL)
    os.kill(os.getpid(), signum)


for _name in ("SIGTERM", "SIGINT", "SIGHUP"):          # SIGHUP: its terminal was closed (Linux, macOS)
    _sig = getattr(signal, _name, None)
    if _sig is None or (_name == "SIGHUP" and signal.getsignal(_sig) == signal.SIG_IGN):        # nohup
        continue
    try:
        signal.signal(_sig, _autosave_signal)
    except (ValueError, OSError):
        pass          # not the main thread (frozen launcher): atexit still covers us


# ---- the channel (/ws; aron/, V3-DESIGN.md §5-6) --------------------------------
# One socket a page: the lights, the recording, the cost and the Attendant are pushed
# when they change, as is everything the engine decides.
_sample_wake = threading.Event()


def _sample_now():
    _sample_wake.set()


def _sample():
    """Reads what changes without telling anyone, about once a second, off the engine's
    thread (the recording's lock can be held while it saves). In Áron Lite it also keeps the
    voice's recording."""
    while True:
        for name, read in (("outputs", _pipe_status), ("record", RECORDING.status), ("cost", _usage_now),
                           ("engine", _engine_status)):
            try:
                ENGINE.post("part", name=name, value=read())
            except Exception as exc:                       # noqa: BLE001 -- one light, not the sampler
                print(f"[status] {name}: {str(exc)[:120]}", flush=True)
        ENGINE.post("attendant_status", value=_verse_status())
        try:
            _outputs_health()
        except Exception as exc:                           # noqa: BLE001 -- one light, not the sampler
            print(f"[status] health: {str(exc)[:120]}", flush=True)
        if LITE:
            _keep_voice(time.monotonic())
        _sample_wake.wait(1.0)
        _sample_wake.clear()


# What the outputs and the recording say, on the light (aron/health.py): only changes are told.
OUTPUT_NAMES = {"propresenter": "ProPresenter", "web_text": "Web captions", "web_audio": "Web audio",
                "youtube": "YouTube captions"}
OUTPUT_STUCK_S = 20               # a caption waiting this long for an output: it is not getting through
_ill = {}


def _health_say(key, issue):
    """issue: (level, text, hint), or None for all is well."""
    if _ill.get(key) == issue:
        return
    _ill[key] = issue
    if issue is None:
        HEALTH.clear(key)
    else:
        HEALTH.set(key, *issue)


def _outputs_health():
    if HEALTH is None:
        return
    for name, out in list(OUTPUTS.items()):
        st = out.out.state() if hasattr(out, "out") else None
        stuck = st and st["waiting"] and st["age_s"] >= OUTPUT_STUCK_S
        _health_say("out." + name, ("warn", f"{OUTPUT_NAMES.get(name, name)}: {st['waiting']} caption(s) waiting, "
                                            f"the oldest {st['age_s']} s", "Check that it is running and reachable.")
                    if stuck else None)
    web = _RELAY_HEALTH.get("publish")
    _health_say("out.web", ("warn", f"Web captions are not reaching your site ({web.get('err') or 'failed'})",
                            "Check this computer's internet connection, and CT_PUBLISH_URL.")
                if web and not web.get("ok") and time.time() - web.get("at", 0) < 120 else None)
    old = WEB_ASKS is not None and WEB_ASKS.apart is False and SETTINGS is not None and len(SETTINGS.plan["out"]["text"]) > 1
    _health_say("out.web.old", ("warn", "The website's files are from before v3.2: it cannot keep two languages apart",
                                "Upload web/captions again (web-captions.zip). Until then it has the translations only.")
                if old else None)
    rec = RECORDING.status()
    _health_say("recording", ("warn", "The recording is full: what is spoken from here is not kept",
                              "The next service is kept again." if LITE else
                              "Press Save now, then Discard (Settings › Voice › Record speech), and the rest is kept.")
                if rec.get("enabled") and rec.get("full") else None)


# What the Router asks for and does not get. The captions go on as Soniox translates them, so nothing
# else shows it: a key OpenAI refuses, or an account with no credit, left every line unchecked (until 2026-12-24).
IN_A_ROW = 3                      # this many times in a row: the light says so
_lost = {}


def _came(key, trouble=None):
    """What `key` stands for came; or not, and `trouble` is (what is wrong, what to do). Any thread."""
    _lost[key] = _lost.get(key, 0) + 1 if trouble else 0
    if not trouble:
        _health_say(key, None)
    elif _lost[key] >= IN_A_ROW:
        _health_say(key, ("warn", *trouble))


def _unchecked(why):
    return (f"The lines are not being checked: {why}", "They stay as Soniox translates them. " + (
        "Put a key that works in the .env file (OPENAI_API_KEY), and start Áron again." if why == router_gate.REFUSED else
        "Add credit at platform.openai.com: the checks come back by themselves." if why == router_gate.SPENT else
        "Usually the network or OpenAI itself: the checks come back by themselves."))


def _check_keys():
    """Áron Lite, as it starts: a key that is refused is on the light then, and not first in a service."""
    def refused(name):
        key = os.environ.get(name)
        return key and first_run.trouble(name, key)
    if refused("SONIOX_API_KEY"):                        # its stream's own light: that says it from Start on
        HEALTH.set("stream", "error", "No captions: Soniox does not accept the key",
                   "Put a key that works in the .env file (SONIOX_API_KEY), and start Áron again.")
    if refused("OPENAI_API_KEY"):
        _health_say("router", ("warn", *_unchecked(router_gate.REFUSED)))


def _shorten_trouble(why):
    """The voice's shortener failed several times in a row (aron/tts.py on_shorten_trouble): any thread."""
    HEALTH.set("voice.shorten", "warn", f"Long sentences could not be said shorter: {why}",
               "While the voice is behind it says them whole. Check the Anthropic key (or OpenAI's) in .env.",
               ttl_s=600)
    ENGINE.post("say", level="warn", msg=f"voice: could not say sentences shorter ({why})")


def _voice_swapped(provider, gone, used):
    """A caption's voice was not there and the next one spoke it (aron/tts.py on_swap): any thread."""
    pick = aron_tts.VOICE_PICK
    a, b = pick.name(provider, gone), pick.name(provider, used)
    who = {"elevenlabs": "ElevenLabs", "soniox": "Soniox"}.get(provider, provider)
    HEALTH.set("voice.swap", "warn", f"The voice “{a}” is not on the {who} account: speaking with “{b}”",
               "Pick a voice in Settings › Voice" + (" or fix CT_EL_VOICE in .env." if provider == "elevenlabs" else "."),
               ttl_s=3600)
    ENGINE.post("say", level="warn", msg=f"voice: “{a}” is not there; speaking with “{b}”")


def _engine_status():
    return {"errors": ENGINE.errors, "slow": ENGINE.slow, "lost": ENGINE.lost,
            "stuck": round(ENGINE.stuck_s()), "waiting": ENGINE.depth() if ENGINE.depth() > 50 else 0,
            "clients": len(ENGINE.hub.clients), "resyncs": ENGINE.hub.resyncs,
            "longest_queue": max([c.depth() for c in list(ENGINE.hub.clients)] or [0]) // 100 * 100}


def _channel_start():
    global ENGINE, VOICE, SETTINGS, WALL, RECORD, MIC, FOLLOW, TRANSCRIPT, HEALTH, INSTANCES, PRINTS, SPEAKER, SOUND, WEB_ASKS
    e = aron_engine.Engine(Clock(), lambda snap: aron_hub.Hub(Clock(), snap, APP_VERSION),
                           journal=(lambda kind, data: JOURNAL.add(kind, **data)) if JOURNAL is not None else None)
    status = aron_engine.Parts(e, "status")
    att = {"status": _verse_status(), "events": deque(maxlen=20)}

    def attendant(ev):
        att["events"].append(ev)
        e.hub.publish("attendant", "attendant.event", ev)

    def attendant_status(value):
        if value != att["status"]:
            att["status"] = value
            if not value["on"]:
                att["events"].clear()
            e.hub.publish("attendant", "attendant.state", value)

    e.on("part", status.set)
    def log_event(level, msg):
        RECORD.log(level, msg)
        e.hub.publish("log", "log", {"level": level, "msg": msg})

    def push_gap(sid, start, secs, words, projectors, recovered):
        if sid:
            RECORD.event(sid, "push_gap", **{"from": start}, secs=secs, words=words,
                         projectors=projectors, recovered=recovered)
        if sid != RECORD.last:
            return  # The episode belongs to an earlier session.
        if recovered is None:
            message = f"{words} words spoken and no caption stored for {secs:g} s"
        else:
            what = "captions stored again" if recovered else "the speech stream closed"
            message = f"{what} after {secs:g} s with {words} words waiting"
        log_event("info" if recovered else "warn", f"Push watchdog — {message} ({projectors} projector pages polling)")

    e.on("push_gap", push_gap)
    e.on("say", log_event)
    HEALTH = aron_health.Health(e, lambda v: status.set("health", v))
    status.set("health", HEALTH.value())
    if aron_wall.PICTURE_WHY:
        print(f"[wall] no wallpaper: {aron_wall.PICTURE_WHY}", flush=True)
        HEALTH.set("wallpaper", "warn", "The projector's wallpaper could not be shown",
                   f"In .env, CT_PROJECTOR_WALLPAPER: {aron_wall.PICTURE_WHY}. Put it right and start Áron again.")
    if SONIOX_RT_SET_ASIDE:                          # .env named a recognizer Soniox does not run
        HEALTH.set("soniox.model", "warn",
                   f"The recognizer “{SONIOX_RT_SET_ASIDE}” in .env {SONIOX_RT_SET_ASIDE_WHY}: "
                   f"hearing with “{SONIOX_RT_MODEL}”",
                   "Fix or delete CT_SONIOX_MODEL in .env.")
    aron_tts.on_swap = _voice_swapped
    aron_tts.on_shorten_trouble = _shorten_trouble
    aron_tts.on_whole = lambda token, audio: e.post("voice_whole", token=token, data=audio)
    aron_tts.on_clip = lambda parts: e.post("voice_clip", parts=parts)
    PRINTS = aron_speaker.Prints(os.path.join(aron_tts.RECORDING.save_dir(), "voiceprints.json"))

    def hearing(value):
        previous = status.parts.get("hearing", {})
        status.set("hearing", value)
        if TRANSCRIPT and TRANSCRIPT.listening and previous.get("id") != value["id"]:
            RECORD.event(TRANSCRIPT.sid, "hearing", who=value["who"], id=value["id"], score=value["score"],
                         match=SETTINGS.plan["voice"]["params"]["voiceprint_match"])

    SPEAKER = aron_speaker.Speaker(e, PRINTS, hearing)
    aron_tts.SPEAKER = SPEAKER
    e.on("attendant", attendant)
    e.on("attendant_status", attendant_status)
    e.snapshot("attendant", lambda: {"status": att["status"], "events": list(att["events"])})
    web_audio = pp = None
    if PROJECT_CAPABLE:
        pp = aron_pp.ProPresenter(_pp_send_text, _pp_clear, _projector_typer, CT_PROPRESENTER_FOLLOW_MIC,
                                  show=lambda: FOLLOW.show())
    if PUBLISH_CAPABLE:
        # The website is asked what its files can do, and, while an operator's page is open, for the languages its
        # readers want: a request always has someone, or a service, to answer it. `asks` is made below.
        WEB_ASKS = aron_web.WebAsks(aron_web._relay_ask,
                                    lambda: asks.menu if any(c.role == "operator" for c in list(e.hub.clients)) else None,
                                    lambda want: e.post("web_asks", want=want))
        OUTPUTS["web_text"] = aron_web.WebText(lambda p: _relay_post(CT_PUBLISH_URL, p, "publish", 8), apart=lambda: WEB_ASKS.apart)
    if PUBLISH_CAPABLE and CT_PUBLISH_CLIP_URL:
        OUTPUTS["web_audio"] = web_audio = aron_web.WebAudio(
            e, lambda x: _relay_post(CT_PUBLISH_CLIP_URL, {"id": x[0], "audio_b64": base64.b64encode(x[1]).decode("ascii")},
                                     "publish-audio", 15),
            lambda b: bare_frames(b) or b, CT_PUBLISH_CLIP_MAX)
    if pp is not None:
        OUTPUTS["propresenter"] = pp
    OUTPUTS["youtube"] = aron_youtube.YouTube(_youtube_put)
    metrics = Metrics(e.clock)
    WALL = aron_wall.Wall(e, CT_PROJECTOR_STALE_S, list(OUTPUTS.values()), _wd_caption, CT_PROJECTOR_LINES, metrics)
    phones = None
    if TTS_CAPABLE:
        VOICE = aron_voice.Voice(e, lambda job, at: _speak_lines(_speak_push(job, at)), web=web_audio)
        e.command("voice.say", VOICE.say)
        VOICE.start()
        if web_audio is not None:                        # Website › Speech, in a language the room's voice is not saying
            phones = aron_web.PhoneSpeech(aron_tts.phone_clip, web_audio.whole)

    def on_session(sid):
        if JOURNAL is not None:
            JOURNAL.session(sid)
        if LITE:                                         # its page has no Save and Clear: each service's audio by itself
            RECORDING.service(sid)

    RECORD = aron_record.Record(e, _record_q.put if SESSION_SAVE else None, on_session)
    RECORD.restore(RECORDING.save_dir(), SESSION_SAVE)
    threading.Thread(target=_record_writer, daemon=True, name="record").start()
    atexit.register(_record_exit)
    def can_say(params, lang):
        return _voice_can(params | {"provider": params["tts_provider"]}, lang)

    service = (Lite if LITE else Service)(_caps(OP_SETTINGS.get("settings", {}).get("model")), can_say, att["status"]["on"])
    SETTINGS = aron_settings.Settings(e, OP_SETTINGS, _settings_q.put, service)
    e.on("xai_models", SETTINGS.refresh_xai)

    def scheduled_start(args):
        if service.c["publish"] and not SETTINGS.plan["out"]["web"]:
            SETTINGS.set({"webText": SETTINGS.plan["langs"]})

    e.command("service.scheduled", scheduled_start)
    if PUBLISH_CAPABLE:
        asks = aron_asks.Asks(e, SETTINGS, lambda v: status.set("asks", v), languages.CAPTION, log_event)
        e.on("web_asks", asks.heard)
        WEB_ASKS.start()
    # Starting the reader can open files. Serialize its switches off the engine thread.
    switches = queue.Queue()

    def reader():
        while True:
            err = _verse_enable(switches.get())
            e.post("attendant_status", value=_verse_status(err))
            if err:
                e.post("say", level="warn", msg=err)

    threading.Thread(target=reader, daemon=True, name="attendant-switch").start()
    requested = [att["status"]["on"]]

    def apply_switches(v):
        RECORDING.enabled, RECORDING.autosave = v["rec"], v["recAuto"]
        if requested[0] != v["attendant"]:
            requested[0] = v["attendant"]
            switches.put(requested[0])

    apply_switches(SETTINGS.values)
    SETTINGS.watchers.append(apply_switches)
    threading.Thread(target=_settings_saver, daemon=True, name="settings").start()
    gates = lambda v: (v.get("autoMode") is True, v.get("autoPrayer") is True)      # noqa: E731
    loose = lambda v: v.get("musicGate") == "loose"                                  # noqa: E731
    MIC = aron_mic.Mic(e, lambda m, p: SETTINGS.set({"autoMode": m, "autoPrayer": p}), gates(SETTINGS.values), HEALTH,
                       loose=loose(SETTINGS.values))
    SETTINGS.watchers.append(lambda v: MIC.set_gates(*gates(v)))
    SETTINGS.watchers.append(lambda v: MIC.set_loose(loose(v)))
    SOUND = aron_sound.Listener(
        lambda client, name, data: e.post("reading", client=client, name=name, data=data),
        lambda: bool(PRINTS.rows()),
        lambda: HEALTH.set("sound", "warn", "The music detector did not start",
                           "The microphone is not muted for a song: mute it by hand. Reinstall Áron if it does not go away."))
    if pp is not None and CT_PROPRESENTER_FOLLOW_MIC:
        FOLLOW = aron_pp.Follow(e, pp.out, _pp_show, _pp_look_state if CT_PROPRESENTER_LOOK else None,
                                CT_PROPRESENTER_QUIET_S, MIC.moved)
        MIC.watchers.append(FOLLOW.mic)
    if pp is not None:
        sent = [SETTINGS.plan["room"]["screens"].get("pp")]

        def pp_switch(v):
            """A language has left ProPresenter: the last line there may be its, and is not left on the screen."""
            now = SETTINGS.plan["room"]["screens"].get("pp")
            if set(sent[0] or ()) - set(now or ()):
                pp.clear()                               # following the Mic, the box is the Mic's
            sent[0] = now
        SETTINGS.watchers.append(pp_switch)
    TRANSCRIPT = aron_transcript.Transcript(
        e, WALL, RECORD, VOICE, MIC, _engine_providers(), _pipeline_env,
        can_say,
        (lambda kind, data: JOURNAL.add(kind, **data)) if JOURNAL is not None else None,
        health=HEALTH, phones=phones, settings=SETTINGS, metrics=metrics)

    def readings():
        e.timer("latency", 1, readings)              # first: one that fails is not the last
        value = metrics.read()
        status.set("latency", value)
        status.set("sound", {**SOUND.state, "heard": SOUND.state["heard"] if MIC.page else {}})
        if TRANSCRIPT.sid:
            RECORD.mark(TRANSCRIPT.sid, reasons=value["reasons"], latency_recent=value["stages"],
                        word_latency=value["words"], prompt_cache=value["cache"])

    readings()
    SETTINGS.watchers.append(TRANSCRIPT.configure)
    SETTINGS.watchers.append(lambda v: RECORD.configure(SETTINGS))
    TRANSCRIPT.configure(SETTINGS.values)
    status.set("instances", {"pages": 0, "others": []})
    if _env_on("CT_INSTANCES", "1"):
        mine = aron_instances.me(int(os.environ.get("CT_PORT") or 5000), APP_VERSION)
        beacon = None
        if CT_LAN:                                        # the firewall already lets this program in
            try:
                beacon = aron_instances.Beacon(mine, _pp_int_env("CT_BEACON_PORT", aron_instances.BEACON_PORT, 1024, 65535))
            except OSError as exc:
                print(f"[instances] not looking on the network: {exc}", flush=True)
        INSTANCES = aron_instances.Instances(e, HEALTH, mine, aron_instances.Registry(aron_instances.DIR, mine), beacon,
                                             listening=lambda: bool(TRANSCRIPT is not None and TRANSCRIPT.listening),
                                             tell=lambda v: status.set("instances", v))
        atexit.register(INSTANCES.stop)
    ENGINE = e
    VERSE_WATCHERS.append(lambda ev: e.post("attendant", ev=ev))
    e.start()
    threading.Thread(target=_sample, daemon=True, name="status").start()
    if INSTANCES is not None:
        INSTANCES.start()


def _engine_providers():
    """What the engine's pipeline asks of the Router, the translators, the quotation judge and the
    translators' context (aron/transcript.py)."""
    def route(body, dropped):
        out = route_check(body)
        if "ms" in out:                            # it was asked
            answered = out.get("bad") is not None or out.get("sl") is not None
            _came("router", None if answered or not out.get("err") else _unchecked(out["err"]))
        return out

    def translate(body, dropped):
        """A line's translation, whole. It may be asked of several at once: the pipeline says which was shown,
        and is kept for the next (history)."""
        lines = translate_lines({**body, "keep": False}, time.monotonic(), VOICE)
        try:
            for line in lines:
                if dropped.is_set():
                    return None
                m = json.loads(line)
                if m.get("type") == "final":
                    return {k: m[k] for k in ("text", "mark", "ears", "cache", "clue_cut", "clue_dropped", "runaway") if k in m}
                if m.get("type") == "error":
                    return {"error": m.get("error") or ""}
            return None
        finally:
            lines.close()                          # a model still writing is no longer read

    def translate_stream(body, dropped):
        """A translator's answer as translate_lines gives it, line by line. Closed when it
        is no longer read: a model still writing stops, and a voice not yet handed on ends."""
        lines = translate_lines(body, time.monotonic(), VOICE)

        def read():
            try:
                for line in lines:
                    if dropped.is_set():
                        return
                    yield json.loads(line)
            finally:
                lines.close()
        return read()
    return {"route": route, "quote": lambda body, dropped: quote_check(body), "early": lambda body, dropped: early_draft(body),
            "translate": translate, "translate_stream": translate_stream,
            "history": history_add, "history_fix": history_fix}


_channel_start()
