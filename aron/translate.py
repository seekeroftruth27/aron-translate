"""A translator's answer, line by line (translate_lines); the Router's check and the
quotation judge (scripts/router_gate.py); the translators' running context; and the models'
latency and pins.
"""
import json
import os
import queue
import threading
import time
from collections import defaultdict, deque

import costs
import early_note
import ears as extra_ears
import join_judge
import model_pins
import openai_socket
import router_gate
from aron import voice as aron_voice
from aron.pipeline.early import after, Onward, units
from aron.pipeline.seams import as_said, so_far_as_said
from synthesize import el_takes_tags
from translate_claude import (_strip_meta as claude_strip_meta, ALLOWED_MODELS, before_line, clue_at, clue_cut_at,
                              clue_tail, DEFAULT_MODEL, DEFAULT_TARGET_LANG, drop_unsure_marks,
                              last_cache_stats as claude_cache_stats,
                              looks_like_meta as claude_looks_like_meta, MarkBefore, NO_UNSURE_HINT, reply_cut_at, ReplayGuard,
                              TARGET_LANGUAGES, translate_stream as claude_translate_stream, unsure_turn,
                              VoiceTagFilter)
from translate_gemini import (GEMINI_MODELS, hears_base, HEARS_NOTE, is_gemini_model,
                              last_cache_stats as gemini_cache_stats,
                              translate_stream as gemini_translate_stream)
from translate_openai import (last_cache_stats as openai_cache_stats, OPENAI_MODELS,
                              translate_stream as openai_translate_stream)
from translate_xai import (is_reasoning_model, is_xai_model, last_cache_stats as xai_cache_stats,
                           translate_stream as xai_translate_stream)
from witness_align import WIT_NOTE
from aron.config import HAS_GEMINI_KEY, HAS_OPENAI_KEY, HAS_XAI_KEY, LITE
from aron.session import _server_warn
from aron.usage import _bump_usage
from aron.tts import (_clause_push, _clause_tts_lines, _clauses_wanted, _matched, _num, _safe_tts_chunk,
                      _split_complete_sentences, _stream_push, _stream_wanted, _tts_opts, _voice_can,
                      EL_EXPRESSION, TTS_CAPABLE)
from aron.hearing import _ear_clues, _hears_clip, EARS_ENABLED, HEARS_FIRST_S, parse_hints


# How long a Router check may take, page and server alike (the server's OpenAI
# calls give up at the same point, so a slow call is never cut short below the
# page's wait). 1200: here, warm 0.15-0.33 s and cold ~0.5 s (2026-10-08); a
# cold HTTPS connection from Europe adds ~3-4 round trips of ~0.15 s.
ROUTER_TIMEOUT_MS = int(os.environ.get("CT_ROUTER_TIMEOUT_MS", "1200"))
# How doubtful (mis-heard or badly translated) a Soniox line must be before the
# Router sends it on. 0.5 until 2026-10-19, 0.3 (readability lab: the lines
# between 0.3 and 0.5 were mostly literal Scripture worth redoing), 0.2 from
# 2026-10-28 (validation/results/2026-10-28-router-threshold, Sol, 370 lines
# judged blind): rough-or-wrong lines on the wall 7.5 -> 5.0 per 100, a third
# of lines sent on, +0.1 s a word; below 0.2 the redos only polish. Back to
# 0.3 on 2026-10-30: live, 0.2 sent on too many lines for what the
# redos gained. 0.2 again from 2026-11-17: replayed on the 2026-11-15
# services, the lines between 0.2 and 0.3 sent on came back better 62 times
# and worse 11 (466 more lines, 21-23% -> 31-34% sent on), mostly Scripture
# wording and names. The page's slider was removed 2026-10-28; this is the one
# place to change it.
try:
    ROUTER_TH = min(0.9, max(0.1, float(os.environ.get("CT_ROUTER_THRESHOLD") or 0.2)))
except ValueError:
    ROUTER_TH = 0.2
# When the Router's mis-hear check gives no answer (failed, or over
# CT_ROUTER_TIMEOUT_MS), a line holding a word Soniox scored under this is sent
# on as a likely mis-hear instead of kept. Only then: on 188 lines with a word
# under 0.5 from four sermons and 2026-11-08 ("pe domnul Cocritan" for "pe
# Domnul cu o cântare"), the check already flagged every mis-hear a low score
# pointed at, so routing on the score alone added sends and caught nothing.
# 0.3: a word under it falls in 1-3% of sermon segments. 0 turns it off.
try:
    ROUTER_UNSURE = min(0.9, max(0.0, float(os.environ.get("CT_ROUTER_UNSURE") or 0.3)))
except ValueError:
    ROUTER_UNSURE = 0.3
# A line whose translation holds a pronoun for God in lower case ("that he may
# pour out his grace") goes to the translator, which capitalises it, when the
# Router's pronoun question (router_gate.questions) scores it over this. 0.5 caught
# 17 of 18 such lines on 2026-11-15 and sent about 4% more lines on; 0.7 sends
# about half as many and catches about two in three. 0 does not ask.
try:
    ROUTER_PRONOUN = min(0.9, max(0.0, float(os.environ.get("CT_ROUTER_PRONOUN") or 0.5)))
except ValueError:
    ROUTER_PRONOUN = 0.5
# Quotation marks, one caption later (router_gate.quote_check): while a quotation
# is open on the wall, each new caption is asked whether it is still inside it,
# and when not, the page closes it on the caption before. "on" does that, "log"
# only asks and writes the answer into the session record (to check it against a
# service before it touches the wall), "off" does not ask.
QUOTE_JUDGE = (os.environ.get("CT_QUOTE_JUDGE") or "log").strip().lower()
if QUOTE_JUDGE not in ("off", "log", "on"):
    QUOTE_JUDGE = "log"
# The mark between two captions (aron/pipeline/joins.py, scripts/join_judge.py): with the Router on,
# a doubtful one is set by the Model, which writes the line after it. "off": they stay as Soniox set
# them. ("log", until 2026-12-26, changed nothing either.)
JOIN_JUDGE = "off" if (os.environ.get("CT_JOIN_JUDGE") or "on").strip().lower() in ("off", "log", "0") else "on"

# A caption that comes late, or on a dead connection, is told in the session record: was it the line, or OpenAI?
openai_socket.on_late = lambda model, what: _server_warn(f"{model}: {what}", kind="late")

