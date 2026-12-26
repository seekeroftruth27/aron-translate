"""A caption into speech: the voices on offer and their settings, the clause buffer
(scripts/voice_clauses.py), the continuous voice (scripts/voice_stream.py) and the running context
of the ElevenLabs voice. The channel's voice (aron/voice.py) asks it for each caption's audio.
"""
import base64
import concurrent.futures as cf
import itertools
import json
import os
import re
import threading
import time

import costs
import languages
import voice_clauses
import voice_director
import voice_shorten
import voice_stream
from synthesize import (el_takes_context, el_takes_tags, EL_TTS_MODEL, EL_VOICE, prewarm as tts_prewarm,
                        SX_TTS_MODEL, SX_VOICE, synthesize_stream, TTS_PROVIDER)
from translate_claude import DEFAULT_TARGET_LANG, TARGET_LANGUAGES
from aron.config import _env_on, HAS_EL_KEY, HAS_SONIOX_KEY, LITE
from aron.session import RECORDING
from aron.usage import _bump_usage
from aron.voice_pick import not_found as voice_not_found, VoicePick
from aron.voices import _elevenlabs_voices, _soniox_cloned_voices, _soniox_voices


# TTS: either backend can speak any target language. ElevenLabs needs its own
# key plus a voice id; Soniox rides on the SONIOX_API_KEY already required for
# STT and ships built-in voices, so having STT configured is enough for it.
# Whichever are available are offered to the operator; a missing voice leaves
# only ElevenLabs off. Captions always work regardless.
EL_TTS_CAPABLE = bool(HAS_EL_KEY and os.environ.get("CT_EL_VOICE"))
SX_TTS_CAPABLE = HAS_SONIOX_KEY
TTS_PROVIDERS = ([("elevenlabs", "ElevenLabs")] if EL_TTS_CAPABLE else []) \
              + ([("soniox", "Soniox")] if SX_TTS_CAPABLE else [])
TTS_CAPABLE = bool(TTS_PROVIDERS)
# Fall back to whatever is actually configured rather than honouring a
# CT_TTS_PROVIDER pointing at a backend with no key behind it.
DEFAULT_TTS_PROVIDER = (TTS_PROVIDER
                        if any(p == TTS_PROVIDER for p, _ in TTS_PROVIDERS)
                        else (TTS_PROVIDERS[0][0] if TTS_PROVIDERS else "elevenlabs"))
# Voice settings the page no longer shows (2026-10-28): set once here.
# Voice mode (CT_EL_VOICE_MODE), for ElevenLabs v4 / v4 Turbo:
#   clauses (default, 2026-11-18) the voice is cut for speaking, not reading:
#           clips end at full stops, and at a comma only once the clip is due
#           with no full stop in sight; each clip is stitched to the ones before it
#           (VoiceContext) and a sentence's first clip carries its delivery tag
#           (voice_director); the page plays each clip a steady
#           CT_VOICE_DELAY_S behind the preacher (scripts/voice_clauses.py)
#   stream  one continuous socket for the service (scripts/voice_stream.py)
#   clips   one request per caption sentence
# CT_EL_STREAM=0, from before the modes, still means clips.
# Expression: the translator may lead a spoken line with a delivery tag such as
# [gently] (clips and stream only; clauses take theirs from voice_director).
# Tighten pauses: Soniox shortens the pauses between words (~10% shorter audio).
# Stability: ElevenLabs voice stability, 0.65 since 2026-11-18 (the voice lab's
# pick: steadier than Brian's own 0.5, expression "not too heavy"); not used by
# the stream.
EL_VOICE_MODE = (os.environ.get("CT_EL_VOICE_MODE") or "").strip().lower()
if EL_VOICE_MODE not in ("clauses", "stream", "clips"):
    EL_VOICE_MODE = "clips" if not _env_on("CT_EL_STREAM", "1") else "clauses"
# The Soniox voice reads clauses too (CT_SX_VOICE_MODE: clauses, the default, or
# clips): the same cut rule, the same delay behind him and the same tags, but no
# stitching -- Soniox takes no context, so each clip starts fresh.
SX_VOICE_MODE = (os.environ.get("CT_SX_VOICE_MODE") or "clauses").strip().lower()
if SX_VOICE_MODE not in ("clauses", "clips"):
    SX_VOICE_MODE = "clauses"
EL_STREAM = EL_VOICE_MODE == "stream"
EL_EXPRESSION = _env_on("CT_EL_EXPRESSION", "0")
SX_TIGHTEN = _env_on("CT_SX_TIGHTEN", "1")
try:
    EL_STABILITY = min(1.0, max(0.0, float(os.environ.get("CT_EL_STABILITY") or 0.65)))
except ValueError:
    EL_STABILITY = 0.65
# How far behind him the voice speaks. Áron Lite holds every sentence to it (Steady delay): most start 10 to
# 12 s after his first word (2026-12-24).
_DELAY = 10.0 if LITE else 12.0
try:
    VOICE_DELAY_S = min(20.0, max(0.0, float(os.environ.get("CT_VOICE_DELAY_S") or _DELAY)))
except ValueError:
    VOICE_DELAY_S = _DELAY
# With Expression tags on, the voice may sit this much further behind him, so each
# clip has time to be styled before its moment (Haiku: 1.8-2.5 s a clip). 0 since
# the delay went to 12 s (2026-11-20): a clip waits that long for its moment anyway.
try:
    VOICE_STYLE_S = min(10.0, max(0.0, float(os.environ.get("CT_VOICE_STYLE_S") or 0.0)))
