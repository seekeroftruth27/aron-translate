"""The pipeline's plain data."""

MAX_LANGS = 5                      # languages a service may be in: one way, a pair, or up to five at once


class Config:
    """The operator's settings and the .env's, as the pipeline reads them."""

    def __init__(self, **kw):
        self.langs, self.auto_flip = ["en"], True
        self.model, self.router = "none-fast", False
        self.pace, self.min_chars = 2, 25                # the Pace bar's stop (cut.PACE), and its shortest unit
        self.tongue_gate, self.quote_judge = "drop", "off"
        self.router_timeout_ms, self.router_unsure = 1200, 0
        self.ears, self.ear_labels, self.ear_wait_ms = [], {}, 700
        self.names = {}                                  # language -> its name
        self.heard = []                                  # what Soniox hears and translates into (scripts/languages.py
                                                         # HEARD); none named: every language is
        self.set(**kw)

    def set(self, **kw):
        for k, v in kw.items():
            if k not in self.__dict__:
                raise ValueError(k)
            setattr(self, k, v)

    def but(self, **kw):
        """Another, the same but for these."""
        return Config(**{**self.__dict__, **kw})

    def pair(self):
        return list(self.langs) if len(self.langs) == 2 else None

    def several(self):
        """Three languages or more: what is heard goes into all the others at once, each by a
        translator of its own (pump.Lane) or a Soniox stream of its own (sxlane.py), each in a
        band of its own (Direction.targets)."""
        return len(self.langs) >= 3

    def none(self):
        """No translator Model: Soniox's own translation is the caption ("none, fast")."""
        return self.model in ("none", "none-fast")

    def soniox_writes(self):
        """Soniox writes the captions: "none", or the Router."""
        return self.none() or bool(self.router)

    def own_streams(self):
        """The languages with a Soniox stream of their own, in the order ticked: where Soniox writes the
        captions of three or more (sxlane.py)."""
        return self.speakable() if self.soniox_writes() and self.several() else []

    def name(self, code):
        return self.names.get(code) or code

    def heard_lang(self, code):
        """Soniox hears it, and writes it: it may be spoken, and have a stream of its own."""
        return not self.heard or code in self.heard

    def speakable(self):
        """The languages ticked that can be the one spoken. One Soniox does not hear is captioned,
        never spoken."""
        return [x for x in self.langs if self.heard_lang(x)]


class Row:
    """What was heard, and beside it what was made of it. `j` is how the record has it."""
    __slots__ = ("seq", "j", "page", "ears", "said0", "after", "upto", "first")

    def __init__(self, seq, j, page):
        self.seq, self.j, self.page = seq, j, page       # page: which transcript it is in, counted by the clears
        self.ears = set()                                # whose reading it shows
        self.said0 = None                                # when its first word was said (epoch ms), once sealed
        self.after = self.upto = None                    # where the words before it ended in the page's audio, and its own, once
        #                                                  sealed; until then upto is how far the captions beside it go
        self.first = None                                # the middle of its first word

    def captioned(self):
        return bool(self.j.get("tgt") or self.j.get("more"))

    def anew(self, words=True):
        """Its words are heard again, and may be others: no ear's reading, reason or failure of the first
        hearing's is theirs. The words stay until the new ones come, or (words=False) go too."""
        self.ears = set()
        if not words:
            self.said0 = self.after = self.upto = self.first = None
        for k in [k for k in self.j if k not in ("n", "seq", "opened") + (("src", "src_lang", "heard") if words else ())]:
            del self.j[k]


class Cap:
    """A caption as it stands on the wall. band: None where it is its row's only caption; with
    three languages or more, the band it is in: the first's is the row's own caption, and the
    one the voice says; the others' are the row's `more`."""
    __slots__ = ("n", "row", "lang", "text", "band")

    def __init__(self, n, row, lang, text, band=None):
        self.n, self.row, self.lang, self.text, self.band = n, row, lang, text, band

    @property
    def id(self):
        return f"s{self.n}"
