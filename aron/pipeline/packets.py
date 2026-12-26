"""Which words each caption is a translation of, and where a packet of the voice ends in it.

The operator reads the Original beside one language, row by row (app/static/shared/pairs.js). The record's rows
are what was heard, cut where the stream or the pace has it, and the captions are cut elsewhere: with three
languages or more each has a Soniox stream of its own, and a translator that is behind takes several rows in one
call. Until 2026-12-25 a caption stood beside the row its last word was said in: with three languages one in
eight had words of the row before it, or after. Every stream tells the same word at the same moment, though: of
1,566 words 4 began more than 0.06 s apart (they end less alike: the last before a pause up to 1.7 s). So the
words of any caption can be found in the Original:

    a row       at: where each of its words began, ms of the service's audio; in a script that has no spaces, its
                characters, and upto: how far into the text each goes
    a caption   packets: [{cap, of?, len, ends?, mid?, by?}], in the order they came. Most cells have one.
        of      where the first of its words began, and the last
        len     how much of the cell's text it is, in characters
        ends    after which of its characters a packet of the voice ends
        mid     [[end, place]]: of the ends inside it, where the last word before it began
        by      who translated it, with the Router on

A packet of the voice is what it says in one breath (scripts/voice_clauses.py): it ends at a full stop, and at a
comma where a long sentence is due. Where one ends is the voice's to say (clip). A language that is not spoken
goes by the same full stops, so its rows look alike.
"""
import collections
import re

from .. import js

ENDS = ".!?…。！？।॥۔؟"                                 # as scripts/languages.py SENTENCE_ENDS
_END = re.compile(rf"[{ENDS}](?:\s?»|[\"'’”“»」)\]])?(?=\s|$)")       # as aron/tts.py: how a caption is handed to the voice
_DONE = re.compile(rf"[{ENDS}][\"'’”“»」)\]]*$")
_CLAUSE = re.compile("[,;:—–،؛，、；：][\"'’”“»」)\\]]*$")
LONG, TOO_LONG = 40, 60            # a row of a language nobody says ends at a clause past so many words, or anywhere
VOICED = 12                        # a language is one the voice says while a clip of it was cut so few captions ago
NEAR, FAR = 0.15, 0.35             # how far from there, as a share of it, the original may show the end of a sentence:
#                                    where it shows more or fewer of them than the translation, and where as many
KEEP = 500                         # captions whose clips may still be told


def sentences(text):
    """How far the whole sentences at its front go, in characters; 0 where none ends."""
    return max((m.end() for m in _END.finditer(text)), default=0)


def across(text, ends, src, at):
    """[[end, place]]: where the last word before these ends of a caption began, going by the marks of what it
    translates. One the original does not show is left out. at: where each word of src began."""
    spans = js.unit_spans(src)
    if not ends or len(spans) != len(at):
        return []
    share, inner = [b / len(src) for _, b in spans], range(len(spans) - 1)
    stops, clauses = ([i for i in inner if x.search(src[slice(*spans[i])])] for x in (_DONE, _CLAUSE))
    off = lambda i, e: abs(share[i] - e / len(text))     # noqa: E731
    if len(stops) == len(ends) and all(off(i, e) <= FAR for e, i in zip(ends, stops)):
        return [[e, at[i]] for e, i in zip(ends, stops)]
    out, last = [], -1
    for e in ends:
        for marks in (stops, clauses):                   # a comma, where the other language has a full stop
            i = min((i for i in marks if i > last), key=lambda i: off(i, e), default=None)
            if i is not None and off(i, e) <= NEAR:
                out.append([e, at[i]])
                last = i
                break
    return out


def _snap(text, k):
    """The end of a word nearest to a character: the voice may have had it before a mark was set right."""
    return min((b for _, b in js.word_spans(text)), key=lambda b: abs(b - k), default=0) if k > 0 else 0


def _moved(was, text, e):
    """Where a place in a caption is, now that it reads otherwise: before the words that stayed, or after them."""
    if e >= len(was):
        return len(text)
    if text.startswith(was[:e]):
        return e
    return len(text) - len(was) + e if text.endswith(was[e:]) else _snap(text, e)


class _Packet:
    """One caption: as the record has it (told), and what that is worked out from."""

    def __init__(self, row, cap, text, lang, ends, at, src, by):
        self.row, self.text, self.lang, self.ends, self.src, self.at = row, text, lang, set(ends), src, at
        self.told = {"cap": cap, **({"of": [at[0], at[-1]]} if at else {}), "len": 0, **({"by": by} if by else {})}
        self.tell()

    def tell(self):
        t, ends = self.told, sorted(self.ends)
        mid = across(self.text, [e for e in ends if e < len(self.text)], self.src, self.at)
        t["len"] = js.length(self.text)
        for key, value in (("ends", [js.length(self.text[:e]) for e in ends]), ("mid", [[js.length(self.text[:e]), x] for e, x in mid])):
            if value:
                t[key] = value
            else:
                t.pop(key, None)

    def cut(self, at, size, last):
        """So many of its characters are in one clip, the last of that clip or not. True: it ends elsewhere than was
        thought."""
        a, z, was = _snap(self.text, at), _snap(self.text, at + size), set(self.ends)
        self.ends = {e for e in was if not a < e <= z} | ({z} if last else set())
        self.tell()
        return self.ends != was


class Packets:
    def __init__(self):
        self._of = collections.OrderedDict()             # caption -> its _Packet
        self._early = collections.OrderedDict()          # caption -> the clips told of it before it came
        self._words = collections.Counter()              # language -> how many since a row of it ended
        self._since = {}                                 # language -> captions since the voice cut a clip of it

    def begin(self):
        """Start: nothing goes on from before."""
        self._words.clear()
        self._since.clear()

    def add(self, into, row, cap, text, lang, at=(), src="", by=""):
        """A caption, at the end of its cell. at: where each word began that it translates, src; or nothing."""
        whole = sentences(text)
        ends = [whole] if whole else []
        if lang in self._since:
            self._since[lang] += 1
        self._words[lang] = len(js.words(text[whole:])) + (0 if whole else self._words[lang])
        if whole < len(text) and self._since.get(lang, VOICED) >= VOICED and self._words[lang] >= (LONG if _CLAUSE.search(text) else TOO_LONG):
            ends.append(len(text))
            self._words[lang] = 0
        p = self._of[cap] = _Packet(row, cap, text, lang, ends, at, src, by)
        for clip in self._early.pop(cap, ()):
            p.cut(*clip)
        into.setdefault("packets", []).append(p.told)
        while len(self._of) > KEEP:
            self._of.popitem(last=False)

    def clip(self, parts):
        """The voice cut a clip from these: [caption, from which of its characters, how many], in their order.
        Returns the rows with a caption that it ends elsewhere than was thought."""
        rows = []
        for k, (cap, at, size) in enumerate(parts):
            p, last = self._of.get(cap), k == len(parts) - 1
            if p is None:                                # a translator's: its voice begins before its last word is written
                self._early.setdefault(cap, []).append((at, size, last))
                while len(self._early) > KEEP:
                    self._early.popitem(last=False)
                continue
            self._since[p.lang] = 0
            if last:
                self._words[p.lang] = 0
            if p.cut(at, size, last) and p.row not in rows:
                rows.append(p.row)
        return rows

    def reads(self, cap, text):
        """A caption was set right, or corrected by hand. A packet that ended with it, or in it, still does."""
        p = self._of.get(cap)
        if p is not None:
            p.ends = {_moved(p.text, text, e) for e in p.ends} - {0}
            p.text = text
            p.tell()
