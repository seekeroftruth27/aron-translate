"""Where what is heard is cut into units for a translator.

Soniox's full stops and commas decide, the moment they are there: a full stop ends a unit of
three words or more, a comma one that has the Pace's `comma` words. Where neither comes, the
unit ends at `most` words, after the longest of them: short words lean on what follows and long
ones land ("un om bogat avea un ispravnic | care a fost"). That is all that is known of a
language here, but for a few words no sentence ends on (NO_END, TITLES), so every one goes by
the same rule. A classifier decided until 2026-12-30, and had learned Romanian and English.
Without it the captions come sooner and read as well (validation/results/2026-12-30-long-captions);
validation/v2/v2_cut.py has it, for the comparison with the v2 page.

Of a unit that goes on for long the beginning is up before it ends (early.py). It is never cut
before the words the wall has something of (`floor`).

A cut is made only of words heard: the finals from the cursor, and of the tentative tail
whatever wet ink allows (wet.py). The words beyond it are read only for what follows the last.
"""
import re

from .. import js
from .packets import ENDS

# The Pace bar's stops: `comma`, so many words before a comma ends a unit; `most`, so many words
# end it without one; `pause`, the silence that ends a unit (ms); `min`, the letters it takes to
# tell its language by (gate.py). Soniox's stop is its own segments (Config.soniox_cuts); this is
# for a language it does not write. At 12 words nine in ten of Pronto's would come within 4.5 s
# instead of 5.2, and read worse for it: of 57 passages cut otherwise 21 worse than before, 2 better.
PACE = [
    {"name": "Soniox", "comma": 3, "most": 18, "pause": 1300, "min": 20},
    {"name": "Pronto", "comma": 3, "most": 18, "pause": 1300, "min": 20},
    {"name": "Moderato", "comma": 7, "most": 18, "pause": 1300, "min": 25},
    {"name": "Lento", "comma": 10, "most": 24, "pause": 2200, "min": 40},
]
# Words before any cut. Soniox puts a full stop wherever the speaker pauses, and with one or two words the Model cannot
# mend it ("He came to us. By night. Alone."): passages with such a unit read worse in half of the readings.
LEAST = 3

# Words that cannot end a sentence, Romanian and English: articles, prepositions, conjunctions,
# clitics, and nothing a real sentence ends on ("Așa e.", "I think so.").
NO_END = set(("un o unui unei unor niște acest această acești aceste acel acea acei acele "
              "al a ai ale alor de la în cu pe din pentru prin spre către fără până între dintre printre lângă despre asupra "
              "și sau dar iar însă ci că dacă deși fiindcă deoarece ca să nici ori precum încât "
              "îl îi le ne mă te se vă își îmi îți ți mi ni li va vor vom vei veți aș ar ați foarte prea "
              "a an the of to in on at for with from by as into onto than and but or nor because if while which who whose whom "
              "my your its our their very every each such whether although unless during among between through toward towards upon via per "
              "i'm you're we're they're he's she's it's that's there's what's gonna wanna").split(" "))
COMMAS = ",;:،؛，、；："
CLOSE = "[\"'’”“»」』)\\]）】》]*"
_MARK = re.compile(f"([{ENDS}{COMMAS}]){CLOSE}\\Z")
_NUMBER = re.compile(r"\d[.,;:]" + CLOSE + r"\Z")
_TERM = re.compile(f"[{ENDS}]{CLOSE}\\Z")
TURN_LETTERS, TURN_SHARE = 12, 0.8
# The marks of the word before, where they come after it: not a quotation mark that opens what follows.
LATE = re.compile(rf"(?:\s*[{ENDS}][\"']*|\s*[{COMMAS})\]）】]|[”’»」』》%％]|[\"'](?=[\s{ENDS}{COMMAS}]))*")


