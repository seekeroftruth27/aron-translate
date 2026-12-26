#!/usr/bin/env python3
"""Áron's server: how it starts, who may ask for what, and its routes, by area. What the
routes call is in aron/ (V3-DESIGN.md §14), one module an area: the channel and the engine,
the page's audio, the translators, the voice, the outputs, the record.

The operator page has one socket (/ws, V3-DESIGN.md §6) and sends its audio on another
(/stt-stream). Besides its files, it asks for a few things by request: what the server
offers (/caps), a line spoken again (/speak), the voices (/voices, /voice-clone), the
recording (/record) and a service to take up again (/session/...). A projector on another
computer may poll the wall (/caption-feed), and a tool here may post captions (/caption).

Run it:
    python app/server.py
then open http://localhost:5000.

Env: CT_PORT (5000); CT_LAN=1 lets other computers show the projector. Requires
SONIOX_API_KEY (STT, its own translation and voice). Optional: ANTHROPIC / OPENAI / GEMINI /
XAI keys for LLM translators (OpenAI also the Router), ELEVENLABS_API_KEY for the
ElevenLabs voice.
"""
import base64
import mimetypes
import os
import re
import socket
import subprocess
import sys
import threading
import time

_START = time.perf_counter()
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPTS)
sys.path.append(os.path.dirname(HERE))      # the aron package

# Native Windows consoles default to a legacy code page (cp1252) that can't encode
# Romanian diacritics (ă, ș, ț, ...). Without this, the first log line containing a
# transcript or translation raises UnicodeEncodeError and 500s the whole request.
# Force UTF-8 on our streams; errors='replace' degrades a stray glyph to '?'
# rather than crashing. No-op where the stream is already UTF-8.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def _load_dotenv():
    """Load KEY=VALUE lines from <project>/.env into the environment -- BEFORE the
    app-module imports below, several of which read their config (CT_* vars) from
    os.environ at IMPORT time. This makes the API keys and voice ids work the same
    way however the server is started. Real env vars still win (setdefault).
    """
    path = os.path.join(os.path.dirname(HERE), ".env")
    if not os.path.exists(path):
        return
    # utf-8-sig: Notepad may start the file with a byte-order mark, which would
    # otherwise glue itself to the first key's name and hide that key.
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.strip()
            # Strip an INLINE comment. .env.example annotates keys with a trailing
            # "# ..." (e.g. CT_PROPRESENTER_URL=... # http://<ip>:<port>), so a value
            # filled in ahead of that comment would otherwise swallow the whole
            # comment -- which is exactly how a projector URL ended up as
            # "presenter...:1025          # http://..." and failed to connect. For an
            # unquoted value the comment starts at the first "#" preceded by
            # whitespace; a quoted value is taken verbatim (a literal # is kept).
            # A blank value with a comment (`KEY=   # note`) arrives here as
            # "# note", so a "#" at the very start opens a comment too -- else
            # the note became the value (a ProPresenter "URL" of "# http://...").
            # launcher.py, model_pins.py and deploy_captions.py read .env the
            # same way (_dotenv_value); keep the four in step.
            if v[:1] in ("'", '"'):
                q = v[0]
                end = v.find(q, 1)
                v = v[1:end] if end != -1 else v[1:]
            else:
                v = re.split(r"(?:^|\s)#", v, maxsplit=1)[0].strip()
            os.environ.setdefault(k.strip(), v)


