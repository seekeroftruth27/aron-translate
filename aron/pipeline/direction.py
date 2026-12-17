"""Which way a bilingual service is being translated.

A sticky property of the session, not a guess a unit: it moves only on a whole unit in the
language being translated into, read as one language, and at once. A speaker who alternates
is followed unit by unit; a phrase quoted in the other language moves nothing.
"""
from . import gate

FLIP_SHARE = 0.8
SWAP_GUARD_MS = 2000               # a swap by hand is not argued with by a unit already in flight


class Direction:
    def __init__(self):
        self.src = self._last_src = ""                   # the side spoken now; the last, while there was a pair
        self._swapped_at = 0

    def reset(self, cfg):
        """A session starts at the pair's own order."""
        self._swapped_at = 0
        if len(cfg.langs) == 2:
            self.src = self._last_src = cfg.langs[0]

    def set_langs(self, before, cfg):
        """The languages changed. A side put back is spoken as it was before it went."""
        was_pair, pair = len(before) == 2, len(cfg.langs) == 2
        if was_pair and self.src:
            self._last_src = self.src
        back = pair and self._last_src in cfg.langs
        if self.src not in cfg.langs:
            self.src = self._last_src if back else cfg.langs[0]
        elif pair and not was_pair and back:
            self.src = self._last_src

    def other(self, cfg):
        """The language being translated into."""
        if len(cfg.langs) != 2:
            return cfg.langs[0]
        return cfg.langs[1] if self.src == cfg.langs[0] else cfg.langs[0]

    def swap(self, cfg, now):
        if len(cfg.langs) == 2:
            self.src = self._last_src = self.other(cfg)
            self._swapped_at = now

    def consider(self, text, langs, cfg, now):
        """A unit was heard. (its share, of how many) when it turned the direction."""
        if len(cfg.langs) != 2 or not cfg.auto_flip:
            return None
        got = gate.clear_language(text, langs, FLIP_SHARE)
        if not got or got[0] != self.other(cfg) or now - self._swapped_at < SWAP_GUARD_MS:
            return None
        self.src = self._last_src = got[0]
        return got[1], got[2]