def with_marks(out, text, a, b):
    """text[a:b] comes next, after the pieces in out: the marks at its front are the last one's, and so is a vowel or
    a tone that stands by itself (Thai). The rest is a piece of its own."""
    if out and out[-1][1] == a:
        late = b if js.unspaced(text[a:b]) and not js.has_letnum(text[a:b]) else min(b, LATE.match(text, a).end())
        if late > a:
            out[-1], a = (out[-1][0], late), late
    if a < b:
        out.append((a, b))


# A full stop that ends no sentence: after an initial ("C. S. Lewis"), after letters with stops between them
# ("U.S."), after a title before a name, as Soniox writes them (in Romanian it writes them out); and after a
# number where that makes it an ordinal ("5. Mai").
_INITIALS = re.compile(r"(?:[^\W\d_]\.)+[^\W\d_]")
TITLES = set(("dr dra mr mrs ms st rev fr prof profa jr sr sra srta dott mme mlle mgr msgr hr hl bl sv szt sf dl d-na pr nr vs "
              "capt lt sgt св αγ डॉ د").split(" "))
ORDINALS = set("bs cs da de et fi hr hu is lv mk nb nn no pl sk sl sr tr".split(" "))
_CLAUSE = re.compile("[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff]")      # Thai, Lao, Burmese, Khmer: a space between two clauses, and no comma
# There the small words come behind the long one they belong to ("लड़के ने"), so a unit ends before a
# long word that follows a short one. In 41 languages parsed by hand these alone want it (2026-12-30).
SMALL_BEHIND = {"hi", "ur", "pa", "ja"}


def b_norm(w):
    """A word as the word lists have it."""
    w = w.lower().replace("ş", "ș").replace("ţ", "ț").replace("’", "'")
    return "".join(c for c in w if js.letnum(c) or c in "'-")


def _short(w, at, lang, nxt):
    """Is the full stop at w[at] the word's own, and no sentence's?"""
    x = w[:at].lstrip("\"'“”„«»‘([¿¡")
    return (len(x) == 1 and x.isupper() and x != "I" or bool(_INITIALS.fullmatch(x)) or x.lower() in TITLES
            or x[-1:].isdigit() and (lang in ORDINALS or nxt[:1].islower()))


def turn(text, letters, going=""):
    """Where another speaker begins: a sentence ended, and from there it is another language, with
    enough of one on either side to go by. 0: nowhere. letters: [(language, how many)] a word.
    going: the language of the unit before, whose speaker's the first words are however few: the
    end of a sentence cut at its comma. A phrase quoted in another language is none: in a bilingual
    service of three hours the language changed 53 times after a sentence's end, each a speaker's
    turn, and 7 times within one, each a quotation (2026-12-15)."""
    spans, own = js.word_spans(text), {}
    for k, (lang, n) in enumerate(letters):
        was = max(own, key=own.get, default=None)
        if (lang and was and lang != was and own[was] >= max(0 if was == going else TURN_LETTERS, TURN_SHARE * sum(own.values()))
                and _TERM.search(text[:spans[k - 1][1]]) and _goes_on(letters[k:], lang)):
            return spans[k - 1][1]
        if lang:
            own[lang] = own.get(lang, 0) + n
    return 0


def _goes_on(letters, lang):
    so_far = 0
    for x, n in letters:
        if x and x != lang:
            return False
        so_far += n
        if so_far >= TURN_LETTERS:
            return True
    return False


class Gap:
    """The place after a word of the pending text, and what is known of it. words, letters: how many
    there are up to it; stop, comma: the mark it has; silence: ms until the next word."""
    __slots__ = ("c", "word", "words", "letters", "stop", "comma", "last", "silence")

    def __init__(self, c, word, words, letters, stop, comma, last, silence):
        self.c, self.word, self.words, self.letters = c, word, words, letters
        self.stop, self.comma, self.last, self.silence = stop, comma, last, silence