except ValueError:
    VOICE_STYLE_S = 0.0

# The server runs threaded so a slow cloud call never blocks another. The
# cloud wait in translate_lines holds nothing at all.
#
# TTS used to share ONE mutex, which bought no ordering -- clips are already
# kept in order by each call's own FIFO in translate_lines -- and cost real latency:
# the first sentence of segment N+1 queued behind the last sentence of segment
# N, and a Replay tap could stall the live voice entirely. What's actually
# worth bounding is how many clips we have in flight at a cloud provider at
# once, so this is a semaphore, not a lock.
# .env.example ships the key blank, so "" and other junk must fall back rather
# than crash the server on boot.
try:
    TTS_MAX_INFLIGHT = max(1, int(os.environ.get("CT_TTS_MAX_INFLIGHT") or 3))
except ValueError:
    TTS_MAX_INFLIGHT = 3
TTS_SEM = threading.BoundedSemaphore(TTS_MAX_INFLIGHT)


class VoiceContext:
    """The running context of the ElevenLabs voice: what it said last, so each
    clip continues the one before it instead of starting cold.

    Captions are packets cut mid-sentence and every sentence of one is its own
    request, so without this each clip is read as a fresh opening: its own pitch
    reset, its own falling end. ElevenLabs takes the context two ways, and every
    clip sends both: `previous_text` (the words said just before) and
    `previous_request_ids` (up to three earlier generations, so it can match the
    actual audio, not only the words). An id is known only once its clip has
    finished, and clips of consecutive packets overlap (TTS_SEM), so ids are
    cited only while every clip since them is finished: never one that skips
    the line said in between.

    One thread per (voice, model, language): a voice or language switch starts
    a new one, as does a pause of CONTEXT_IDLE_S (a new service, or the voice
    was off). Replay (/speak) uses none -- it repeats a line out of order."""
    KEEP = 3                  # clips remembered (the API takes up to 3 ids)
    TEXT_MAX = 600            # chars of previous_text
    CONTEXT_IDLE_S = 300

    def __init__(self):
        self._lock = threading.Lock()
        self._key = None
        self._said = []       # [{"text", "id" (None until done), "at"}], oldest first

    def begin(self, key, text):
        """Context for the clip about to speak `text`, plus its handle for done()."""
        now = time.monotonic()
        with self._lock:
            if key != self._key or (self._said and now - self._said[-1]["at"] > self.CONTEXT_IDLE_S):
                self._key, self._said = key, []
            prev = " ".join(e["text"] for e in self._said)[-self.TEXT_MAX:].strip()
            ids = []
            for e in reversed(self._said):
                if not e["id"]:
                    break
                ids.insert(0, e["id"])
            entry = {"text": text, "id": None, "at": now}
            self._said = (self._said + [entry])[-self.KEEP:]
        ctx = {}
        if prev:
            ctx["previous_text"] = prev
        if ids:
            ctx["previous_request_ids"] = ids[-self.KEEP:]
        return ctx, entry

    def done(self, entry, request_id):
        with self._lock:
            entry["id"] = request_id
            entry["at"] = time.monotonic()

    def failed(self, entry):
        """The clip was never spoken: it is not context for the next one."""
        with self._lock:
            if entry in self._said:
                self._said.remove(entry)


# _get_http_session is synthesize.get_session, imported above: ONE pool for the
# whole process rather than a second one alongside the TTS session. Both talk to
# api.elevenlabs.io, so sharing means the subscription/voices polling below
# doubles as a keep-alive heartbeat for the very connection the next clip
# synthesizes over, instead of warming a pool TTS never touches.


def _el_voice_settings(data):
    """ElevenLabs voice_settings from the request's `vs` block (style / speed)
    for live expressivity tuning; stability is CT_EL_STABILITY. None if
    absent/invalid (EL defaults)."""
    vs = data.get("vs")
    if not isinstance(vs, dict):
        return None
    def _f(k, default, lo, hi):
        try:
            return min(max(float(vs.get(k, default)), lo), hi)
        except (TypeError, ValueError):
            return default
    return {
        "stability": EL_STABILITY,
        "similarity_boost": 0.75,
        "style": _f("style", 0.0, 0.0, 1.0),
        "use_speaker_boost": True,
        "speed": _f("speed", 1.0, 0.7, 1.2),
    }


def _sx_voice_settings(data):
    """Soniox knobs from the request's `sx` block. Deliberately NOT the same
    shape as _el_voice_settings: Soniox has no stability/style equivalent, and
    its speed is a top-level field rather than part of a voice_settings dict."""
    sx = data.get("sx")
    if not isinstance(sx, dict):
        return None
    try:
        speed = min(max(float(sx.get("speed", 1.0)), 0.7), 1.3)
    except (TypeError, ValueError):
        speed = 1.0
    return {"speed": speed, "reduce_silence": SX_TIGHTEN}


_prewarm_at = 0.0
_PREWARM_TTL = 60.0


