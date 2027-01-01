"""A safety net under the sentences that go on and on: their caption begins before they have ended (Config.early).

A unit is as long as its sentence, and until it has ended the wall says nothing. Most end soon
enough, but at Pronto people wait more than seven seconds 12 times in ten minutes, at Lento 20 times.
So once the oldest word that is not up was said LONG_MS ago, the Model is asked for the caption of
what has been said so far, and all of it but its last word goes up; and once more where the sentence
goes on for as long again. That is 7 of 100 captions at Pronto and 17 at Lento, and hardly anybody
waits seven seconds then.

When the unit is cut it goes to the translator as ever (pump.py), whole, with what of its caption
is up, and the Model writes the rest. The unit stays one: one row, one caption, one clip of the
voice, and nothing people have read is changed. The price is that a sentence goes on from where it
was begun, whatever it turns out to be: at Pronto 4 of 100 passages read worse for it, and 2 better.

It was first built to begin at 3.5 s, with what two drafts in a row agreed on. That touched 25 of 100
captions, 19 of 100 passages read worse and 2 better, and it took 1,900 drafts an hour instead of 130
(validation/results/2026-12-30-long-captions).

What is up never ends on a short word: short words lean on what follows ("of |", "that |"), and
long ones land. That needs no list of words, so it holds in every language. Where the verb comes
last (VERB_LAST) nothing begins early: most languages want it sooner than it is said.

One Early for each translator (a Pump), which its pipeline lets look whenever something was heard,
an answer came, or it is time (Pipeline.begin_early).
"""
import collections
import re

from .. import js
from .cut import COMMAS
from .joins import Line
from .model import Cap
from .packets import ENDS

LONG_MS = 5500                     # a word that is not up so long after it was said: the draft is asked for, and is there half a second later
FIRST = 3                          # words that go up at the first step: with one or two there is nothing to read yet, and they bind the rest
SHORT = 3                          # letters of a word that what is up does not end on
WAIT_MS = 2500                     # a draft is not waited for longer
FAILS = 2                          # drafts of one unit that may fail before no more of it are asked for
RATE = 40                          # captions by which it is told how much of what was said a caption's words hold
# The object stands before its verb in more than half of the sentences of each (41 languages parsed by
# hand, 2026-12-30), or in all their kin: hi ja ko ta te tr ur 94-100%, fa 97, af 90, eu 86, nl 63,
# de 60, hu 51. In Hindi, Turkish, Korean and Hungarian early beginnings were read, and read badly.
VERB_LAST = set("af az bn de eu fa gu hi hu ja kk kn ko ml mr nl pa ta te tr ur".split())

_MARKS = re.compile(f"[{ENDS}{COMMAS}]+[\"'’”“»」)\\]]*$")
_OPEN = re.compile(f"\\s*[{COMMAS}.。।۔…]+$")
_FIRST = re.compile(f"^[\\s{ENDS}{COMMAS}]+")
_HANGUL = re.compile("[\uac00-\ud7af]")
_TIGHT = re.compile(f"^[{ENDS}{COMMAS}”»)\\]’」]")       # what follows the word before it without a space


# ---- the text of a caption, in units: words, or in a script without spaces its characters ------------
def units(t):
    return [t[a:b] for a, b in js.unit_spans(t)]


def _key(u):
    return "".join(c for c in u.lower().replace("ş", "ș").replace("ţ", "ț") if js.letnum(c))


def same(a, b):
    """How many units two texts have in common from the start: their marks may differ."""
    n = 0
    for x, y in zip(units(a), units(b)):
        if _key(x) != _key(y):
            break
        n += 1
    return n


def front(t, n):
    """Its first n units."""
    spans = js.unit_spans(t)
    return t[:spans[min(n, len(spans)) - 1][1]] if n > 0 and spans else ""


def after(t, n):
    """What comes after its first n units."""
    spans = js.unit_spans(t)
    return t[spans[n][0]:] if n < len(spans) else ""


def mark(u):
    """The marks a unit ends with, or in a script without spaces the text up to it."""
    m = _MARKS.search(u)
    return m[0] if m else ""


def settle(t):
    """Without the short words it ends on, unless a mark stands there."""
    w = js.words(t)
    while w and not js.unspaced(w[-1]) and not mark(w[-1]) and js.letters(w[-1]) * (2 if _HANGUL.search(w[-1]) else 1) <= SHORT:
        w.pop()
    return " ".join(w)


