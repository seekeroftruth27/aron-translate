"""What Soniox is told when one of the page's streams opens, and what else hears the
stream: the audio tap (a caption's own audio, for a translator that hears) and the extra ears
(scripts/ears.py), with their readings of each packet.
"""
import io
import json
import os
import re
import threading
import time
from collections import deque

import soundfile as sf

import about_note
import languages
from aron.pipeline.model import MAX_LANGS
from translate_claude import SOURCE_LANGUAGES
from witness_align import (packet_state as witness_state, reaches_end as witness_reaches_end,
                           stale as witness_stale)


# Cloud pipeline. STT is Soniox realtime only -- one stateless cloud call,
# multilingual (detects/handles any of its 60+ languages), so any source
# language needs no extra model. The server runs on just Flask + requests +
# soundfile -- nothing loads locally, and the live TTS path decodes nothing: the
# provider's own mp3 bytes are relayed straight to the browser as they arrive.
# Soniox's realtime model: stt-rt-v6. stt-rt-v5 is deprecated: from 2027-02-01 Soniox answers its
# requests with v6 (docs.soniox.com/stt/models, read 2026-12-24), which mis-hears less and shows each
# word about 0.35 s later (validation/results/2026-11-03-soniox-v6/). CT_SONIOX_MODEL may name another
# realtime model to try, which becomes the default and the Recognizer menu's second entry. A name
# that is not one (2026-11-29's .env read "stt-vt-6") or v5 is set aside: the stream uses v6, and the
# health light names the line to fix.
SONIOX_RT_DEFAULT = "stt-rt-v6"
SONIOX_RT_OLD = ("stt-rt-v5",)


def soniox_rt_model(name):
    """CT_SONIOX_MODEL as Aron uses it: (model, the name set aside, or "")."""
    name = (name or "").strip()
    if not name:
        return SONIOX_RT_DEFAULT, ""
    if re.fullmatch(r"stt-rt-[a-z0-9][a-z0-9.-]*", name) and name not in SONIOX_RT_OLD:
        return name, ""
    return SONIOX_RT_DEFAULT, name


SONIOX_RT_MODEL, SONIOX_RT_SET_ASIDE = soniox_rt_model(os.environ.get("CT_SONIOX_MODEL"))
SONIOX_RT_SET_ASIDE_WHY = (("is going (Soniox drops it in February 2027)" if SONIOX_RT_SET_ASIDE in SONIOX_RT_OLD else "is not a Soniox model")
                           if SONIOX_RT_SET_ASIDE else "")       # for the health light and the console
# The page's Recognizer menu: the stream opens on whichever of these the operator
# picked (hello's sx_model), the default otherwise; a saved pick of v5 opens as v6.
# One choice: the page shows no menu.
SONIOX_RT_CHOICES = list(dict.fromkeys([SONIOX_RT_DEFAULT, SONIOX_RT_MODEL]))
SONIOX_WS_URL = "wss://stt-rt.soniox.com/transcribe-websocket"
# Extra ears: streaming recognizers beside Soniox (scripts/ears.py), whose
# readings of each caption can ride to the translator as text
# (scripts/witness_align.py picks the stretch).
#
# Switched off 2026-10-07 (they trailed Soniox: every packet opened a fresh
# session and paid its handshake); back ON 2026-10-08 with one session per ear
# for the whole stream, sliced at each packet seal. An ear only runs when it is
# ticked. CT_EARS=0 is the whole switch -- /caps reports no ears (so the page
# draws none of its ear controls and sends none of its ear fields), and the
# stream and the translators ignore any that a stale page still sends. "Translator
# hears the caption" (Gemini taking the caption's own audio) is unaffected.
EARS_ENABLED = os.environ.get("CT_EARS", "1").strip().lower() not in ("0", "false", "no", "off")


