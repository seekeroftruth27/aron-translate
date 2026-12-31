"""The mark between two captions: whose it is, and when it is doubted (2026-12-26; until then a mark was put
right after both captions were up, by a judge of its own).

Soniox ends a sentence wherever the preacher pauses, and closes a quotation there too: "He gave them
bread. So that none went hungry." Whether the full stop is right nobody knows before the next words are
there. So a caption's last mark is a guess until then, and the next caption brings the one that stays:

  - A caption that Soniox wrote and nobody doubts leaves the mark as Soniox set it.
  - Where the Decision Router doubts the line, or the mark before it, the Model writes the line and
    begins its reply with the mark that belongs before it (scripts/translate_claude.py MARK_RULE).
  - Where the Model writes every line it is asked for every mark: with the Pace on Soniox and no Router,
    and at Pronto, Moderato and Lento, whose captions Áron cuts (pump.py). Until 2026-12-30 those had no
    mark but the Model's own guess: at Pronto one quotation in five was never closed.

Both go up in the same moment. Nothing else on the wall changes: what has been read stays as it was.

On the Router's way the mark is doubted where
  - Luna, the Router's judge, is shown the join printed each way, beside her other questions
    (scripts/join_judge.py), and thinks it a mistake: above DOUBT;
  - a quotation has just been closed, or is open though Soniox has closed it: whose words are these?
  - the two sides contradict each other: a question mark, and then a small letter.

This keeps what is on the screen of one line of captions, for these questions. A model that is known to
set marks badly is not asked for them (Config.marks); then they stay as Soniox set them. What was
measured is in validation/results/2026-12-26-the-mark-first, and of the three Paces in 2026-12-30-marks-at-pronto.
"""
import collections
import re

from .. import js
from . import quotes

DOUBT = {"en": -0.25, "ro": -0.25}  # Luna's score above which a mark is doubted...
DOUBT_ELSE = -0.55                 # ...and in any other language, where she is less sure of a stray one
GAP_MS = 20000                     # said this long after the one before went up, a caption begins anew
CONTEXT = 14                       # captions a question shows from before the sentence
SENTENCE, QUOTATION = 8, 14        # captions back to where a sentence began, or a quotation, at most
KEEP = CONTEXT + QUOTATION + 2

# How each language writes what is looked at here; one that is not named, as English does. These are the
# marks Soniox used in the 60 it writes (scripts/languages.py).
STOPS = ".。।۔"                      # full stops: Western; Chinese and Japanese; Hindi, Bengali and Punjabi; Urdu
OWN = {"zh": {",": "，", ".": "。", "?": "？", "!": "！", ":": "：", ";": "；"}, "ja": {",": "、", ".": "。", "?": "？", "!": "！", ":": "："},
       "ar": {",": "،", "?": "؟", ";": "؛"}, "fa": {",": "،", "?": "؟", ";": "؛"}, "ur": {",": "،", ".": "۔", "?": "؟", ";": "؛"},
       "hi": {".": "।"}, "bn": {".": "।"}, "pa": {".": "।"}, "el": {"?": ";"}}