class Heard:
    """The pending text as the cut rules read it: the finals from the cursor, then the
    tentative tail, and the tokens under both (finals: words.toks; the tail's offsets are into
    the raw tail, of which the first `skip` characters were sent already)."""

    def __init__(self, words, tail, tail_toks, skip, audio_ms):
        self.fin, fl = words.text, len(words.text)
        self.full, self.audio_ms = self.fin + tail, audio_ms
        self.segs = [(t.a - words.sent, t.b - words.sent, t) for t in words.toks if t.b > words.sent]
        self.segs += [(fl + max(0, t.a - skip), fl + t.b - skip, t) for t in tail_toks if t.b > skip]

    def _time(self, a, b):
        """The earliest start and latest end of the letter-bearing tokens under [a, b): a mark
        has its own, later time and is not speech."""
        s = e = None
        for ga, gb, t in self.segs:
            if gb <= a or ga >= b or not js.has_letnum(self.full[max(ga, a):min(gb, b)]):
                continue
            if t.s is not None and (s is None or t.s < s):
                s = t.s
            if t.e is not None and (e is None or t.e > e):
                e = t.e
        return s, e

    def pieces(self):
        """The words of all that is heard: where each begins and ends. In a script that has no spaces, what Soniox
        told one by one, each with the marks after it; a number or a name in other letters is one ("11.61", "YouTube")."""
        out, ends = [], sorted({b for _, b, _ in self.segs})
        for a, b in js.word_spans(self.full):
            if not js.unspaced(self.full[a:b]):
                out.append((a, b))
                continue
            for e in [x for x in ends if a < x < b and (js.unspaced(self.full[x - 1]) or js.unspaced(self.full[x]))] + [b]:
                with_marks(out, self.full, a, e)
                a = e
        return out

    def gaps(self, p):
        """The places in p where a unit may end."""
        spans, out, words, letters = self.pieces(), [], 0.0, 0
        for i, (a, b) in enumerate(spans):
            if b > len(p):
                break
            w, last = self.full[a:b], i == len(spans) - 1
            if not letters and not js.has_letnum(w):
                continue                                 # a mark that came late: the unit's before
            words, letters, m = words + js.measure(w), letters + js.letters(w), _MARK.search(w)
            stop = comma = False
            nxt = "" if last else self.full[slice(*spans[i + 1])]
            if m and not (last and b > len(self.fin) and _NUMBER.search(w)):           # "120.": it may go on ("120.5") until it is final
                lang = self.lang(a, b)
                stop = m[1] in ENDS or m[1] == ";" and lang == "el"                    # a Greek question
                if (b_norm(w[:m.start()]) in NO_END and not (stop and nxt[:1].isupper())        # "și." is a breath, not an end
                        or m[1] == "." and _short(w, m.start(), lang, nxt) or m[1] == "、" and lang == "zh"):
                    stop = m = False
                comma = bool(m) and not stop
            elif nxt and _CLAUSE.match(w[-1]) and self.full[b] in js.SPACES and _CLAUSE.match(nxt):
                comma = True
            e, silence = self._time(a, b)[1], None
            if e is not None:
                s = self.audio_ms if last else self._time(*spans[i + 1])[0]
                silence = None if s is None else max(0, s - e)
            out.append(Gap(b, w, words, letters, stop, comma, last, silence))
        return out

    def lang(self, a, b):
        return next((t.lang for ga, gb, t in self.segs if gb > a and ga < b and t.lang), "")

    def each(self, p, cut, key, better, spans=js.word_spans):
        """One value a word of p[:cut], from the tokens under it that bear a letter or a digit."""
        src, out = p[:cut], []
        for a, b in spans(src):
            v = None
            for ga, gb, t in self.segs:
                x = getattr(t, key)
                if gb <= a or ga >= b or x is None or not js.has_letnum(src[max(ga, a):min(gb, b)]):
                    continue
                if v is None or better(x, v):
                    v = x
            out.append(v)
        return out

    def said(self, p, cut):
        """When each word was said: its latest end."""
        return self.each(p, cut, "said", lambda n, o: n > o)

    def conf(self, p, cut):
        """Its least sure piece: one shaky syllable makes another word."""
        return self.each(p, cut, "conf", lambda n, o: n < o)

    def places(self, p, cut):
        """Where each word ended in the page's audio."""
        return self.each(p, cut, "at", lambda n, o: n > o)

    def starts(self, p, cut, spans=js.unit_spans):
        """Where each piece of it began that the Original may be cut at (js.unit_spans)."""
        return self.each(p, cut, "begun", lambda n, o: n < o, spans)

    def first(self, place):
        """The first word that ends after a place: where it begins, and its middle, or None."""
        t = next((t for a, b, t in self.segs if t.at is not None and t.at > place and None not in (t.s, t.e)
                  and js.has_letnum(self.full[max(a, 0):b])), None)
        return None if t is None else (t.at - (t.e - t.s), t.at - (t.e - t.s) / 2)

    def last(self):
        """Where the last word heard ends in the page's audio."""
        return max((t.at for a, b, t in self.segs if t.at is not None and js.has_letnum(self.full[max(a, 0):b])), default=0.0)

    def upto(self, p, place):
        """How much of p ends by there."""
        return max((b for (_, b), at in zip(js.word_spans(p), self.places(p, len(p))) if at is not None and at <= place), default=0)

    def langs(self, p, cut):
        return [x for x in self.each(p, cut, "lang", lambda n, o: False) if x]

    def letters(self, p, cut):
        """[(language, letters)] a word."""
        return list(zip(self.each(p, cut, "lang", lambda n, o: False), (js.letters(w) for w in js.words(p[:cut]))))

    def span(self, p, cut, tap):
        s = [v for v in self.each(p, cut, "s", lambda n, o: n < o) if v is not None]
        e = [v for v in self.each(p, cut, "e", lambda n, o: n > o) if v is not None]
        return {"tap": tap, "s": min(s), "e": max(e)} if s and e and tap is not None else None


