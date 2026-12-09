"""The voices the page offers, and the speaker's own voice captured from a soundcheck
(Soniox and ElevenLabs).
"""
import io
import os
import time

import soundfile as sf

from synthesize import get_session as _get_http_session, SX_TTS_MODEL
from translate_claude import LANGUAGES, translate as claude_translate
from aron.config import HAS_EL_KEY


# Cache the ElevenLabs voice list (for the in-app voice dropdown).
_el_voices = {"at": 0.0, "data": None}
_EL_VOICES_TTL = 300.0


# Cache the Soniox voice list. Soniox returns its voices nested inside the
# model catalogue, so one call covers every model's roster.
_sx_voices = {"at": 0.0, "data": None}


# Soniox voice cloning. A cloned voice is created from one reference clip and
# then used exactly like a built-in one -- the voice id simply goes in the same
# `voice` field -- so nothing in the synthesis path needs to know the
# difference. Two hard limits shape the code below: the reference clip may be
# at most 2 minutes, and an ORGANISATION may hold only 20 cloned voices at once
# (not 20 per project), which is why deletion is offered in the UI rather than
# left to the console.
SX_VOICES_URL = "https://api.soniox.com/v1/voices"
SX_CLONE_MAX_SECONDS = 120        # Soniox rejects longer clips during processing
SX_CLONE_READY_TIMEOUT = 45.0     # measured ~2s; this is the give-up bound, not the norm


def _wav_seconds(raw):
    """Duration of a WAV payload, or None if it can't be read. Only used to
    reject an over-long reference clip before upload, so an unreadable header
    is not fatal here -- Soniox will reject a genuinely broken file anyway."""
    try:
        return sf.info(io.BytesIO(raw)).duration
    except Exception:
        return None


def _sx_clone_state(voice):
    """(status, error_message) of a cloned voice for the model we synthesize
    with. A voice reports per-model status because a model released after the
    voice was created starts out 'not_computed'; only the model we actually
    call matters here."""
    for m in voice.get("models") or []:
        if m.get("model") == SX_TTS_MODEL:
            return m.get("status"), m.get("error_message")
    return "not_computed", None


def _soniox_cloned_voices():
    """Voices cloned on this account. Deliberately uncached: the list changes
    when the operator captures or deletes one, and it is read only when the
    voice picker is refreshed."""
    key = os.environ.get("SONIOX_API_KEY")
    if not key:
        return [], "no Soniox key"
    try:
        r = _get_http_session().get(SX_VOICES_URL,
                                    headers={"Authorization": f"Bearer {key}"}, timeout=10)
        if r.status_code != 200:
            return [], f"HTTP {r.status_code}"
        out = []
        for v in (r.json().get("voices") or []):
            if not v.get("id"):
                continue
            status, err = _sx_clone_state(v)
            out.append({"name": v.get("name") or v["id"], "voice_id": v["id"],
                        "cloned": True, "status": status,
                        "description": err or "Captured voice"})
        out.sort(key=lambda x: (x["name"] or "").lower())
        return out, None
    except Exception as exc:
        return [], str(exc)[:60]


def _soniox_clone(name, audio, filename="reference.wav"):
    """Create a cloned voice from one reference clip and wait for it to become
    usable. Returns (voice_dict, error). Soniox prepares the voice
    asynchronously, so this polls rather than trusting the 201 -- synthesis with
    a voice that is still 'processing' would fail."""
    key = os.environ.get("SONIOX_API_KEY")
    if not key:
        return None, "no Soniox key"
    headers = {"Authorization": f"Bearer {key}"}
    try:
        r = _get_http_session().post(
            SX_VOICES_URL, headers=headers,
            files={"file": (filename, audio, "audio/wav")},
            data={"name": name}, timeout=60)
        if r.status_code >= 400:
            detail = r.text[:200]
            try:
                j = r.json()
                detail = j.get("error_message") or j.get("message") or detail
                # The org-wide cap is the one failure an operator can actually
                # act on, so say what to do about it instead of relaying jargon.
                if j.get("error_type") == "limit_exceeded" or r.status_code == 429:
                    detail = ("Soniox allows 20 captured voices per organisation. "
                              "Delete one you no longer need and try again.")
                elif r.status_code == 409:
                    detail = f"a captured voice named {name!r} already exists"
            except ValueError:
                pass
            return None, detail
        v = r.json()
        vid = v.get("id")
        if not vid:
            return None, "Soniox returned no voice id"
        # Poll until the voice is usable with the model we synthesize through.
        deadline = time.time() + SX_CLONE_READY_TIMEOUT
        status, err = _sx_clone_state(v)
        while status in ("processing", "not_computed") and time.time() < deadline:
            time.sleep(1.0)
            g = _get_http_session().get(f"{SX_VOICES_URL}/{vid}", headers=headers, timeout=15)
            if g.status_code != 200:
                break
            status, err = _sx_clone_state(g.json())
        if status != "ready":
            # A voice that never came good is dead weight against the 20-voice
            # cap, so don't leave it behind for the operator to find later.
            try:
                _get_http_session().delete(f"{SX_VOICES_URL}/{vid}", headers=headers, timeout=15)
            except Exception:
                pass
            return None, err or f"voice did not become ready ({status})"
        return {"voice_id": vid, "name": v.get("name") or name}, None
    except Exception as exc:
        return None, str(exc)[:120]