# Diagnostic: log the INPUT of each translator call (the source text handed to the
# model), so a runaway can be correlated with its output. Counts are always logged;
# CT_LOG_MT_INPUT=1 adds the full source text. Off-by-default full text keeps the
# console readable in normal use.
CT_LOG_MT_INPUT = (os.environ.get("CT_LOG_MT_INPUT") or "").strip().lower() in ("1", "true", "yes", "on")


def _warm_mt(on_xai_models=None):
    """Pre-open the translator TLS connections in the background so the first
    caption of the service doesn't pay client construction + TCP/TLS handshake
    on top of the model call."""
    import translate_claude, translate_openai, translate_xai, translate_gemini
    if LITE:                             # its one translator, if there is a key for it
        if HAS_OPENAI_KEY:
            translate_openai.warm()
        return
    if HAS_XAI_KEY:
        # An unrelated provider warming up slowly must not delay the model list.
        threading.Thread(target=translate_xai.warm, args=(on_xai_models,), daemon=True, name="xai").start()
    translate_claude.warm()
    if HAS_OPENAI_KEY:
        translate_openai.warm()
    if HAS_GEMINI_KEY:
        translate_gemini.warm()
        # Catch a moved reasoning floor at startup rather than mid-service --
        # the Gemini-shaped version of translate_xai's check_default_model.
        translate_gemini.check_default_model()
# Model pins: what each pinned model was when last validated, plus the latency
# baseline the runtime alarm compares against. Advisory throughout -- see
# scripts/model_pins.py for why an existence check alone is not enough.


def _check_pins():
    """Report any pinned model that is no longer what it was validated as.

    Runs in the background during startup, on purpose: it makes up to
    three provider calls, and a slow catalogue must never stand between the
    operator and a service that is about to start. Advisory only -- the result
    is printed and offered on /caps, and never changes which model is used."""
    try:
        results = model_pins.check_pins()
        if results:
            model_pins.report(results)
        with PIN_LOCK:
            PIN_STATUS.extend(results)
    except Exception as exc:                 # a broken pin file is not an outage
        print(f"[pins] check skipped ({exc})", flush=True)


PIN_STATUS = []
PIN_LOCK = threading.Lock()

# Rolling translation context: recent (source, target) pairs replayed to Claude
# so each segment is translated with the sermon's running context. Keyed by
# SESSION, not by target: under auto-detect the source already varies per
# segment, and a replayed turn's context value never depended on what language
# its source happened to be in. A one-way session keys on its single target; a
# bilingual pair keys on the PAIR, so one pooled history spans both directions
# and a speaker handover doesn't halve the context (each entry carries its own
# target, so the replay still tags every turn the way it was actually
# translated). A defaultdict means any key lazily gets its own deque, no fixed
# keys. Entries older than HISTORY_MAX_AGE_S are dropped (after a long silence
# the old context is more likely to mislead than help).
HISTORY = defaultdict(lambda: deque(maxlen=6))   # key -> deque of (ts, src, tgt, target_lang)
HISTORY_LOCK = threading.Lock()
HISTORY_MAX_AGE_S = 300
# Runaway guard (translate_lines): a reply longer than RATIO x its source + SLACK
# characters is the model over-generating. A faithful translation runs about
# 0.8-1.5x; the slack keeps a two-word fragment's reply ("So I." -> "Așa că
# eu.") and an expanded abbreviation well clear of it.
RUNAWAY_RATIO, RUNAWAY_SLACK = 3, 60

# Rolling per-model translate latency, and the alarm built on it. This is the
# RUNTIME half of the model-pin idea: a silent remap onto a reasoning model is
# invisible to a catalogue check (the id still resolves, requests still return
# 200) but it cannot hide from a median -- reasoning happens before the first
# token, so it lands squarely on the number measured here. Compared against the
# model's pinned baseline rather than a fixed threshold, because Sonnet is
# legitimately slower than Haiku and one global number would either cry wolf or
# say nothing.
MT_LATENCY = defaultdict(lambda: deque(maxlen=25))   # model -> recent seconds
MT_LATENCY_LOCK = threading.Lock()
MT_SLOW = {}                                          # model -> (observed_p50, baseline)
MT_UNPINNED_SAID = set()


def _cache_state(stats):
    """Classify one call's prompt-cache counters for the Translation panel light.

    States, and what each one means for the bill:
      hit   -- the system prefix was served from cache, at ~0.1x input price.
               The steady state during a service.
      write -- this call CREATED the entry, at ~1.25x input price. Expected on
               the first call, on the first call after a >5min gap (the TTL),
               and on the first call after any edit to the prompt or glossary.
               Claude only -- Gemini builds its cache in a separate request, so
               no single caption is ever the one that pays to create it.
      off   -- nothing was served from cache, so this caption paid full input
               price for the whole system prompt, silently. For Claude that
               means the prefix is under the minimum cacheable size; for Gemini
               it means the explicit cache is disabled, still being built, or
               could not be built; for OpenAI and xAI (automatic caching, no
               write premium, so never `write`) it is the first call, a call
               after a few minutes idle, or a prompt under their 1024-token
               floor. Either way it is the state worth catching.
      None  -- no usage came back from the call. The light stays dark rather
               than guessing.
    """
    if not stats:
        return None
    read, write = stats["read"], stats["write"]
    if read:
        state = "hit"
    elif write:
        state = "write"
    else:
        state = "off"
    return {"state": state, "read": read, "write": write,
            "input": stats["input"],
            # Whole prompt, every provider. Claude reports it separately because
            # its input_tokens excludes the cached part; the others count it in.
            "prompt": stats.get("prompt", stats["input"])}