SPACED = {"fr": ":»"}                # a space before these
UNSPACED = {"zh", "ja"}            # no space between words
# These close a sentence with the form of its verb, and Soniox's translation does so wherever it ends one: what
# comes after is a sentence too, or may stand alone. The last letters of those forms: such a full stop stays.
CLOSED = {"ja": "[すたるだいうくつぬぶむぐねよか]", "ko": "[다요죠까라자네오지]"}
NO_STOPS = {"th"}                  # nothing to doubt, and nothing says where the quoted words end: left as it is
ENDS, INNER = STOPS + "?!…？！؟", ",;:，、；：،؛"
# What a mark is, however a language writes it.
_KIND = {c: k for k, all_ in {".": STOPS + "…", "?": "?？؟", "!": "!！", ",": ",，、،", ":": ":：", ";": ";；؛", "–": "–—-"}.items() for c in all_}
_WORD = re.compile(r"(?<=[\w,] )([^\W\d_][\w’'-]*)")        # a word inside a line: nothing but its own nature decides its letter
# Words that are never a name. One not listed is lowered once this service has shown it small inside a
# line; until then, or if it was shown both ways (His and his), Luna is asked.
SAFE = {"en": """a an and as at because but by for from how if in into it its like more most no nor not of on or our out over so some than that the their them then
 there these they this those through to under until up upon us we were what when where whether which while who whom whose why will with without would she her
 he his him you your my me be being been is are was were just even only also according having come both either neither all any every each one two before after about against
 between during since though although let do does did can could should may might must shall go take look see again now here such other another first second""".split(),
        "ro": """a ai al ale am ar are asta astfel atunci au așa aș ca care ce cea cei cele cel cu când că căci cât chiar ci cine cum cât dacă dar de deci deoarece deși din dintre doar
 după e ea ei ele este eu face fără fi fie fiind fost iar în încât înainte între îi îl își la le lor lui mai mult mă mi ne nici noi nu nouă o ori pe pentru peste până prin prea sau
 să se sunt spre sub și ta te toate toți tot un una unde unei unui unor va vă vor voi vom vei către asupra numai atât cea aceea acela aceasta acest acei aceste""".split()}
# Words that may stand for God, in the languages that write them with a capital then (languages.DIVINE_CAPS): Luna
# sees the join with their capital kept too, and is always asked about it.
_HIM = set("""he his him himself you your yours me my mine who whom whose
 el lui său sa săi sale tu tău ta ție tine însuși căruia""".split())
DIVINE = {"en": _HIM, "ro": _HIM, "pl": set("on jego go jemu mu nim niego ty ciebie cię tobie ci twój twoja twoje twego twoją twojej twoim twoich".split()),
          "ru": set("он его него ему нему им ним свой своего ты тебя тебе тобой твой твоё твое".split()),
          "uk": set("він його нього йому ним свій свого ти тебе тобі твій твоє".split()), "id": {"dia", "ia", "engkau", "kau"}, "ms": {"dia", "engkau"}}