# ElevenLabs voice cloning, which exists alongside Soniox's for one reason:
# accent. A clone reproduces the speaker's accent along with their timbre, so a
# Romanian speaker cloned and then asked to speak English sounds like a
# Romanian speaking English -- faithful to the person, but not what a service
# translating INTO English wants. Soniox offers no lever for that; its clone is
# whatever it captured. ElevenLabs does: remixing takes a voice you own plus a
# description of what to change and returns previews of a new voice, and accent
# is explicitly one of the attributes it will change. So the flow is
# capture -> clone -> remix towards native pronunciation in the target
# language -> keep the remix and delete the raw clone, which would otherwise
# hold a voice slot for nothing.
EL_API = "https://api.elevenlabs.io/v1"
EL_CLONE_CAPABLE = HAS_EL_KEY
# How far the remix may travel from the reference audio. Both ends are failure
# modes -- too low and the accent survives, too high and it stops sounding like
# the speaker at all, which defeats the point of cloning them -- so this is
# offered as three named steps rather than a raw 0-1 slider.
EL_REMIX_STRENGTH = {"light": 0.35, "medium": 0.6, "strong": 0.85}
EL_REMIX_TIMEOUT = 180            # the remix generates and speaks a test script; it is not quick


def _el_key_headers():
    return {"xi-api-key": os.environ.get("ELEVENLABS_API_KEY", "")}


def _el_error(r):
    """The useful part of an ElevenLabs failure. It nests the real message in
    detail.message, and its two actionable failures -- the account's voice slots
    being full, and instant cloning not being on the plan -- are worth saying in
    the operator's terms rather than relaying the API's."""
    detail = r.text[:200]
    try:
        d = (r.json() or {}).get("detail")
    except ValueError:
        return detail
    if isinstance(d, str):
        return d
    if isinstance(d, dict):
        detail = d.get("message") or detail
        status = d.get("status") or ""
        if "voice_limit" in status:
            detail = ("this ElevenLabs account has no free voice slots. Delete a "
                      "captured voice you no longer need and try again.")
        elif "instant_voice_cloning" in status:
            detail = "this ElevenLabs plan does not include instant voice cloning"
    return detail


# The demo script the remix is conditioned on, and why we write it ourselves.
# The endpoint will generate one for you (auto_generate_text), but MEASURED
# against the live API it writes that script in ENGLISH even when the voice
# description asks for a native Spanish speaker -- it sprinkles in a "Amigos"
# and carries on in English. Demonstrating a "native Spanish voice" on English
# text is exactly the wrong conditioning: it teaches the remix to speak ENGLISH
# with a Spanish accent, which is the problem we are trying to remove. So the
# script is rendered into the target language first, through the translator the
# app already runs, and auto_generate_text is kept only as the fallback.
EL_REMIX_SEED = (
    "Good morning, and thank you all for coming. It is good to be together "
    "again, and to have a quiet hour in the middle of a noisy week. Before we "
    "begin, take a breath, settle in, and let the room go still. There is no "
    "hurry here. We have time enough for everything that matters.")
EL_REMIX_TEXT_MIN, EL_REMIX_TEXT_MAX = 100, 1000    # the endpoint's own bounds


def _el_remix_text(lang):
    """The seed paragraph in `lang`, or None to let ElevenLabs write its own.

    Never fatal: this runs at soundcheck, and a translator hiccup should cost
    the accent pass some quality, not the capture."""
    if lang == "en":
        return EL_REMIX_SEED
    try:
        out = (claude_translate(EL_REMIX_SEED, target_lang=lang) or "").strip()
    except Exception as exc:
        print(f"[clone] remix script stays English: {str(exc)[:90]}", flush=True)
        return None
    # A translation that came back empty, truncated or somehow enormous is worse
    # than no script at all -- the endpoint would reject it and lose the take.
    if EL_REMIX_TEXT_MIN <= len(out) <= EL_REMIX_TEXT_MAX:
        return out
    print(f"[clone] remix script stays English: translation was {len(out)} chars", flush=True)
    return None


