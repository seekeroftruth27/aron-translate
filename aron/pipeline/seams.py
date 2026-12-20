"""One caption beside the one before: the full stop a sentence does not end on, and text that
would be said twice.

Better to drop than to show twice: a gap is a gap, a repeat makes the reader distrust the
whole wall, and it is read aloud besides.
"""
import re

from .. import js

COMMIT_MEMORY = 3                  # captions a restating one is compared with
STALE_OVERLAP, STALE_WORDS = 0.7, 5
DISPATCH_MEMORY = 8
_TERMINAL = re.compile("[.!?…][\"'’”)\\]]?(?=" + js.S + "|\\Z)")


def terminal_end(text, n=1):
    """Just past the n-th sentence end, or -1."""
    for m in _TERMINAL.finditer(text):
        n -= 1
        if n == 0:
            return m.end()
    return -1


def patch(before, after):
    """The caption before, without its full stop where the next goes on with the sentence: it
    starts in lower case. Nothing else is inferred; a capital may be a name."""
    b = before.rstrip(js.SPACES)
    if js.lower_letter(after[:1]) and len(b) > 1 and b[-1] == "." and b[-2] != ".":
        return b[:-1]
    return b


def word_key(w):
    return "".join(c for c in w.lower() if js.letnum(c)) or w


class Commits:
    """The newest captions, as a translation that restates one would overlap them. Overlap and
    not equality: two translations of the same words never match word for word."""

    def __init__(self):
        self._newest = []

    def note(self, text):
        if text:
            self._newest = [text, *self._newest][:COMMIT_MEMORY]

    def drop_restated(self, text):
        """(text without the whole leading sentences already on the wall, how many those were).
        Never the last one, so what is new is never lost."""
        if not text or not self._newest:
            return text, 0
        keys = {word_key(w) for c in self._newest for w in js.words(c)}
        out, dropped = js.trim(text), 0
        for _ in range(COMMIT_MEMORY + 1):
            at = terminal_end(out)
            if at < 0 or not _stale(out[:at], keys):
                break
            rest = js.trim(out[at:])
            if not rest:
                break
            out, dropped = rest, dropped + 1
        return out, dropped


def _stale(sentence, keys):
    w = [word_key(x) for x in js.words(sentence)]
    return len(w) >= STALE_WORDS and sum(x in keys for x in w) / len(w) >= STALE_OVERLAP


class Dispatched:
    """The newest units sent on. Sent twice is the same words and the same audio; the same words
    said again later are a refrain. Without times the words are all there is."""

    def __init__(self):
        self._newest = []                                # (text, from, to)

    def repeated(self, text, said):
        """(already sent?, seconds since it was last said, when that is what lets it through)"""
        text = js.trim(text or "")
        if not text:
            return False, None
        said = [t for t in said or () if t is not None]
        start, stop = (min(said), max(said)) if said else (None, None)
        before = next((d for d in self._newest if d[0] == text), None)
        if before and not (said and before[2] is not None and start > before[2]):
            return True, None
        self._newest = [(text, start, stop), *self._newest][:DISPATCH_MEMORY]
        return False, (start - before[2]) / 1000 if before else None

    def forget(self, texts):
        """These were never translated: they may come again."""
        self._newest = [d for d in self._newest if d[0] not in texts]
