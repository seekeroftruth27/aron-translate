"""Quotation marks across captions.

Captions are cut mid-thought, so a quotation opens in one and closes, or doesn't, several
later, and its writers disagree on style. Here: one style a language; a closer with nothing
open is dropped; an opener still waiting after MAX_WORDS, longer than most passages are that
somebody reads out, is taken back out of the line that opened it. Only marks ever move, never
a word.
"""
import re

from .. import js

MAX_WORDS = 150                    # 60 until 2026-12-30: readings of 90 words lost their marks, though the Model closed them at their end (joins.py)
# Opener then closer; any other language takes English “…”. After a low „ a “ closes.
STYLE = {"ro": "„”", "pl": "„”", "hu": "„”", "de": "„“", "cs": "„“", "sk": "„“", "bg": "„“",
         "fr": "«»", "es": "«»", "it": "«»", "ca": "«»", "ru": "«»", "uk": "«»", "el": "«»", "no": "«»",
         "be": "«»", "kk": "«»", "ar": "«»", "fa": "«»",
         "ja": "「」", "zh-hant": "「」"}
MARKS = "\"“”„«»「」"
TURNED, _TURN = {"sl"}, str.maketrans("«»", "»«")        # Soniox writes these »…«
_GAP = js.SPACES + ".,;:!?"                              # after a closing mark
_BEFORE = js.SPACES + "([—–:"                            # before an opening straight one
_CLOSED = re.compile("[”“»」\"]" + js.S + "*\\Z")


def style(lang):
    return STYLE.get(lang, "“”")


def turned(text, lang):
    return text.translate(_TURN) if lang in TURNED else text


def _opens(text, j, open_now, low):
    """Whether the mark at j opens, with a quotation open before it or not."""
    c, before, after = text[j], text[j - 1] if j else " ", text[j + 1:j + 2] or " "
    if c in "„«「":
        return True
    if c == "“":                                         # after a word, before a gap: German „…“'s closer
        return not (before not in js.SPACES and after in _GAP) and not (open_now and (low or after in _GAP))
    return c == "\"" and before in _BEFORE and after not in _GAP


def without(text, mark, n):
    """Its n-th `mark` (from 0) taken out."""
    at = -1
    for _ in range(n + 1):
        at = text.find(mark, at + 1)
        if at < 0:
            return text
    return text[:at] + text[at + 1:] if at >= 0 else text


def ends(text, low):
    """Where a caption's marks reach past it: (the first opener it leaves open, the first closer
    with nothing before it to close), -1 for none."""
    stack, close = [], -1
    for j, c in enumerate(text):
        if c not in MARKS:
            continue
        if _opens(text, j, bool(stack), low):
            stack.append(j)
        elif stack:
            stack.pop()
        elif close < 0:
            close = j
    return stack[0] if stack else -1, close


def follow_source(text, src, lang):
    """A translator places marks by meaning and cannot see the next caption, so one that
    reaches past this must be one the source has: one it lacks is taken out, and its closer at
    the end of the line is put back. A quotation opened and closed inside stays."""
    if not text or src is None:
        return text
    s, t, out = ends(src, False), ends(turned(text, lang), style(lang)[0] == "„"), text
    for i in sorted((t[k] for k in (0, 1) if t[k] >= 0 and s[k] < 0), reverse=True):
        out = out[:i] + out[i + 1:]
    if s[1] >= 0 and t[1] < 0 and not js.has_letnum(src[s[1] + 1:]) and not _CLOSED.search(out):
        out = out.rstrip(js.SPACES) + "”"                # fix() turns it into the language's own
    return js.one_space(out)


def unopened(text, src, theirs, lang):
    """A line the Model wrote with the mark before it (joins.py): a quotation that it leaves open must be one that
    Soniox has opened there, in what was said or in its own translation of it. One it has not is taken out."""
    low = style(lang)[0] == "„"
    at = ends(turned(text, lang), low)[0]
    return js.one_space(text[:at] + text[at + 1:]) if at >= 0 and ends(src or "", False)[0] < 0 and ends(turned(theirs or "", lang), low)[0] < 0 else text