def _prewarm_tts():
    """Open a pooled connection to each configured TTS host (see
    synthesize.prewarm). Throttled: a flaky Soniox socket reconnects up to three
    times with backoff, and each of those re-enters /stream -- one handshake per
    minute is all this is worth."""
    global _prewarm_at
    now = time.time()
    if now - _prewarm_at < _PREWARM_TTL:
        return
    _prewarm_at = now
    for provider, _ in TTS_PROVIDERS:
        warmed = tts_prewarm(provider)
        if warmed:
            print(f"[tts ] prewarmed {', '.join(warmed)}", flush=True)
        missing = VOICE_PICK.env_missing(provider)        # left out now, not at the first caption
        if missing:
            VOICE_PICK.gone(provider, missing)
            d = VOICE_PICK.default(provider)
            print(f"[tts ] the voice .env names ({missing}) is not on the {provider} account:"
                  f" Default is {d or 'no voice'}", flush=True)
            if d and on_swap is not None:
                on_swap(provider, missing, d["voice_id"])


def _tts_provider(data):
    """Which backend this request wants, ignoring anything not configured."""
    p = (data.get("tts_provider") or "").strip().lower()
    return p if any(p == name for name, _ in TTS_PROVIDERS) else DEFAULT_TTS_PROVIDER


# The voice a caption is spoken in (aron/voice_pick.py): the one picked, else Default -- the
# voice used last, else .env's, else the account's first. One the provider says is not there
# is left out and the caption goes to the next. on_swap(provider, gone, used) tells the
# operator (aron/channel.py sets it).
_sx_all = {"at": 0.0, "data": None}


def _soniox_all():
    """Soniox's voices with the account's ready captures (cached 5 min, as the built-ins are; a list
    that failed for 20 s, and its error said, so Default never takes it as the whole account)."""
    data = _sx_all["data"]
    if data is None or time.time() - _sx_all["at"] > (300 if data[1] is None else 20):
        vs, err = _soniox_voices()
        cloned, cerr = _soniox_cloned_voices()
        _sx_all.update(at=time.time(), data=([v for v in cloned if v.get("status") == "ready"] + list(vs), err or cerr))
    return _sx_all["data"]


VOICE_PICK = VoicePick({"elevenlabs": _elevenlabs_voices, "soniox": _soniox_all},
                       os.path.join(RECORDING.save_dir(), "voices-used.json"),
                       {"elevenlabs": EL_VOICE, "soniox": SX_VOICE})
on_swap = None


def _picked(opts):
    """opts with the voice its provider will speak in, picked (the other provider's is left)."""
    p = opts.get("provider") or TTS_PROVIDER
    key = "sx_voice" if p == "soniox" else "el_voice"
    return {**opts, key: VOICE_PICK.pick(p, opts.get(key))[0]}


def _voice_of(opts):
    p = opts.get("provider") or TTS_PROVIDER
    return p, opts.get("sx_voice" if p == "soniox" else "el_voice")


# Settings › Voice › Voiceprint match (the page's voiceprint_match): a line the speaker heard now
# says is spoken in the voice his print maps to (aron/speaker.py; aron/channel.py sets SPEAKER).
# Live lines only: a Replay or a Test speaks in the voice picked.
SPEAKER = None


def _matched(data, opts):
    """(opts in the voice of the speaker heard now, {voice_id, name, score}), or (opts, None): Voiceprint
    match is off, nobody it knows is speaking, or his voice is not there any more."""
    if data.get("voiceprint_match") is not True or SPEAKER is None:
        return opts, None
    p = opts.get("provider") or TTS_PROVIDER
    got = SPEAKER.voice(p)
    if not got or VOICE_PICK.pick(p, got["voice_id"])[1] != "asked":
        return opts, None
    return {**opts, ("sx_voice" if p == "soniox" else "el_voice"): got["voice_id"]}, got


def _swap_voice(opts, exc):
    """A caption's voice is not there: opts with the next voice, or None (another failure, or
    no voice left). The operator hears of it once per voice."""
    if not voice_not_found(exc):
        return None
    p, gone = _voice_of(opts)
    VOICE_PICK.gone(p, gone)
    nxt = _picked({**opts, ("sx_voice" if p == "soniox" else "el_voice"): None})
    used = _voice_of(nxt)[1]
    if not used or used == gone:
        return None
    if on_swap is not None:
        try:
            on_swap(p, gone, used)
        except Exception:                        # noqa: BLE001 -- telling must not cost the caption
            pass
    return nxt


# Pulls COMPLETE sentences off a translator's growing streamed output, so each one can
# be handed to TTS as soon as it's ready instead of waiting for the whole batch (as the
# page's splitAtLastTerminal did, validation/v2/index.html). A caption may close a
# quotation the way its language does (” “ » 」, aron/pipeline/quotes.py).
_SENTENCE_END_RE = re.compile(rf"[{languages.SENTENCE_ENDS}](?:\s?»|[\"'’”“»」)\]])?(?=\s|$)")


def _split_complete_sentences(text):
    last = -1
    for m in _SENTENCE_END_RE.finditer(text):
        last = m.end()
    if last == -1:
        return "", text
    return text[:last], text[last:]


def _tts_opts(data, target_lang):
    """Everything the TTS stage needs for this request, in one bundle: which
    backend, that backend's voice/model, and its own knobs. `language` is the
    target language the operator picked, as the voices name it -- ElevenLabs
    infers it from the text and ignores this, but Soniox requires it and errors
    on a bad code."""
    return _picked({
        "provider": _tts_provider(data),
        "language": languages.voice_code(target_lang),
        "el_settings": _el_voice_settings(data),
        "el_voice": (data.get("el_voice") or "").strip() or None,
        "el_model": (data.get("el_model") or "").strip() or None,
        "sx_settings": _sx_voice_settings(data),
        "sx_voice": (data.get("sx_voice") or "").strip() or None,
        "sx_model": (data.get("sx_model") or "").strip() or None,
    })