def joined(a, b):
    """Two parts of one text: a space between them where one belongs, and one mark where both have one."""
    a, b = a.rstrip(), re.sub(rf"\s+(?=[{ENDS}{COMMAS}])", "", b.strip())
    if not a or not b:
        return a or b
    marks = ENDS + COMMAS
    if a[-1] in marks and b[0] in marks:
        if a[-1] in ENDS or a[-1] == b[0]:
            b = b[1:].lstrip()
        else:
            a = a[:-1]
    if not b:
        return a
    return a + ("" if _TIGHT.match(b) or js.unspaced(a[-1]) or js.unspaced(b[0]) else " ") + b


def repeats(up, reply, final=True):
    """How many units at the front of a reply say again what is up: all of it, or its last two and more.
    None: not known yet, while more of the reply is to come."""
    have, got = [_key(x) for x in units(up)], [_key(x) for x in units(reply)]
    if not final:
        got = got[:-1]                                   # the newest unit may go on
    for k in ([len(have)] if have else []) + list(range(min(len(have), 8), 1, -1)):
        if len(got) >= k:
            if got[:k] == have[-k:]:
                return k
        elif not final and got == have[-k:][:len(got)]:
            return None
    return 0


class Onward:
    """A reply that goes on from what is up, as it comes in, made the whole caption's text: what is up first,
    then the rest."""

    def __init__(self, up):
        self.up, self._held, self._going = up, "", False

    def feed(self, chunk):
        if self._going:
            return chunk
        self._held += chunk
        n = repeats(self.up, self._held, final=False)
        if n is None or not after(self._held, n + 1):    # a word is read whole before what goes before it is known
            return ""
        return self._go(n)

    def flush(self):
        """The reply is over."""
        return "" if self._going else self._go(repeats(self.up, self._held))

    def _go(self, n):
        rest = after(self._held, n) if n else self._held.lstrip()
        self._going = True
        if rest.strip() in ("", "0"):                    # nothing is missing
            return self.up
        return joined(self.up, rest) + rest[len(rest.rstrip()):]


# ---- what is heard, and the draft ----------------------------------------------------------------------
class Said:
    """What is heard and not cut yet. ends, said: of each unit, where it ends in the text and when it was
    said (epoch ms); sure: how many there are before the newest word, which may become another; newest: that
    word; words: how many words the sure ones are."""
    __slots__ = ("text", "ends", "said", "sure", "newest", "words")

    def __init__(self, heard):
        self.text = heard.full
        self.ends = [b for _, b in js.unit_spans(self.text)]
        self.said = heard.each(self.text, len(self.text), "said", lambda n, o: n > o, js.unit_spans)
        pieces = heard.pieces()
        end = pieces[-2][1] if len(pieces) > 1 else 0
        self.sure = sum(b <= end for b in self.ends)
        self.newest, self.words = js.trim(self.text[end:]), js.measure(self.text[:end])

    def upto(self):
        return js.trim(self.text[:self.ends[self.sure - 1]]) if self.sure else ""


class Begun:
    """What of a unit's caption is up as the unit is cut. n: the caption's number; steps: [[epoch ms, units up by then]];
    joined: what became of the mark before it (joins.py)."""
    __slots__ = ("n", "text", "steps", "joined")

    def __init__(self, n, text, steps, joined):
        self.n, self.text, self.steps, self.joined = n, text, steps, joined

    def asks(self):
        """For the translator."""
        return {"up": self.text, "whole": True}