def parse_hints(raw):
    """Normalize a language-hint request into a list of at most five valid codes.

    Accepts a list, a comma-separated string, or a single code; "auto" and
    anything not in SOURCE_LANGUAGES is dropped, as are duplicates. The result's
    LENGTH is what the rest of the pipeline switches on: 0 = auto-detect,
    1 = a pinned one-way hint, 2 = a bilingual pair with automatic direction,
    3 to 5 = the room's languages, each translated into all the others (Soniox
    only hears them: the translators write every caption)."""
    if isinstance(raw, str):
        raw = raw.split(",")
    elif not isinstance(raw, (list, tuple)):
        raw = [raw] if raw else []
    out = []
    for h in raw:
        code = str(h or "").strip().lower()
        if code and code != "auto" and code in SOURCE_LANGUAGES and code not in out:
            out.append(code)
    return out[:MAX_LANGS]


def _soniox_lang_config(hints):
    """The language half of a Soniox config, of a stream's config.

    Language identification is switched on for auto (as before) and for a PAIR,
    where it is load-bearing rather than cosmetic: the browser's direction engine
    decides which way to translate each unit from the per-token `language` field,
    and without LID those tokens carry none. A single pinned hint deliberately
    still leaves it off, exactly as before -- that path has no direction to
    decide, so this is not the place to change what it sends."""
    config = {}
    if hints:
        config["language_hints"] = list(hints)
    if len(hints) != 1:
        config["enable_language_identification"] = True
    return config


# Soniox exposes three endpoint controls and the app historically sent only one.
# Measured here on synthesised Romanian (6 sentences x 3 runs, end-of-speech to
# the '<end>' token, over a 2.5s trailing silence):
#
#   max_endpoint_delay_ms  700 / 1300 / 2200  ->  0.34s / 0.32s / 0.31s
#   endpoint_latency_adjustment_level 0/1/2/3 ->  0.31s / 0.21s / 0.15s / 1.70s
#   endpoint_sensitivity  -0.5 / 0 / +0.5 / +1 -> 0.33s / 0.32s / 0.32s / 0.31s
#
# Two things follow. max_endpoint_delay_ms is a CEILING (default 2000) and the
# detector fires far below it, so the Pace bar's pause value -- which is wired to
# it -- changes nothing on clean audio; it earns its keep on the browser-side
# idle timers instead. And level 1 is a real ~100ms win whose spread also
# TIGHTENS (0.19-0.45s -> 0.11-0.30s), with no extra endpoints and an unchanged
# transcript. Levels 2 and 3 contradict their own documentation ("higher values
# reduce endpoint latency more aggressively"): 2 goes bimodal and 3 is five times
# slower than 1. Level 3 is not broken though, it is PATIENT -- on a clip with a
# 0.9s pause inside each sentence it is the only level that does not split there
# (0 wrong splits, against 3 of 3 at levels 0, 1 and 2), which is a trade a
# hesitant preacher might want. All of it was measured on synthetic speech with
# digital silence; a real sanctuary has noise, breath and trailing filler, which
# is exactly the regime endpoint_sensitivity exists for and the regime this clip
# cannot reproduce. The knobs are on the panel to be settled on a Sunday rather
# than guessed at from a lab clip.
ENDPOINT_ADJUST_MAX = 3          # endpoint_latency_adjustment_level's maximum (Soniox's docs: 0-3)


def _endpoint_tuning(hello):
    """(level, sensitivity) from the browser's hello frame, clamped to the API's
    documented ranges. Junk degrades to 'unset' rather than raising: a bad knob
    must cost the service a tuning option, never the transcription itself."""
    try:
        level = int(hello.get("ep_adjust") or 0)
    except (TypeError, ValueError):
        level = 0
    try:
        sens = float(hello.get("ep_sens") or 0.0)
    except (TypeError, ValueError):
        sens = 0.0
    return (max(0, min(ENDPOINT_ADJUST_MAX, level)),
            round(max(-1.0, min(1.0, sens)), 2))