def lands(gaps, i, lang):
    """How well a unit ends after gap i, where no mark says so: after a long word with a short one behind
    it, or (SMALL_BEHIND) before a long one that follows a short one; and the longer the speaker paused
    there, a tenth of a second for a letter, up to ten. In a script that has no spaces there are no words
    to go by, and the pause decides."""
    g, nxt = gaps[i], gaps[i + 1]
    paused = (g.silence or 0) / 100
    if js.unspaced(g.word):
        return paused
    a, b = js.letters(g.word), js.letters(nxt.word)
    return (b - a / 2 if lang in SMALL_BEHIND else a - b / 2) + min(10, paused)


class Cutter:
    """Where to cut the pending text p, given why it is looked at now: "size" (a word came),
    "endpoint" (Soniox heard a pause), "idle" and "hardidle" (nothing came), "stop"."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.floor = 0                                   # letters of p that the wall has something of (early.py)
        self.why = ""                                    # for the log: what decided, where no mark did

    def stop(self):
        return PACE[max(0, min(len(PACE) - 1, self.cfg.pace))]

    def again(self, reason):
        """One burst can close two units: after a cut, is what is left looked at once more?"""
        return reason == "size"

    def cut(self, reason, p, heard):
        self.why = ""
        if not js.has_letter(p):
            return 0
        if reason in ("stop", "hardidle"):
            return len(p)
        stop, gaps = self.stop(), heard.gaps(p)
        for g in gaps:
            enough = LEAST if g.stop or g.last and reason != "size" else stop["comma"]        # at a pause any mark will do
            if (g.stop or g.comma) and g.words >= enough and g.letters >= max(1, self.floor):
                return g.c                               # a number alone ("150.") goes with what follows
        if gaps and gaps[-1].words >= stop["most"]:
            open_ = [i for i, g in enumerate(gaps[:-1]) if g.words >= LEAST and g.letters >= self.floor]
            if open_:
                self.why = f"{stop['most']} words"
                return gaps[max(open_, key=lambda i: (lands(gaps, i, heard.lang(0, len(p))), i))].c
        return 0
