"""What Soniox has heard: one transcript that only grows, and one cursor into it.

A final token comes once and never changes; a tentative one may change, vanish or be
replaced, and is only ever shown. What is taken lies between the cursor and the cut, and
the cursor only rises, so nothing can be taken twice.
"""
import collections

from .. import js


class Token:
    """One final token: where it lies (a to b), when it was said (s to e, ms of the stream's
    audio; `said`, epoch ms; `begun` and `at`, the places in the page's audio where it begins and ends),
    how sure Soniox was and in what language."""
    __slots__ = ("a", "b", "s", "e", "said", "begun", "at", "conf", "lang")

    def __init__(self, a, b, tk, said, at=None):
        self.a, self.b, self.s, self.e, self.said, self.at = a, b, tk.get("start_ms"), tk.get("end_ms"), said, at
        self.begun = at if None in (at, self.s, self.e) else at - (self.e - self.s)
        self.conf, self.lang = tk.get("confidence"), tk.get("language")


class Words:
    """Places are counted from the session's start. Only what is not yet taken is kept."""

    def __init__(self):
        self.sent, self.text, self.toks, self._last = 0, "", collections.deque(), " "
        self.langs = []                                  # of the tokens since the last row was sealed

    @property
    def end(self):
        return self.sent + len(self.text)

    def open_ended(self):
        """The last character said is no space: what comes next may be welded to it."""
        return not js.space(self._last)

    def add(self, text, tk, said, at=None):
        self.toks.append(Token(self.end, self.end + len(text), tk, said, at))
        self.text += text
        self._last = text[-1:] or self._last
        if tk.get("language"):
            self.langs.append(tk["language"])

    def cut(self, place):
        """How many of the waiting characters lie before `place`."""
        return max(0, min(place, self.end) - self.sent)

    def take(self, n):
        """The next n characters, gone from here."""
        got, self.text = self.text[:n], self.text[n:]
        self.sent += len(got)
        while self.toks and self.toks[0].b <= self.sent:
            self.toks.popleft()
        return got

    def forget_after(self, place):
        """What was said after this place of the page's audio is gone from here: it is heard again."""
        keep = []
        for t in self.toks:
            if t.at is None or t.at > place:
                break
            keep.append(t)
        self.toks = collections.deque(keep)
        self.text = self.text[:keep[-1].b - self.sent] if keep else ""
        self._last = self.text[-1:] or " "
        self.langs = [t.lang for t in keep if t.lang]

    # ---- the evidence under the next n characters, word by word -------------------------
    def each(self, n, key, better, spans=js.word_spans):
        """One value a word: the best of the tokens under it that bear a letter or digit (a
        mark has times and a confidence of its own). None where Soniox gave none."""
        out, text = [], self.text[:n]
        toks = [(t.a - self.sent, t.b - self.sent, getattr(t, key)) for t in self.toks]
        for a, b in spans(text):
            best = None
            for ta, tb, v in toks:
                if tb <= a or ta >= b or v is None or not js.has_letnum(text[max(ta, a):min(tb, b)]):
                    continue
                if best is None or better(v, best):
                    best = v
            out.append(best)
        return out

    def said(self, n):
        """When each word was said: its latest end."""
        return self.each(n, "said", lambda v, best: v > best)

    def place(self, n):
        """Where the last of them ended in the page's audio, or None."""
        return max((v for v in self.each(n, "at", lambda v, best: v > best) if v is not None), default=None)

    def starts(self, n):
        """Where each piece of them began that the Original may be cut at (js.unit_spans)."""
        return self.each(n, "begun", lambda v, best: v < best, js.unit_spans)

    def first(self, n):
        """The first word of them: where it begins in the page's audio, and its middle, or None."""
        t = next((t for t in self.toks if t.a - self.sent < n and None not in (t.s, t.e, t.at)
                  and js.has_letnum(self.text[max(0, t.a - self.sent):t.b - self.sent])), None)
        return None if t is None else (t.at - (t.e - t.s), t.at - (t.e - t.s) / 2)

    def conf(self, n):
        """Soniox's confidence in each word: its least sure piece, since one shaky syllable is
        enough to make it another word."""
        return self.each(n, "conf", lambda v, best: v < best)

    def word_langs(self, n):
        return self.each(n, "lang", lambda v, best: False)

    def lang_letters(self, n):
        """[(language, how many letters)] a word. Letters, not words: Soniox can write a
        language it does not know in a script without spaces."""
        return list(zip(self.word_langs(n), (js.letters(w) for w in js.words(self.text[:n]))))

    def span(self, n, tap):
        """The stretch of the stream's audio, or None when Soniox gave no times."""
        s = [v for v in self.each(n, "s", lambda v, best: v < best) if v is not None]
        e = [v for v in self.each(n, "e", lambda v, best: v > best) if v is not None]
        return {"tap": tap, "s": min(s), "e": max(e)} if s and e and tap is not None else None


def lang_stats(langs):
    """(the language most of them are, how many, of how many, its share)"""
    counts, total = {}, 0
    for x in langs or ():
        if x:
            counts[x] = counts.get(x, 0) + 1
            total += 1
    best, n = None, 0
    for x in counts:
        if counts[x] > n:
            best, n = x, counts[x]
    return best, n, total, n / total if total else 0


def majority(langs):
    return lang_stats(langs)[0]
