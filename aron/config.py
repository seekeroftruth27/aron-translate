"""What the server is set up with: its folder and version, which providers have a key, who
may ask for what, and how a setting is read from the environment.
"""
import os
import sys

from aron import guard
HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
# Where a file the .env names is looked for: beside the program, then where it was started, as
# launcher.py looks for the .env itself.
ENV_FOLDERS = (os.path.dirname(os.path.abspath(sys.executable)) if getattr(sys, "frozen", False)
               else os.path.dirname(HERE), os.getcwd())

HAS_SONIOX_KEY = bool(os.environ.get("SONIOX_API_KEY"))
HAS_EL_KEY = bool(os.environ.get("ELEVENLABS_API_KEY"))   # TTS only
# Alternative translator backend: OpenAI (gpt-6-luna), same interface and
# same prompt/hardening (translate_openai reuses translate_claude's). Routed
# purely by model name; needs OPENAI_API_KEY or the UI hides the options.
HAS_OPENAI_KEY = bool(os.environ.get("OPENAI_API_KEY"))
# Third translator backend: xAI Grok (grok-4.20-non-reasoning by default;
# the picker is built from the live catalogue -- see translate_xai), same
# interface and same prompt/hardening (translate_xai reuses translate_claude's).
# Routed purely by model name; needs XAI_API_KEY or the UI hides the option.
HAS_XAI_KEY = bool(os.environ.get("XAI_API_KEY"))
# Fourth translator backend: Google Gemini (gemini-3.5-flash-lite by default),
# same interface and same prompt/hardening (translate_gemini reuses
# translate_claude's). Routed purely by model name; needs GEMINI_API_KEY or the
# UI hides the options. Unlike the others its models REASON BY DEFAULT and are
# pinned non-reasoning per request -- see translate_gemini.THINKING_LEVEL.
HAS_GEMINI_KEY = bool(os.environ.get("GEMINI_API_KEY"))


def _pp_int_env(name, default, lo, hi):
    """A bounded integer from the environment (silently clamped, default on junk)."""
    try:
        v = int(float(os.environ.get(name) or default))
    except (TypeError, ValueError):
        v = default
    return max(lo, min(hi, v))


def _read_version():
    """App version from version.txt, wherever it lives -- the repo root when run
    from source, or the PyInstaller bundle root when frozen. "unknown" if missing
    (e.g. an older build where version.txt was not bundled)."""
    candidates = []
    _mei = getattr(sys, "_MEIPASS", None)
    if _mei:
        candidates.append(os.path.join(_mei, "version.txt"))
    candidates.append(os.path.join(os.path.dirname(HERE), "version.txt"))  # repo root
    candidates.append(os.path.join(HERE, "version.txt"))
    for _p in candidates:
        try:
            with open(_p, encoding="utf-8") as _f:
                _v = _f.read().strip()
            if _v:
                return _v
        except OSError:
            continue
    return "unknown"


APP_VERSION = _read_version()


def _env_on(name, default):
    return (os.environ.get(name) or default).strip().lower() not in ("0", "false", "no", "off")


# CT_LITE=1 is Áron Lite (aron/lite.py): one page with a few settings, over the same engine. Without it
# Áron opens as the full version, with its Settings (aron/first_run.py reads the same).
LITE = _env_on("CT_LITE", "0")

# ---- who may ask for what (aron/guard.py) --------------------------------------
# Runs before everything else, the audio socket's handshake included. Only this
# computer, unless CT_LAN=1 opens the projector's page and feed to others.
# CT_ALLOWED_HOSTS: extra names this server is reached by, comma-separated.
CT_LAN = (os.environ.get("CT_LAN") or "").strip().lower() in ("1", "true", "yes", "on")
GUARD = guard.Guard(lan=CT_LAN, names=(os.environ.get("CT_ALLOWED_HOSTS") or "").split(","))
