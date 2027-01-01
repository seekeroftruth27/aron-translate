"""What the page is told the server offers (/caps), the keys' health, and the .env's part
of the pipeline's settings.
"""
import os
import time

import early_note
import ears as extra_ears
import join_judge
import languages
import router_gate
import voice_director
import voice_shorten
from synthesize import AUDIO_MIME, SX_TTS_MODEL
from translate_claude import ascii_key_problem, LANGUAGES, TARGET_LANGUAGES
from translate_xai import cached_models as xai_cached_models
from aron.config import _env_on, CT_LAN, HAS_EL_KEY, HAS_GEMINI_KEY, HAS_OPENAI_KEY, HAS_SONIOX_KEY, HAS_XAI_KEY, LITE
from aron import speaker
from aron.session import RECORDING
from aron.outputs.web import PUBLISH_CAPABLE
from aron.outputs.youtube import CT_YOUTUBE_LANG, YOUTUBE_CAPABLE
from aron.outputs.propresenter import (CT_PROPRESENTER_FOLLOW_MIC, CT_PROPRESENTER_LOOK,
                                       CT_PROPRESENTER_QUIET_S, PROJECT_CAPABLE)
from aron.outputs.wall import (CT_PROJECTOR_BG, CT_PROJECTOR_BOTTOM_PX, CT_PROJECTOR_FONT_PX, CT_PROJECTOR_H,
                               CT_PROJECTOR_HIGHLIGHT, CT_PROJECTOR_LATEST_ONLY, CT_PROJECTOR_LEFT_PX,
                               CT_PROJECTOR_LINES, CT_PROJECTOR_MAX_H_PX, CT_PROJECTOR_RIGHT_PX, CT_PROJECTOR_W,
                               PICTURE, STRIP)
from aron.tts import (DEFAULT_TTS_PROVIDER, EL_EXPRESSION, EL_STABILITY, EL_STREAM, EL_VOICE_MODE,
                      SX_TIGHTEN, SX_TTS_CAPABLE, SX_VOICE_MODE, TTS_CAPABLE, TTS_PROVIDERS, VOICE_DELAY_S,
                      VOICE_STYLE_S)
from aron.hearing import EAR_WAIT_MS, EARS_ENABLED, SONIOX_RT_CHOICES, SONIOX_RT_MODEL
from aron.translate import (_mt_p50, _pin_status, JOIN_JUDGE, MT_LATENCY, MT_SLOW, QUOTE_JUDGE, ROUTER_PRONOUN,
                            ROUTER_TH, ROUTER_TIMEOUT_MS, ROUTER_UNSURE)
from aron.voices import EL_CLONE_CAPABLE, SX_CLONE_MAX_SECONDS


# The tongues gate (aron/pipeline/gate.py): a unit Soniox tags as a language
# nobody in the room speaks is held off the wall. drop (default) | watch (log only) | off.
TONGUE_GATE = (os.environ.get("CT_TONGUE_GATE", "drop").strip().lower() or "drop")
if TONGUE_GATE not in ("drop", "watch", "off"):
    TONGUE_GATE = "drop"
# The translator that also hears each caption's audio (gemini-3.6-flash + audio)
# left the Model menu 2026-10-29; CT_GEMINI_AUDIO=1 offers it again.
GEMINI_AUDIO = _env_on("CT_GEMINI_AUDIO", "0")
# Who writes a line that the Model is late with, or fails (aron/service.py BACKUPS): a model of the menu, or off.
BACKUP_MODEL = (os.environ.get("CT_BACKUP_MODEL") or "").strip().lower()
# A sentence that goes on for long begins to show before it has ended (aron/pipeline/early.py), with the Models that
# can go on with a caption that is up already.
EARLY_MODELS = early_note.MODELS if _env_on("CT_EARLY_START", "1") else ()