# ---- the audio tap: the caption's own audio, for a translator that hears ----
# The browser's PCM passes through stt_stream on its way to Soniox. Each stream
# keeps its last TAP_KEEP_S of it, counted from the stream's first byte -- the
# clock Soniox's own token times (start_ms / end_ms) run on, since Soniox times
# exactly the bytes it is sent. So a caption's word times, read in the browser,
# name the same stretch here. Every stream gets a fresh id, sent to the browser
# before any token; a translator's call that names another stream's id gets no audio,
# which is what keeps a reconnect from pairing a caption with the wrong clip.
TAP_KEEP_S = 90
HEARS_PAD_BEFORE_MS = 200     # onset only: a longer lead-in hands the model the previous caption's last words
HEARS_PAD_AFTER_MS = 100      # the last word's tail; more lets the next caption's first word in
HEARS_MAX_MS = 30000          # a runaway span (a merged batch) is trimmed to its end
HEARS_FIRST_S = float(os.environ.get("CT_HEARS_FIRST_S") or "2.5")   # blank in .env.example = default


class _AudioTap:
    def __init__(self, tap_id, sample_rate):
        self.id, self.rate = tap_id, sample_rate
        self.lock = threading.Lock()
        self.buf = bytearray()
        self.base = 0                     # bytes dropped off the front so far
        self.ears = {}                    # the stream's extra ears (scripts/ears.py), by name
        self.packets = {}                 # packet id -> {ear: {"ev": Event, "text": str}}
        self.packet_meta = {}             # packet id -> (sealed at, monotonic; text; prev; earlier)

    def feed(self, data):
        with self.lock:
            self.buf += data
            extra = len(self.buf) - TAP_KEEP_S * self.rate * 2
            if extra > 0:
                extra -= extra % 2
                del self.buf[:extra]
                self.base += extra

    def clip(self, start_ms, end_ms):
        """WAV bytes for [start_ms, end_ms) of the stream, 16 kHz mono, or None
        when the stretch has scrolled out of the buffer or never arrived."""
        bpm = self.rate * 2 / 1000.0
        with self.lock:
            have = (self.base + len(self.buf)) / bpm
            end_ms = min(end_ms, have)
            a = int(start_ms * bpm) // 2 * 2 - self.base
            b = int(end_ms * bpm) // 2 * 2 - self.base
            if a < 0 or b - a < int(0.3 * self.rate) * 2:
                return None
            pcm = bytes(self.buf[a:b])
        return _wav16k(pcm, self.rate)