def _el_remix_prompt(lang):
    """What to ask the remix model for. Names the target language twice on
    purpose -- once for the accent, once for the pronunciation -- and spells out
    what must NOT change, because a remix told only what to fix will happily
    drift the age, gender and pace of the voice along with the accent."""
    name = LANGUAGES.get(lang, lang)
    return (f"A native {name} speaker. Neutral, standard {name} accent with "
            f"native {name} pronunciation and no trace of a foreign accent. "
            f"Otherwise the same person: same timbre, same age, same gender, "
            f"same warmth, same unhurried pace.")


def _el_delete_voice(voice_id):
    """Best-effort delete. Used both for the operator's own delete and to clear
    up the intermediate clone after a remix, where a failure is not worth
    surfacing -- it costs a voice slot, not the take."""
    try:
        r = _get_http_session().delete(f"{EL_API}/voices/{voice_id}",
                                       headers=_el_key_headers(), timeout=15)
        # A voice that is already gone is the state the caller wanted, so it is
        # a success rather than an error. ElevenLabs reports that as a 400 with
        # status "voice_does_not_exist" -- NOT as a 404 -- so the status code
        # alone can't be trusted here (measured against the live API).
        if r.status_code in (200, 202, 204, 404):
            return True, None
        try:
            d = (r.json() or {}).get("detail") or {}
            if isinstance(d, dict) and (d.get("code") == "voice_not_found"
                                        or d.get("status") == "voice_does_not_exist"):
                return True, None
        except ValueError:
            pass
        return False, _el_error(r)
    except Exception as exc:
        return False, str(exc)[:120]


def _elevenlabs_clone(name, audio, accent_lang=None, strength="medium",
                      filename="reference.wav"):
    """Clone the captured voice and, when a target language is given, remix the
    speaker's own accent out of it. Returns (voice_dict, error).

    A failed accent pass is deliberately NOT an error: the plain clone is still
    a usable voice, and throwing away a take the speaker already stood there and
    recorded is the worse outcome. The dict carries a `warning` instead, so the
    UI can say the voice is the speaker's accent and all."""
    if not os.environ.get("ELEVENLABS_API_KEY"):
        return None, "no ElevenLabs key"
    headers = _el_key_headers()
    try:
        r = _get_http_session().post(
            f"{EL_API}/voices/add", headers=headers,
            files={"files": (filename, audio, "audio/wav")},
            # remove_background_noise: the reference is recorded in the room the
            # service happens in, so it carries that room. Cleaning it up gives
            # the clone the speaker rather than the building.
            data={"name": name, "remove_background_noise": "true"}, timeout=120)
        if r.status_code >= 400:
            return None, _el_error(r)
        base_id = (r.json() or {}).get("voice_id")
        if not base_id:
            return None, "ElevenLabs returned no voice id"
        if not accent_lang:
            return {"voice_id": base_id, "name": name}, None

        desc = _el_remix_prompt(accent_lang)
        script = _el_remix_text(accent_lang)
        body = {"voice_description": desc}
        if script:
            body["text"] = script
        else:
            body["auto_generate_text"] = True
        if strength in EL_REMIX_STRENGTH:
            body["prompt_strength"] = EL_REMIX_STRENGTH[strength]
        warning = None
        remixed = None
        try:
            g = _get_http_session().post(f"{EL_API}/text-to-voice/{base_id}/remix",
                                         headers=headers, json=body,
                                         timeout=EL_REMIX_TIMEOUT)
            if g.status_code >= 400:
                warning = _el_error(g)
            else:
                previews = (g.json() or {}).get("previews") or []
                gid = previews[0].get("generated_voice_id") if previews else None
                if not gid:
                    warning = "the accent pass returned no preview"
                else:
                    c = _get_http_session().post(
                        f"{EL_API}/text-to-voice", headers=headers,
                        json={"voice_name": name, "voice_description": desc,
                              "generated_voice_id": gid}, timeout=60)
                    if c.status_code >= 400:
                        warning = _el_error(c)
                    else:
                        remixed = (c.json() or {}).get("voice_id")
                        if not remixed:
                            warning = "the accent pass returned no voice id"
        except Exception as exc:
            warning = str(exc)[:120]
        if remixed:
            # The raw clone has served its purpose as the remix's reference and
            # would otherwise sit on a voice slot sounding wrong.
            _el_delete_voice(base_id)
            return {"voice_id": remixed, "name": name}, None
        return ({"voice_id": base_id, "name": name,
                 "warning": f"kept the speaker's own accent — {warning}"}, None)
    except Exception as exc:
        return None, str(exc)[:120]