class Marks:
    """The marks of one language, and a caption's two ends as they show them."""

    def __init__(self, lang):
        self.lang, (self.open, self.shut) = lang, quotes.style(lang)
        self.own, self.gap = OWN.get(lang, {}), "" if lang in UNSPACED else " "
        self.comma, self.ask = self.own.get(",", ","), self.own.get("?", "?")
        self.doubt = DOUBT.get(lang, DOUBT_ELSE)
        ends, shut = ENDS + (self.ask if self.ask == ";" else ""), rf"\s?[{self.shut}\"]"      # French has a space before it
        self._tail = re.compile(rf"(?:[\s{ends}{INNER}{self.shut}\"]|(?<=[{ends}{INNER}{self.shut}\"])['’])*$")      # .’ closes a quotation inside another
        self._closed = re.compile(rf"({shut})\s*([{ends}]*)$")       # a quotation ends the caption, ”. as well as .”
        self._ended = re.compile(rf"[{ends}]['’]?$")
        self._marked = re.compile(rf"[{ends}{INNER}'’–—-]$")
        self._verb_ends = re.compile(CLOSED.get(lang, "(?!)") + rf"[{ends}]*$")
        # Afrikaans and Dutch leave an article like 'n small: the capital is on the word after it.
        article = "(?:['’][a-z] )?" if lang in ("af", "nl") else ""
        self._first = re.compile(rf"([{self.open}\"]?{article})([\w’'-]+)")

    def cut(self, t):
        """(its words, the marks after them)"""
        at = self._tail.search(t).start()
        return t[:at], t[at:]

    def unclosed(self, t):
        """A caption without the closing quotation mark at its end."""
        m = self._closed.search(t)
        body = t[:m.start()]
        return body if self._ended.search(body) else body + m[2]

    def end(self, t):
        """What a caption ends: a "quotation", a "sentence", or "" for neither."""
        return "quotation" if self._closed.search(t) else "sentence" if self._ended.search(t) else ""

    def marked(self, t):
        return bool(self._marked.search(t))

    def closed(self, t):
        """Its last sentence is closed by its verb, in a language where that ends it."""
        return bool(self._verb_ends.search(t))

    def small(self, t):
        """With a small first letter; "I" and words all in capitals stay."""
        m = self._first.match(t)
        if not m or self.lang == "en" and (m[2] == "I" or m[2][:2] in ("I'", "I’")) or (len(m[2]) > 1 and m[2].isupper()):
            return t
        k = len(m[1])
        low = {"I": "ı", "İ": "i"}.get(t[k]) if self.lang in ("tr", "az") else None
        return t[:k] + (low or t[k].lower()) + t[k + 1:]

    def first(self, t):
        """Its first word, or None where it begins with a dash or a bracket."""
        m = self._first.match(t)
        return m and m[2]

    # ---- marks by what they are ----------------------------------------------------------------
    def kinds(self, marks):
        """What these marks are, in their order: ".", "?", "!", ",", ":", ";", "–", and "”" for a closing
        quotation mark, each once."""
        out = []
        for c in marks:
            k = "?" if c == self.ask else "”" if c in quotes.MARKS else _KIND.get(c)
            if k and k not in out:
                out.append(k)
        return out

    def stops(self, marks):
        return any(k in ".?!" for k in self.kinds(marks))

    def write(self, kinds):
        """Marks as this language prints them."""
        out = ""
        for k in kinds:
            c = self.shut if k == "”" else self.own.get(k, k)
            out += (" " if c in SPACED.get(self.lang, "") or k == "–" else "") + c
        return out

    def settle(self, had, mark):
        """The marks a caption ends on, once the Model has said which belong there. had: those that are there
        now, and stay as they are where they are meant. A question that Soniox heard stays one, and so do its
        exclamation mark and its three dots: a full stop in their place says no more than that a sentence ends."""
        was, new = self.kinds(had), self.kinds(mark)
        first = lambda ks: next((k for k in ks if k != "”"), "")                    # noqa: E731
        k, old, shut = first(new), first(was), "”" in new
        if k == "." and old in ("?", "!"):
            k = old
        if (k, shut) == (old, "”" in was) or was in (["”", ","], ["”", "?"]) and k in ("", old):
            return had                                   # the second: a few words quoted in the middle of a sentence (What is “grace”?). They do not go on
        if not k or not shut:
            return self.write([x for x in (k, "”" if shut else "") if x])
        order = was if old and "”" in was else new
        return self.write([k, "”"] if order.index("”") > 0 else ["”", k])

    def like(self, t):
        """What was said, with the marks at its end as this language prints them."""
        words, had = self.cut(t)
        return words + self.write(self.kinds(had))


_marks = {}


def marks(lang):
    if lang not in _marks:
        _marks[lang] = Marks(lang)
    return _marks[lang]


def starts_small(t):
    m = re.search(r"\w", t)
    return bool(m) and m[0].islower()


def says(t):
    return bool(re.search(r"\w", t))


class _Up:
    """A caption on the screen; or one still at the Router, as Soniox wrote it (cap None). text, src: its words,
    and what was spoken; at: when it came (epoch ms); anew: nothing before it goes on into it; theirs: how Soniox
    wrote it; model: the Model wrote it."""
    __slots__ = ("cap", "_text", "src", "lang", "at", "theirs", "model", "anew", "m")

    def __init__(self, cap, text, src, lang, at, anew=False):
        self.cap, self._text, self.src, self.lang, self.at, self.anew = cap, text, src, lang, at, anew
        self.theirs, self.model, self.m = "", False, marks(lang)

    @property
    def text(self):
        return self._text if self.cap is None else self.cap.text


class Line:
    """What the Model writes a caption of, where Áron cut it (pump.py, early.py), as a segment of Soniox's comes here from
    the Router. en: the words said, whose marks at the end are Soniox's. anew, wall: it begins a text of its own; when it
    came (epoch ms)."""
    __slots__ = ("lang", "said", "wall", "anew", "en")
    join = None                                          # Luna is not asked: the Model says of every mark whether it stays

    def __init__(self, lang, said, wall, anew, src):
        self.lang, self.said, self.wall, self.anew, self.en = lang, said, wall, anew, marks(lang).like(src)