def _voice_can(opts, target_lang):
    """Can the voice in `opts` say this caption language? A caption language
    the chosen voice model does not know is shown and left unspoken.
    The same check supplies the operator menu, live service and replay."""
    p = opts.get("provider") or TTS_PROVIDER
    model = (opts.get("el_model") or EL_TTS_MODEL) if p == "elevenlabs" else None
    return languages.can_speak(p, model, target_lang)


def _tts_chunk_lines(text, opts, meta=None):
    """One sentence -> a run of {"type":"audio_chunk"} NDJSON lines, yielded as
    the provider produces the audio rather than after the clip is complete.

    Chunks of one sentence are contiguous and in order; `last` marks the final
    one so a client that needs whole clips (Replay's cache, and the non-MSE
    playback fallback) can reassemble them. The semaphore is held for the whole
    stream -- it bounds concurrent generations, and a Soniox generation lasts as
    long as the audio does.

    The seq-0 line also carries this clip's latency numbers, so the browser can
    average them alongside the stages it times for itself:
      ttfb_ms   request sent -> first audio byte (the provider's own answer time)
      queue_ms  how long this sentence waited for a TTS_SEM slot
      in_ms     the page's request reaching this server -> this line (_in_ms)
    Split apart because they are different problems with different fixes: a slow
    ttfb_ms is a provider question, while a queue_ms that is never 0 means
    CT_TTS_MAX_INFLIGHT is too low for how fast the speaker is going. From the
    browser the two are one undivided wait, which is why they are measured here.

    The seq-0 line also carries `text`: the exact sentence these bytes speak. It
    costs nothing (the client already has the caption) and it is what lets a
    saved recording line each clip up with its words -- the caption is a whole
    batch, while a clip is one sentence of it.

    `meta` is the recorder's half: the source line and target language this
    sentence came from. The clip is buffered as it streams, so saving a service
    afterwards needs no second synthesis and no second copy of the traffic."""
    t0 = time.monotonic()
    kept = [] if RECORDING.enabled and (meta or {}).get("record", True) else None
    spoke_at = time.time()
    entry = None
    if (opts.get("provider") or TTS_PROVIDER) == "elevenlabs" and not opts.get("no_context"):
        context = out_voice((meta or {}).get("out")).context
        ctx, entry = context.begin(
            (opts.get("el_voice") or EL_VOICE, opts.get("el_model") or EL_TTS_MODEL,
             opts.get("language")), text)
        opts = {**opts, "el_context": ctx}
    opts = {k: v for k, v in opts.items() if k != "no_context"}
    finished = False
    try:
        with TTS_SEM:
            queue_ms = round((time.monotonic() - t0) * 1000)
            seq = 0
            pending = None
            stats = {}
            metrics = None      # attached to the seq-0 line, whichever one that turns out to be
            for chunk in synthesize_stream(text, stats=stats, **opts):
                if metrics is None:
                    metrics = {"ttfb_ms": stats.get("ttfb_ms", 0), "queue_ms": queue_ms}
                    # first_bytes is logged and not sent: it answers a question about
                    # OUR buffering (a first chunk of exactly chunk_bytes means the
                    # wait was requests filling a buffer, not the provider being
                    # slow), which is a developer's question, not an operator's.
                    print(f"[tts] first byte {metrics['ttfb_ms']}ms"
                          f" (open {stats.get('open_ms', 0)}ms,"
                          f" {stats.get('first_bytes', 0)}B"
                          + (f", queued {queue_ms}ms" if queue_ms >= 5 else "")
                          + (f", context {len(opts['el_context'].get('previous_request_ids', []))} clip(s)"
                             f"/{len(opts['el_context'].get('previous_text', ''))}c"
                             if opts.get("el_context") else "") + ")"
                          f" [{opts.get('provider') or TTS_PROVIDER}] {text[:48]!r}", flush=True)
                # Hold one chunk back so the final line can carry last=true without
                # needing a separate terminator.
                if pending is not None:
                    line = {"type": "audio_chunk", "seq": seq,
                            "data": base64.b64encode(pending).decode("ascii")}
                    if seq == 0:
                        line.update(metrics, **_in_ms(meta), **_begins(meta))
                        line["text"] = text
                    if kept is not None:
                        kept.append(pending)
                    yield json.dumps(line) + "\n"
                    seq += 1
                pending = chunk
            if pending is not None:
                line = {"type": "audio_chunk", "seq": seq, "last": True,
                        "data": base64.b64encode(pending).decode("ascii")}
                if seq == 0:
                    line["text"] = text
                    if metrics:
                        line.update(metrics)
                    line.update(**_in_ms(meta), **_begins(meta))
                if kept is not None:
                    kept.append(pending)
                yield json.dumps(line) + "\n"
            finished = True
            if not (meta or {}).get("matched"):         # a voice matched to him is not the one picked
                VOICE_PICK.used(*_voice_of(opts))        # Default is this voice from now on
            if entry is not None:
                context.done(entry, stats.get("request_id"))
    finally:
        if entry is not None and not finished:
            context.failed(entry)
        # In a `finally` so a stream that dies part way through still banks the
        # seconds the room actually heard: those bytes were played, and a
        # recording that silently omits them would put every later cue out by
        # their length.
        if kept:
            meta = meta or {}
            RECORDING.add(b"".join(kept), text=text, src=meta.get("src", ""),
                          lang=meta.get("lang", ""), out=meta.get("out") or "",
                          provider=opts.get("provider") or TTS_PROVIDER,
                          spoke_at=spoke_at)
    # A voice tag goes to the provider as "[tag] " in front of the text and is
    # billed like the rest of it.
    tag = opts.get("el_tag")
    _bump_usage(tts_chars=len(text) + (len(tag) + 3 if tag else 0))
    costs.tts(opts.get("provider"), len(text) + (len(tag) + 3 if tag else 0),
              opts.get("el_model") or EL_TTS_MODEL)