def _open_windows(url):
    """The Windows batch file starts this module directly."""
    if sys.platform == "win32" and os.environ.get("CT_OPEN", "1") not in ("0", "false", "no"):
        try:
            subprocess.Popen(["cmd.exe", "/c", "start", "", url],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            print(f"[app] could not open the browser: {exc}", flush=True)


_load_dotenv()   # must precede the imports below (they read env at import time)
if __name__ == "__main__":
    from aron import first_run
    if first_run.wanted():                               # Áron Lite without its keys: a page asks for them
        first_run.ask(int(os.environ.get("CT_PORT") or 5000), os.path.join(os.path.dirname(HERE), ".env"),
                      os.path.join(os.path.dirname(HERE), "lite.env.example"), _open_windows)
        _load_dotenv()
        os.environ["CT_OPEN"] = "0"                      # that page goes on to the operator's
        _START = time.perf_counter()
# numpy's matrix products on one thread: the detectors' runs are short (aron/sound.py), and more threads
# of them would take the cores from the engine. Read as numpy loads.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

sys.path.insert(0, HERE)

from flask import Flask, jsonify, redirect, request, Response, send_from_directory
from flask_sock import Sock
from werkzeug.serving import make_server

import costs
import join_judge
import outbound
import router_gate
import voice_director
from aron import (engine as aron_engine, guard, hub as aron_hub, ports, soniox as aron_soniox, speaker as aron_speaker,
                  transcript as aron_transcript)
from synthesize import AUDIO_MIME, EL_TTS_MODEL, synthesize_bytes
from translate_claude import ascii_key_problem, DEFAULT_TARGET_LANG, TARGET_LANGUAGES
from aron.config import APP_VERSION, CT_LAN, GUARD, HAS_GEMINI_KEY, HAS_OPENAI_KEY, HAS_SONIOX_KEY, HAS_XAI_KEY, LITE
from aron.session import (_journal_ids, _JOURNAL_PATHS, _req_counts, _REQ_KEEP_MIN, _req_lock, JOURNAL,
                          RECORDING)
from aron.usage import _bump_usage, _el_subscription, _usage_now
from aron.outputs.web import CT_PUBLISH_URL, PUBLISH_CAPABLE
from aron.outputs.youtube import (_youtube_put, _yt_lang_ok, _YT_LOCK, _YT_LOG, _yt_srt, _YT_STATE,
                                  CT_YOUTUBE_LANG, YOUTUBE_CAPABLE)
from aron.outputs.propresenter import (CT_PROPRESENTER_COLS, CT_PROPRESENTER_LINES, CT_PROPRESENTER_MESSAGE,
                                       CT_PROPRESENTER_TYPE_MS, CT_PROPRESENTER_TYPE_WORDS,
                                       CT_PROPRESENTER_URL, PROJECT_CAPABLE, PROJECT_TYPING)
from aron.tts import (_prewarm_tts, _tts_opts, _voice_can, DEFAULT_TTS_PROVIDER, EL_STABILITY, EL_VOICE_MODE,
                      SX_TTS_CAPABLE, SX_VOICE_MODE, TTS_CAPABLE, TTS_PROVIDERS, TTS_SEM, VOICE_DELAY_S, VOICE_PICK)
from aron.hearing import (_ears_wanted, _soniox_config, soniox_auth, SONIOX_RT_MODEL, SONIOX_RT_SET_ASIDE,
                          SONIOX_RT_SET_ASIDE_WHY, SONIOX_WS_URL)
from aron.translate import _check_pins, _warm_mt, JOIN_JUDGE
from aron.voices import (_el_delete_voice, _el_voices, _elevenlabs_clone, _elevenlabs_voices, _soniox_clone,
                         _soniox_cloned_voices, _soniox_delete_voice, _soniox_voices, _wav_seconds,
                         EL_CLONE_CAPABLE, SX_CLONE_MAX_SECONDS)
from aron.attendant import _verse_enable, _verse_live, _verse_status
from aron import wallpaper as aron_wallpaper
from aron.outputs.wall import PICTURE_PATH
from aron.status import _caps, _key_health, _netdiag, _pipeline_env
from aron.channel import (_check_keys, _health_say, _Hears, _LaneHears, _page_gone_later, _PROJ_SEEN, _sample_now,
                          _session_files, _session_rec, _stream_opened, ENGINE, PRINTS, RECORD, SETTINGS, SOUND,
                          TRANSCRIPT, WALL)
from aron.settings import LANG, WINDOWS

PORT = int(os.environ.get("CT_PORT", "5000"))

print(f"[app] {'Áron Lite' if LITE else 'Áron'} v{APP_VERSION}", flush=True)
print("[app] starting...", flush=True)

# A key pasted with a smart-quote or en/em-dash (the usual copy-through-Word
# mistake) is accepted here but later rejected by the HTTP client as an opaque
# UnicodeEncodeError 500 the first time it's used. Check them at startup so
# the operator sees a plain-English warning in the console right away instead.
for _key_name in ("ANTHROPIC_API_KEY", "SONIOX_API_KEY", "OPENAI_API_KEY", "ELEVENLABS_API_KEY"):
    _key_problem = ascii_key_problem(_key_name, os.environ.get(_key_name))
    if _key_problem:
        print(f"[app] WARNING: {_key_problem}", flush=True)

print("[app] STT: " + (f"Soniox ready ({SONIOX_RT_MODEL})" if HAS_SONIOX_KEY
      else "NONE -- set SONIOX_API_KEY"), flush=True)
if SONIOX_RT_SET_ASIDE:
    print(f"[app] WARNING: CT_SONIOX_MODEL={SONIOX_RT_SET_ASIDE} in .env {SONIOX_RT_SET_ASIDE_WHY}; "
          f"hearing with {SONIOX_RT_MODEL}. Fix or delete that line.", flush=True)


def _say_setup():
    """What .env has set up, for the console."""
    print("[app] MT: Claude"
          + (" + gpt-6-luna (OpenAI)" if HAS_OPENAI_KEY else "")
          + (" + Grok (xAI)" if HAS_XAI_KEY else "")   # exact models come from the live catalogue
          + (" + Gemini (Google)" if HAS_GEMINI_KEY else "")
          + ("" if (HAS_OPENAI_KEY and HAS_XAI_KEY and HAS_GEMINI_KEY)
             else " (set OPENAI_API_KEY / XAI_API_KEY / GEMINI_API_KEY for more options)"),
          flush=True)
    print("[app] TTS " + (f"ready via {', '.join(n for _, n in TTS_PROVIDERS)}"
                          f" (default {DEFAULT_TTS_PROVIDER}; any target language can be spoken)"
                          if TTS_CAPABLE else
                          "OFF (set ELEVENLABS_API_KEY + CT_EL_VOICE, or SONIOX_API_KEY)"), flush=True)
    print(f"[app] Soniox voice: {SX_VOICE_MODE}"
          + (f" ({VOICE_DELAY_S:g} s behind him)" if SX_VOICE_MODE == "clauses" else ""), flush=True)
    print(f"[app] ElevenLabs voice: {EL_VOICE_MODE}"
          + (f" (clips cut at full stops, {VOICE_DELAY_S:g} s behind him; tags from "
             f"{ {'claude': voice_director.CLAUDE_MODEL, 'luna': voice_director.LUNA_MODEL}.get(voice_director.backend(), 'nobody') })"
             if EL_VOICE_MODE == "clauses" else "")
          + f", stability {EL_STABILITY:g}", flush=True)

    print(f"[app] Web captions {'ON -> ' + CT_PUBLISH_URL if PUBLISH_CAPABLE else 'OFF (set CT_PUBLISH_URL + CT_PUBLISH_TOKEN to stream captions to your website)'}", flush=True)

    _pp_mode = (f" [typing {CT_PROPRESENTER_TYPE_WORDS}w/{CT_PROPRESENTER_TYPE_MS}ms, "
                f"{CT_PROPRESENTER_LINES}x{CT_PROPRESENTER_COLS}]" if PROJECT_TYPING else "")
    print(f"[app] ProPresenter {'ON -> ' + CT_PROPRESENTER_URL + ' (message ' + CT_PROPRESENTER_MESSAGE + ')' + _pp_mode if PROJECT_CAPABLE else 'OFF (set CT_PROPRESENTER_URL + CT_PROPRESENTER_MESSAGE to project captions to ProPresenter)'}", flush=True)


def _say_lite():
    """The same for Áron Lite: who does what, in a few lines."""
    plan = SETTINGS.plan
    print("[app] Translates: Soniox" + (
        f"; {router_gate.MODEL} checks every line, {plan['model']} does the doubtful ones again"
        + (f", {join_judge.MODEL} sets their joins right" if JOIN_JUDGE == "on" else "") if plan["router"]
        else " alone (set OPENAI_API_KEY to have the doubtful lines checked and done again)"), flush=True)
    print("[app] Speaks: " + (" or ".join(n for _, n in TTS_PROVIDERS) if TTS_CAPABLE else "OFF (set SONIOX_API_KEY)"), flush=True)
    if PUBLISH_CAPABLE:
        print(f"[app] Website: {CT_PUBLISH_URL}", flush=True)


_say_lite() if LITE else _say_setup()
threading.Thread(target=_warm_mt, args=(lambda models: ENGINE.post("xai_models", models=models),),
                 daemon=True).start()
if not LITE:                      # the pinned models are the full version's
    threading.Thread(target=_check_pins, daemon=True).start()

# The pages' scripts are ES modules, which a browser runs only when they come as JavaScript.
# Python takes the types from the Windows registry, which may say text/plain (design §14).
mimetypes.add_type("text/javascript", ".js")

app = Flask(__name__, static_folder=None)
app.json.sort_keys = False   # preserve LANGUAGES' order (e.g. "auto" first) over the wire
app.config["SOCK_SERVER_OPTIONS"] = {"max_message_size": guard.WS_MESSAGE_MAX}
sock = Sock(app)   # registers the /stt-stream WebSocket on the same server


# ---- who may ask for what (aron/guard.py) ------------------------------------
# Runs before everything else, the audio socket's handshake included. Only this computer,
# unless CT_LAN=1 opens the projector's page and feed to others (aron/config.py).
_FORWARDED = ("X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "Forwarded",
              "X-Real-IP", "Via", "CF-Connecting-IP")
_guard_said = {}


def _server_ip():
    s = request.environ.get("werkzeug.socket")
    try:
        return s.getsockname()[0] if s is not None else None
    except OSError:
        return None


def _window():
    """The projector window at the port that was asked: "0" at Áron's own (aron/ports.py)."""
    n = int(request.environ.get("SERVER_PORT") or 0) - PORT
    return str(n) if 0 < n < WINDOWS else "0"


def _shows():
    """What this projector page shows: its window's languages, or one language wherever it is (?lang=es)."""
    lang = (request.args.get("lang") or "").lower()
    return [lang] if LANG.fullmatch(lang) else [_window()]


def _is_local():
    return GUARD.is_local(request.remote_addr, _server_ip(),
                          any(h in request.headers for h in _FORWARDED))


@app.before_request
def _guard_request():
    h = request.headers
    status, why = GUARD.check(
        method=request.method, path=request.path, peer=request.remote_addr,
        host=h.get("Host"), port=int(request.environ.get("SERVER_PORT") or 0),
        origin=h.get("Origin"), fetch_site=h.get("Sec-Fetch-Site"),
        length=request.content_length, chunked="Transfer-Encoding" in h,
        server_ip=_server_ip(), forwarded=any(x in h for x in _FORWARDED),
        websocket=h.get("Upgrade", "").lower() == "websocket")
    if status:
        now = time.monotonic()
        if now - _guard_said.get(why, -60) >= 60:          # a line a minute for each reason
            _guard_said[why] = now
            print(f"[guard] refused {request.method} {request.path[:60]!r} from {request.remote_addr}: {why}"
                  + (" (CT_LAN=1 lets other computers show the projector)"
                     if why == "remote" and request.path in guard.LAN_PATHS else ""), flush=True)
        return jsonify(error="refused: " + why), status
    # A link on another site may open the page, but not start the service with it.
    if request.path == "/" and request.args.get("autostart") \
            and h.get("Sec-Fetch-Site") in ("cross-site", "same-site"):
        return redirect("/")


@app.after_request
def _guard_headers(resp):
    for k, v in guard.headers("/projector" if request.environ.get("aron.projector") else request.path).items():
        resp.headers.setdefault(k, v)
    return resp


@app.errorhandler(Exception)
def _json_errors(e):
    """Live captions consume JSON; an unhandled exception must never reach the
    browser as an HTML error page (the client's r.json() would choke on '<').
    Return the error as JSON and log the full traceback server-side."""
    import traceback
    from werkzeug.exceptions import HTTPException
    code = e.code if isinstance(e, HTTPException) else 500
    print(f"[err] {request.path}: {type(e).__name__}: {e}", flush=True)
    if not isinstance(e, HTTPException):
        traceback.print_exc()
    return jsonify(error=f"{type(e).__name__}: {e}"), code


# ---- what reached the server (aron/session.py, aron/journal.py) --------------
# Requests a minute by endpoint, for the session record; a tool's captions, for the journal.
def _count_request():
    path = request.url_rule.rule if request.url_rule else "(none)"
    minute = int(time.time() // 60)
    with _req_lock:
        if minute not in _req_counts:
            for m in [m for m in _req_counts if m <= minute - _REQ_KEEP_MIN]:
                del _req_counts[m]
            _req_counts[minute] = {}
        _req_counts[minute][path] = _req_counts[minute].get(path, 0) + 1


@app.before_request
def _note_request():
    _count_request()
    if JOURNAL is not None and request.method == "POST" and request.path in _JOURNAL_PATHS:
        rid = request.environ["aron.journal"] = next(_journal_ids)
        JOURNAL.add("req", id=rid, path=request.path, body=request.get_json(force=True, silent=True))


@app.after_request
def _note_answer(resp):
    rid = request.environ.get("aron.journal")
    if rid is None:
        return resp
    JOURNAL.add("ans", id=rid, status=resp.status_code, **({"body": resp.get_json(silent=True)} if resp.is_json else {}))
    return resp


# ---- the pages and their files -----------------------------------------------
@app.route("/")
def index():
    """The operator's page: Áron Lite's, or the full version's (CT_LITE=0). At the port of another projector
    window, and for another computer, the projector."""
    if _window() != "0" or not _is_local():
        return projector()
    return send_from_directory(HERE, "lite.html" if LITE else "index.html")


@app.route("/help")
def help_pdf():
    """The quick start guide (QUICKSTART.pdf at the repo root), for the ? button."""
    return send_from_directory(os.path.dirname(HERE), "QUICKSTART.pdf")


@app.route("/projector")
def projector():
    """Standalone caption strip for the big screen -- point a ProPresenter web
    object here, or open it on any machine on the LAN. It carries only the
    projector's own CSS/JS (no operator UI) and takes the wall from the channel, or
    by polling /caption-feed. It shows the languages of the window at this port."""
    request.environ["aron.projector"] = True
    return send_from_directory(HERE, "projector.html")


@app.route("/wallpaper")
def wallpaper_ep():
    """The picture behind the projector's captions, which .env names (CT_PROJECTOR_WALLPAPER;
    aron/wallpaper.py): for projectors here, and with CT_LAN=1 on other computers."""
    got = aron_wallpaper.load(PICTURE_PATH) if PICTURE_PATH else None
    if not got:
        return jsonify(error="no wallpaper"), 404
    resp = Response(got[0], mimetype=got[1])
    resp.headers["Cache-Control"] = "no-cache"       # the page asks for ?v=<id>; a new picture is a new id
    return resp


@app.route("/static/<path:fn>")
def static_asset(fn):
    """The pages' own scripts (static/operator, static/lite, static/projector, static/shared), as
    JavaScript (registered above), and asked for again after an update."""
    resp = send_from_directory(os.path.join(HERE, "static"), fn)
    resp.headers["Cache-Control"] = "no-cache"
    return resp


# ---- the page's audio (aron/hearing.py, aron/soniox.py, aron/sound.py) --------
@sock.route("/stt-stream")
def stt_stream(ws):
    """The operator page's audio, up to the engine, which keeps Soniox's stream itself
    (aron/soniox.py) and decides what was heard (aron/transcript.py).

    First frame: {client, session?, sample_rate, gain?}. Then PCM, {type: "gain", db} when the Gain
    it was made with changes, and an optional {type: "stop", why}. The service's choices only travel on
    the ordered settings channel."""
    import json
    if not HAS_SONIOX_KEY:
        try:
            ws.send(json.dumps({"error": "Soniox key not configured"}))
        except Exception:
            pass
        return
    gen = _stream_opened()     # a page is (back) on the audio stream: a pending page-gone save is off
    try:
        hello = json.loads(ws.receive(timeout=10) or "{}")
    except Exception:
        return
    if JOURNAL is not None:
        JOURNAL.stream_opened(gen)
        JOURNAL.add("ctl", conn=gen, msg=hello)
        JOURNAL.add("env", conn=gen, env={k: v for k, v in _pipeline_env().items() if k != "names"})
    if not (isinstance(hello, dict) and aron_transcript.decides(hello)):
        try:
            ws.send(json.dumps({"error": "this page is older than the server: reload it"}))
        except Exception:
            pass
        return
    return _engine_stream(ws, hello, gen)


def _engine_stream(ws, hello, gen):
    """/stt-stream for a stream the engine decides: the page's audio comes up, nothing goes
    down. The engine opens and shuts Soniox's stream (aron/soniox.py), and what it says goes to
    the engine's transcript. The detectors hear the same audio (aron/sound.py)."""
    import json
    stopped, rate = False, hello["sample_rate"]

    def streams(plan):
        """Soniox's streams from the engine plan: (what they are told, to compare; connect, hears, lane)."""
        page = SETTINGS.service.recognition(plan, hello["sample_rate"])
        config, hints, sample_rate, desc = _soniox_config(page)
        ears = _ears_wanted(page)

        def connect():
            sx = outbound.socket(SONIOX_WS_URL, open_timeout=15, additional_headers=soniox_auth())
            sx.send(json.dumps(config))
            print(f"[stream] Soniox RT open {desc} (the engine's)", flush=True)
            return sx

        def lane(lang):
            """A language's own stream: the same audio, translated into it (aron/pipeline/sxlane.py)."""
            own = {**config, "translation": {"type": "one_way", "target_language": lang}}

            def connect_lane():
                sx = outbound.socket(SONIOX_WS_URL, open_timeout=15, additional_headers=soniox_auth())
                sx.send(json.dumps(own))
                print(f"[stream] Soniox RT open for {lang} alone (one way into it)", flush=True)
                return sx
            return aron_soniox.Source(ENGINE, connect_lane, lambda conn: _LaneHears(), sample_rate)
        told = dict(config)                    # no key in it: that goes with the connection
        # When switching between one target and several, the reader of the translation
        # changes. Reopen at the first unfinished word even if the wire config is identical.
        return (told, list(ears), plan["shared_target"]), connect, lambda conn: _Hears(sample_rate, hints, ears), lane

    key, connect, hears, lane = streams(SETTINGS.plan)
    src = aron_soniox.Source(ENGINE, connect, hears, rate, lane=lane)
    src.key, src.configure = key, streams
    try:
        ws.send(json.dumps({"engine": True}))
    except Exception:
        src.end()
        return
    ENGINE.post("audio", ev="open", src=src, hello=hello)
    SOUND.start()
    sound = SOUND.open(hello["client"], hello.get("session"), rate, hello.get("gain"))
    if TTS_CAPABLE:
        threading.Thread(target=_prewarm_tts, daemon=True).start()
    try:
        while True:
            data = ws.receive(timeout=1)
            if src.taken_by is not None:          # another page's stream took its place (aron/transcript.py)
                stopped = True
                try:
                    ws.send(json.dumps({"taken": src.taken_by}))
                except Exception:
                    pass
                break
            if data is None:
                continue
            if isinstance(data, (bytes, bytearray)):
                src.feed(bytes(data))
                SOUND.feed(sound, data)
                continue
            try:
                m = json.loads(data)
                typ = m.get("type")
            except Exception:
                continue
            if JOURNAL is not None:
                JOURNAL.add("ctl", conn=gen, raw=data)
            if typ == "gain":
                SOUND.gain(sound, m.get("db"))
            if typ == "stop":
                stopped = True
                SOUND.stop(sound)
                ENGINE.post("audio", ev="stop", src=src, why=m.get("why"))
                break
    except Exception:
        pass
    finally:
        ENGINE.post("audio", ev="close", src=src)
        if JOURNAL is not None:
            JOURNAL.add("stream", conn=gen, ev="close", stopped=stopped)
        if not stopped:            # the page closed, crashed or slept: save if it doesn't come back
            _page_gone_later(gen)
        print("[stream] the page's audio closed", flush=True)


# ---- the channel (aron/channel.py) -------------------------------------------
@sock.route("/ws")
def channel_ws(ws):
    def shut():
        try:
            ws.sock.shutdown(socket.SHUT_RDWR)         # also frees a writer blocked in send
        except OSError:
            pass

    # Each event goes at once. Otherwise one that follows another waits until the page has acknowledged
    # the first: one caption in eleven came 40 ms late, on this computer itself (2026-12-24).
    ws.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    client = aron_hub.Client("operator" if _is_local() else "view")
    client.shows = _shows()
    aron_engine.Connection(ENGINE, client, lambda t: ws.receive(timeout=t), ws.send, shut).run()


# ---- the voice (aron/tts.py, aron/voices.py) ---------------------------------
@app.route("/speak", methods=["POST"])
def speak_ep():
    """Synthesize one already-translated line on demand (the caption Replay
    button). Plays back in the browser; does not touch the live
    translation/history path."""
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify(error="Expected a replay or soundcheck"), 400
    plan = SETTINGS.plan
    params = plan["voice"]["params"]
    if "soundcheck" in data:
        target_lang, text = SETTINGS.service.soundcheck(plan, data.get("target_lang"))
    else:
        # Replay retains the line's language, even after the targets change.
        target_lang = str(data.get("target_lang") or DEFAULT_TARGET_LANG).lower()
        if target_lang not in TARGET_LANGUAGES:
            target_lang = DEFAULT_TARGET_LANG
        text = data.get("text")
        if not isinstance(text, str) or not text.strip():
            return jsonify(audio=""), 200
        text = text.strip()
    if not TTS_CAPABLE:
        return jsonify(error="TTS not configured"), 503
    opts = _tts_opts(params, target_lang)
    if "soundcheck" in data:
        selected = opts["sx_voice" if opts["provider"] == "soniox" else "el_voice"]
        if not selected or selected != data["soundcheck"]:
            return jsonify(error="The selected voice changed. Check the selection and try again."), 409
    if not _voice_can(opts, target_lang):
        return jsonify(audio=""), 200
    with TTS_SEM:
        clip = synthesize_bytes(text, **opts)
    _bump_usage(tts_chars=len(text))
    costs.tts(opts.get("provider"), len(text), opts.get("el_model") or EL_TTS_MODEL)
    return jsonify(audio=base64.b64encode(clip).decode("ascii"), mime=AUDIO_MIME, language=target_lang)


@app.route("/instance")
def instance_ep():
    """Which program answers here: the launcher asks before starting a second Aron (launcher.py)."""
    return jsonify(app="aron", version=APP_VERSION, port=PORT, listening=bool(TRANSCRIPT is not None and TRANSCRIPT.listening))


@app.route("/voices")
def voices_ep():
    """Voices for the in-app voice dropdown (cached 5 min), for whichever
    backend the UI asks about. Degrades gracefully: returns {voices: [],
    error: ...} rather than failing, so a listing problem on one provider never
    takes the picker down."""
    if request.args.get("provider") == "soniox":
        vs, err = _soniox_voices()
        # Captured (cloned) voices first: if the operator went to the trouble of
        # capturing one for this service, it's the one they mean to use.
        cloned, cerr = _soniox_cloned_voices()
        ready = [v for v in cloned if v.get("status") == "ready"]
        return jsonify(voices=ready + vs, **_voice_default("soniox"), **({"error": err or cerr} if (err or cerr) else {}))
    vs, err = _elevenlabs_voices()
    return jsonify(voices=vs, **_voice_default("elevenlabs"), **({"error": err} if err is not None else {}))


def _voice_default(provider):
    """What "Default" speaks with now (the voice used last, .env's, or the account's first), and
    a .env voice the account does not have (aron/voice_pick.py), for the picker to say so."""
    d, missing = VOICE_PICK.default(provider), VOICE_PICK.env_missing(provider)
    return {**({"default": d} if d else {}), **({"env_missing": missing} if missing else {})}


@app.route("/voice-clone", methods=["POST"])
def voice_clone_ep():
    """Capture the speaker's own voice from a soundcheck clip, so the spoken
    translation can carry it into any target language.

    Deliberately an explicit, operator-driven step rather than something that
    happens automatically to whoever is talking: a clone reproduces pace,
    accent and breathing, not just timbre, so it wants one clean take of one
    consenting speaker -- not a snippet grabbed mid-service off a room mic with
    the congregation in the background. Body is raw WAV; ?name= labels it in the picker.

    ?provider= says which backend clones it, because the two differ in what a
    clone can be: Soniox keeps the speaker exactly as captured, accent and all,
    while ElevenLabs can remix the accent towards the target language. With
    ElevenLabs, ?accent= is the target language code to sound native in (omit it
    to keep the speaker's own accent) and ?strength= is light/medium/strong."""
    provider = (request.args.get("provider") or "").strip() or DEFAULT_TTS_PROVIDER
    raw = request.get_data()
    if not raw:
        return jsonify(error="no audio received"), 400
    secs = _wav_seconds(raw)
    name = (request.args.get("name") or "").strip()[:60] or "Captured voice"
    # Names must be unique within the project, and an operator recapturing after
    # a bad take would otherwise collide with their own previous attempt.
    name = f"{name} · {time.strftime('%d %b %H:%M')}"
    print(f"[clone] {provider}: {len(raw)} bytes ({secs:.1f}s) -> {name!r}" if secs is not None
          else f"[clone] {provider}: {len(raw)} bytes -> {name!r}", flush=True)

    if provider == "elevenlabs":
        if not EL_CLONE_CAPABLE:
            return jsonify(error="ElevenLabs not configured"), 503
        accent = (request.args.get("accent") or "").strip()
        if accent and accent not in TARGET_LANGUAGES:
            return jsonify(error=f"unknown target language {accent!r}"), 400
        strength = (request.args.get("strength") or "medium").strip()
        v, err = _elevenlabs_clone(name, raw, accent or None, strength)
        # A capture changes the account's voice list, which is cached for five
        # minutes -- without this the operator's own new voice wouldn't appear.
        _el_voices["data"] = None
    else:
        if not SX_TTS_CAPABLE:
            return jsonify(error="Soniox not configured"), 503
        if secs is not None and secs > SX_CLONE_MAX_SECONDS:
            # Soniox accepts an over-long clip at upload and only fails later
            # during processing, which would read as a mysterious failure.
            return jsonify(error=f"reference clip is {secs:.0f}s; "
                                 f"Soniox allows at most {SX_CLONE_MAX_SECONDS}s"), 400
        v, err = _soniox_clone(name, raw)
    if err:
        print(f"[clone] ERROR: {err}", flush=True)
        return jsonify(error=err), 502
    if v.get("warning"):
        print(f"[clone] {v['voice_id']} with a caveat: {v['warning']}", flush=True)
    else:
        print(f"[clone] ready: {v['voice_id']}", flush=True)
    return jsonify(**v)


@app.route("/voice-clone/<voice_id>", methods=["DELETE"])
def voice_clone_delete_ep(voice_id):
    """Delete a captured voice. Offered in-app because both backends cap how
    many you may hold -- Soniox at 20 per ORGANISATION, ElevenLabs by plan -- so
    a season of Sundays would otherwise quietly fill the ceiling. ?provider=
    says whose voice this is."""
    if (request.args.get("provider") or "").strip() == "elevenlabs":
        if not EL_CLONE_CAPABLE:
            return jsonify(error="ElevenLabs not configured"), 503
        ok, err = _el_delete_voice(voice_id)
        _el_voices["data"] = None
        if ok:
            PRINTS.unmap("elevenlabs", voice_id)         # the voice gone: no speaker is spoken in it
        return jsonify(ok=True) if ok else (jsonify(error=err or "delete failed"), 502)
    if not os.environ.get("SONIOX_API_KEY"):
        return jsonify(error="Soniox not configured"), 503
    ok, err = _soniox_delete_voice(voice_id)
    if ok:
        PRINTS.unmap("soniox", voice_id)
    return jsonify(ok=True) if ok else (jsonify(error=err), 502)


@app.route("/voiceprints", methods=["GET", "POST", "PATCH", "DELETE"])
def voiceprints_ep():
    """Settings › Voice › Voiceprint match: the table of speakers (aron/speaker.py). Each has the
    name the operator gave him, his CAM++ voiceprint, and the ElevenLabs and Soniox voices chosen
    to speak for him. A print is made (/voiceprints/measure) when a voice is captured, or when the
    operator presses Learn while the speaker talks.

    GET: {model, speakers: [{id, name, voices: {elevenlabs, soniox}, added, from, speech_s}]} (no prints).
    POST {name?, print: [512 numbers], speech_s, from, voices?}: a new speaker, named by the date
    and time he was made unless a name is given.
    PATCH {id, name?, voices?: {provider: voice_id or null}}: rename him, or choose his voices.
    DELETE ?id=: forget him."""
    if request.method == "GET":
        return jsonify(model=aron_speaker.MODEL, speakers=PRINTS.listing())
    if request.method == "DELETE":
        ok = PRINTS.remove((request.args.get("id") or "").strip())
        return jsonify(ok=ok, speakers=PRINTS.listing())
    d = request.get_json(silent=True) or {}
    if not isinstance(d, dict):
        return jsonify(error="not an object"), 400
    try:
        if request.method == "PATCH":
            row = PRINTS.update(str(d.get("id") or ""), name=d.get("name"), voices=d.get("voices"))
            print(f"[speaker] {row['id']}: {row['name']!r}, voices {row['voices']}", flush=True)
            return jsonify(ok=True, speakers=PRINTS.listing())
        if d.get("model", aron_speaker.MODEL) != aron_speaker.MODEL:
            return jsonify(error=f"a print of another model ({d.get('model')!r})"), 400
        row = PRINTS.add(d.get("name"), d.get("print"),
                         source=d.get("from") if d.get("from") in ("capture", "learn") else "learn",
                         speech_s=d.get("speech_s"), voices=d.get("voices"))
    except KeyError:
        return jsonify(error="no such speaker"), 404
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    print(f"[speaker] new speaker {row['id']} ({row['name']!r}, {row['from']}, {row['speech_s']} s of speech, "
          f"voices {row['voices']})", flush=True)
    return jsonify(ok=True, id=row["id"], speakers=PRINTS.listing())


@app.route("/voiceprints/measure", methods=["POST"])
def voiceprint_measure_ep():
    """A take of one speaker (the body: a WAV) -> {print, speech_s, of_s} (aron/sound.py). print is
    null with too little speech in it. Nothing is kept: the page sends the print on."""
    try:
        return jsonify(SOUND.models.print_of(request.get_data()))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400


# ---- the outputs (aron/outputs/) ---------------------------------------------
@app.route("/caption", methods=["POST"])
def caption_ep():
    """A caption from a tool on this computer, onto the wall (aron/outputs/wall.py, `_old`):
    {id,text,done} for a segment, {type:"pace",wps,dwell,highlight,lines,font} for the
    wall's reveal pacing, or {action:"clear"}. The operator page puts its captions on the
    socket; this stays for tools, under the request guard (V3-DESIGN.md §16, question 5)."""
    # force=True: a tool may post the JSON as text/plain.
    data = request.get_json(force=True, silent=True) or {}
    if not isinstance(data, dict):
        data = {}
    ENGINE.post("caption_old", data=data)
    return jsonify(ok=True, rev=WALL.rev)


@app.route("/caption-feed")
def caption_feed_ep():
    """What a projector polls (~4x/second) when it cannot keep the channel open
    (V3-DESIGN.md §16, question 3). Returns {changed:false}
    with just the rev/epoch when nothing moved since ?since=<rev>, else the current
    segments, less anything older than CT_PROJECTOR_STALE_S. Epoch
    bumps on Clear so a late-joining projector resets."""
    try:
        since = int(request.args.get("since"))
    except (TypeError, ValueError):
        since = -1
    pid = (request.args.get("pid") or request.remote_addr or "?")[:64]
    if pid in _PROJ_SEEN or len(_PROJ_SEEN) < 200:         # any caller can make up a pid
        _PROJ_SEEN[pid] = _shows(), time.monotonic()
    return jsonify(WALL.feed(since))


@app.route("/youtube", methods=["GET", "POST"])
def youtube_ep():
    """POST {id, text, lang?, t?}: a finalized caption (t = when its first words were
    spoken, epoch ms). Captions in CT_YOUTUBE_LANG are kept for the replay .srt and,
    with CT_YOUTUBE_CAPTION_URL set, posted live once per segment. GET: the status."""
    if request.method == "GET":
        with _YT_LOCK:
            return jsonify(live=YOUTUBE_CAPABLE, lang=CT_YOUTUBE_LANG, posted=_YT_STATE["posted"],
                           failed=_YT_STATE["failed"], err=_YT_STATE["err"], kept=len(_YT_LOG))
    data = request.get_json(silent=True) or {}
    got = _youtube_put(str(data.get("id") or ""), str(data.get("text") or ""), data.get("lang"), data.get("t"))
    if got is None:
        return jsonify(error="missing id or text"), 400
    return jsonify(ok=True, skipped="lang") if got == "lang" else jsonify(ok=True, live=got)


@app.route("/youtube/voice.mp3")
def youtube_voice_ep():
    """The spoken translation in CT_YOUTUBE_LANG as one mp3 on the stream's
    timeline, for the replay's extra audio language: ?start=<epoch ms> is when the
    stream started. Built from the recording buffer (Rec), so it holds what was
    voiced since that was last cleared."""
    try:
        start = int(request.args.get("start") or 0) / 1000.0
    except ValueError:
        return jsonify(error="start must be epoch ms"), 400
    if not start:
        return jsonify(error="start (epoch ms) is required"), 400
    body, placed = RECORDING.voice_track(start, keep=lambda c: _yt_lang_ok(c.get("lang")))
    if not placed:
        return jsonify(error="no voice recorded since then"), 409
    name = f"voice-{CT_YOUTUBE_LANG or 'translation'}.mp3"
    return Response(body, mimetype=AUDIO_MIME, headers={
        "Content-Disposition": f'attachment; filename="{name}"', "Content-Length": str(len(body))})


@app.route("/youtube/captions.srt")
def youtube_srt_ep():
    """The kept captions as subtitles for the stream's replay: ?start=<epoch ms> is
    when the stream started (the video's 0:00); captions before it are left out.
    Each shows until the next one, for at most 7 s."""
    try:
        start = int(request.args.get("start") or 0)
    except ValueError:
        return jsonify(error="start must be epoch ms"), 400
    body = _yt_srt(start)
    name = f"captions-{CT_YOUTUBE_LANG or 'translation'}.srt"
    return Response(body, mimetype="application/x-subrip",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---- the Attendant (aron/attendant.py) ---------------------------------------
@app.route("/verse", methods=["POST"])
def verse_ep():
    """{action:"enable", on}: Settings' Attendant switch;
    {action:"clear"}: empty the scratchpad (a new service);
    {text}: feed words that did not come over /stt-stream (a tool, a test)."""
    data = request.get_json(silent=True) or {}
    if data.get("action") == "enable":
        err = _verse_enable(data.get("on"))
        _sample_now()
        return jsonify(ok=not err, **_verse_status(err))
    verse = _verse_live()
    if verse is None:
        return jsonify(ok=False, err="the Attendant is off"), 200
    if data.get("action") == "clear":
        with verse.lock:
            verse.memory.clear()
        return jsonify(ok=True)
    if data.get("text"):
        threading.Thread(target=verse.feed, args=(str(data["text"])[:2000],), daemon=True).start()
        return jsonify(ok=True)
    return jsonify(ok=False, err="action or text"), 400


# ---- the session recording -------------------------------------------------
# Everything spoken this session, kept clip by clip with the sentence it speaks
# and when it was said (aron/recorder.py). Four endpoints, no state machine: ask
# what is in the buffer, download it, write it to disk, throw it away.


@app.route("/record", methods=["POST"])
def record_ctl_ep():
    """save | clear | on | off.

    `save` writes the buffer to disk as a folder (audio.mp3 + captions.srt +
    captions.vtt + segments.json + transcript.html) and is what auto-save-on-exit
    calls -- from a `pagehide` beacon it is a few dozen bytes, because the audio
    never left this process. `clear` starts a fresh buffer; `on`/`off` set
    whether clips are kept at all, for the run (CT_RECORD sets the default)."""
    data = request.get_json(silent=True) or {}
    action = (data.get("action") or request.args.get("action") or "").strip().lower()
    if action == "save":
        path = RECORDING.save(reason=(data.get("reason") or "manual"))
        if not path:
            return jsonify(error="nothing recorded yet", **RECORDING.status()), 409
        if data.get("clear"):
            RECORDING.clear()
        return jsonify(**RECORDING.status())      # status carries `saved`, the path
    if action == "clear":
        RECORDING.clear()
    elif action in ("on", "off"):
        RECORDING.enabled = (action == "on")
    elif action in ("autosave_on", "autosave_off"):
        RECORDING.autosave = action.endswith("_on")
    elif action:
        return jsonify(error=f"unknown action {action!r}"), 400
    return jsonify(**RECORDING.status())


@app.route("/record/download")
def record_download_ep():
    """The buffer as a download. `fmt=zip` (default) bundles the audio with its
    cues, the timestamp map and a transcript; `fmt=mp3` is the bare audio for
    someone who only wants the sound.

    Built in memory: a service is tens of megabytes of already-compressed mp3,
    and this runs on the operator's own machine."""
    fmt = (request.args.get("fmt") or "zip").lower()
    if RECORDING.empty():
        return jsonify(error="nothing recorded yet"), 409
    name = RECORDING.name()
    if fmt == "mp3":
        body, mime, fn = RECORDING.mp3(), AUDIO_MIME, name + ".mp3"
    elif fmt == "srt":
        body, mime, fn = RECORDING.srt().encode("utf-8"), "text/plain; charset=utf-8", name + ".srt"
    elif fmt == "json":
        body, mime, fn = (RECORDING.segments_json().encode("utf-8"),
                          "application/json; charset=utf-8", name + ".json")
    else:
        body, mime, fn = RECORDING.zip_bytes(), "application/zip", name + ".zip"
    return Response(body, mimetype=mime, headers={
        "Content-Disposition": f'attachment; filename="{fn}"',
        "Content-Length": str(len(body)),
    })


# ---- resuming the service on a reopened page ---------------------------------
# A page reopened mid-service picks up the last session: its transcript rows
# come back and it goes on writing the same record rather than a second one.
# Only a session a page has LEFT is offered -- marked closed as its page's channel
# goes (aron/record.py), or by _page_gone -- so a second tab opened beside a live one
# never takes over its record. And only within RESUME_S of leaving: after a
# longer gap it is another service. "Start fresh" (POST action=forget) stops
# that session being offered again.
RESUME_S = 20 * 60


@app.route("/session/resume")
def session_resume_ep():
    """The last session record if a reopened page may resume it, else {}. Start fresh
    declines it (session.new on the channel, aron/record.py)."""
    sid = RECORD.last
    rec = RECORD.get(sid) if sid else None
    if not rec or not rec.get("closed") or rec.get("resume_declined") or not rec.get("rows"):
        return jsonify({})
    try:
        age_ms = time.time() * 1000 - float(rec["closed"])
    except (TypeError, ValueError):
        return jsonify({})
    return jsonify({**rec, "log_n": RECORD.log_n(sid)} if age_ms <= RESUME_S * 1000 else {})


@app.route("/session/download")
def session_download_ep():
    """One session record as session.html (default) or `fmt=json`."""
    sid = request.args.get("id") or RECORD.last or ""
    rec = _session_rec(sid) if sid else None
    if not rec:
        return jsonify(error="no such session"), 404
    fmt = (request.args.get("fmt") or "html").lower()
    files = _session_files(rec)
    if fmt == "json":
        body, mime, fn = files["session.json"], "application/json; charset=utf-8", sid + ".json"
    else:
        body, mime, fn = files["session.html"], "text/html; charset=utf-8", sid + ".html"
    return Response(body, mimetype=mime, headers={
        "Content-Disposition": f'attachment; filename="{fn}"',
        "Content-Length": str(len(body)),
    })


# ---- what the page is told (aron/status.py, aron/usage.py) -------------------
@app.route("/caps")
def caps_ep():
    """The operator needs controls and effective settings. Keep the full report for tools."""
    if not _is_local():          # a projector on another computer: its own settings only
        return jsonify(projector_screen=_window(), **{k: v for k, v in _caps().items() if k.startswith("projector_")})
    caps = _caps()
    if request.args.get("view") == "operator":
        keys = ("lite", "languages", "target_languages", "heard_languages", "ears", "stt", "stt_stream",
                "soniox_models", "soniox_model", "router", "router_model", "router_timeout_ms",
                "join_judge", "join_model", "model_slow", "model_pins", "tts",
                "tts_providers", "voice_delay_s", "voice_fit", "voiceprint", "audio_mime", "record",
                "record_on", "record_autosave", "projector_lines", "projector_wallpaper", "projector_strip",
                "lan", "port", "publish", "propresenter", "propresenter_follow_mic", "youtube", "youtube_lang")
        return jsonify(version=APP_VERSION, lan_url=_lan_url(), initial_settings=SETTINGS.snapshot(),
                       **{k: caps[k] for k in keys if k in caps})
    return jsonify(projector_screen=_window(), **caps, initial_settings=SETTINGS.snapshot(), available_models=SETTINGS.service.models)


def _lan_url():
    """Where another computer opens the first projector, with CT_LAN=1; else "". The others are at the ports after it."""
    if not CT_LAN:
        return ""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))                  # sends nothing: it only picks the way out
            return f"http://{s.getsockname()[0]}:{PORT}"
    except OSError:                                      # no network
        return ""


@app.route("/usage")
def usage_ep():
    """Credit meter: ElevenLabs remaining-credit snapshot + this-run tally of
    what we sent (cloud STT minutes, cloud TTS characters, Claude calls)."""
    return jsonify(elevenlabs=_el_subscription(), **_usage_now())


@app.route("/status")
def status_ep():
    """Full under-the-hood snapshot for the in-app diagnostics panel: which
    cloud engines are active, basic config, and per-key health."""
    return jsonify(
        stt=HAS_SONIOX_KEY,
        tts=TTS_CAPABLE,
        uptime_s=round(time.perf_counter() - _START),
        keys={
            "anthropic": _key_health("ANTHROPIC_API_KEY"),    # translation (required)
            "soniox": _key_health("SONIOX_API_KEY"),          # speech-to-text (required)
            "elevenlabs": _key_health("ELEVENLABS_API_KEY"),  # spoken output (optional)
        },
    )


@app.route("/netdiag")
def netdiag_ep():
    """On-demand transport probe -- the in-app version of scripts/net_diag.ps1.
    For each realtime host it times DNS, TCP connect (one round trip, so this IS
    the RTT) and the TLS handshake, so a slow service can be split into transport
    vs provider time. It opens its OWN throwaway sockets, only when the operator
    asks, and nothing here runs on the live caption path -- so it cannot slow it.
    Best run between services or during a lull, since it does touch the network."""
    return jsonify(_netdiag())


def _projector_ports(host):
    """A listener for each projector window but the first, as the table has them."""
    def say(port, trouble):
        _health_say(f"projector.{port}", trouble and (
            "warn", f"The projector at {port} cannot open: {trouble}",
            "Close the program that uses this port. Or add another projector in Settings › Projector, and take this one away."))

    windows = ports.Ports(PORT, lambda port: ports.Listener(make_server, host, port, app), say)
    follow = lambda v: windows.want(int(k) for k in v["projectors"] if k != "pp")          # noqa: E731
    follow(SETTINGS.values)
    SETTINGS.watchers.append(follow)
    return windows


def serve(open_browser=_open_windows):
    """Bind before handing off to the browser. No timer or speculative port probe."""
    host = "0.0.0.0" if CT_LAN else "127.0.0.1"
    with make_server(host, PORT, app, threaded=True) as server:
        _projector_ports(host)
        url = f"http://localhost:{server.server_port}"
        print(f"[app] ready in {time.perf_counter() - _START:.3f}s from server import -> {url}", flush=True)
        print("Close this window to stop the server.", flush=True)
        SOUND.start()                                    # its models are read while the browser opens
        if LITE:
            threading.Thread(target=_check_keys, daemon=True, name="keys").start()
        # A desktop browser command can block until the user closes that window.
        threading.Thread(target=open_browser, args=(url,), daemon=True, name="browser").start()
        server.log_startup()
        server.serve_forever()


if __name__ == "__main__":
    serve()