class Joins:
    """What is on the screen of one line of captions (the pipeline's own, or one language's), and the mark at its
    end."""

    def __init__(self, pipe, host, tag=""):
        """host: whose captions these are: their quotation marks, and whether one is on its way up (still)."""
        self._p, self._h, self._tag = pipe, host, tag
        self._small, self._large = collections.defaultdict(set), collections.defaultdict(set)   # words as this service shows them inside a line
        self._caps, self._new = [], None                 # those that are up; the one that just went up
        self._break = self._ends = False                 # nothing goes on from those before; and what is owed is put on the last of them
        self._open = False                               # a quotation is open as Soniox has it

    # ---- what is said to it --------------------------------------------------------------------------
    def up(self, cap, src):
        """A caption went up."""
        if not self._p.cfg.marks():
            self._caps = []
            return
        for w in _WORD.findall(cap.text):
            if w != "I" or cap.lang != "en":
                (self._small if w[0].islower() else self._large)[cap.lang].add(w)
        self._new = _Up(cap, None, src or "", cap.lang, self._p.wall)
        self._caps = [*self._caps, self._new][-KEEP:]

    def wrote(self, s, model, note):
        """...and this is what it was made from (a segment, or a Line). model: the Model wrote it. note: for the record."""
        x, self._new = self._new, None
        if x is None:
            return
        x.theirs, x.model = s.en, model
        x.anew = len(self._caps) < 2 or not self._follows(self._caps[-2], s)
        self._open = self._open and not x.anew
        o, c = quotes.ends(quotes.turned(s.en, x.lang), x.m.open == "„")
        self._open = o >= 0 or self._open and c < 0
        if note:
            self._p.kept(x.cap.row, x.lang, x.cap.band).setdefault("joins", []).append(note)     # a row may hold two captions
            self._p.touch(x.cap.row)

    def anew(self, peek=False):
        """Does a packet that comes now begin a text of its own? Once after each `over`. peek: it has not come yet."""
        begins, self._break = self._break, self._break and peek
        return begins

    def over(self, gone=False):
        """Nothing goes on from what was said until now: Stop, a hold, a Model that sets no marks; gone: its language.
        What is still on its way up belongs to it."""
        self._break = self._ends = True
        if gone:
            self._pay()
        self.settle()

    def settle(self):
        if self._ends and self._h.still():
            self._ends = False
            self._pay()

    def reset(self):
        """The wall is about to be cleared, or a service begins."""
        self._pay()
        self._caps, self._new, self._break, self._ends, self._open = [], None, False, False, False

    # ---- a packet comes ------------------------------------------------------------------------------
    def _follows(self, a, s):
        """The packet may go on from this caption: in the same language, and said soon after it."""
        if a is None or s.anew or a.lang != s.lang or s.lang in NO_STOPS or a.cap is not None and not self._p.standing(a.cap):
            return False
        return min((t for t in s.said or () if t is not None), default=s.wall) - a.at <= GAP_MS

    def _before(self, s):
        """The caption the packet goes on from, or None."""
        a = self._caps[-1] if self._caps and self._p.cfg.marks() else None
        return a if self._follows(a, s) and says(a.text) and says(s.en) else None

    def _mark(self, a, B):
        """The caption before as the question about its mark has it: with a sentence ended there, or None. Where the
        Model left its line open and Soniox ended a sentence, it is Soniox's stop that is asked about."""
        A, m = a.text, a.m
        if self._his_stop(a):
            A = m.cut(A)[0] + m.cut(a.theirs)[1].strip()
        return A if m.end(A) == "sentence" and m.open not in B and not starts_small(B) and not m.closed(A) else None

    def _his_stop(self, a):
        """The Model wrote this caption and left it open, or at a comma, where Soniox ended a sentence."""
        return a.model and a.m.end(a.theirs) == "sentence" and not set(a.m.kinds(a.m.cut(a.text)[1])) & set(".?!:”")

    def question(self, s, line):
        """What Luna is to say of the mark before a packet, as Soniox wrote it (scripts/join_judge.py), or None where there
        is nothing to ask. line: the packets before it that are not up yet."""
        if not self._p.cfg.marks():
            return None
        there = [*self._caps, *(_Up(None, x.en, x.ro, x.lang, x.wall, x.anew) for x in line)]
        a, B, m = there[-1] if there else None, s.en, marks(s.lang)
        A = self._mark(a, B) if self._follows(a, s) and says(a.text) and says(B) else None
        if A is None:
            return None
        i = at = len(there) - 1
        while at > max(0, i + 1 - SENTENCE) and not there[at].anew and there[at - 1].lang == s.lang and not m.end(there[at - 1].text):
            at -= 1
        lead, words, low = [x.text for x in there[at:i]], m.cut(A)[0], self._lowered(B, s.lang)
        ways = [("keep", A, B), ("comma", words + m.comma, low), ("none", words, low)]
        if low != B and m.first(B).lower() in DIVINE.get(s.lang, ()):
            ways.append(("comma-cap", words + m.comma, B))
        return {"lang": s.lang, "src_lang": s.spoken, "earlier": m.gap.join(x.text for x in there[max(0, at - CONTEXT):at] if x.lang == s.lang),
                "on": m.gap.join([*lead, A]), "on_src": marks(s.spoken).gap.join(x.src for x in there[at:]), "new": B, "new_src": s.ro,
                "ways": [[way, m.gap.join(t for t in (*lead, x, y) if t)] for way, x, y in ways]}

    def _sure(self, w, lang):
        """A word that is no name: listed, or this service has shown it small inside a line."""
        return w.lower() in SAFE.get(lang, ()) or w.lower() in self._small[lang]

    def _lowered(self, B, lang):
        """The new caption as the rest of a sentence: a small letter, unless its first word may be a name.
        Where there is no list, one that has not been shown with a capital inside a line is printed small."""
        m = marks(lang)
        w = m.first(B)
        if not w or not w[0].isupper():
            return B
        return m.small(B) if self._sure(w, lang) or lang not in SAFE and w not in self._large[lang] else B

    # ---- its turn has come -----------------------------------------------------------------------------
    def doubted(self, s):
        """Why the Model is to say which mark belongs before a packet: "join", "quote", or "" where the mark stays."""
        a = self._before(s)
        if a is None:
            return ""
        A, B, m = a.text, s.en, a.m
        end, doubt = m.end(A), s.join is not None and s.join > m.doubt
        if end == "sentence" and starts_small(B):        # after a full stop it comes off by rule (seams.patch)
            return "" if m.kinds(m.cut(A)[1]) == ["."] and A.endswith(".") else "join"
        if self._quoted() and not self._open:            # Soniox has closed it, the screen has not: nobody else will. Not in the
            return "quote" if m.cut(A)[1].strip() else ""        # middle of a clause: nobody goes over to his own words there
        if end == "quotation":
            return "quote" if m.open not in B and not B.endswith((":", "：")) and (starts_small(B) or m.marked(m.unclosed(A))) else ""
        return "join" if doubt and self._mark(a, B) else ""

    def before(self, s):
        """What the Model is told of the screen before a line, or None: nothing on it goes on into this one."""
        a = self._before(s)
        if a is None:
            return None
        i = at = len(self._caps) - 1
        quote, m = self._quoted() or a.m.end(a.text) == "quotation", a.m
        while at > max(0, i + 1 - (QUOTATION if quote else SENTENCE)) and not self._caps[at].anew and (
                m.open not in self._caps[at].text if quote else not m.end(self._caps[at - 1].text)):
            at -= 1
        return {"text": m.gap.join(x.text for x in self._caps[at:]), "mark": m.cut(a.text)[1].strip(), "quote": quote}

    def put(self, s, line, mark):
        """The packet (or the Line) goes up as `line`: the mark before it with it. mark: what the Model says belongs
        there; None: it was not asked, or did not say. Returns what is noted of it in the record."""
        a, note = self._before(s), {} if s.join is None else {"doubt": s.join}
        if a is None:
            self._pay()
            return note
        A, m = a.text, a.m
        words, had = m.cut(A)
        was, new = m.kinds(had), had
        w = m.first(line)
        begins = line[:1] in m.open + "‘\"" or bool(w and w[0].isupper() and w != "I" and self._sure(w, s.lang))     # a sentence, or somebody's words: no name
        begins = begins or m.kinds(mark or "") == ["”"] and line[:1].isupper()       # it says where the quotation ends, and of the stop nothing
        if isinstance(s, Line) and "?" in m.kinds(mark or "") and "?" not in was + m.kinds(m.cut(a.theirs)[1]):
            # Nobody has asked anything: it is the mark of the line itself ("Right? He goes on"), six times of six (2026-12-30).
            mark = "".join(k for k in was if k != "”") + "”" * ("”" in m.kinds(mark))
        if mark is not None:
            new = m.settle(had, mark)
            his = m.cut(a.theirs)[1].strip() if self._his_stop(a) else had
            if (begins or m.closed(words)) and (m.stops(his) or ":" in m.kinds(his)) and not m.stops(new) and ":" not in m.kinds(new):
                # "It goes on", and then it begins, or its verb has closed it: the stop stays. Whose words they are is the Model's to say.
                new = his if line[:1] in m.open else m.settle(his, next(k for k in m.kinds(his) if k in ".?!:") + "”" * ("”" in m.kinds(new)))
            if isinstance(s, Line) and "," in was and not set(m.kinds(new)) - {"”"}:
                new = m.settle(had, "," + "”" * ("”" in m.kinds(new)))       # its own comma: of 128 that Terra took off for nothing half belonged there
            if "”" in m.kinds(new) and "”" not in was and not self._quoted():
                new = m.settle(had, "".join(k for k in m.kinds(new) if k != "”"))        # nothing is open that it could close
        elif isinstance(s, Line):
            pass                                         # the Model set the one that is there, and says nothing of it now
        elif self._his_stop(a) and not starts_small(line) or a.model and not was and set(m.kinds(m.cut(a.theirs)[1])) & set(",:;"):
            new = m.cut(a.theirs)[1].rstrip()            # both as Soniox wrote them, had the Model not left its line open: so is the mark
        if new != had and not words.endswith(("–", "—", "-")):
            note["did"] = _done(was, m.kinds(new))
            self._set(a, words + new)
            self._p.log("info", f"{self._tag}join: {', '.join(note['did'])} · {' '.join(a.text.split()[-4:])} | {' '.join(line.split()[:4])}")
        return {**note, **({"mark": mark} if mark is not None else {})}

    def _set(self, a, text):
        """The caption before, with its marks set. Is a quotation open after it now?"""
        self._p.mend(a.cap, text, a.src)
        at = len(self._caps) - 1
        while at and not self._caps[at].anew:
            at -= 1
        self._h.quotes.again([x.cap for x in self._caps[at:]])

    def _quoted(self):
        """A quotation that began in this text is open on the screen."""
        q, last = self._h.quotes.open, self._caps[-1] if self._caps else None
        return (q is not None and last is not None and q.cap.lang == last.lang and self._p.standing(q.cap)
                and any(x.cap is q.cap for x in self._caps))

    def _pay(self):
        """The words stopped, or go on in another language: a quotation that is open on the screen alone is closed."""
        a = self._caps[-1] if self._caps else None
        if a is None or not self._quoted() or self._open or not self._p.standing(a.cap):
            return
        words, had = a.m.cut(a.text)
        self._set(a, words + a.m.settle(had, "".join(k for k in a.m.kinds(had) if a.m.lang == "en" or k in ".?!") + "”"))


def _done(was, now):
    """What became of the marks, for the record and the log."""
    names = {".": "full stop", "?": "question mark", "!": "exclamation mark", ",": "comma", ":": "colon", ";": "semicolon", "–": "dash"}
    a, b = (next((k for k in x if k != "”"), "") for x in (was, now))
    return ([names.get(b, "no mark")] if a != b else []) + (["goes on"] if "”" in was and "”" not in now else ["closed"] if "”" in now and "”" not in was else [])