# on_clip(parts): the voice cut a clip, from these parts of captions: [(caption, at which of its characters,
# how many)] (aron/pipeline/packets.py: the operator's rows end where it does). Any thread; it must not wait.
on_clip = None


def _clip_cut(parts):
    if on_clip is not None:
        try:
            on_clip(parts)
        except Exception as exc:                  # noqa: BLE001 -- telling must not cost the clip
            print(f"[voice] where a clip was cut is not told: {type(exc).__name__}: {str(exc)[:120]}", flush=True)


class OutVoice:
    """What the voice keeps from clip to clip, for one output of this computer: the clauses still to be cut, the
    director who has heard what was said, the clips' running context, the open connection. Two languages spoken at
    once, on two outputs, would cut each other's sentences and answer for each other's queue."""

    def __init__(self):
        self.director = voice_director.VoiceDirector()
        self.clauses = voice_clauses.ClauseVoice(self.director, on_cut=_clip_cut)
        self.context, self.stream = VoiceContext(), voice_stream.VoiceStream()


_OUT_VOICES, _out_lock = {}, threading.Lock()


def out_voice(out=""):
    """The voice of an output, by its name ("" for this computer's own choice)."""
    with _out_lock:
        v = _OUT_VOICES.get(out or "")
        if v is None:
            v = _OUT_VOICES[out or ""] = OutVoice()
        return v


def _in_ms(meta):
    """{"in_ms": ms since the page's request reached this server}, for a clip's
    first line, or {} where the caller did not stamp `meta["t_in"]`
    (time.monotonic()). The page times the same clip from when it sent the
    request, so its number less this one is the time the request spent waiting in
    the browser for a connection -- which the server cannot see."""
    t_in = (meta or {}).get("t_in")
    return {"in_ms": round((time.monotonic() - t_in) * 1000)} if t_in else {}


def _begins(meta):
    """{"from": at which of the caption's characters this clip begins}, for its first line: the page marks
    the row it is saying, and keeps the clip for that row's Replay."""
    at = (meta or {}).get("from")
    return {} if at is None else {"from": at}


def _num(v):
    """A number from the page, or None."""
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _clauses_wanted(data, opts):
    """How much speech the room's voice still has queued (seconds) when this
    request's words should go into the clause buffer (voice_clauses), else
    None: the clauses mode for this voice -- ElevenLabs with a model that takes
    request stitching, or Soniox."""
    provider = opts.get("provider") or TTS_PROVIDER
    if provider == "soniox":
        if SX_VOICE_MODE != "clauses":
            return None
    elif provider != "elevenlabs" or EL_VOICE_MODE != "clauses" or \
            not el_takes_context(opts.get("el_model") or EL_TTS_MODEL):
        return None
    try:
        return max(0.0, float(data.get("voice_lag") or 0))
    except (TypeError, ValueError):
        return 0.0


def _clause_push(text, opts, lag, tags=False, due=None, out="", of=None):
    """Hand one sentence (or open tail) to the clause buffer now; the part it
    returns is spoken, or found to have ridden in an earlier clip, by
    _clause_tts_lines. `tags`: the page's Expression tags setting (opt-in),
    whether a sentence this part begins asks voice_director for its tag;
    `due`: seconds until the page would play this caption (voice_due_s);
    `out`: the output it is said on; `of`: (the caption it is from, at which of its characters)."""
    if (opts.get("provider") or TTS_PROVIDER) == "soniox":
        key = ("soniox", opts.get("sx_voice") or SX_VOICE, opts.get("sx_model") or SX_TTS_MODEL,
               opts.get("language"))
    else:
        key = ("elevenlabs", opts.get("el_voice") or EL_VOICE, opts.get("el_model") or EL_TTS_MODEL,
               opts.get("language"))
    return out_voice(out).clauses.push(text, key, lag, tags=tags, due=due, of=of)


# A shortener that keeps failing (not one that turns an answer away, or runs out of time): told once
# SHORTEN_TROUBLE calls in a row have failed, as on_shorten_trouble(why). Any thread.
SHORTEN_TROUBLE = 3
on_shorten_trouble = None
_shorten_fails = [0]
_BENIGN = ("unchanged", "checked out", "no time", "off")
# Settings › Voice › When behind (the page's voice_fit): what the voice gives up when it falls behind him.
#   condense  a long clip past CUT_AT_S behind said shorter; past SHED_AT_S one that matters little left out
#   luna      past SHED_AT_S behind, a clip that matters little left out
#   late      nothing here: the page leaves out a sentence that would start 30 s late, whatever it says
# luna and condense have Luna score every clip, kept on its row ("clips") whether or not it decides.
FIT_MODES = ("condense", "luna", "late")
_SCORES = cf.ThreadPoolExecutor(4, thread_name_prefix="voice-imp")
# A clip the room heard shorter or not at all is still made whole for the recording and the website
# (2026-12-08: the archive is stitched from the recording): one at a time, after its live clip, out of
# the voice's stitched context. on_whole(token, audio) hands the website the place kept for it
# (aron/voice.py, aron/outputs/web.py). Any thread. It takes none of the live voice's TTS_SEM slots: it
# is made exactly when the room is behind, and a slot it held kept a live clip waiting. _WHOLE's one
# thread is its own bound, so the provider sees at most TTS_MAX_INFLIGHT + 1 requests at once.
on_whole = None
_WHOLE = cf.ThreadPoolExecutor(1, thread_name_prefix="voice-whole")
_whole_n = itertools.count(1)


