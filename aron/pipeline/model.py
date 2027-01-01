"""The pipeline's plain data."""

MAX_LANGS = 5                      # languages a service may be in: one way, a pair, or up to five at once


class Config:
    """The operator's settings and the .env's, as the pipeline reads them."""

    def __init__(self, **kw):
        self.targets_only = False  # earlier journals encode a bilingual pair instead
        self.shared_target = None  # multi-target translation carried by the original stream
        self.sx_targets = None     # the targets with a Soniox stream now (Service.plan); None: every one it hears,
                                   # []: a pair translated both ways by the one stream (two_way)
        self.langs, self.auto_flip = ["en"], True
        self.model, self.router = "none-fast", False
        self.every = False                               # the Model writes every caption, at the pieces Soniox cuts (router.py)
        self.backups = {}                                # language -> who writes a line that the Model is late with, or fails
        self.pace, self.min_chars = 2, 25                # the Pace bar's stop (cut.PACE), and the letters it tells a unit's language by
        self.early = False                               # a long caption begins while its sentence is being said (early.py)
        self.early_models = None                         # ...these can go on from what is up; None: any
        self.tongue_gate, self.quote_judge = "drop", "off"
        self.join_judge = "off"                          # the Model sets the mark before a line it writes (joins.py): on | off
        self.mark_models = None                          # ...these do it well enough; None: any
        self.router_timeout_ms, self.router_unsure = 1200, 0
        self.ears, self.ear_labels, self.ear_wait_ms = [], {}, 700
        self.about = ""                                  # what the church says of this service: whoever is asked about a line is told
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
        return list(self.langs) if not self.targets_only and len(self.langs) == 2 else None

    def several(self):
        """Multiple targets can receive the same utterance at once, each with a
        translator of its own (pump.Lane) or a Soniox stream of its own (sxlane.py), each in a
        band of its own (Direction.targets)."""
        return len(self.langs) >= (2 if self.targets_only else 3)

    def told(self):
        """What goes with every question about a line, to the Router's checker or a translator."""
        return {"about": self.about} if self.about else {}

    def none(self):
        """No translator Model: Soniox's own translation is the caption ("none, fast")."""
        return self.model in ("none", "none-fast")

    def in_line(self):
        """What Soniox translates is not a caption yet: it is checked first, or the Model writes it anew (router.py)."""
        return bool(self.router or self.every)

    def soniox_cuts(self):
        """A caption is a segment of Soniox's own translation: as Soniox wrote it ("none"), or as the Router's line has it."""
        return self.none() or self.in_line()

    def sets_marks(self, model):
        """It sets the mark before a line better than Soniox does."""
        return self.mark_models is None or model in self.mark_models

    def goes_on(self, model):
        """Can it go on with a caption that is up already?"""
        return self.early_models is None or model in self.early_models

    def marks(self):
        """The mark between two captions is the Model's to set, where it writes the second (joins.py)."""
        return self.join_judge == "on" and not self.none() and self.sets_marks(self.model)

    def two_way(self):
        """Two targets, both heard, and nobody speaking a third: one stream translates the pair both
        ways and its segments make every caption, as with one target (Service.plan)."""
        return self.targets_only and self.sx_targets == [] and self.soniox_cuts() and len(self.langs) == 2

    def by_segments(self):
        """The original stream's own segments make the captions."""
        return self.soniox_cuts() and (not self.several() or self.two_way())

    def own_streams(self):
        """Multi-target Soniox caption readers, including the one sharing the original. Only the targets
        someone may need now have one: not the language being spoken (Service.plan)."""
        if not self.soniox_cuts() or not self.several() or self.two_way():
            return []
        return [x for x in self.speakable() if self.sx_targets is None or x in self.sx_targets]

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
    __slots__ = ("seq", "j", "page", "ears", "said0", "after", "upto", "first", "caps")

    def __init__(self, seq, j, page):
        self.seq, self.j, self.page = seq, j, page       # page: which transcript it is in, counted by the clears
        self.ears = set()                                # whose reading it shows
        self.said0 = None                                # when its first word was said (epoch ms), once sealed
        self.after = self.upto = None                    # where the words before it ended in the page's audio, and its own, once
        #                                                  sealed; until then upto is how far the captions beside it go
        self.first = None                                # the middle of its first word
        self.caps = []                                   # its captions, in their order (Cap)

    def captioned(self):
        return bool(self.j.get("tgt") or self.j.get("more"))

    def anew(self, words=True):
        """Its words are heard again, and may be others: no ear's reading, reason or failure of the first
        hearing's is theirs. The words stay until the new ones come, or (words=False) go too."""
        self.ears, self.caps = set(), []
        if not words:
            self.said0 = self.after = self.upto = self.first = None
        for k in [k for k in self.j if k not in ("n", "seq", "opened") + (("src", "src_lang", "heard", "at", "upto") if words else ())]:
            del self.j[k]


class Cap:
    """A caption as it stands on the wall. band: None where it is its row's only caption; with
    three languages or more, the band it is in: the first's is the row's own caption, and the
    one the voice says; the others' are the row's `more`. kept: as its row has it (Pipeline.mend)."""
    __slots__ = ("n", "row", "lang", "text", "band", "kept")

    def __init__(self, n, row, lang, text, band=None):
        self.n, self.row, self.lang, self.text, self.band, self.kept = n, row, lang, text, band, text
        row.caps.append(self)

    @property
    def id(self):
        return f"s{self.n}"