def _caps(saved_model=None):
    return dict(
        lite=LITE,                                     # Áron Lite's page, and its few settings (CT_LITE)
        projector_window=LITE,                         # Áron Lite's own window: a double click fills the screen
        projector_socket=True,                         # projectors read the wall from /ws (polling where it cannot open)
        languages=LANGUAGES,                           # {code: display name}, includes "auto"
        target_languages=list(TARGET_LANGUAGES.keys()), # valid targets (excludes "auto")
        heard_languages=list(languages.HEARD),         # Soniox hears + translates these; pairs use only these
        model_languages=languages.model_languages(),   # {model: [codes]} each Model may caption (measured)
        voice_languages=languages.voice_languages(),   # {soniox: [...], elevenlabs: {model: [...]}}
        tts=TTS_CAPABLE,
        router=HAS_OPENAI_KEY,                         # the Router needs OpenAI's Decisions API
        router_timeout_ms=ROUTER_TIMEOUT_MS,
        router_th=ROUTER_TH,                           # named in the session record
        router_unsure=ROUTER_UNSURE,
        router_pronoun=ROUTER_PRONOUN,                 # named in the session record
        quote_judge=QUOTE_JUDGE if HAS_OPENAI_KEY else "off",   # on | log | off (CT_QUOTE_JUDGE)
        join_judge=JOIN_JUDGE if HAS_OPENAI_KEY else "off",     # on | off (CT_JOIN_JUDGE)
        mark_models=join_judge.MODELS,                 # the Models that set the mark before a line themselves
        early_models=EARLY_MODELS,                     # those a long caption begins early with (CT_EARLY_START)
        backup_model=BACKUP_MODEL,                     # "": the service's own choice (CT_BACKUP_MODEL)
        router_model=router_gate.MODEL,                # named in the session record
        soniox_model=SONIOX_RT_MODEL,                  # the Recognizer menu's default
        soniox_models=SONIOX_RT_CHOICES,               # ... and its choices
        ear_wait_ms=EAR_WAIT_MS,
        tongue_gate=TONGUE_GATE,                       # drop | watch | off (CT_TONGUE_GATE)
        tts_providers=[{"id": p, "name": n} for p, n in TTS_PROVIDERS],
        tts_provider=DEFAULT_TTS_PROVIDER,
        # Container the audio_chunk / Replay bytes arrive in, so the browser
        # picks its MediaSource type and data: URLs from the server rather than
        # hardcoding a format the server might change under it.
        audio_mime=AUDIO_MIME,
        sx_tts_model=SX_TTS_MODEL,
        # the voice settings set in .env, named in the session record
        el_stream=EL_STREAM, el_expression=EL_EXPRESSION,
        el_stability=EL_STABILITY, sx_tighten=SX_TIGHTEN,
        el_voice_mode=EL_VOICE_MODE,                   # clauses | stream | clips
        sx_voice_mode=SX_VOICE_MODE,                   # clauses | clips
        voice_delay_s=VOICE_DELAY_S,                   # clauses: the page plays each clip this far behind him
        voice_style_s=VOICE_STYLE_S,                   # ...and this much more with Expression tags on
        voice_director=voice_director.backend() or "off",   # claude | luna | off: who picks the tags
        # Settings › Voice › When behind: who can say a clip shorter (claude | openai | None) and whether
        # Luna can say what matters least (an OpenAI key); off altogether with CT_VOICE_SHORTEN=off
        voice_fit={"shorten": voice_shorten.backend(), "luna": voice_shorten.can_leave_out()},
        # Settings › Voice › Voiceprint match: is its model here; and the rule's numbers, for the
        # session record (aron/speaker.py)
        voiceprint=os.path.isfile(speaker.MODEL_PATH),
        voiceprint_rule={"on": speaker.ON, "off": speaker.OFF, "gate": speaker.GATE, "speech_s": speaker.N * 4},
        # Soundcheck voice capture: which backends can clone, and which of them
        # can additionally remix the speaker's accent towards the target
        # language (ElevenLabs can, Soniox can't -- see _elevenlabs_clone).
        voice_clone=bool(SX_TTS_CAPABLE or EL_CLONE_CAPABLE),
        voice_clone_providers=(["soniox"] if SX_TTS_CAPABLE else [])
                            + (["elevenlabs"] if EL_CLONE_CAPABLE else []),
        voice_clone_accent=(["elevenlabs"] if EL_CLONE_CAPABLE else []),
        voice_clone_max_s=SX_CLONE_MAX_SECONDS,
        stt=HAS_SONIOX_KEY,
        stt_stream=HAS_SONIOX_KEY,   # Soniox realtime streaming (/stt-stream) available
        anthropic=bool(os.environ.get("ANTHROPIC_API_KEY")),   # Claude translator options available
        openai=HAS_OPENAI_KEY,       # OpenAI translator option (gpt-6-luna) available
        xai=HAS_XAI_KEY,             # xAI Grok translator option available
        gemini=HAS_GEMINI_KEY,       # Google Gemini translator options available
        gemini_audio=GEMINI_AUDIO,   # offer gemini-3.6-flash + audio in the Model menu (CT_GEMINI_AUDIO)
        ears=([{"name": n, "label": l} for n, l in extra_ears.available()]   # extra ears beside Soniox
              if EARS_ENABLED else []),                                      # (off unless CT_EARS=1)
        publish=PUBLISH_CAPABLE,     # the website's relay configured
        lan=CT_LAN,                  # other computers may open the projectors
        port=int(os.environ.get("CT_PORT") or 5000),   # Áron's own, and the first projector's
        youtube=YOUTUBE_CAPABLE,     # live captions posted to YouTube (CT_YOUTUBE_CAPTION_URL)
        youtube_lang=CT_YOUTUBE_LANG,  # ...in this language, which the replay .srt also keeps
        propresenter=PROJECT_CAPABLE, # ProPresenter's Message configured
        propresenter_follow_mic=PROJECT_CAPABLE and CT_PROPRESENTER_FOLLOW_MIC, # the Message is shown/cleared with the Mic, no text
        propresenter_look=PROJECT_CAPABLE and CT_PROPRESENTER_FOLLOW_MIC and bool(CT_PROPRESENTER_LOOK), # ...only on that Look
        propresenter_quiet_s=CT_PROPRESENTER_QUIET_S, # ...and cleared after this many seconds of silence (0 = never)
        projector_w=CT_PROJECTOR_W,  # networked #projector fixed size (px, 0 = fill the window)
        projector_h=CT_PROJECTOR_H,
        projector_bg=CT_PROJECTOR_BG,        # its background (CSS colour, or "transparent")
        projector_font=CT_PROJECTOR_FONT_PX, # caption text size in px (0 = scale with window)
        projector_bottom=CT_PROJECTOR_BOTTOM_PX,  # lift the strip up from the bottom edge (px)
        projector_max_h=CT_PROJECTOR_MAX_H_PX,    # cap the strip height so it stays in a band (px)
        projector_left=CT_PROJECTOR_LEFT_PX,      # left margin (px, 0 = default 6vw)
        projector_right=CT_PROJECTOR_RIGHT_PX,    # right margin (px, 0 = default 6vw)
        projector_latest_only=CT_PROJECTOR_LATEST_ONLY,  # show only the current message, not a history
        projector_lines=CT_PROJECTOR_LINES,       # lines a single long message may fill
        projector_highlight=CT_PROJECTOR_HIGHLIGHT,  # how many recent sentences stay bright
        projector_wallpaper=PICTURE,              # .env's picture: its id, or ""
        projector_strip=STRIP,                    # .env's dark strip
        # Session recording: the spoken clips are piling up server-side and can
        # be saved off (/record, /record/download). `record_autosave` is the
        # startup default -- the browser may flip it live for the run.
        record=True,
        record_on=RECORDING.enabled,
        record_autosave=RECORDING.autosave,
        record_dir=RECORDING.save_dir(),
        # Live xAI catalogue so the picker follows xAI's month-to-month
        # turnover instead of rotting. Served from the background-refreshed
        # cache (see translate_xai.list_models) -- this endpoint gates the whole
        # UI, so it must never block on an upstream call.
        xai_models=xai_cached_models(saved_model) if HAS_XAI_KEY else [],
        # Model health, both halves of it: identity drift found at startup, and
        # any model whose live median has run away from its pinned baseline.
        # Advisory -- the UI shows it, nothing acts on it.
        model_pins=[r for r in _pin_status() if r["status"] in ("missing", "drifted")],
        model_slow=[{"model": m, "p50": p50, "baseline": base}
                    for m, (p50, base) in sorted(MT_SLOW.items())],
        # Observed medians for every model used this run, pinned or not -- what
        # you read after a service to decide what latency_p50_s should be.
        model_p50={m: _mt_p50(m) for m in sorted(MT_LATENCY)},
    )