class Open:
    """The n-th opener of a caption, waiting for its closer, and the words since."""
    __slots__ = ("cap", "n", "words")

    def __init__(self, cap, n, words):
        self.cap, self.n, self.words = cap, n, words


class Quotes:
    """edit(cap, fn): a caption already on the wall, changed in place; whether anything was."""

    def __init__(self, edit, log):
        self._edit, self._log = edit, log
        self.open, self._waiting, self.shut = None, -1, False

    def take_back(self, o):
        mark = style(o.cap.lang)[0]
        if self._edit(o.cap, lambda t: without(t, mark, o.n)):
            self._log("info", "quote: took back an opening mark that was never closed")

    def _forget(self):
        self.take_back(self.open)
        self.open = None

    def fix(self, text, lang):
        """The caption as it should be shown. An opener it leaves waiting is bound to it by
        bind(), once there is a caption; `shut`, whether its first closer closed the quotation
        an earlier one left open."""
        self._waiting, self.shut = -1, False
        if not text:
            return text
        if self.open and self.open.cap.lang != lang:     # the direction flipped mid-quote
            self._forget()
        text, (opener, closer) = turned(text, lang), style(lang)
        out, opened, here = "", 0, -1                    # here: which of this caption's openers is open
        for j, c in enumerate(text):
            if c not in MARKS:
                out += c
            elif _opens(text, j, bool(self.open) or here >= 0, opener == "„"):
                if here >= 0:
                    out, opened, here = without(out, opener, here), opened - 1, -1
                elif self.open:
                    self._forget()
                here, opened, out = opened, opened + 1, out + opener
            else:
                if here >= 0:
                    here = -1
                elif self.open:
                    self.open, self.shut = None, True
                else:
                    continue                             # nothing to close
                out += closer
        out = js.one_space(out)
        if self.open:
            self.open.words += len(js.words(out))
            if self.open.words > MAX_WORDS:
                self._forget()
        if here >= 0:
            self._waiting = here
        return out

    def again(self, caps):
        """The marks at the end of the newest of these captions were set anew (joins.py): is a quotation open after it,
        and since when? caps: the text it ends, in one language."""
        low, found = style(caps[-1].lang)[0] == "„" if caps else False, None
        for k, cap in enumerate(caps):
            n = 0
            for j, c in enumerate(cap.text):
                if c not in MARKS:
                    continue
                if _opens(cap.text, j, found is not None, low):
                    found, n = (cap, n, j, k), n + 1
                else:
                    found = None
        if found is None:
            self.open = None
        elif self.open is None or (self.open.cap, self.open.n) != found[:2]:
            cap, n, j, k = found
            self.open = Open(cap, n, len(js.words(cap.text[j:])) + sum(len(js.words(x.text)) for x in caps[k + 1:]))

    def bind(self, cap):
        if self._waiting < 0:
            return
        pieces = cap.text.split(style(cap.lang)[0])
        at = len("x".join(pieces[:self._waiting + 1]))
        self.open, self._waiting = Open(cap, self._waiting, len(js.words(cap.text[at:]))), -1
        if self.open.words > MAX_WORDS:
            self._forget()

    def close_back(self, o, before, cap, shut, qin):
        """The quotation ended with the caption before: the mark moves there."""
        opener, closer = style(o.cap.lang)
        if before and js.trim(before.text).endswith(opener):
            self.take_back(o)                            # it only opened there: nothing quoted yet
        elif before:
            self._edit(before, lambda t: t if js.trim(t).endswith(closer) else t.rstrip(js.SPACES) + closer)
        if shut:
            self._edit(cap, lambda t: without(t, closer, 0))
        if self.open is o:
            self.open = None
        self._log("info", f"quote: closed on the caption before -- the newest is the preacher's own words ({qin})")