class Early:
    def __init__(self, pump):
        self._p, self._pump = pump._p, pump
        self._rate = collections.deque(maxlen=RATE)      # (units said, units of the caption), of the newest
        self._call = None
        self.forget()

    def forget(self):
        """The next unit's begins with nothing."""
        self.up, self.n, self.steps = "", 0, []          # what is up; the caption's number, once some is
        self._row = self._target = self._band = self._t = self._line = self._joined = None
        self.again()

    def again(self):
        """What was heard is heard once more (Pipeline._unhear): what is up stays."""
        if self._call is not None:
            self._p.unask(self._call)
        self._call, self._was, self._draft, self._fails = None, "", None, 0       # _draft: one that came: (letters of the words it was made from, its text, the mark before it, its joins.Line)

    def learned(self, src, text):
        """A caption is whole: so many units were said for so many of its own."""
        a, b = len(js.unit_spans(src)), len(js.unit_spans(text))
        if a and b:
            self._rate.append((a, b))

    def look(self, h, target, band):
        """A draft that came goes up; and one is asked for where people have waited long. In how many ms to look again, or None."""
        if self._draft:
            self._show(h, target, band)
        old, text = self._old(h), h.upto()
        if old is None:
            return None
        if old < LONG_MS:
            return LONG_MS - old
        if self._call is None and self._fails < FAILS and h.words > FIRST and text != self._was and not self._busy():
            self._ask(h, text, target)
        return None

    def _old(self, h):
        """How long ago the oldest word that is not up was said, or None."""
        said, own = (sum(x[k] for x in self._rate) for k in (0, 1))
        rate = max(.3, min(3.5, said / own)) if len(self._rate) >= 5 and own else 1.0
        first = min(h.sure, js.js_round(len(js.unit_spans(self.up)) * rate))
        at = next((t for t in h.said[first:h.sure] if t is not None), None)
        return None if at is None else self._p.wall - at

    def _busy(self):
        """The caption before is still being written: how the screen ends is not known."""
        return not self._pump.still()

    # ---- the draft --------------------------------------------------------------------------------
    def _ask(self, h, text, target):
        p, pair, letters, joins = self._p, self._p.cfg.pair(), js.letters(text), self._pump._home.joins
        self._was, line = text, Line(target, h.said[:h.sure], p.wall, joins.anew(peek=True), text)
        before = None if self.up else joins.before(line)
        self._call = p.ask("early", {"text": text, "target_lang": target, "model": p.cfg.model, **({"pair": pair} if pair else {}),
                                     "early": {"up": self.up, "newest": h.newest}, **({"flagged": {"before": before}} if before else {}), **p.cfg.told()},
                           WAIT_MS, lambda d, late: self._came(letters, line, d))

    def _came(self, letters, line, d):
        self._call = None
        reply = d.get("text") if isinstance(d, dict) and "error" not in d else None
        if not isinstance(reply, str):
            self._fails += 1
        elif js.has_letnum(reply) and js.trim(reply) != "0":
            self._draft = letters, joined(self.up, after(reply, repeats(self.up, reply))), d["mark"] if isinstance(d.get("mark"), str) else None, line
        self._p.begin_early()

    def _show(self, h, target, band):
        """All of the draft goes up but its last word, and no comma or full stop after that: whether one belongs there, who writes the rest will know."""
        (letters, draft, before, line), self._draft, have = self._draft, None, len(js.unit_spans(self.up))
        text = _OPEN.sub("", settle(front(draft, len(js.unit_spans(draft)) - 1)))
        if not self.up:
            text = _FIRST.sub("", text)                  # a mark at its front is the caption's before
        if same(self.up, text) < have or len(js.unit_spans(text)) <= have or js.measure(text) < FIRST:
            return
        if not self.up:
            self._line, self._joined = line, self._pump._home.joins.put(line, text, before)
        self._put(text, target, band, letters, next((x for x in h.said if x is not None), None))

    def _put(self, text, target, band, made, t):
        p, home = self._p, self._pump._home
        first = not self.up
        if first:
            p.caps += 1
            self.n, self._row = p.caps, p.live_row()
            self._target, self._band, self._t = target, band, t
            p.note_spoken(f"s{self.n}", p.direction.src)
        self.up = text
        self.steps.append([js.js_round(p.wall), len(js.unit_spans(text))])
        p.cutter.floor = max(p.cutter.floor, made)       # the unit is not cut before what these words were written from
        n, where = self._row.j["n"], () if band is None else (band,)
        p.emit("draft", n, text, *(() if band is None else (target, band)))
        p.emit("caption", "early", f"s{self.n}", text, target, None, self._t, n, *where)
        if first:
            p.seam(text, target, home)                   # the caption before goes on into this one

    # ---- the unit is cut ------------------------------------------------------------------------------
    def take(self):
        """The unit, whole, is on its way to the translator: what of its caption is up (Begun), or None."""
        got = Begun(self.n, self.up, self.steps, self._joined) if self.up else None
        self.forget()
        return got

    def over(self):
        """The unit was cut, or what was heard is gone, and nobody writes the rest. What is up stays, as a caption."""
        if self.up:
            p, home, row, n = self._p, self._pump._home, self._row, self._row.j["n"]
            seg, text, target, band = f"s{self.n}", self.up, self._target, self._band
            p.done(row, None, target, band, tgt=text, cap=seg, by=p.cfg.model, why="translator", early=self.steps)
            p.emit("shown", seg, [])
            p.emit("caption", "final", seg, text, target, row.j.get("src"), self._t, n, *(() if band is None else (band,)))
            home.commits.note(text)
            home.last = Cap(self.n, row, target, text, band)
            home.joins.up(home.last, row.j.get("src") or "")
            home.joins.wrote(self._line, True, self._joined)
        self.forget()