def _key_health(name):
    """Per-key status for the diagnostics panel: is it set, and if so is it
    usable (plain ASCII -- see ascii_key_problem). Lets the UI show a clear
    good / missing / invalid indicator instead of the operator guessing why a
    stage isn't working."""
    val = os.environ.get(name)
    problem = ascii_key_problem(name, val)
    return {
        "present": bool(val),
        "ok": bool(val) and not problem,
        "problem": problem,   # human-readable reason when set-but-invalid, else null
    }


def _pipeline_env():
    """The .env's part of the pipeline's settings (aron/pipeline/model.py), as /caps tells the page."""
    return {"tongue_gate": TONGUE_GATE, "quote_judge": QUOTE_JUDGE if HAS_OPENAI_KEY else "off",
            "join_judge": JOIN_JUDGE if HAS_OPENAI_KEY else "off", "mark_models": list(join_judge.MODELS),
            "early_models": list(EARLY_MODELS),
            "router_timeout_ms": ROUTER_TIMEOUT_MS, "router_unsure": ROUTER_UNSURE, "ear_wait_ms": EAR_WAIT_MS,
            "ear_labels": dict(extra_ears.available()) if EARS_ENABLED else {}, "names": LANGUAGES,
            "heard": sorted(languages.HEARD)}


def _netdiag():
    """For /netdiag: each realtime host's DNS, TCP connect and TLS handshake times. Áron Lite's are those it
    uses: OpenAI's model translates, and Anthropic's only makes the voice's long lines shorter."""
    import socket, ssl, concurrent.futures as _cf
    SAMPLES = 3
    hosts = []
    if HAS_SONIOX_KEY:
        hosts.append(("Soniox STT", "stt-rt.soniox.com"))
        hosts.append(("Soniox TTS", "tts-rt.soniox.com"))
    if not LITE or os.environ.get("ANTHROPIC_API_KEY"):
        hosts.append(("Anthropic", "api.anthropic.com"))
    if HAS_OPENAI_KEY:
        hosts.append(("OpenAI", "api.openai.com"))
    if HAS_XAI_KEY and not LITE:
        hosts.append(("xAI", "api.x.ai"))
    if HAS_GEMINI_KEY and not LITE:
        hosts.append(("Google Gemini", "generativelanguage.googleapis.com"))
    if HAS_EL_KEY:
        hosts.append(("ElevenLabs", "api.elevenlabs.io"))
    ctx = ssl.create_default_context()

    def probe(host, port=443):
        t = time.perf_counter()
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except Exception as e:
            return {"error": "DNS", "detail": str(e)[:80]}
        dns_ms = (time.perf_counter() - t) * 1000.0
        fam = infos[0][0]; addr = infos[0][4]
        tcps, tlss, loss = [], [], 0
        for _ in range(SAMPLES):
            s = socket.socket(fam, socket.SOCK_STREAM)
            s.settimeout(5.0)
            try:
                t = time.perf_counter(); s.connect(addr); tcps.append((time.perf_counter() - t) * 1000.0)
                t = time.perf_counter()
                ss = ctx.wrap_socket(s, server_hostname=host); ss.close()
                tlss.append((time.perf_counter() - t) * 1000.0)
            except Exception:
                loss += 1
                try: s.close()
                except Exception: pass
        def stat(xs):
            return None if not xs else {"min": round(min(xs), 1),
                                        "avg": round(sum(xs) / len(xs), 1),
                                        "jit": round(max(xs) - min(xs), 1)}
        return {"dns": round(dns_ms, 1), "tcp": stat(tcps), "tls": stat(tlss),
                "loss": loss, "samples": SAMPLES}

    results = []
    with _cf.ThreadPoolExecutor(max_workers=max(1, len(hosts))) as ex:
        futs = [(label, h, ex.submit(probe, h)) for (label, h) in hosts]
        for label, h, f in futs:
            try:
                r = f.result(timeout=25)
            except Exception as e:
                r = {"error": "probe", "detail": str(e)[:80]}
            results.append({"label": label, "host": h, **r})
    return {"hosts": results, "at": int(time.time())}