def _wav16k(pcm, rate):
    """s16le mono PCM -> 16 kHz WAV bytes (Gemini bills audio by the second, not
    the byte, so this only shrinks the upload: 48 kHz -> 16 kHz by averaging
    each run of three samples, a crude but sufficient low-pass for speech)."""
    import numpy as np
    x = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    if rate % 16000 == 0 and rate > 16000:
        k = rate // 16000
        x = x[: len(x) // k * k].reshape(-1, k).mean(axis=1)
        rate = 16000
    out = io.BytesIO()
    sf.write(out, x.astype(np.int16), rate, format="WAV", subtype="PCM_16")
    return out.getvalue()


# Per-packet ears. When the engine seals a packet (aron/soniox.py Source.packet), every ear
# is sliced there (ears.Ear.slice: the provider finalises what it has heard, on
# the session that stays open) and its reading of the packet is lined up out of
# its running transcript as soon as it has heard the packet out: its last word
# and a word past it (witness_align.packet_state). The text goes to the engine (the page
# shows it under the packet) and waits here for the translator (_ear_clues). An ear that has not
# heard the packet's end within PACKET_READ_S has nothing more to say about it.
PACKETS_KEEP = 80
PACKET_READ_S = 6.0
# An ear's partial changes every ~0.1-0.2 s and each lining-up costs 3-100 ms of
# CPU (Pi 5, 8-40 words) under the GIL the Soniox relay shares. Each ear is
# lined up again at most every PACKET_ALIGN_MIN_S, or four times as long as its
# last lining-up took: a Router packet (~5 words, ~3 ms) every tick, a long
# assembler row no more than a quarter of the time.
PACKET_ALIGN_MIN_S = 0.2
# A stretch that reaches the packet's last word but has no word past it yet (the
# speaker paused, or the ear is still on it) counts as whole -- sent without "…" --
# only once it has stood unchanged this long. An ear still on the word rewrites it
# every 0.1-0.2 s ("Domnului Iis" -> "Domnului Iisus Hristos").
PACKET_STABLE_S = 0.4
# How long the translator's call may wait, from a packet's seal, for each ear to reach its
# last word when it is asked to (ear_wait_ms; the Router's sent-on segments).
# Whole sermon, 27 meaning-changing mis-hears, gpt-6-sol-fast with all three
# ears: their readings as of seal +0.15 s (when the check returns) 21 right,
# +0.4 s 25, +0.7 s 26; without ears 20 (validation/results/2026-10-09-ear-sermon).
try:
    EAR_WAIT_MS = max(0, min(1500, int(os.environ.get("CT_EAR_WAIT_MS") or 700)))
except ValueError:
    EAR_WAIT_MS = 700


_EAR_LANG = [None]            # the language the ears last latched to (survives a stream restart)
EAR_LANG_WORDS, EAR_LANG_SHARE = 30, 0.75


def _ear_lang_latch(tap, lang):
    """-> feed(tokens): the language of Soniox's last EAR_LANG_WORDS final
    source words; when one holds EAR_LANG_SHARE of them and is not the ears'
    language, every ear switches to it (a pair's other side needs as much
    sustained speech before it takes over)."""
    recent = deque(maxlen=EAR_LANG_WORDS)
    cur = [lang]

    def feed(tokens):
        for t in tokens:
            if not t.get("is_final") or not t.get("language") or t.get("translation_status") == "translation":
                continue
            if t.get("text", "").startswith(" ") or not recent:     # a word's first piece
                recent.append(t["language"])
        if len(recent) < EAR_LANG_WORDS:
            return
        top = max(set(recent), key=recent.count)
        if top != cur[0] and recent.count(top) >= EAR_LANG_SHARE * len(recent):
            cur[0] = _EAR_LANG[0] = top
            for ear in tap.ears.values():
                ear.set_lang(top)
    return feed


def _start_packet_ears(tap, pid, text, prev, send):
    if not tap.ears:
        return
    for ear in tap.ears.values():
        ear.slice()
    if not text:
        return
    # text: the ear's reading once it has heard the packet out (packet_state);
    # partial: the best-lined-up stretch so far (what the Router sends when that is
    # all there is); reach: it gets to the packet's last word; since: when it last changed
    slots = {n: {"ev": threading.Event(), "text": "", "partial": "", "reach": False, "since": 0.0}
             for n in tap.ears}
    tap.packets[pid] = slots
    # The texts of the packets sealed before this one, newest last: a reading that
    # lines up with one of them better than with this packet is an ear running
    # behind, not its reading of this packet (witness_align.stale), and is dropped.
    earlier = [m[1] for m in list(tap.packet_meta.values())[-12:]]
    tap.packet_meta[pid] = (time.monotonic(), text, prev, earlier)
    for old in list(tap.packets)[:-PACKETS_KEEP]:
        tap.packets.pop(old, None)
        tap.packet_meta.pop(old, None)

    def run():
        t0 = time.monotonic()
        todo, seen, nxt = dict(tap.ears), {}, {}
        while todo and time.monotonic() - t0 < PACKET_READ_S:
            for n, ear in list(todo.items()):
                if time.monotonic() < nxt.get(n, 0.0):
                    continue
                snap = ear.snapshot()
                if seen.get(n) == snap:                  # nothing new heard: nothing to line up again
                    continue
                seen[n] = snap
                ta = time.monotonic()
                alt, settled = witness_state(text, snap, prev)
                if alt and witness_stale(alt, text, earlier):
                    alt, settled = None, False
                nxt[n] = time.monotonic() + max(PACKET_ALIGN_MIN_S, 4 * (time.monotonic() - ta))
                if alt and alt != slots[n]["partial"]:
                    slots[n].update(partial=alt, reach=witness_reaches_end(text, alt), since=time.monotonic())
                r = alt if settled else None
                if r:
                    slots[n]["text"] = r
                    slots[n]["ev"].set()
                    del todo[n]
                    try:
                        send(json.dumps({"packet_ear": n, "id": pid, "text": r}))
                    except Exception:
                        pass
            if todo:
                time.sleep(0.2)
        for n in todo:
            # Never moved on past the packet (the speaker paused): a stretch that
            # reaches the last word is still its reading; one that does not, nothing.
            if _slot_whole(slots[n]):
                slots[n]["text"] = slots[n]["partial"]
            slots[n]["ev"].set()
            try:
                send(json.dumps({"packet_ear": n, "id": pid, "text": slots[n]["text"]}))
            except Exception:
                pass
    threading.Thread(target=run, daemon=True, name=f"pkt-{pid}").start()


def _slot_whole(slot, alt=None):
    """Does the packet thread's stretch (or `alt`, if it is the same) reach the
    packet's last word and has it stood still for PACKET_STABLE_S?"""
    return (slot["reach"] and (alt is None or alt == slot["partial"])
            and time.monotonic() - slot["since"] >= PACKET_STABLE_S)


def _ear_clues(req, packets, names, wait_s=0.0):
    """{ear: its text of a caption's packets} -- the one rule for every path that
    translates (the Router's sent-on segments and the normal pipeline alike;
    2026-10-08): every named ear's text goes -- the same as Soniox's or
    not, and for a packet whose end the ear has not reached, the stretch it has
    so far, marked "…". Only an ear with nothing lined up for any of the packets
    is left out. Reads what the packet threads (_start_packet_ears) have lined up.

    wait_s > 0 (asked for the Router's sent-on segments): first wait,
    until each packet's seal + wait_s at most, for every ear to hear the packet
    out (its last word, and a word past it: witness_align.packet_state); an ear
    still short then is lined up once more here, on
    its newest text, so the reading is as fresh as the deadline allows."""
    tap = _tap_for(req)
    out = {}
    if tap is None:
        return out
    fresh = {}
    if wait_s > 0:
        for pid in packets:
            meta, slots = tap.packet_meta.get(pid), tap.packets.get(pid) or {}
            if not meta:
                continue
            for n in names:
                if n in slots:
                    slots[n]["ev"].wait(max(0.0, meta[0] + wait_s - time.monotonic()))
            for n in names:
                ear = tap.ears.get(n)
                if n in slots and not slots[n]["text"] and ear is not None:
                    alt, settled = witness_state(meta[1], ear.snapshot(), meta[2])
                    if alt and not witness_stale(alt, meta[1], meta[3]):
                        whole = settled or _slot_whole(slots[n], alt)
                        fresh[(pid, n)] = alt if whole else alt + " …"
    for n in names:
        parts = []
        for pid in packets:
            slot = (tap.packets.get(pid) or {}).get(n)
            if slot and slot["ev"].is_set() and slot["text"]:
                parts.append(slot["text"])
            elif (pid, n) in fresh:
                parts.append(fresh[(pid, n)])
            elif slot and slot["partial"]:
                parts.append(slot["partial"] + ("" if _slot_whole(slot) else " …"))
        alt = " ".join(parts).strip()
        if alt:
            out[n] = alt
    return out


_TAPS = {}                    # id -> _AudioTap, the newest few streams
_TAPS_LOCK = threading.Lock()
_TAP_SEQ = [0]


def _open_tap(sample_rate):
    with _TAPS_LOCK:
        _TAP_SEQ[0] += 1
        tap = _AudioTap(_TAP_SEQ[0], sample_rate)
        _TAPS[tap.id] = tap
        for old in sorted(_TAPS)[:-2]:
            del _TAPS[old]
    return tap


def _tap_for(req):
    try:
        return _TAPS.get(int(req["tap"]))
    except (KeyError, TypeError, ValueError):
        return None


def _hears_clip(req):
    """The caption's audio for a translator's call whose body has {"audio": {"tap", "s", "e"}}."""
    try:
        tap = _TAPS.get(int(req["tap"]))
        s, e = float(req["s"]), float(req["e"])
    except (KeyError, TypeError, ValueError):
        return None
    if tap is None or e <= s:
        return None
    # The caption's own stretch only. A longer lead-in (20 s heard more in the
    # lab) is NOT offered: in the app, with little history, gemini-3.6-flash
    # translated the whole 20 s onto one caption (2026-10-07, test server).
    start = max(s, e - HEARS_MAX_MS) - HEARS_PAD_BEFORE_MS
    return tap.clip(max(0.0, start), e + HEARS_PAD_AFTER_MS)


def soniox_auth():
    """The key, sent with the connection: in the handshake's Authorization header. Soniox
    deprecated the start request's api_key and refuses a connection whose key is only there
    from 15 January 2027 (docs.soniox.com/guides/authentication/migrate-websocket-authentication).
    Sending it here keeps it out of every message, so nothing that logs one can show it."""
    return {"Authorization": f"Bearer {os.environ['SONIOX_API_KEY']}"}


def _soniox_config(hello):
    """What Soniox is told when one of the page's streams opens, from the recognition plan:
    (config, hints, sample rate, how the log names it). The key is not in it: it goes with the
    connection (soniox_auth), the only way Soniox takes it from 15 January 2027."""
    hints = parse_hints(hello.get("hints") or hello.get("source"))
    sample_rate = int(hello.get("sample_rate") or 16000)
    endpoint_ms = int(hello.get("endpoint_ms") or 0)
    ep_adjust, ep_sens = _endpoint_tuning(hello)
    sx_model = hello.get("sx_model") if hello.get("sx_model") in SONIOX_RT_CHOICES else SONIOX_RT_MODEL
    # Soniox's own translation, asked for only under the model "none, fast", where
    # it IS the caption. Its tokens come back on the SAME stream tagged
    # translation_status="translation" (originals stay "original").
    translate_to = (hello.get("translate_to") or "").lower()
    config = {
        "model": sx_model,
        "audio_format": "pcm_s16le",
        "sample_rate": sample_rate,
        "num_channels": 1,
        "enable_endpoint_detection": True,   # '<end>' tokens mark phrase boundaries
    }
    config.update(_soniox_lang_config(hints))
    if endpoint_ms:                          # recognition plan (3 s) -> endpoint delay
        config["max_endpoint_delay_ms"] = max(500, min(3000, endpoint_ms))
    # The two detector knobs, off by default so the stream is byte-identical to
    # what it was before they existed -- which is what makes an A/B honest.
    if ep_adjust:
        config["endpoint_latency_adjustment_level"] = ep_adjust
    if ep_sens:
        config["endpoint_sensitivity"] = ep_sens
    # What the church says of the service, and the names in it: in 38 minutes of a vigil it heard 19 names wrong
    # without, 13 with one line about it, and 2 with every name typed (2026-12-29).
    context = about_note.context(hello.get("about"))
    if context:
        config["context"] = context
    # With a PAIR, Soniox's own two_way mode translates in whichever direction it
    # hears, which is why a direction flip never needs the socket re-handshaking
    # the way the one-way target does -- the config is already symmetric.
    # The engine's plan says which (pair); the v2 page's hello meant it by two hints.
    if translate_to and len(hints) == 2 and hello.get("pair", True):
        config["translation"] = {"type": "two_way",
                                 "language_a": hints[0], "language_b": hints[1]}
    elif (translate_to and translate_to != "auto" and [translate_to] != hints
          and translate_to in languages.HEARD):   # a caption-only language: Soniox can't write it
        config["translation"] = {"type": "one_way", "target_language": translate_to}
    xl = config.get("translation") or {}
    xl_note = ""
    if xl.get("type") == "two_way":
        xl_note = f", translating {xl['language_a']}<->{xl['language_b']}"
    elif xl:
        xl_note = f", translating ->{xl.get('target_language')}"
    # Name the endpoint tuning in the log only when it is NOT the default, so a
    # tuned Sunday is distinguishable from an untuned one in the console history
    # -- the whole point of the knobs is comparing one service against another.
    ep_note = ""
    if ep_adjust:
        ep_note += f", ep_adjust={ep_adjust}"
    if ep_sens:
        ep_note += f", ep_sens={ep_sens:+.2f}"
    if context:
        ep_note += f", told of the service ({len(context.get('terms', ()))} names)"
    return config, hints, sample_rate, f"[{sx_model}, hints={hints or 'auto'}, {sample_rate}Hz" + xl_note + ep_note + "]"


def _ears_wanted(hello):
    return (hello.get("ears") or ([hello["witness"]] if hello.get("witness") else [])) if EARS_ENABLED else []
