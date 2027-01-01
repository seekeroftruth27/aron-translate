"""Live services detect the source from each unit and omit it from the ordered targets.
The following describes the older pair mode retained for replay.

The languages ticked are the room's. One of them is being spoken, and what is said is
translated into the others: with two, a bilingual service; with three to five, whatever is
heard goes into all the rest at once. With one ticked there is no direction: anything heard
goes into it.

With three or more, each language after the first ticked has a band of its own on the wall,
in the order they were ticked; while one of them is being spoken, its band carries the first
ticked instead. So a reader's language stays where it is, and the first ticked is in the band
of whichever language is being spoken.

Which is spoken is a sticky property of the session, not a guess a unit: it moves only on a
whole unit in another of the languages, read as one language, and at once. A speaker who
alternates is followed unit by unit; a phrase quoted in another language moves nothing.

A language Soniox does not hear is captioned, never spoken (Config.speakable): the direction
never rests on it.
"""
from . import gate, words

FLIP_SHARE = 0.8
SWAP_GUARD_MS = 2000               # a swap by hand is not argued with by a unit already in flight


class Direction:
    def __init__(self):
        self.src = self._last_src = ""                   # the language spoken now; the last, while there were several
        self._swapped_at = 0

    def reset(self, cfg):
        """A session starts at the first language ticked that can be spoken."""
        self._swapped_at = 0
        if cfg.targets_only:
            self.src = self._last_src = ""
        elif len(cfg.langs) >= 2:
            self.src = self._last_src = _first(cfg)

    def set_langs(self, before, cfg):
        """The languages changed. One put back is spoken as it was before it went."""
        if cfg.targets_only:
            return
        was, now = len(before) >= 2, len(cfg.langs) >= 2
        if was and self.src:
            self._last_src = self.src
        back = now and self._last_src in cfg.speakable()
        if self.src not in cfg.speakable():
            self.src = self._last_src if back else _first(cfg)
        elif now and not was and back:
            self.src = self._last_src

    def targets(self, cfg):
        """The languages being translated into, band by band. With two, the other one."""
        if cfg.targets_only:
            return [lang for lang in cfg.langs if lang != self.src]
        if len(cfg.langs) < 2:
            return list(cfg.langs[:1])
        first = cfg.langs[0]
        return [first if x == self.src else x for x in cfg.langs[1:]]

    def other(self, cfg):
        """The language being translated into: of several, the first band's. The voice says it."""
        return (self.targets(cfg) or [""])[0]

    def swap(self, cfg, now):
        if not cfg.targets_only and len(cfg.langs) == 2 and cfg.heard_lang(self.other(cfg)):
            self.src = self._last_src = self.other(cfg)
            self._swapped_at = now

    def set_src(self, lang, cfg, now):
        """By hand: this one is being spoken. False where it changes nothing."""
        if cfg.targets_only or len(cfg.langs) < 2 or lang not in cfg.speakable() or lang == self.src:
            return False
        self.src = self._last_src = lang
        self._swapped_at = now
        return True

    def consider(self, text, langs, cfg, now, always=False):
        """A unit was heard. (its share, of how many) when it turned the direction. always: it
        follows with Auto off too (the captions are Soniox's segments: Pipeline.soniox_cuts)."""
        if cfg.targets_only:
            lang, _, n, share = words.lang_stats(langs)
            if not lang or lang == self.src or share <= .5:
                return None
            self.src = lang
            return share, n
        if len(cfg.langs) < 2 or not (cfg.auto_flip or always):
            return None
        got = gate.clear_language(text, langs, FLIP_SHARE)
        if not got or got[0] == self.src or got[0] not in cfg.speakable() or now - self._swapped_at < SWAP_GUARD_MS:
            return None
        self.src = self._last_src = got[0]
        return got[1], got[2]


def _first(cfg):
    """The first ticked that can be spoken; if none can, the first."""
    return (cfg.speakable() or cfg.langs)[0]