def _soniox_voices():
    """Built-in Soniox voices for the configured model (cached 5 min). Unlike
    ElevenLabs these are shared names ("Adrian", "Maya"), not per-account ids,
    and they're scoped per model -- so filter to the model we actually call.

    A listing that fails is tried once more; still failing, the last good list stands (with no
    error) if there is one. Otherwise ([], error): the caller must not read an empty or partial
    list as "these voices are not there" (2026-12-08, Jo's laptop: the built-ins failed to list,
    only the captured voice showed, and Default left Adrian for the capture)."""
    key = os.environ.get("SONIOX_API_KEY")
    if not key:
        return [], "no Soniox key"
    now = time.time()
    if _sx_voices["data"] is not None and now - _sx_voices["at"] < _EL_VOICES_TTL:
        return _sx_voices["data"], None
    err = None
    for attempt in range(2):
        try:
            r = _get_http_session().get("https://api.soniox.com/v1/tts-models",
                                        headers={"Authorization": f"Bearer {key}"}, timeout=10)
            if r.status_code != 200:
                err = f"HTTP {r.status_code}"
                if r.status_code < 500 and r.status_code != 429:
                    break                                   # asking again will not help
                continue
            models = r.json().get("models") or []
            m = next((x for x in models if x.get("id") == SX_TTS_MODEL), None) \
                or (models[0] if models else None)
            if not m:
                err = "no models"
                break
            vs = [{"name": v.get("id"), "voice_id": v.get("id"),
                   "gender": v.get("gender"), "description": v.get("description")}
                  for v in (m.get("voices") or []) if v.get("id")]
            if not vs:
                err = f"no voices for {m.get('id')}"
                break
            vs.sort(key=lambda x: (x["name"] or "").lower())
            _sx_voices["data"] = vs
            _sx_voices["at"] = now
            return vs, None
        except Exception as exc:                        # noqa: BLE001 -- a timeout, a dropped connection
            err = str(exc)[:80] or type(exc).__name__
    print(f"[voices] Soniox's voices could not be listed: {err}"
          + (" (the last list stands)" if _sx_voices["data"] else ""), flush=True)
    if _sx_voices["data"]:
        return _sx_voices["data"], None
    return [], err


def _elevenlabs_voices():
    """This account's ElevenLabs voices for the picker (cached 5 min): (voices, error)."""
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        return [], "no ElevenLabs key"
    now = time.time()
    if _el_voices["data"] is not None and now - _el_voices["at"] < _EL_VOICES_TTL:
        return _el_voices["data"], None
    try:
        r = _get_http_session().get("https://api.elevenlabs.io/v2/voices?page_size=100",
                         headers={"xi-api-key": key}, timeout=10)
        if r.status_code != 200:
            return [], f"HTTP {r.status_code}"
        # "cloned" is an instant clone of a captured voice; "generated" is what a
        # remix of one becomes. Both are this account's own captures rather than
        # library voices, so both get the captured treatment in the picker.
        vs = [{"name": v.get("name"), "voice_id": v.get("voice_id"),
               **({"cloned": True, "description": "Captured voice"}
                  if v.get("category") in ("cloned", "generated") else {})}
              for v in (r.json().get("voices") or []) if v.get("voice_id")]
        # Captured voices first (if the operator captured one for this service,
        # it is the one they mean to use), then the go-to EN/RO voices pinned to
        # the top regardless of their ElevenLabs library name (the RO one is
        # labeled "Bogdan, voce radio/tv" but is actually Jora Slobod) so they
        # don't get lost among 30+ voices.
        _PINNED = ("auq43ws1oslv0tO4BDa7", "OlBp4oyr3FBAGEAtJOnU")  # Adam Stone, Jora/Bogdan
        vs.sort(key=lambda x: (not x.get("cloned"),
                                x["voice_id"] not in _PINNED,
                                _PINNED.index(x["voice_id"]) if x["voice_id"] in _PINNED else 0,
                                (x["name"] or "").lower()))
        _el_voices["data"] = vs
        _el_voices["at"] = now
        return vs, None
    except Exception as exc:
        return [], str(exc)[:60]


def _soniox_delete_voice(voice_id):
    """Delete a captured Soniox voice: (ok, error)."""
    key = os.environ.get("SONIOX_API_KEY")
    try:
        r = _get_http_session().delete(f"{SX_VOICES_URL}/{voice_id}",
                                       headers={"Authorization": f"Bearer {key}"}, timeout=15)
        # 404 means it's already gone, which is the state the caller wanted.
        if r.status_code in (200, 202, 204, 404):
            return True, None
        return False, f"HTTP {r.status_code}"
    except Exception as exc:
        return False, str(exc)[:120]