def _say_whole(token, text, opts, meta, heard, spoke_at):
    """The clip `text` whole, recorded with what the room heard instead (`heard`: the shorter line,
    or "" when left out), and its audio to the website's place `token` (None: no website)."""
    audio = b""
    try:
        provider = opts.get("provider") or TTS_PROVIDER
        audio = b"".join(synthesize_stream(text, stats={}, **opts))
        tag = opts.get("el_tag") or opts.get("sx_tag")
        chars = len(text) + (len(tag) + 3 if tag else 0)
        _bump_usage(tts_chars=chars)
        costs.tts(provider, chars, opts.get("el_model") or EL_TTS_MODEL)
        RECORDING.add(audio, text=text, src=(meta or {}).get("src", ""), lang=(meta or {}).get("lang", ""),
                      out=(meta or {}).get("out") or "", provider=provider, spoke_at=spoke_at, heard=heard)
    except Exception as exc:                      # noqa: BLE001 -- the room's voice is not touched
        print(f"[voice] the whole clip for the record failed: {type(exc).__name__}: {str(exc)[:120]}", flush=True)
    finally:
        if token is not None and on_whole is not None:
            on_whole(token, audio)


def phone_clip(text, data, lang):
    """Website › Speech for a language the room's voice is not saying: the caption `text` whole, in
    the voice the page picked (`data`: its voice's params), as one mp3; b"" when that voice cannot
    say the language. Not the room's: no TTS_SEM slot (the room's voice is never kept waiting for
    the phones), no recording and no voice context. Raises what the provider raised."""
    lang = str(lang or "").lower()
    if lang not in TARGET_LANGUAGES:
        return b""
    opts, _ = _matched(data, _tts_opts(data, lang))
    if not text.strip() or not _voice_can(opts, lang):
        return b""
    provider = opts.get("provider") or TTS_PROVIDER
    audio = b"".join(synthesize_stream(text, stats={}, **opts))
    tag = opts.get("el_tag") or opts.get("sx_tag")
    chars = len(text) + (len(tag) + 3 if tag else 0)
    _bump_usage(tts_chars=chars)
    costs.tts(provider, chars, opts.get("el_model") or EL_TTS_MODEL)
    return audio


def _room_only(lines):
    """Audio lines for the room alone: the website gets the clip whole instead (_say_whole)."""
    for line in lines:
        try:
            d = json.loads(line)
        except ValueError:
            d = None
        yield json.dumps({**d, "room": True}) + "\n" if isinstance(d, dict) and d.get("type") == "audio_chunk" else line


def _fit_mode(meta):
    """The page's voice_fit, carried in the request's meta (the voice's options go to the provider)."""
    mode = (meta or {}).get("fit")
    if not voice_shorten.ON:
        return "late"
    return mode if mode in FIT_MODES else "condense"


def _score(fut, wait):
    """Luna's score from an asked future, waiting at most `wait` s; None without one."""
    try:
        return fut.result(timeout=wait)[0]
    except Exception:                             # noqa: BLE001 -- slow or failed: no opinion
        return None


def _fit(part, clip, lang, mode):
    """What the voice says of a clip (scripts/voice_shorten.py): the clip itself, a shorter line, or
    None (left out); the clip's note for its row ({chars, behind?, imp?, left?, now?, said?, ms?,
    why?}); and Luna's score still on its way, or None."""
    note = {"chars": len(clip)}
    behind = part.behind
    if behind is not None:
        note["behind"] = round(behind, 1)
    if mode == "late":
        return clip, note, None
    imp = None
    if voice_shorten.can_leave_out():
        imp = _SCORES.submit(voice_shorten.importance, clip, part.earlier, lang, voice_shorten.IMP_TIMEOUT_S * 2)
    if imp is not None and behind is not None and behind > voice_shorten.SHED_AT_S:
        score = _score(imp, voice_shorten.IMP_TIMEOUT_S + 0.2)
        if score is not None:
            note["imp"] = score
            if score < voice_shorten.SHED_BAR:
                note["left"] = True
                return None, note, None
    if mode != "condense" or behind is None or behind <= voice_shorten.CUT_AT_S or len(clip) < voice_shorten.MIN_CHARS:
        return clip, note, imp
    # Its audio must be back before the voice reaches it: what was queued ahead of it, less the time
    # gone since it was cut and the voice's first audio.
    left = part.cut_at + part.ahead - part.voice.clock() - voice_clauses.FIRST_AUDIO_S
    short, info = voice_shorten.shorten(clip, part.earlier, lang, timeout=left)
    note.update({k: info[k] for k in ("ms", "why") if k in info})
    why = info.get("why")
    if short is None and why is not None and why not in _BENIGN:
        _shorten_fails[0] += 1
        if _shorten_fails[0] == SHORTEN_TROUBLE and on_shorten_trouble is not None:
            on_shorten_trouble(why)
    elif short is not None:
        _shorten_fails[0] = 0
    if short is None:
        return clip, note, imp
    note.update(now=len(short), said=short)
    return short, note, imp


