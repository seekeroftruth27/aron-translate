"""The Attendant: which Bible verse is in focus (scripts/verse_detect.py).
"""
import os
import queue
import threading

import verse_detect
from synthesize import get_session as _get_http_session
from aron.config import _env_on


# ---- The Attendant: which Bible verse is in focus (scripts/verse_detect.py) ----
# Is the speaker citing a verse ("Ioan 1:1", a bare "versetul 4" after a chapter
# he named), alluding to one, or reading Scripture right now? Models name the
# verse; no Bible text is kept. Off until Settings switches it on (Wall ›
# Attendant), or from the start with CT_VERSE=1. It reads Soniox's words on
# /stt-stream as they are drafted (a confirmed word comes ~4.7 s after it is
# spoken, a draft ~0.5 s), in small packets, with its model calls in parallel,
# and only reports: to the page on the channel (`attendant`), and CT_VERSE_WEBHOOK, if
# set, gets each event as a JSON POST. What to do with an event (arm
# ProPresenter, show the verse) is the listener's business.
#   CT_VERSE          1: on from the start (Settings can still switch it)
#   CT_VERSE_WEBHOOK  URL to POST each event to (optional)
#   CT_VERSE_MEMORY   the scratchpad file (default <project>/recordings/verse_memory.json)
#   CT_VERSE_MODEL    names a new passage: gpt-6-sol (OpenAI key) by default, else
#                     claude-haiku-5-5 (Anthropic key)
#   CT_VERSE_BLIND_MODEL  the rare blind check after a citation ("is he reading what he
#                     named?"): claude-opus-5-5 (Anthropic key), else CT_VERSE_MODEL
#   CT_VERSE_TRACK_MODEL  follows a known passage from memory: gpt-6-sol (OpenAI key)
#   CT_VERSE_TEXT     on (default): fetch the passage's text and track with one Luna call a
#                     packet (Sol only until the text is here); off: Sol tracks from memory
#   CT_VERSE_BIBLE    a getBible translation for the verse text (e.g. cornilescu); unset:
#                     CT_VERSE_RECITE_MODEL (gpt-6-luna) recites the verses from memory
#   CT_VERSE_TRANSLATION  the translation's name for the reciter (e.g. Cornilescu)
#   CT_VERSE_GATE     luna (default with an OpenAI key): a Luna decision on each packet
#                     ("is Scripture coming? enough to name it?"); off: no gate
#   CT_VERSE_FOCUS    on (default): a reading goes active only after he brings the text into
#                     focus ("versetul 4", "să citim") or asks for it; else it stays armed
#   CT_VERSE_SEATED   on (default): "please be seated" ends a reading at once
#   CT_VERSE_IDLE     segment (default): at rest, a packet a clause (the Router's cadence);
#                     words: every 6 words
#   CT_VERSE_READ_EARLY  digits (default): a number starts the reader alongside the gate;
#                     alert: also every alert packet (2.21; Sol's calls cost the most)
#   CT_VERSE_STILL    with CT_VERSE_TEXT: "is he still reading?" in the same call (text,
#                     plain or off); CT_VERSE_STILL_TH (0.5) is where he has stopped
#   CT_VERSE_REQUEST_WORDS  the church's own "please project it" phrases, comma-separated
#                     (optional: the reader hears such requests anyway, a second or so later)
VERSE = None
VERSE_ON = False
VERSE_RUN = None            # the Dispatcher: the detector's calls on a few threads
_VERSE_Q = queue.Queue(maxsize=200)
VERSE_WEBHOOK = os.environ.get("CT_VERSE_WEBHOOK", "").strip()
VERSE_WATCHERS = []         # fn(ev) for each event: the channel, once it is made


def _verse_emit(ev):
    for fn in VERSE_WATCHERS:
        fn(ev)
    print(f"[vrs] {ev['level']} {ev['type']} {ev.get('how') or ev.get('state')} {ev['ref']}"
          + (" cited" if ev.get("cited") else ""), flush=True)      # a reference only, never the sermon
    if VERSE_WEBHOOK:
        try:
            _VERSE_Q.put_nowait(ev)
        except queue.Full:
            pass


def _verse_worker():
    """The webhook, in order; and a tick every second (alerts lapse, silence pauses
    a reading and then ends it)."""
    while True:
        try:
            ev = _VERSE_Q.get(timeout=1)
        except queue.Empty:
            if VERSE is not None and VERSE_ON:
                VERSE.tick()
            continue
        try:
            _get_http_session().post(VERSE_WEBHOOK, json=ev, timeout=3,
                                     headers={"User-Agent": "ChurchTranslate/1.0"})
        except Exception as exc:
            print(f"[vrs] webhook error: {str(exc)[:120]}", flush=True)


def _verse_how():
    if not verse_detect.reader():
        return ""
    parts = [f"verses named by {verse_detect.MODEL}"]
    if verse_detect.BLIND_MODEL != verse_detect.MODEL:
        parts.append(f"checked blind by {verse_detect.BLIND_MODEL}")
    if VERSE and VERSE.text:
        src = (f"getBible {verse_detect.BIBLE}, else " if verse_detect.BIBLE else "") + \
            f"{verse_detect.RECITE_MODEL} reciting"
        parts.append(f"followed with the text ({src})")
    elif VERSE and VERSE.track:
        parts.append(f"followed by {verse_detect.TRACK_MODEL}")
    if VERSE and VERSE.gate:
        parts.append(f"after a {verse_detect.DECIDE_MODEL} gate")
    return ", ".join(parts)


def _verse_start():
    """Make the detector (once) -> "" or why it cannot run."""
    global VERSE, VERSE_RUN
    if not verse_detect.reader():
        return "needs an Anthropic or OpenAI key"
    if VERSE is None:
        mem_path = os.environ.get("CT_VERSE_MEMORY") or os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "recordings", "verse_memory.json")
        os.makedirs(os.path.dirname(mem_path), exist_ok=True)
        VERSE = verse_detect.VerseDetector(_verse_emit, memory=verse_detect.Scratchpad(mem_path))
        VERSE_RUN = verse_detect.Dispatcher(VERSE)
        threading.Thread(target=_verse_worker, daemon=True).start()
        print(f"[vrs] Attendant ready: {_verse_how()}", flush=True)
    return ""


class _VerseChunker:
    """One stream's Soniox messages -> the Attendant's packets: the draft words as
    well as the confirmed ones, a few at a time (verse_detect.Packetizer)."""

    def __init__(self):
        self.pk = verse_detect.Packetizer()

    def tokens(self, toks):
        end = self.pk.tokens(toks)
        if VERSE is None or not VERSE_ON:
            return
        if VERSE.request_words:              # the church's request phrases, before the words are final
            VERSE.hear(self.pk.wet())
        pkt = self.pk.take(VERSE.fast(), end)
        if pkt is not None:
            VERSE_RUN.packet(pkt)


if _env_on("CT_VERSE", "0"):
    VERSE_ON = not _verse_start()


def _verse_enable(on):
    """Settings' Attendant switch -> "" or why it cannot run."""
    global VERSE_ON
    err = _verse_start() if on else ""
    VERSE_ON = bool(on) and not err
    print(f"[vrs] Attendant {'on' if VERSE_ON else 'off'}" + (f" ({err})" if err else ""), flush=True)
    return err


def _verse_live():
    """The detector while the Attendant is on, else None."""
    return VERSE if VERSE_ON else None


def _verse_status(err=""):
    err = err or ("" if verse_detect.reader() else "needs an Anthropic or OpenAI key")
    return {"on": VERSE_ON and VERSE is not None, "how": _verse_how(), "err": err}
