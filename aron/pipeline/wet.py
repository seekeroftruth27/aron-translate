"""Wet ink: cutting before Soniox has finalised (the page's wetSync and the rest).

Soniox finalises late, some seconds behind first hearing, while its tentative words are
almost always already right a second in. So the cut rules see the finals and the tentative
tail, and a unit leaves as soon as its sentence is heard.

The cursor still only moves over finals. A cut that reaches into the tail books a debt: the
letters it sent from there, normalised. The finals that come after are paid against it word
by word. Letters, not words: Soniox re-tokenises underneath ("îmi lădița" becomes
"mlădița"); a final word the debt covers less than half of is the next unit's. A revision
under a paid debt is logged and the transcript's line corrected; the translation, of the
words as heard, stands. Fails toward dropping, never toward saying twice.
"""
import re

from .. import js

_FIRST = re.compile(f"{js.S}*({js.NS}+)")


def norm(w):
    """Letters and digits only, lower case, the cedilla forms folded."""
    return "".join(c for c in w.lower().replace("ş", "ș").replace("ţ", "ț") if js.letnum(c))


def letters(w):
    return js.length(norm(w))


def align(old, new):
    """new index -> old index, or -1: a free prefix and suffix and the longest common
    subsequence over the middle, walked forward so a word matches the earliest place it can."""
    out, p = [-1] * len(new), 0
    while p < len(old) and p < len(new) and old[p] == new[p]:
        out[p] = p
        p += 1
    s = 0
    while s < len(old) - p and s < len(new) - p and old[len(old) - 1 - s] == new[len(new) - 1 - s]:
        out[len(new) - 1 - s] = len(old) - 1 - s
        s += 1
    oi, ni = old[p:len(old) - s], new[p:len(new) - s]
    m, n = len(oi), len(ni)
    if not m or not n or m * n > 40000:
        return out
    w = n + 1
    lcs = [0] * ((m + 1) * w)
    for i in range(m - 1, -1, -1):
        for j in range(n - 1, -1, -1):
            lcs[i * w + j] = lcs[(i + 1) * w + j + 1] + 1 if oi[i] == ni[j] else max(lcs[(i + 1) * w + j], lcs[i * w + j + 1])
    i = j = 0
    while i < m and j < n:
        if oi[i] == ni[j]:
            out[p + j] = p + i
            i += 1
            j += 1
        elif lcs[(i + 1) * w + j] >= lcs[i * w + j + 1]:
            i += 1
        else:
            j += 1
    return out


def skip(text, debt):
    """How much of the front of text a debt still covers: (characters, words)."""
    chars = words = 0
    for m in js.WORD.finditer(text):
        if debt <= 0:
            break
        n = letters(m[0])
        if n and debt < n / 2:
            break                                        # the debt ends before this word
        debt -= n
        chars, words = m.end(), words + 1
    return chars, words