def _clause_tts_lines(part, opts, meta=None):
    """The audio lines for one part: nothing if its words were spoken in an
    earlier part's clip; else the clip as the director styled it (or plain,
    with its sentence's tag), through the stitched clip path
    (_tts_chunk_lines). A clip the voice will start far behind him may be said
    shorter, or left out (_fit, as Settings › Voice › When behind says). Every
    clip spoken or left out ends with a "note" line, what was decided for it, which
    goes on its row and is never audio. Never raises (_safe_tts_chunk)."""
    try:
        clip = part.wait()
    except RuntimeError as exc:
        yield json.dumps({"type": "error", "stage": "tts", "error": str(exc)}) + "\n"
        return
    if not clip:
        return
    if part.of:
        meta = {**(meta or {}), "from": part.of[1]}
    try:
        say, note, imp = _fit(part, clip, opts.get("language"), _fit_mode(meta))
    except Exception as exc:                      # noqa: BLE001 -- said whole
        print(f"[voice] shortening failed: {type(exc).__name__}: {str(exc)[:120]}", flush=True)
        say, note, imp = clip, {"chars": len(clip)}, None
    # The room hears it shorter or not at all: the recording and the website still get it whole.
    whole = say is not clip and (RECORDING.enabled or bool((meta or {}).get("web")))
    token = next(_whole_n) if whole and (meta or {}).get("web") else None
    if token is not None:
        yield json.dumps({"type": "whole", "token": token}) + "\n"      # the website's place for it, in order
    if say is None:
        part.voice.spoke_less(part, 0)
        part.voice.forget(part)
        print(f"[voice] left out, {note.get('behind')} s behind, mattering {note.get('imp')}: {clip[:60]!r}", flush=True)
        yield json.dumps({"type": "note", **note}) + "\n"
        if whole:
            _WHOLE.submit(_say_whole, token, clip, opts, meta, "", time.time())
        return
    shorter = say is not clip
    if shorter:
        part.voice.spoke_less(part, len(say.split()))
        print(f"[voice] said shorter ({note['now']}/{note['chars']} chars, {note.get('behind')} s behind): "
              f"{say[:60]!r}", flush=True)
    words, tag = part.voice.speech(part, plain=say if shorter else None)
    if (opts.get("provider") or TTS_PROVIDER) == "soniox":
        said_opts = {**opts, "sx_tag": tag} if tag else opts       # Soniox v2 reads [tags] too
    else:
        tag = tag if el_takes_tags(opts.get("el_model") or EL_TTS_MODEL) else None
        said_opts = {**opts, "el_tag": tag} if tag else opts
    spoke_at = time.time()
    live = _safe_tts_chunk(words, said_opts, {**(meta or {}), "record": False} if whole else meta)
    yield from (_room_only(live) if token is not None else live)
    if whole:
        _WHOLE.submit(_say_whole, token, clip, said_opts, meta, say, spoke_at)
    # Luna's score is only kept for the record here, so it is never waited for: it was asked before the
    # clip was synthesized and is nearly always back by now. Waiting held this caption's next clip, its
    # end (the website's audio goes out in caption order behind it), and its row's "end" time, up to 2 s.
    if imp is not None:
        score = _score(imp, 0)
        if score is not None:
            note["imp"] = score
    yield json.dumps({"type": "note", **note}) + "\n"


def _stream_wanted(data, opts):
    """How far behind the captions the page's voice is (seconds) when this
    request should speak through the one continuous voice connection
    (voice_stream), else None. CT_EL_STREAM turns it on; the page sends
    `voice_lag` from its audio queue."""
    if not EL_STREAM:
        return None
    model = opts.get("el_model") or EL_TTS_MODEL
    if not voice_stream.can_stream(opts.get("provider") or TTS_PROVIDER, model):
        return None
    try:
        return max(0.0, float(data.get("voice_lag") or 0))
    except (TypeError, ValueError):
        return 0.0


def _stream_push(text, opts, lag, out=""):
    """Hand `text` to the continuous voice now; its audio is read later with
    _stream_tts_lines. Pushing is separate from reading so the next sentence
    reaches the voice while this one is still being spoken."""
    model = opts.get("el_model") or EL_TTS_MODEL
    tag = opts.get("el_tag") if el_takes_tags(model) else None
    said = (f"[{tag}] " if tag else "") + text.strip() + " "
    return out_voice(out).stream.push(said, opts.get("el_voice") or EL_VOICE, model,
                                      opts.get("language"), lag)


