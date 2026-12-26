"""What this run has used: the credit meter's tally, and ElevenLabs' credits left.
"""
import os
import threading
import time

import costs
from synthesize import get_session as _get_http_session


# Usage tracking for the credit meter (this server run). Cloud STT bills per
# minute, cloud TTS per character; we tally what we actually sent to ElevenLabs.
_usage = {"stt_secs": 0.0, "tts_chars": 0, "claude_calls": 0}
_usage_lock = threading.Lock()

# Cache the ElevenLabs subscription (remaining credits) so /usage polling does
# not hammer the API.
_el_sub = {"at": 0.0, "data": None}
_EL_SUB_TTL = 30.0


def _bump_usage(**deltas):
    with _usage_lock:
        for k, v in deltas.items():
            _usage[k] += v


def _el_subscription():
    """ElevenLabs character usage/limit for the billing period (cached). Reports
    the reason if it can't read (e.g. a key scoped to STT+TTS only lacks the
    'user read' permission the subscription endpoint needs)."""
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        return None
    now = time.time()
    if _el_sub["data"] is not None and now - _el_sub["at"] < _EL_SUB_TTL:
        return _el_sub["data"]
    try:
        r = _get_http_session().get("https://api.elevenlabs.io/v1/user/subscription",
                         headers={"xi-api-key": key}, timeout=10)
        if r.status_code == 200:
            j = r.json()
            _el_sub["data"] = {"used": j.get("character_count"),
                               "limit": j.get("character_limit")}
        elif r.status_code in (401, 403):
            _el_sub["data"] = {"error": "key lacks 'user read' scope"}
        else:
            _el_sub["data"] = {"error": f"HTTP {r.status_code}"}
        _el_sub["at"] = now
    except Exception as exc:
        _el_sub["data"] = {"error": str(exc)[:60]}
        _el_sub["at"] = now
    return _el_sub["data"]


def _usage_now():
    """This run's tally, its estimated cost and whose keys were called lately: no call goes out for it."""
    with _usage_lock:
        u = dict(_usage)
    return {"session": {"stt_min": round(u["stt_secs"] / 60.0, 1),
                        "tts_chars": u["tts_chars"],
                        "claude_calls": u["claude_calls"]},
            "cost": costs.snapshot(), "used": costs.used()}
