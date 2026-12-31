"""The pipeline's plain data."""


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
        self.set(**kw)

    def set(self, **kw):
        for k, v in kw.items():
            if k not in self.__dict__:
                raise ValueError(k)
            setattr(self, k, v)

    def pair(self):
        return list(self.langs) if len(self.langs) == 2 else None

    def name(self, code):
        return self.names.get(code) or code


class Row:
    """What was heard, and beside it what was made of it. `j` is how the record has it."""
    __slots__ = ("seq", "j", "page", "ears")

    def __init__(self, seq, j, page):
        self.seq, self.j, self.page = seq, j, page       # page: which transcript it is in, counted by the clears
        self.ears = set()                                # whose reading it shows


class Cap:
    """A caption as it stands on the wall."""
    __slots__ = ("n", "row", "lang", "text")

    def __init__(self, n, row, lang, text):
        self.n, self.row, self.lang, self.text = n, row, lang, text

    @property
    def id(self):
        return f"s{self.n}"
