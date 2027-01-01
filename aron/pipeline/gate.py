"""What may not reach the wall though it was said: tongues, words too unclear to make
captions of, a few words over and over, and (one way) what is already in the captions' language.

Speaking in tongues with no interpreter (1 Cor 14:28): Soniox always writes some language,
and a translator makes a confident caption of it. What gives it away is the language it is
tagged with, one nobody in the room speaks: a language Soniox does not know came out 97-99%
so, and not one word of some 110,000 in 29 recorded services did. Confidence is a backstop
for near-silence, below anything a real service gave.
"""
from .. import js
from . import seams, words

LID_MIN_CHARS = 40                 # a unit this long is enough to tell its language by
SAME_LANG_SHARE = 0.8
SHORT_SHARE, SHORT_TOKENS = 1, 3   # a shorter one must all agree, and not be a word or two
TONGUE_SHARE, TONGUE_LETTERS = 0.6, 12
UNCLEAR_CONF, UNCLEAR_WORDS = 0.08, 5
# In the hush between two speakers Soniox can write a few words over and over that nobody said: on
# 2026-12-27 up to 27 rows running, 0.4 s apart, four times in one service.
# Two are shown, for people do say a thing twice; the rest are held until something else is said.
REPEAT_WORDS, REPEATS_SHOWN, REPEAT_GAP_MS = 4, 2, 2500
# After tongues a short fragment is the same speech, not a quoted word: for this long the
# floor on letters is gone. A lone "Shalom" in a sermon still needs it.
TONGUE_STICKY_MS = 10000
# The room's languages: two or more ticked say them; one way says only the captions', so what
# is spoken is learned, and once learned is replaced only on far more evidence. At the same bar, 65% of
# a short service in tongues became the room's language and the Romanian was held.
HOME_WORDS, HOME_SHARE, HOME_SWAP_WORDS, HOME_SWAP_SHARE = 30, 0.6, 300, 0.8


def clear_language(text, langs, share):
    """The language a unit is in, when it is in one: (language, share, of how many, short)."""
    lang, _, total, part = words.lang_stats(langs)
    short = js.length(text or "") < LID_MIN_CHARS
    if part < (SHORT_SHARE if short else share) or (short and total < SHORT_TOKENS):
        return None
    return lang, part, total, short


def phrase(text):
    """What a unit says, once: ("good", "night") of "Good night. Good night.", or None where that is
    more than a few words."""
    w = [k for k in (seams.word_key(x) for x in js.words(text or "")) if js.has_letnum(k)]
    n = next((n for n in range(1, min(len(w), REPEAT_WORDS) + 1) if len(w) % n == 0 and w == w[:n] * (len(w) // n)), 0)
    return tuple(w[:n]) or None


class Gate:
    def __init__(self, home=""):
        self.home, self._tally, self._total, self._tongue_at = home, {}, 0, -1e9
        self._run = (None, 0, 0)                         # the words said last, how often running, and until when
        self.ticked = set()                              # earlier in this service: whoever spoke one speaks on

    def room(self, langs):
        if len(langs) >= 2:
            return set(langs)
        return {*langs, self.home, *self.ticked} if self.home else None

    def heard(self, langs, cfg):
        """Every unit while translating. True: the room's language is another now. Words in the
        captions' language do not count: a service may open with an announcement in it."""
        if cfg.targets_only or len(cfg.langs) >= 2:
            return False
        for x in langs or ():
            if x and x not in cfg.langs:
                self._tally[x] = self._tally.get(x, 0) + 1
                self._total += 1
        top = self._top(HOME_SWAP_WORDS, HOME_SWAP_SHARE) if self.home else self._top(HOME_WORDS, HOME_SHARE)
        if not top or top == self.home:
            return False
        self.home = top
        return True

    def _top(self, least, share):
        if self._total < least:
            return ""
        best, n = "", 0
        for x in self._tally:
            if self._tally[x] > n:
                best, n = x, self._tally[x]
        return best if n / self._total >= share else ""

    def tongues(self, letters, conf, cfg, now):
        """(why it is held, or None; the same when it would be, with the gate only watching)"""
        if (cfg.tongue_gate or "drop") == "off":
            return None, None
        held, room, tagged, out, strange = None, None if cfg.targets_only else self.room(cfg.langs), 0, 0, []
        for lang, n in letters or ():
            if lang:
                tagged += n
                if room and lang not in room:
                    out += n
                    strange.append(lang)
        floor = 1 if now - self._tongue_at < TONGUE_STICKY_MS else TONGUE_LETTERS
        if room and tagged >= floor and out / tagged >= TONGUE_SHARE:
            held = {"code": "tongue", "note": "(not a language of this service)",
                    "detail": f"{js.js_round(100 * out / tagged)}% {words.majority(strange)}"
                              + (" · after tongues" if floor == 1 else "")}
            self._tongue_at = now
        sure = [c for c in conf or () if c is not None]
        if not held and len(sure) >= UNCLEAR_WORDS:
            mean = js.mean(sure)
            if mean < UNCLEAR_CONF:
                held = {"code": "unclear", "note": "(not clear enough to translate)", "detail": "confidence " + js.to_fixed(mean, 2)}
        return (None, held) if cfg.tongue_gate == "watch" else (held, None)

    def repeats(self, text, said, wall):
        """The same few words again, straight after the last time, and shown twice already."""
        what, times = phrase(text), [t for t in said or () if t is not None]
        first, last = (min(times), max(times)) if times else (wall, wall)
        was, n, end = self._run
        n = n + 1 if what and what == was and first - end <= REPEAT_GAP_MS else 1
        self._run = (what, n, last)
        return {"code": "repeat", "note": "(repeated — not translated)", "detail": f"time {n}"} if n > REPEATS_SHOWN else None

    def same_language(self, text, langs, cfg):
        """One way only: what is already in the captions' language needs no translating. Too
        short to judge passes: a line that did not need it costs less than a silent gap."""
        if len(cfg.langs) >= 2 or js.length(text or "") < min(LID_MIN_CHARS, cfg.min_chars):
            return None
        got = clear_language(text, langs, SAME_LANG_SHARE)
        if not got or got[0] != cfg.langs[0]:
            return None
        return {"code": "same-lang", "note": "(already in " + cfg.name(cfg.langs[0]) + ")",
                "detail": f"{js.js_round(got[1] * 100)}% {got[0]}" + (" · short" if got[3] else "")}