def _mt_p50(model):
    d = MT_LATENCY.get(model)
    if not d:
        return None
    ordered = sorted(d)
    return round(ordered[len(ordered) // 2], 2)


def _note_latency(model, seconds):
    """Record one call and, if the rolling median has drifted well past the
    pinned baseline, say so ONCE per model rather than every call -- a warning
    that repeats every line is a warning the operator learns to scroll past."""
    with MT_LATENCY_LOCK:
        d = MT_LATENCY[model]
        d.append(seconds)
        if len(d) < model_pins.LATENCY_MIN_SAMPLES:
            return
        p50 = _mt_p50(model)
        status, base = model_pins.latency_verdict(model, p50)
        if status == "unpinned":
            # No baseline means no alarm is possible, so say what one WOULD be:
            # otherwise the only way to learn the number is to already have it.
            # Once per model per run -- it is an invitation, not a problem.
            if model not in MT_UNPINNED_SAID:
                MT_UNPINNED_SAID.add(model)
                print(f"[mt ] {model} median {p50:.1f}s over {len(d)} calls; no "
                      f"baseline pinned -- set latency_p50_s in "
                      f"config/model_pins.json to arm the slow-model alarm",
                      flush=True)
        elif status == "slow" and model not in MT_SLOW:
            MT_SLOW[model] = (p50, base)
            print(f"[mt ] WARNING: {model} median {p50:.1f}s vs pinned {base:.1f}s "
                  f"-- more than {model_pins.LATENCY_ALARM_RATIO:g}x slower than "
                  f"when it was validated; check it has not been remapped",
                  flush=True)
        elif status == "ok" and model in MT_SLOW:
            MT_SLOW.pop(model, None)      # recovered (a transient network spell)


def _first_within(gen, secs):
    """Run `gen` on a worker thread; return an iterator over its items if the
    first one arrives within `secs`, else None (the worker is told to stop and
    whatever it still yields is dropped). An exception before the first item is
    re-raised here; after it, it surfaces where the iterator is read."""
    q = queue.Queue()
    stop = threading.Event()
    END = object()

    def run():
        try:
            for item in gen:
                if stop.is_set():
                    break
                q.put(item)
        except BaseException as exc:            # noqa: BLE001 -- handed to the reader
            q.put(exc)
        finally:
            q.put(END)
            try:
                gen.close()
            except Exception:
                pass

    threading.Thread(target=run, daemon=True).start()
    try:
        first = q.get(timeout=secs)
    except queue.Empty:
        stop.set()
        return None
    if isinstance(first, BaseException):
        raise first

    def rest():
        item = first
        while item is not END:
            if isinstance(item, BaseException):
                raise item
            yield item
            item = q.get()
    return rest()


def _provider_for(model):
    """The translate_stream for a model id (routing by name)."""
    if model in OPENAI_MODELS:
        return openai_translate_stream
    if is_xai_model(model):
        return xai_translate_stream
    if is_gemini_model(model):
        return gemini_translate_stream
    return claude_translate_stream


# Where a hearing caption goes when Gemini is slow or failing: a text-only
# translator on another provider, so one outage does not take both paths.
HEARS_FALLBACK = (os.environ.get("CT_HEARS_FALLBACK")
                  or ("gpt-6-sol-fast" if HAS_OPENAI_KEY else DEFAULT_MODEL))


def _asked(model):
    """The model a request names, or the default where that one cannot be asked here."""
    # Grok ids come from the LIVE catalogue (/caps), so they cannot be checked
    # against a hardcoded tuple -- is_xai_model covers the whole namespace.
    # Gemini is the opposite case and checked the strict way: its options are a
    # curated, static tuple (the catalogue is 58 entries of mostly image/video
    # models -- see translate_gemini.GEMINI_MODELS), so an id outside it was
    # never offered and falls back rather than being passed upstream.
    if not (model in ALLOWED_MODELS or model in OPENAI_MODELS
            or is_xai_model(model) or model in GEMINI_MODELS):
        model = DEFAULT_MODEL
    # A reasoning model spends its thinking BEFORE the first token, so the whole
    # cost lands on time-to-first-word with the room watching a blank screen.
    # They are no longer offered; refuse one that still arrives (a setting saved
    # before they were dropped) rather than serve seconds of caption lag.
    if is_reasoning_model(model):
        print(f"[mt ] refusing reasoning model {model!r} -> {DEFAULT_MODEL}", flush=True)
        model = DEFAULT_MODEL
    if model in OPENAI_MODELS and not HAS_OPENAI_KEY:
        model = DEFAULT_MODEL   # GPT picked but no key configured -> Claude default
    if is_xai_model(model) and not HAS_XAI_KEY:
        model = DEFAULT_MODEL   # Grok picked but no key configured -> Claude default
    if is_gemini_model(model) and not HAS_GEMINI_KEY:
        model = DEFAULT_MODEL   # Gemini picked but no key configured -> Claude default
    return model


def _context(target_lang, pair):
    """The captions already given, as every request replays them: (where they are kept, [(src, tgt, that turn's own
    target)]). In a pooled bilingual history the turns run both ways, and each must be replayed under the tag it was
    actually translated with. See translate_claude.history_turns."""
    hist = HISTORY["-".join(sorted(pair)) if pair else target_lang]
    now = time.monotonic()
    with HISTORY_LOCK:
        while hist and now - hist[0][0] > HISTORY_MAX_AGE_S:
            hist.popleft()
        return hist, [(src, tgt, lang) for _, src, tgt, lang in hist]


def _stats(fn, heard=()):
    """Prompt-cache state of the call this thread has just made, for the Translation panel's cache light and the
    latency panel's cache row. Every backend reports exact per-call counters: Claude via cache_control, Gemini via
    an explicit cachedContents handle, OpenAI and xAI via prompt_tokens_details.cached_tokens on the usage chunk
    that stream_options.include_usage asks for. Each keeps its counters thread-local, so this is the answer for
    THIS request. heard: the hearing call's (another thread's)."""
    if fn is claude_translate_stream:
        return claude_cache_stats()
    if fn is gemini_translate_stream:
        return heard[0] if heard else gemini_cache_stats()
    if fn is openai_translate_stream:
        return openai_cache_stats()
    return xai_cache_stats() if fn is xai_translate_stream else None


def translate_lines(data, t_in, voice=None):
    """A translator's answer, its NDJSON lines one by one, for a request body `data` that
    reached this server at `t_in` (time.monotonic()). ValueError: a bad voice_cap."""
    text = (data.get("text") or "").strip()
    target_lang = (data.get("target_lang") or DEFAULT_TARGET_LANG).lower()
    if target_lang not in TARGET_LANGUAGES:
        target_lang = DEFAULT_TARGET_LANG
    # `pair` marks a bilingual session and scopes the history + system prompt.
    # It never decides direction -- target_lang alone does that, already chosen by
    # the browser's direction engine -- so a pair whose target isn't a member is
    # incoherent and is dropped rather than second-guessed.
    pair = parse_hints(data.get("pair"))
    pair = tuple(pair) if len(pair) == 2 and target_lang in pair else None
    about = str(data.get("about") or "")            # what the church says of this service (scripts/about_note.py)
    model = data.get("model") or DEFAULT_MODEL
    # What the translator is given beside Soniox's text, each its own switch:
    #   hear     -- the caption's own audio (models that take audio: Gemini)
    #   readings -- the extra ears' readings of the caption, as text
    # A saved "<model>+hears" (the first build of this) means hear=True.
    hear = bool(data.get("hear"))
    if hears_base(model):
        model, hear = hears_base(model), True
    readings_on = bool(data.get("readings")) and EARS_ENABLED
    model = _asked(model)
    speak = bool(data.get("tts")) and TTS_CAPABLE
    # A wording anchor for the model (translate_claude.anchored_turn). The app no
    # longer sends one -- the Live draft it came from was removed 2026-10-01 --
    # but research scripts still may. Absent (or empty) it changes nothing.
    # Bounded: a runaway anchor must not inflate the prompt.
    draft = (data.get("draft") or "").strip()[:600]
    # The Router's clue: Soniox's translation of a segment its checker doubted,
    # and why (translate_claude.FLAGGED_RULE). Rides in the draft slot. A line nobody was asked
    # about has none: the Model writes them all.
    # `before`: what is on the screen as this line comes, for the mark that belongs between them
    # (translate_claude.MARK_RULE); the answer's `mark` is what the model says of it.
    fl = data.get("flagged") if isinstance(data.get("flagged"), dict) else {}
    clue = str(fl.get("en") or "").strip()[:600]
    if clue or before_line(fl):
        draft = {**({"en": clue, "why": str(fl.get("why") or "")} if clue else {}),
                 **({"before": fl["before"]} if before_line(fl) else {})}
    # Soniox's per-word confidence, one entry per word of `text`. Only the model
    # sees the brackets it produces; history, replay guard and recorder keep `text`.
    conf = data.get("conf")
    # Not for models the hint misleads: Haiku 5.5 left flagged words untranslated
    # in the English ("obtain mânuirea", "come with mulțime") and fell from 12 to
    # 9 of 22 planted mis-hears with it (validation/results/2026-10-07-haiku-5-5/).
    model_text = (unsure_turn(text, conf) if isinstance(conf, list) and model not in NO_UNSURE_HINT
                  else text)
    tts_opts, match = _matched(data, _tts_opts(data, target_lang))   # Settings › Voice › Voiceprint match
    speak = speak and _voice_can(tts_opts, target_lang)
    stream_lag = _stream_wanted(data, tts_opts) if speak else None
    clause_lag = _clauses_wanted(data, tts_opts) if speak else None
    clause_tags = bool(data.get("voice_tags"))      # Settings › Voice › Expression tags
    clause_due = _num(data.get("voice_due_s"))      # seconds until the page would play it
    output = str(data.get("voice_out") or "")       # the output of this computer it is said on
    # Expression (CT_EL_EXPRESSION): the translator may lead its reply with a delivery tag
    # for the voice (translate_claude.VOICE_TAG_NOTE). Asked for only when the
    # reply will be spoken by a model that reads tags -- otherwise the prompt is
    # exactly what it was and there is nothing to take off.
    expressive = (speak and EL_EXPRESSION and clause_lag is None
                  and tts_opts["provider"] == "elevenlabs"
                  and el_takes_tags(tts_opts["el_model"]))
    # What the recorder files each clip under: the line that was spoken came
    # from THIS source text, into THIS language. One sentence of the batch is
    # one clip, so the source is the batch's -- the honest attribution, and the
    # one that lets a saved transcript sit source beside translation.
    rec_meta = {"src": text, "lang": target_lang, "t_in": t_in, "fit": data.get("voice_fit"), "out": output,
                "web": data.get("voice_seg") is not None, "matched": match["name"] if match else None}

    # voice_cap: the page takes this batch's audio on its socket (aron/voice.py), so
    # the answer ends at "final".
    voice_out = None
    if data.get("voice_cap") is not None and voice is not None:
        try:
            voice_out = voice.out(aron_voice.cap_id(data.get("voice_cap")), data.get("voice_seg"))
        except ValueError:
            raise ValueError("voice_cap") from None

    if not text:
        def _empty():
            if voice_out is not None:
                voice_out.put(None)
            yield json.dumps({"type": "final", "text": "", "seconds": 0}) + "\n"
        return _empty()

    hist, history = _context(target_lang, pair)
    # What this reply may not simply restate: the captions already given in this
    # direction. Its head is judged against them before it is shown, spoken or
    # stored -- see translate_claude.ReplayGuard.
    same_way = [(src, tgt) for src, tgt, lang in history if lang == target_lang]
    replay = ReplayGuard([tgt for _, tgt in same_way], text, [src for src, _ in same_way])
    # A caption that was begun while its sentence was being said (aron/pipeline/early.py): the model writes the rest
    # of it, and `onward` makes the two one text again, which is what is shown, said and kept.
    onward = None
    if isinstance(data.get("early"), dict) and data["early"].get("up"):
        up = str(data["early"]["up"])
        onward = Onward(up)
        draft = {**(draft if isinstance(draft, dict) else {}),
                 "early": {"screen": early_note.screen([tgt for _, tgt in same_way], up), "up": up, "whole": True}}
    # A reply that copies the Router's clue (FLAGGED_RULE, in this call's user
    # turn) is cut where the clue begins -- see translate_claude.clue_at.
    clued = bool(clue)
    # keep False: a line may be asked of several at once, and whoever asks says what is kept of it
    # for the next (history_add).
    keep = data.get("keep") is not False
    # A reply that only repeats what was said is no translation, and is neither shown nor spoken: whoever asks has another
    # model do it (aron/pipeline/pump.py). may_stay: unless one has left the words so already, or they are in that language.
    may_stay = bool(data.get("may_stay"))
    # The TTS worker's in-queue and its stop flag, reachable from guarded() below.
    tts_ctl = {"in": None, "cancel": threading.Event(), "handed": False}

    def generate():
        t0 = time.time()
        full = ""
        body = ""          # `full` short of the Router's clue, if the model copied it
                           # in: all of the reply that is ever judged, shown or kept
        skip = None if replay.armed and not onward else 0      # leading chars of `body` that replay earlier
                                             # captions; None = not judged yet
        shown = 0          # chars of body[skip:] already emitted as a caption delta
        fed = 0            # chars of body[skip:] already handed to TTS
        tts_pending = ""   # accumulated NOT-yet-sent-to-TTS tail
        audio_started = False
        suppressed = False # the reply turned into a refusal/meta note -- stop
                           # revealing and speaking it mid-stream (see below)
        # Takes the voice tag off before the text reaches `full`, so the caption,
        # the history and everything downstream of them never see one.
        tags = VoiceTagFilter() if expressive else None
        head = MarkBefore() if before_line(draft) else None     # and the mark before the line, which is the engine's

        # Per-sentence TTS runs on a background worker so an ElevenLabs call
        # (0.5-1s each) never stalls the caption deltas. Sentences go in FIFO
        # and ready NDJSON lines (audio_chunk, or a stage-tagged tts error --
        # _safe_tts_chunk never raises) come out FIFO, so clips keep sentence
        # order. TTS_SEM inside _safe_tts_chunk still bounds how many clips are
        # in flight at the provider server-wide. The client already accepts delta /
        # audio_chunk / error lines in any interleaving; only "final" must be
        # (and stays) last.
        tts_in = tts_out = None
        if speak:
            tts_in, tts_out = queue.Queue(), voice_out or queue.Queue()
            tts_ctl["in"] = tts_in
            cancel = tts_ctl["cancel"]

            if clause_lag is not None:
                # Clauses: every sentence goes into the clause buffer the moment
                # it is complete (so a clip can be cut as soon as its words are
                # in); a reader then speaks, in order, each part that heads a clip.
                parts = queue.Queue()

                def _clause_feeder():
                    cap, at = data.get("voice_of"), 0      # the caption these are from, and how far into it they are
                    while True:
                        sentence = tts_in.get()
                        if sentence is None or cancel.is_set():
                            parts.put(None)
                            return
                        begins = at + len(sentence) - len(sentence.lstrip())
                        at += len(sentence)
                        parts.put(_clause_push(sentence, tts_opts, clause_lag, clause_tags, clause_due, output,
                                               (cap, begins) if cap else None))

                def _clause_worker():
                    while True:
                        part = parts.get()
                        if part is None:
                            tts_out.put(None)
                            return
                        lines = _clause_tts_lines(part, tts_opts, rec_meta)
                        for line in lines:
                            if cancel.is_set():
                                lines.close()
                                break
                            tts_out.put(line)

                threading.Thread(target=_clause_feeder, daemon=True).start()

            if stream_lag is not None:
                # The continuous voice: every sentence goes into the open
                # connection the moment it is complete; a reader takes the audio
                # out in order. The other path's single worker would wait out each
                # sentence's audio before handing over the next.
                pushed = queue.Queue()

                def _tts_feeder():
                    while True:
                        sentence = tts_in.get()
                        if sentence is None or cancel.is_set():
                            pushed.put(None)
                            return
                        try:
                            pushed.put((sentence, _stream_push(sentence, tts_opts, stream_lag, output)))
                        except (RuntimeError, OSError) as exc:
                            pushed.put((sentence, exc))

                def _tts_worker():
                    while True:
                        item = pushed.get()
                        if item is None:
                            tts_out.put(None)
                            return
                        sentence, clip = item
                        if isinstance(clip, Exception):
                            print(f"[tts] ERROR: {clip}", flush=True)
                            tts_out.put(json.dumps({"type": "error", "stage": "tts",
                                                    "error": str(clip)}) + "\n")
                            continue
                        lines = _safe_tts_chunk(sentence, tts_opts, rec_meta, stream_lag, clip)
                        for line in lines:
                            if cancel.is_set():
                                lines.close()
                                break
                            tts_out.put(line)

                threading.Thread(target=_tts_feeder, daemon=True).start()

            def _tts_worker_clips():
                while True:
                    sentence = tts_in.get()
                    if sentence is None:                # shutdown sentinel
                        tts_out.put(None)
                        return
                    if cancel.is_set():                 # the page gave up: speak nothing more
                        continue
                    # One sentence now produces MANY lines, pushed as the audio
                    # arrives. One worker means sentences never overlap, so a
                    # sentence's chunks stay contiguous and in order.
                    lines = _safe_tts_chunk(sentence, tts_opts, rec_meta, stream_lag)
                    for line in lines:
                        if cancel.is_set():
                            lines.close()
                            break
                        tts_out.put(line)

            threading.Thread(target=_clause_worker if clause_lag is not None
                             else _tts_worker if stream_lag is not None
                             else _tts_worker_clips, daemon=True).start()

        # Hands on whatever of the reply is new since the last call -- to the
        # caption as a delta, to TTS as whole sentences -- from `skip` on. The part
        # before `skip` restates captions already given and goes to neither.
        def _reveal():
            nonlocal shown, fed, tts_pending, audio_started
            visible = body[skip:]
            lines = []
            if len(visible) > shown:
                lines.append(json.dumps({"type": "delta", "text": visible[shown:],
                                         **({"mark": head.mark} if head and head.mark is not None and not shown else {})}) + "\n")
                shown = len(visible)
            if tts_in is not None and len(visible) > fed:
                tts_pending += visible[fed:]
                fed = len(visible)
                complete, tts_pending = _split_complete_sentences(tts_pending)
                if complete.strip():
                    audio_started = True
                    tts_in.put(complete)
            return lines

        def _own():                 # what the model wrote: of a caption that was begun before, what comes after the beginning
            return after(body[skip:], len(units(onward.up))) if onward else body[skip:]

        # Same streaming contract for every provider (yields text chunks, raises
        # RuntimeError on API failure) -- provider is decided by model name.
        translate_fn = _provider_for(model)
        used_model = model          # what actually answered, for the latency books
        heard_cache = []            # the hearing call's cache counters (another thread's)
        audio_req = data.get("audio") or {}
        # Hearing: the caption's own audio rides beside Soniox's text, for a model
        # that takes audio. No clip (another STT path, a reconnect, a stretch
        # already scrolled out) means the same model on the text alone.
        hearing = hear and is_gemini_model(model)
        clip = _hears_clip(audio_req) if hearing else None
        if hearing and clip is None:
            print("[mt ] hears: no audio for this caption -> text only", flush=True)
        ear_names = set(data.get("ears") or extra_ears.EARS)
        packet_ids = [p for p in (data.get("packets") or []) if isinstance(p, int)]
        # the ears' texts of exactly this caption's packets (_ear_clues: one rule)
        try:
            ear_wait = max(0, min(1500, int(data.get("ear_wait_ms") or 0))) / 1000
        except (TypeError, ValueError):
            ear_wait = 0.0
        t_ears = time.monotonic()
        readings = _ear_clues(audio_req, packet_ids, ear_names, ear_wait) if readings_on and packet_ids else {}
        if ear_wait and readings_on and packet_ids:
            print(f"[mt ] ears: waited {time.monotonic() - t_ears:.2f}s (cap seal +{ear_wait:g}s)", flush=True)
        # The INPUT half of the [mt] pair: what the model is actually being asked to
        # translate this call. Printed BEFORE the call so it lands even if the call
        # is slow or fails, and right above the "[mt] Ns … -> out" line, so a giant
        # output can be read against the size of the input that produced it. A tiny
        # input beside a giant output would point at the model; a giant input beside
        # it points upstream (STT/segmentation). Full source only when asked.
        _dr = (f", {len(onward.up.split())} words up" if onward else f", flagged {draft['why']}" if clued else ", the mark before it too" if isinstance(draft, dict)
               else f", draft {len(draft)}c" if draft else "")
        _un = model_text.split("\n\n")[0].count("⟦")
        print(f"[mt ] IN [->{target_lang}] {len(text)} chars, {len(text.split())} words, "
              f"ctx {len(history)}{_dr}" + (f", unsure {_un}" if _un else "")
              + (f": {model_text.split(chr(10))[0]!r}" if CT_LOG_MT_INPUT else ""), flush=True)
        # The extra ears' readings, as the lab sent them: a numbered list after the
        # text (and before the audio note). Measured with a translator that hears
        # (43 of 47 mis-hears, no right word lost); a text-only translator gains
        # 2-3 and loses 1-3 right words. Sent whenever an ear is ticked, to any
        # translator (2026-10-08: the clue always goes when it is there).
        ears_note = ("\n\n" + WIT_NOTE.format(alts="\n".join(
            f"{k + 1}. «{r}»" for k, r in enumerate(readings.values())))) if readings else ""
        for n, r in readings.items():
            print(f"[mt ] ear: {extra_ears.EARS[n].label} heard {r!r}", flush=True)
        if readings_on and not readings:
            print("[mt ] ears: no reading in time", flush=True)

        def _call(fn, txt, m, **extra):
            return fn(txt, history=history, target_lang=target_lang, model=m,
                      draft=draft, pair=pair, expressive=expressive, about=about, **extra)
        try:
            stream = None
            if clip is not None:
                # One trip: the model hears the stretch and reads Soniox's text.
                # Its first word must come within HEARS_FIRST_S, or the caption
                # goes to HEARS_FALLBACK on the text alone -- an overloaded Gemini
                # (2026-10-07: 15-28 s calls for an hour) must not hold the room.
                def _heard():
                    # Runs on _first_within's worker: Gemini's cache counters are
                    # thread-local, so they are read here and carried back.
                    yield from _call(gemini_translate_stream, model_text + ears_note + "\n\n" + HEARS_NOTE,
                                     model, audio=clip)
                    heard_cache.append(gemini_cache_stats())
                try:
                    stream = _first_within(_heard(), HEARS_FIRST_S)
                    why = f"no first word in {HEARS_FIRST_S:g}s"
                except Exception as exc:                     # noqa: BLE001 -- any failure falls back
                    why = str(exc)[:120]
                if stream is None:
                    print(f"[mt ] hears: {why} -> {HEARS_FALLBACK} on the text", flush=True)
                    translate_fn = _provider_for(HEARS_FALLBACK)
                    used_model = HEARS_FALLBACK
                    stream = _call(translate_fn, model_text, HEARS_FALLBACK)
                else:
                    print(f"[mt ] hears: {(len(clip) - 44) / 32000:.1f}s of audio", flush=True)
            else:
                stream = _call(translate_fn, model_text + ears_note, model)
            for chunk in stream:
                chunk = drop_unsure_marks(chunk)
                if head:
                    chunk = head.feed(chunk)
                chunk = tags.feed(chunk) if tags else chunk
                full += onward.feed(chunk) if onward else chunk
                # A note of ours, copied in, is never caption text: `body` stops
                # where it begins, and a tail that may be its first words waits
                # for the next chunk. The rest of the stream is still read to its
                # end, for the cache and cost books.
                body = full[:clue_at(full, final=False) if clued else reply_cut_at(full, text, final=False)]
                if tags and tags.tag:
                    # Known before any of the reply's text is, so before its
                    # first sentence can reach the TTS worker that reads it.
                    tts_opts["el_tag"] = tags.tag
                # A refusal / meta-reply must never be shown or spoken. Once the
                # partial text trips the meta detector, stop here: emit no more
                # deltas and feed no more sentences to TTS. claude_strip_meta
                # blanks the final caption below, and that empty "final" replaces
                # whatever few words already streamed. Detection is early
                # (refusals lead with the marker) so TTS usually never starts.
                if not suppressed and claude_looks_like_meta(body):
                    suppressed = True
                    tts_pending = ""            # never speak the buffered tail
                if suppressed:
                    continue
                # Nothing is shown or spoken until the head is judged: a reply that
                # opens by restating earlier captions must reach neither the screen
                # nor the voice. An ordinary reply is judged at its third word.
                if skip is None:
                    skip = replay.cut(body, final=False)
                    if skip is None:
                        continue
                if not (shown or may_stay) and so_far_as_said(_own(), text, within=bool(onward)):
                    continue                            # the next word tells whether it is translating
                yield from _reveal()
                if tts_out is not None:
                    while True:                         # ship finished clips, never wait
                        try:
                            line = tts_out.get_nowait()
                        except queue.Empty:
                            break
                        yield line
        except RuntimeError as exc:
            print(f"[mt ] ERROR: {exc}", flush=True)
            if tts_in is not None:
                tts_in.put(None)   # let the worker exit; pending clips are moot
            yield json.dumps({"type": "error", "stage": "translate", "error": str(exc)}) + "\n"
            return
        if head:
            full += head.flush()
        if tags:
            last = tags.flush()
            full += onward.feed(last) if onward else last
        if onward:
            full += onward.flush()
        # Finished: the English opening words, or a copy in any language by its
        # length (translate_claude.clue_overrun) -- 2026-11-01's was in Romanian.
        body = full[:clue_cut_at(full, text, draft["en"]) if clued else reply_cut_at(full, text)]
        if skip is None:                  # the reply ended while still being judged
            skip = replay.cut(body, final=True)
        left = not (suppressed or may_stay) and as_said(_own(), text)
        if not (suppressed or left):
            yield from _reveal()
        # Cut since it was shown (reply_cut_at): what of it still waits for the voice is not said.
        gone = fed - len(body[skip:])
        if gone > 0:
            tts_pending = tts_pending[:max(0, len(tts_pending) - gone)]

        dt = time.time() - t0
        _bump_usage(claude_calls=1)
        stats = _stats(translate_fn, heard_cache)
        cache = _cache_state(stats)
        if stats:   # the cost box
            costs.llm(used_model, prompt=stats.get("prompt", stats["input"]), cached=stats["read"],
                      write=stats["write"], output=stats.get("output", 0), line="Backup" if data.get("backup") else None)
        # From here on the reply IS what follows `skip`: the caption, the history
        # entry and the voice all agree, so the next call is shown exactly what the
        # room was shown -- never a restatement it could learn to repeat.
        out = claude_strip_meta(body[skip:].strip())
        replayed = body[:skip].split()
        clue_cut = full[len(body):].split()
        # Still more than the caption after the cut (a short copied fragment):
        # dropped whole -- the page keeps Soniox's line (translate_claude.clue_tail).
        clue_dropped = bool(clued and out and clue_tail(out, text, draft["en"]))
        if clue_dropped:
            print(f"[mt ] WARNING: {used_model} ran past the caption on a sent-on line -- "
                  f"dropped, Soniox's line kept: {out[:100]!r}", flush=True)
            src = text if len(text) <= 60 else text[:59].rstrip() + "…"
            _server_warn(f"Router: {used_model} ran past the caption for «{src}»"
                         f" — dropped, Soniox's line kept", kind="clue")
            out = ""
        _note_latency(used_model, dt)
        if replayed:
            print(f"[mt ] replay: dropped {len(replayed)} leading word(s) restating earlier "
                  f"captions: {' '.join(replayed)!r}", flush=True)
        if clue_cut:
            did = "copied the Router's clue into its reply" if clued else "ran past the caption"
            print(f"[mt ] WARNING: {used_model} {did} -- "
                  f"cut {len(clue_cut)} word(s) before display: {' '.join(clue_cut)[:100]!r}",
                  flush=True)
            src = text if len(text) <= 60 else text[:59].rstrip() + "…"
            _server_warn((f"Router: {used_model} copied the clue into its reply to «{src}»" if clued else
                          f"{used_model} ran past the caption for «{src}»")
                         + f" — {len(clue_cut)} word(s) cut before display", kind="clue")
        print(f"[mt ] {dt:.1f}s [->{target_lang}] {used_model} (ctx {len(history)})"
              f" -> {out!r}", flush=True)
        if tags and (tags.tag or tags.dropped):
            print(f"[mt ] voice tag: {tags.tag or '-'}"
                  + (f" (removed, not spoken: {', '.join(tags.dropped)})"
                     if tags.dropped else ""), flush=True)
        # Runaway guard: an output many times its source's length is the model
        # over-generating (a recognised Scripture completed past what was said, a
        # hallucinated run). Keeping just THAT reply off the history is not enough:
        # the turns that led the model there stay, so every later call is asked
        # with the same bad examples, and nothing new is stored to push them out.
        # Observed 2026-09-25: six restating turns froze in place and every
        # caption for minutes restated the same prefix. So the context goes too --
        # a few captions without it cost far less than one poisoned. The over-long
        # caption itself still ships. Rare in practice: ReplayGuard strips the
        # commonest cause above, and the batch cap
        # (BATCH_MAX_CHARS) keeps one call from carrying minutes of sermon.
        ran_on = bool(out) and len(out) > RUNAWAY_RATIO * len(text) + RUNAWAY_SLACK
        if ran_on:
            with HISTORY_LOCK:
                hist.clear()
            print(f"[mt ] WARNING: output {len(out)}c vs source {len(text)}c is "
                  f"disproportionate -- not stored, history cleared (runaway guard)", flush=True)
        elif out and keep and not left:                     # the next would be shown how to leave its own untranslated
            with HISTORY_LOCK:
                hist.append((time.monotonic(), text, out, target_lang))

        # The caption goes out HERE, before a single byte of audio, because it is
        # already authoritative: the model has finished and `out` will not change.
        # It used to be emitted last, after the whole batch had been synthesized,
        # which made the request -- and therefore the client's one-batch-at-a-time
        # gate -- last as long as the SPEECH did. Soniox generates at about
        # realtime, so a batch took roughly as long to process as it took to say,
        # and the pipeline could never catch up: measured at 7.0s held per call
        # against 0.9s of actual model time, with the room 13s behind. Now the
        # next translation starts while this batch is still being spoken.
        #
        # Audio lines continue AFTER this one and the stream ends when the last
        # of them has gone. A client that only wants text is finished at `final`
        # and may simply stop reading.
        yield json.dumps({"type": "final", "text": out, "seconds": round(dt, 1),
                          "cache": cache,
                          **({"replayed": len(replayed)} if replayed else {}),
                          **({"clue_cut": len(clue_cut)} if clue_cut else {}),
                          **({"clue_dropped": True} if clue_dropped else {}),
                          **({"runaway": True} if ran_on else {}),
                          **({"as_said": True} if left else {}),
                          **({"tag": tags.tag} if tags and tags.tag else {}),
                          **({"mark": head.mark} if head and head.mark is not None else {}),
                          # the ears' readings the translator was given (shown under the source)
                          **({"ears": readings} if readings and used_model == model else {})}) + "\n"

        if left:
            return                     # guarded() stops the voice, should it have begun
        if speak and out:
            if tts_pending.strip():
                # Flush whatever tail never hit a terminal (e.g. no trailing
                # punctuation) -- the pipeline above only ships COMPLETE
                # sentences as they're detected.
                tts_in.put(tts_pending)
            elif not audio_started:
                # Nothing was ever split off as a complete sentence (e.g. a
                # very short reply) -- synthesize the whole thing now.
                tts_in.put(out)

        if tts_in is not None:
            tts_in.put(None)       # end of sentences: drain the worker fully
            if voice_out is not None:
                tts_ctl["handed"] = True      # the rest goes on the page's socket
                return
            while True:
                line = tts_out.get()
                if line is None:
                    break
                yield line

    def guarded():
        # The page aborts a call it has given up on (a stall before "final", the
        # audio deadline after it): the generator is closed at its next yield and
        # never reaches the sentinel. Without this the TTS worker went on
        # synthesizing -- and recording -- sentences nobody would hear (and a
        # resend then spoke them again), and then waited on its queue forever.
        try:
            yield from generate()
        finally:
            if tts_ctl["in"] is not None and not tts_ctl["handed"]:
                tts_ctl["cancel"].set()
                tts_ctl["in"].put(None)
            if voice_out is not None and not tts_ctl["handed"]:
                voice_out.put(None)            # nothing more will be spoken

    return guarded()


def early_draft(data):
    """How the Model would go on from what is on the wall, of a sentence that is still being said
    (aron/pipeline/early.py): {"text", "mark"?}, or {"error"}. It is no turn of the context: the whole caption will be."""
    text = (data.get("text") or "").strip()
    target_lang = (data.get("target_lang") or "").lower()
    if not text or target_lang not in TARGET_LANGUAGES:
        return {"error": "nothing to translate"}
    pair = parse_hints(data.get("pair"))
    pair = tuple(pair) if len(pair) == 2 and target_lang in pair else None
    model, told = _asked(hears_base(data.get("model") or DEFAULT_MODEL) or data.get("model") or DEFAULT_MODEL), data.get("early") or {}
    _, history = _context(target_lang, pair)
    up = str(told.get("up") or "")
    early = {"screen": early_note.screen([tgt for _, tgt, lang in history if lang == target_lang], up), "up": up,
             "newest": told.get("newest")}
    flagged = data.get("flagged")
    head = MarkBefore() if before_line(flagged) else None      # with the mark that belongs before it
    draft = {"early": early, **({"before": flagged["before"]} if head else {})}
    fn, t0, out = _provider_for(model), time.time(), ""
    try:
        for chunk in fn(text, history=history, target_lang=target_lang, model=model, draft=draft, pair=pair,
                        about=str(data.get("about") or "")):
            out += head.feed(chunk) if head else chunk
        out += head.flush() if head else ""
    except RuntimeError as exc:
        return {"error": str(exc)}
    stats = _stats(fn)
    if stats:
        costs.llm(model, prompt=stats.get("prompt", stats["input"]), cached=stats["read"], write=stats["write"],
                  output=stats.get("output", 0), line="Early start")
    out = drop_unsure_marks(out).strip()
    if claude_looks_like_meta(out):
        out = ""
    if as_said(out, text):
        return {"error": "not translated"}
    print(f"[mt ] {time.time() - t0:.1f}s [->{target_lang}] {model} early, {len(text.split())} words -> {out[-80:]!r}", flush=True)
    return {"text": out, **({"mark": head.mark} if head and head.mark is not None else {})}


def route_check(data):
    """The Router's answer to a segment the engine asks about (aron/transcript.py)."""
    if not HAS_OPENAI_KEY:
        return {"route": False, "err": "no OPENAI_API_KEY"}
    ro, en = (data.get("ro") or "").strip(), (data.get("en") or "").strip()
    if not ro or not en:
        return {"route": False}
    ctx = [c for c in (data.get("ctx") or []) if isinstance(c, dict)][-router_gate.SL_CTX:]
    conf = data.get("conf") if isinstance(data.get("conf"), list) else None
    limit = ROUTER_TIMEOUT_MS / 1000
    # The mark before it, asked at the same moment (scripts/join_judge.py): 12 ms more than the two questions alone.
    join = router_gate.submit(join_judge.doubt, data["join"], limit) if isinstance(data.get("join"), dict) and JOIN_JUDGE == "on" else None
    t0 = time.monotonic()
    out = router_gate.decide(ro, en, ctx, timeout=limit, th=ROUTER_TH,
                             conf=conf, unsure=ROUTER_UNSURE, div=ROUTER_PRONOUN,
                             src=data.get("src_lang") or None, tgt=data.get("lang") or None, about=str(data.get("about") or ""))
    if join:
        try:
            out["join"] = (join.result(timeout=max(0.0, limit + 0.2 - (time.monotonic() - t0))) or {}).get("s")
        except Exception as exc:                          # noqa: BLE001 -- no opinion: the mark stays
            print(f"[rt ] the mark before it: {type(exc).__name__}", flush=True)
        out["ms"] = round(1000 * (time.monotonic() - t0))
    print(f"[rt ] {out['ms']}ms bad {out.get('bad')} sens {out.get('sens')} sl {out.get('sl')}"
          f" div {out.get('div')} low {out.get('low')}" + (f" join {out.get('join')}" if join else "")
          + f" -> {out['why'] or 'keep'}: {en[:60]!r}", flush=True)
    return out


def quote_check(data):
    """The quotation judge's answer to the lines the engine asks about (aron/transcript.py)."""
    if not HAS_OPENAI_KEY or QUOTE_JUDGE == "off":
        return {"act": ""}
    lines = [c for c in (data.get("lines") or []) if isinstance(c, dict)]
    at = data.get("at")
    if not isinstance(at, int) or not 0 <= at < len(lines) - 1 or len(lines) > 40:
        return {"act": ""}
    out = router_gate.quote_check(lines, at, timeout=ROUTER_TIMEOUT_MS / 1000)
    print(f"[qt ] {out['ms']}ms qin {out.get('qin')} -> {out['act'] or 'open'}"
          f" ({QUOTE_JUDGE}): {(lines[-1].get('en') or '')[:60]!r}", flush=True)
    return out


def _turn(data):
    """(whose context, its source, its translation, the language), or None when it is not one to keep."""
    src, tgt = (data.get("src") or "").strip(), (data.get("tgt") or "").strip()
    target_lang = (data.get("target_lang") or DEFAULT_TARGET_LANG).lower()
    if not src or not tgt or target_lang not in TARGET_LANGUAGES:
        return None
    pair = parse_hints(data.get("pair"))
    return "-".join(sorted(pair)) if len(pair) == 2 and target_lang in pair else target_lang, src, tgt, target_lang


def history_add(data):
    """One more turn of the translators' running context: False when the body is not one to keep."""
    turn = _turn(data)
    if turn is None:
        return False
    with HISTORY_LOCK:
        HISTORY[turn[0]].append((time.monotonic(), *turn[1:]))
    return True


def history_fix(data):
    """A caption's last mark is another one, now that the next is there (aron/pipeline/joins.py): in its turn
    of the context too, if it is still there."""
    turn = _turn(data)
    if turn is None:
        return False
    key, src, tgt, lang = turn
    with HISTORY_LOCK:
        turns = HISTORY.get(key) or ()
        for i in reversed(range(len(turns))):
            if turns[i][1] == src and turns[i][3] == lang:
                turns[i] = (turns[i][0], src, tgt, lang)
                return True
    return False


def _pin_status():
    with PIN_LOCK:
        return list(PIN_STATUS)