def _stream_tts_lines(text, opts, meta=None, lag=0.0, clip=None):
    """_tts_chunk_lines for the continuous voice: the text goes into the
    service's open connection and the audio cut out for it comes back as the
    same audio_chunk lines, so the page plays both the same way. No TTS_SEM
    and no VoiceContext: one connection carries its own context. `clip` is the
    text already pushed by _stream_push."""
    model = opts.get("el_model") or EL_TTS_MODEL
    kept = [] if RECORDING.enabled else None
    spoke_at = time.time()
    if clip is None:
        clip = _stream_push(text, opts, lag, (meta or {}).get("out") or "")
    said = clip.text
    seq, pending = 0, None
    try:
        for chunk in clip:
            if pending is not None:
                line = {"type": "audio_chunk", "seq": seq,
                        "data": base64.b64encode(pending).decode("ascii")}
                if seq == 0:
                    line.update({"ttfb_ms": clip.ttfb_ms, "queue_ms": 0, "text": text}, **_in_ms(meta))
                    print(f"[tts] stream first byte {clip.ttfb_ms}ms (lag {lag:.1f}s)"
                          f" [elevenlabs {model}] {text[:48]!r}", flush=True)
                if kept is not None:
                    kept.append(pending)
                yield json.dumps(line) + "\n"
                seq += 1
            pending = chunk
        line = {"type": "audio_chunk", "seq": seq, "last": True,
                "data": base64.b64encode(pending or b"").decode("ascii")}
        if seq == 0:
            line.update({"ttfb_ms": clip.ttfb_ms, "queue_ms": 0, "text": text}, **_in_ms(meta))
        if kept is not None and pending:
            kept.append(pending)
        yield json.dumps(line) + "\n"
    finally:
        clip.abandoned = True   # a page that stopped reading: drop the rest unheard
        if kept:
            meta = meta or {}
            RECORDING.add(b"".join(kept), text=text, src=meta.get("src", ""),
                          lang=meta.get("lang", ""), out=meta.get("out") or "", provider="elevenlabs",
                          spoke_at=spoke_at)
        _bump_usage(tts_chars=len(said))
        costs.tts("elevenlabs", len(said), model)


def _safe_tts_chunk(text, opts, meta=None, stream_lag=None, clip=None):
    """Like _tts_chunk_lines, but never raises -- the caption may have already
    streamed successfully by the time a sentence's TTS call happens, and a
    synthesis failure (quota, bad voice id, network blip) shouldn't cost that.
    Yields audio_chunk lines on success, or a stage-tagged error line on failure
    so the client can tell a TTS problem apart from a translate one.

    A failure PART WAY through a stream still ends the sentence with a `last`
    marker before the error, so a client reassembling chunks is never left
    holding an unterminated clip.

    A voice the provider says is not there is left out, and the sentence is said
    again in the next voice (_swap_voice) rather than going unspoken."""
    started = False
    try:
        lines = (_tts_chunk_lines(text, opts, meta) if stream_lag is None
                 else _stream_tts_lines(text, opts, meta, stream_lag, clip))
        for line in lines:
            started = True
            yield line
    except (RuntimeError, OSError) as exc:
        print(f"[tts] ERROR: {exc}", flush=True)
        swap = _swap_voice(opts, exc) if not started and stream_lag is None else None
        if swap is not None:
            yield from _safe_tts_chunk(text, swap, meta)
            return
        if started:
            yield json.dumps({"type": "audio_chunk", "last": True, "data": ""}) + "\n"
        yield json.dumps({"type": "error", "stage": "tts", "error": str(exc)}) + "\n"


def _speak_push(data, t_in):
    """Hand a caption's words to the voice now, in the caller's order; _speak_lines
    reads what comes of it. `data` is what voice.say takes (aron/voice.py)."""
    text = (data.get("text") or "").strip()
    target_lang = str(data.get("target_lang") or DEFAULT_TARGET_LANG).lower()
    if target_lang not in TARGET_LANGUAGES:
        target_lang = DEFAULT_TARGET_LANG
    opts, match = _matched(data, _tts_opts(data, target_lang))
    out = str(data.get("voice_out") or "")
    meta = {"src": (data.get("src") or "").strip(), "lang": target_lang, "t_in": t_in, "fit": data.get("voice_fit"), "out": out,
            "web": data.get("web") is True, "matched": match["name"] if match else None}
    lag = _stream_wanted(data, opts)
    clause_lag = _clauses_wanted(data, opts)
    clause_tags = bool(data.get("voice_tags"))
    clause_due = _num(data.get("voice_due_s"))

    if not text or not _voice_can(opts, target_lang):
        return opts, meta, lag, [], None
    # what translate_lines' worker would have been handed: the complete
    # sentences, then the open tail
    whole, tail = _split_complete_sentences(text)
    pieces = [(p.strip(), at) for p, at in ((whole, 0), (tail, len(text) - len(tail.lstrip()))) if p.strip()]
    parts = [p for p, _ in pieces]
    if clause_lag is not None:
        cap = data.get("seg")
        return opts, meta, lag, parts, [_clause_push(p, opts, clause_lag, clause_tags, clause_due, out, (cap, at) if cap else None)
                                        for p, at in pieces]
    if lag is None:
        return opts, meta, lag, parts, [None] * len(parts)
    try:
        return opts, meta, lag, parts, [_stream_push(p, opts, lag, out) for p in parts]
    except (RuntimeError, OSError) as exc:
        return opts, meta, lag, parts, exc


def _speak_lines(pushed):
    opts, meta, lag, parts, clips = pushed
    if isinstance(clips, Exception):
        yield json.dumps({"type": "error", "stage": "tts", "error": str(clips)}) + "\n"
        return
    for part, clip in zip(parts, clips or ()):
        if isinstance(clip, voice_clauses.Part):
            yield from _clause_tts_lines(clip, opts, meta)
        else:
            yield from _safe_tts_chunk(part, opts, meta, lag, clip)