class Wet:
    def __init__(self, pipe):
        self._p = pipe
        self.cuts = self.revised = 0
        self.reset()

    def reset(self):
        self.partial = self.tail = ""                    # the raw tentative tail; less the words already sent
        self.skip_words = self.skip_chars = 0            # what was sent of it, in words and characters
        self.words = []                                  # [text, first heard] a word of the finals pending and the tail
        self.debt = 0                                    # letters sent from the tail, not yet seen as finals
        self.said = self.got = self.head = ""            # what was sent from it, the finals paid for it; the row's finals
        self.row = 0                                     # the row that cut sealed, to correct
        self.again = ""                                  # a lost stream's owed letters, heard again by the next
        self._p.cancel("wet")

    def lost(self, again=False):
        """A stream lost takes its tail with it. The next one first hears the audio sent after its
        last final word, so what is owed comes again as finals, and pays for itself if it comes
        first (issue 202); anything else heard first is said after the reconnect, and the debt is
        written off then. Not again (a reopen after a drought): written off now. The finals that
        did come stay."""
        p = self._p
        if self.debt > 0 and again:
            owed, n = "", 0
            for w in reversed(js.words(self.said)):
                if n >= self.debt:
                    break
                owed, n = w + " " + owed, n + letters(w)
            self.again = norm(owed)
        else:
            if self.debt > 0:
                p.log("warn", f"wet ink: socket lost with {self.debt} letters still owed — written off")
            self.debt, self.said, self.got, self.head, self.row, self.again = 0, "", "", "", 0, ""
        self.partial = self.tail = ""
        self.skip_words = self.skip_chars = 0
        p.cancel("wet")
        del self.words[min(len(self.words), len(js.words(p.words.text))):]

    def sync(self, partial):
        """A message came: each word keeps the time it was first heard while its letters stand.
        By content, not position, so a word put in or split anywhere does not make every word
        after it young again."""
        p = self._p
        self.partial = partial
        full = js.words(p.words.text + partial)
        at = align([norm(w[0]) for w in self.words], [norm(w) for w in full])
        self.words = [[w, self.words[at[i]][1] if at[i] >= 0 else p.now] for i, w in enumerate(full)]
        self._settle()
        self._retail()

    def _retail(self):
        self.skip_chars, self.skip_words = skip(self.partial, self.debt)
        self.tail = self.partial[self.skip_chars:]

    def _settle(self):
        """Pay the debt with finals: the cursor goes over final words until the letters sent
        are covered."""
        p = self._p
        if self.again and self.debt > 0:                 # a lost stream's debt: is the next one hearing those words?
            first = next((x for x in map(norm, js.words(p.words.text)) if x), None)
            if first is None:
                return                                   # nothing final yet: still owed
            heard, self.again = self.again.startswith(first), ""
            if not heard:
                p.log("warn", f"wet ink: socket lost with {self.debt} letters still owed — written off")
                self.debt, self.said, self.got, self.head, self.row = 0, "", "", "", 0
                return
        while self.debt > 0:
            m = _FIRST.match(p.words.text)
            if not m:
                return                                   # no final word yet: still owed
            n = letters(m[1])
            if n and self.debt < n / 2:
                break
            p.words.take(len(m[0]))
            if self.words:
                self.words.pop(0)
            self.debt -= n
            self.got += m[0]
        self.debt = 0
        if norm(self.said) != norm(self.got):
            self.revised += 1
            p.log("warn", f"wet ink: sent “{js.trim(self.said)}” — Soniox finalised “{js.trim(self.got)}” "
                          f"({self.revised} of {self.cuts} wet cuts revised)")
            if self.row:
                p.revised(self.row, js.trim(self.head + self.got))   # the transcript's line; the translation stands
        self.said = self.got = self.head = ""
        self.row = 0

    def passed(self):
        """Words said after those sent from the tail are read now, from a stream that finished them first
        (Pipeline._fill_replies). They pay no debt: the finals still to come for it are skipped with their copy."""
        self.debt, self.said, self.got, self.head, self.row = 0, "", "", "", 0

    def eligible(self, reason):
        """The tail a cut may reach into: up to its first word younger than the hold."""
        p = self._p
        if not p.wet_on() or not self.tail:
            return ""
        if reason == "stop":
            return self.tail                             # nothing more is coming to grow a fragment
        hold, i = p.cutter.stop()["hold"], len(js.words(p.words.text)) + self.skip_words
        for a, _ in js.word_spans(self.tail):
            w = self.words[i] if i < len(self.words) else None
            i += 1
            if w is None or p.now - w[1] < hold:
                return self.tail[:a].rstrip(js.SPACES)
        return self.tail

    def book(self, owed, row, head):
        """A cut reached into the tail: its words are owed. A second while one is owed adds to
        it (the letters follow on); only the row's correction is then left out."""
        if self.debt > 0:
            self.row, self.head = 0, ""
        else:
            self.row, self.head = row, head
        self.debt += letters(owed)
        self.said += owed
        self.cuts += 1
        self._retail()
