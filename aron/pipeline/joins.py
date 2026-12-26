"""Where one caption meets the next: a full stop in the middle of a sentence is taken off again, and a
quotation closed too soon is closed where the quoted words end (2026-12-23; in every language that
Soniox writes, with its own marks, since 2026-12-24).

Soniox ends a sentence wherever the preacher pauses, and closes a quotation there too: "He gave them
bread. So that none went hungry." Every caption goes up as ever, at once. Then its join with the one
before it is looked at, and what is wrong there is set right in place: on the wall and the website, in
the transcript and the record, and in what the translator is told was said. Only marks and first
letters ever change, so no word turns into another. The clip the voice says was made by then.

  1. After a sentence end Luna, the Router's judge, sees the join printed each way and says how likely
     the mark is a mistake. Above DOUBT, some 3 joins in 10 in English and Romanian and half of them
     elsewhere, a stronger model decides: a comma, no mark, or it stays. A caption that stops in
     mid-sentence is judged together with the next one, so it waits for that.
  2. After a closing quotation mark the stronger model says whose words the new caption is. Where the
     quoted words go on, the mark comes off, and is owed to the caption they end in. At a comma before
     that it is asked again: he may have gone on in his own words. Then, and where another quotation
     begins first, the mark goes back.
  3. The rest is by rule. The new caption takes a small letter, unless its first word may be a name or
     stand for God: then Luna is asked. A question mark that comes off is owed to the sentence's end.
     What is owed as the words stop goes on the last caption.

One join after the other: each sees the one before it mended. No answer, or a late one, changes
nothing. The questions are in scripts/join_judge.py; what was measured, in
validation/results/2026-12-23-caption-joins and 2026-12-24-joins-every-language.
"""
import collections
import re

from . import quotes

DOUBT = {"en": -0.25, "ro": -0.25}  # Luna's score above which a mark is judged...
DOUBT_ELSE = -0.55                 # ...and in any other language, where she is less sure of a stray one
GAP_MS = 20000                     # said this long after the one before went up, a caption begins anew
NEXT_MS = 8000                     # a caption that stops in mid-sentence waits this long for the next
LATE_MS = 8000                     # up this long, a caption has been read: nothing is asked about it any more
LUNA_MS, JUDGE_MS = 1500, 4000     # an answer that takes longer is none
CONTEXT = 14                       # captions a question shows from before the sentence, or the quotation
SENTENCE, QUOTATION = 8, 14        # captions back to where that began, at most
KEEP = CONTEXT + QUOTATION + 2
OWED_WORDS = 60                    # as quotes.py: longer than any verse quoted in one breath

WAIT = object()                    # it is not known yet whether a caption follows

# How each language writes what is looked at here; one that is not named, as English does. These are the
# marks Soniox used in the 60 it writes (scripts/languages.py).
STOPS = ".。।۔"                      # full stops: Western; Chinese and Japanese; Hindi, Bengali and Punjabi; Urdu
COMMA = {"zh": "，", "ja": "、", "ar": "،", "fa": "،", "ur": "،"}
ASK = {"zh": "？", "ja": "？", "ar": "؟", "fa": "؟", "ur": "؟", "el": ";"}
UNSPACED = {"zh", "ja"}            # no space between words
# These close a sentence with the form of its verb, and Soniox's translation does so wherever it ends one: what
# comes after is a sentence too, or may stand alone. The last letters of those forms: such a full stop stays.
CLOSED = {"ja": "[すたるだいうくつぬぶむぐねよか]", "ko": "[다요죠까라자네오지]"}
NO_STOPS = {"th"}                  # nothing to take off, and nothing says where the quoted words end: left as it is
ENDS, INNER = STOPS + "?!…？！؟", ",;:，、；：،؛"
_SHORT = re.compile(r"\b(?:mr|mrs|ms|dr|st|sf|pr|prof|rev|cap|vs|nr)$", re.I)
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
        self.comma, self.ask, self.gap = COMMA.get(lang, ","), ASK.get(lang, "?"), "" if lang in UNSPACED else " "
        self.doubt = DOUBT.get(lang, DOUBT_ELSE)
        self.ways = {"1": "comma", "2": "comma" if lang in ("ja", "ko") else "none"}      # there what follows a pause is set off
        ends, shut = ENDS + (self.ask if self.ask == ";" else ""), rf"\s?[{self.shut}\"]"      # French has a space before it
        self._tail = re.compile(rf"[\s{ends}{INNER}{self.shut}\"]*$")
        self._closed = re.compile(rf"({shut})\s*([{ends}]*)$")       # a quotation ends the caption, ”. as well as .”
        self._ended = re.compile(rf"[{ends}]$")
        self._marked = re.compile(rf"[{ends}{INNER}'’–—-]$")
        self._done = re.compile(rf"[{ends}](?:{shut})?$")            # its sentence is over, in a quotation or not
        self._one = re.compile(rf"(?<![{STOPS}])[{STOPS}]$")         # one full stop, not three
        self._verb_ends = re.compile(CLOSED.get(lang, "(?!)") + rf"[{ends}]*$")
        self._over = re.compile(rf"([{ends}]+)(?:{shut})?(?:\s*$|(?=\s{'+' if self.gap else '*'}[{self.open}\"–—¿¡\s-]*([^\W\d_])))")   # a mark, and the letter after it
        # Afrikaans and Dutch leave an article like 'n small: the capital is on the word after it.
        article = "(?:['’][a-z] )?" if lang in ("af", "nl") else ""
        self._first = re.compile(rf"([{self.open}\"]?{article})([\w’'-]+)")

    def cut(self, t):
        """(its words, the marks after them)"""
        at = self._tail.search(t).start()
        return t[:at], t[at:]

    def unclosed(self, t):
        """A caption without the closing quotation mark at its end, and that mark as it was written: with the
        space before it, and the full stop after it."""
        m = self._closed.search(t)
        body = t[:m.start()]
        return body if self._ended.search(body) else body + m[2], m[1] + (m[2] if self._one.search(m[2]) else "")

    def close(self, t, shut):
        """A caption with a closing mark, written as the one that came off; after its comma in English alone."""
        if self._one.search(shut) and self._one.search(t) or t[-1:] == self.comma and self.lang != "en":
            return t[:-1] + shut.rstrip(STOPS) + t[-1]
        return t + shut.rstrip(STOPS)

    def end(self, t):
        """What a caption ends: a "quotation", a "sentence", or "" for neither."""
        return "quotation" if self._closed.search(t) else "sentence" if self._ended.search(t) else ""

    def ended(self, t):
        return bool(self._ended.search(t))

    def marked(self, t):
        return bool(self._marked.search(t))

    def done(self, t):
        return bool(self._done.search(t))

    def closed(self, t):
        """Its last sentence is closed by its verb, in a language where that ends it."""
        return bool(self._verb_ends.search(t))

    def goes_on(self, t):
        """A quotation that ends in a full stop, with a comma for that, or None where it does not. English
        has the comma inside it."""
        m = self._closed.search(t)
        if not m or m[2] or m[1][-1] != self.shut or not self._one.search(t[:m.start()]):
            return None
        return t[:m.start() - 1] + (self.comma + m[1] if self.lang == "en" else m[1] + self.comma)

    def asked(self, t):
        """With a question mark at the end of its first sentence, or None where it does not end one. A mark
        other than a full stop stays."""
        for m in self._over.finditer(t):
            if (not m[2] or not m[2].islower()) and not (m[1] == "." and _SHORT.search(t[:m.start()])):
                return t[:m.start()] + self.ask + t[m.end(1):] if m[1] in STOPS else t
        return None

    def asks(self, marks):
        return self.ask in marks or "?" in marks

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

    def words(self, t):
        """How many words, about."""
        return len(t.split()) if self.gap else len(t) // 2

    def again(self, A, B):
        """The new caption begins with the word the one before ends with: he said it twice."""
        last, first = self.cut(A)[0].split()[-1:], B.split()[:1]
        return bool(last and first) and last[0].lower() == first[0].lower().rstrip(ENDS + INNER)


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
    """A caption that went up. src: its own source words; said: when their first was, or it went up;
    at: when it went up (both epoch ms); now: that on the engine's clock; first: how it read then; m: its
    language's marks."""
    __slots__ = ("cap", "src", "src_lang", "said", "at", "now", "first", "m")

    def __init__(self, cap, src, src_lang, said, at, now):
        self.cap, self.src, self.src_lang, self.said, self.at, self.now, self.first = cap, src, src_lang, said, at, now, cap.text
        self.m = marks(cap.lang)

    def stop(self):
        """The full stop it had, where the next caption has taken it off since (seams.patch)."""
        return "." if self.first == self.cap.text + "." else ""


def follows(a, b):
    """b may go on from a: in the same language, and soon after it."""
    return a is not None and b is not None and a.cap.lang == b.cap.lang and b.said - a.at <= GAP_MS


class Joins:
    """The joins of one line of captions: the pipeline's own, or a language's own stream's. router: its
    Router, whose captions these are."""

    def __init__(self, pipe, router, tag=""):
        self._p, self._router, self._tag, self._call = pipe, router, tag, None
        self._small, self._large = collections.defaultdict(set), collections.defaultdict(set)   # words as this service shows them inside a line
        self._anew()

    def reset(self):
        """The wall is about to be cleared, or a service begins: what went up before is no caption to go on from."""
        if self._call is not None:
            self._p.unask(self._call)
        self._pay_here()
        self._anew()

    def _anew(self):
        self._caps, self._line = [], collections.deque()  # those that went up; those whose join is still to come
        self._a = self._b = self._gen = self._call = None     # the join in hand, and how far it has got
        self._rests, self._ends = False, False           # it waits for the next caption; none comes after those being checked
        self._owed, self._off, self._since, self._asks = "", None, 0, False    # a closing mark owed, the caption it came off, the words since; a question mark

    # ---- captions come ---------------------------------------------------------------------------
    def up(self, cap, src, src_lang, said):
        """A caption went up. said: when its words were (epoch ms)."""
        p = self._p
        if p.cfg.join_judge not in ("on", "log") or not p.cfg.router:
            return
        if not p.standing(cap):                          # at the Router as the wall was cleared: it can't be changed any more
            return self._come(None)
        first = min((t for t in said or () if t is not None), default=p.wall)
        x = _Up(cap, src or "", src_lang or "", min(first, p.wall), p.wall, p.now)
        self._caps.append(x)
        self._come(x)

    def over(self, gone=False):
        """Nothing goes on from the newest caption: Stop, a hold, the Router off; gone: its language.
        Those the Router is still checking belong to it."""
        self._ends = True
        self.settle(gone)

    def settle(self, gone=False):
        if self._ends and (gone or self._router.idle()):
            self._ends = False
            self._come(None)

    def _come(self, x):
        self._line.append(x)
        if self._rests:
            call, self._call, self._rests = self._call, None, False
            self._p.unask(call)
            self._go(self._next())
        elif self._gen is None:
            self._go()

    def _next(self):
        """The caption after the one in hand, None where none goes on from it, or WAIT."""
        if not self._line:
            return WAIT
        return self._line[0] if follows(self._b, self._line[0]) else None

    def _go(self, got=None):
        """The join in hand as far as it gets without an answer, then those behind it."""
        while True:
            try:
                if self._gen is None:
                    if not self._line:
                        return
                    self._a, self._b = self._b, self._line.popleft()
                    self._gen, got = self._join(self._a, self._b), None
                asks = self._gen.send(got)
            except StopIteration:
                self._gen = None
                continue
            except Exception as exc:                     # noqa: BLE001 -- the captions stand as they are
                self._gen = None
                self._p.log("warn", f"{self._tag}join: {type(exc).__name__}: {exc}")
                continue
            if asks is not None:
                self._call = self._p.ask("join", asks, JUDGE_MS if asks["ask"] in ("stop", "quote") else LUNA_MS, self._told)
                return
            got = self._next()
            if got is WAIT:
                self._rests, self._call = True, self._p.rest(NEXT_MS, self._told)
                return

    def _told(self, data, late):
        self._call, self._rests = None, False
        self._go(data if isinstance(data, dict) and "error" not in data else None)

    # ---- one join ----------------------------------------------------------------------------------
    # A generator: it yields a question, and is sent its answer or None; or None, and is sent the
    # caption that follows b, or None.
    def _join(self, a, b):
        if a is not None:
            for w in _WORD.findall(a.cap.text):
                if w != "I" or a.cap.lang != "en":
                    (self._small if w[0].islower() else self._large)[a.cap.lang].add(w)
        if not follows(a, b) or b.cap.lang in NO_STOPS:
            return
        del self._caps[:max(0, self._caps.index(b) - KEEP)]
        did, note, owed = [], {}, self._owed
        if owed:
            yield from self._still(a, b, did, note)
        self._pay(a, b, did)
        # A caption that opens a quotation, wherever in it, begins something else; one of marks alone, nothing.
        if not owed and self._p.now - b.now <= LATE_MS and says(a.cap.text) and says(b.cap.text) and b.m.open not in b.cap.text:
            yield from self._mend(a, b, did, note)
        if self._p.cfg.join_judge == "on" and "goes on" not in did and starts_small(b.cap.text) and b.m.goes_on(a.cap.text):
            self._put(a, b.m.goes_on(a.cap.text))
            did.append("comma in the quotation")
        if did or note:
            self._write(a, b, did, note)
        if (self._owed or self._asks) and (yield None) is None:
            self._pay_here()

    def _still(self, a, b, did, note):
        """A closing mark is owed, and the caption before ended at a comma: is the new one the quoted words
        still? (Nobody goes over to his own words in the middle of a clause: asked everywhere, it closed two
        English quotations there and helped none.)"""
        B, m = b.cap.text, b.m
        if self._p.now - b.now > LATE_MS or not says(B) or m.open in B or B.endswith((":", "：")) or not m.cut(a.cap.text)[1].strip():
            return
        d = yield self._question("quote", b, m.close(a.cap.text, self._owed), B, b.src)
        note["quote"] = d and d.get("digit")
        if note["quote"] == "2":
            self._back(a, m, did)

    def _back(self, a, m, did):
        """The quoted words ended before the new caption. Where a sentence ended with the mark that came off,
        it goes back there: the next one was his own from its start. Where the quoted sentence ran on, it goes
        on the caption before ("Blessed be the Lord, | God, our salvation,” | and I greet you")."""
        off, t = self._off, self._off.cap.text
        if m.ended(t):
            self._put(off, m.close(t, self._owed))
            self._owed = ""
        else:
            self._put(a, self._shut(a.cap.text, m))
        did.append("mark back")

    def _pay_here(self):
        """The words stopped with the caption in hand: what is owed goes on it."""
        did = (["question mark on"] if self._asks else []) + (["mark on"] if self._owed else [])
        if did:
            self._put(self._b, self._shut(self._b.cap.text, self._b.m))
            self._write(self._a, self._b, did, {})

    def _pay(self, a, b, did):
        """The marks owed: on the new caption, where the sentence or the quoted words end in it."""
        B, m = b.cap.text, b.m
        self._since += m.words(B)
        if self._owed and (m.open in B or B.endswith((":", "：")) or not says(B) or self._since > OWED_WORDS):
            self._back(a, m, did)
        ends = bool(self._owed) and m.ended(B + b.stop())
        if ends:
            B += b.stop()
        B = self._ask(B, did, m)
        if ends:
            B, self._owed = m.close(B, self._owed), ""
            did.append("mark on")
        self._put(b, B)

    def _ask(self, B, did, m):
        """The new caption with the question mark that is owed, if its sentence ends in it."""
        now = m.asked(B) if self._asks else None
        if now is None:
            return B
        self._asks = False
        if now != B:
            did.append("question mark on")
        return now

    def _shut(self, t, m):
        """A caption with every mark that is owed, though its sentence has not ended."""
        t = m.close(t.rstrip(f" –—-{INNER}") + m.ask if self._asks else t, self._owed)
        self._owed, self._asks = "", False
        return t

    def _mend(self, a, b, did, note):
        A, B, m, shut, way, low = a.cap.text, b.cap.text, b.m, "", "", False
        was = A, m.first(B)
        if m.end(A) == "quotation":
            # Closed without a mark of its own: taken off, the closing one would leave two sentences run together.
            if B.endswith((":", "：")) or not starts_small(B) and not m.marked(m.unclosed(A)[0]):
                return
            d = yield self._question("quote", b, A, B, b.src)
            note["quote"] = d and d.get("digit")
            if note["quote"] != "1":
                return
            A, shut = m.unclosed(A)
        if m.end(A) == "sentence":
            way = yield from self._stop(a, b, A, bool(shut), note)
            if way:
                low = yield from self._lowers(b, A)
        if not shut and not way:
            return
        # From here on nothing is asked: the marks are set by how the two read now. The new caption may
        # have lost its full stop to the next one meanwhile (seams.patch).
        B = b.cap.text
        if (a.cap.text, m.first(B)) != was:
            note["changed"] = True
            return
        here = (["goes on"] if shut else []) + ([] if not way else ["no mark" if way == "none" else "comma"])
        if self._p.cfg.join_judge != "on":
            note["would"] = here
            return
        did += here
        if way:
            body, had = m.cut(A)
            A, self._asks = body + ("" if way == "none" else m.comma), m.asks(had)
        ends = bool(shut) and m.ended(B + b.stop())
        if ends:                                         # the next caption, asked about in its turn, may be somebody else's words
            B += b.stop()
        B = self._ask(m.small(B) if way and low else B, did, m)
        if ends:
            B = m.close(B, shut)
        elif shut:
            self._owed, self._off, self._since = shut, a, m.words(B)
        self._put(a, A)
        self._put(b, B)

    def _stop(self, a, b, A, goes_on, note):
        """What belongs after A's last word: "comma", "none", or "" for the mark that is there."""
        B = b.cap.text
        if b.m.closed(A):
            return ""
        d = yield self._question("doubt", b, A, B, b.src, self._ways(A, B, b.cap.lang))
        note["doubt"] = d and d["s"]
        if goes_on and starts_small(B):                  # inside a quotation that goes on: it does not begin a sentence
            return "comma" if d is not None and d["comma"] >= d["none"] else "none"
        if d is None or d["s"] <= b.m.doubt:
            return ""
        src = b.src
        if not b.m.done(B):
            n = yield None
            if n is not None and says(n.cap.text):
                B, src = b.cap.text + b.m.gap + n.cap.text, b.src + marks(b.src_lang).gap + n.src
        d = yield self._question("stop", b, A, B, src)
        note["judge"] = d and d.get("digit")
        way = b.m.ways.get(note["judge"], "")
        return "comma" if way == "none" and b.m.again(A, b.cap.text) else way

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

    def _lowers(self, b, A):
        """Whether the new caption takes a small letter. A word that may stand for God, one this service has
        not shown small, and one it has shown both ways, are asked about with both spellings printed."""
        B, lang, m = b.cap.text, b.cap.lang, b.m
        w, low = m.first(B), m.small(B)
        if low == B:
            return False
        if self._sure(w, lang) and w not in self._large[lang] and w.lower() not in DIVINE.get(lang, ()):
            return True
        body = m.cut(A)[0]
        d = yield self._question("spelling", b, A, B, b.src, [("keep", A, B), ("comma, small", body + m.comma, low), ("none, small", body, low),
                                                              ("comma, capital", body + m.comma, B), ("none, capital", body, B)])
        return bool(d and d.get("small"))

    def _ways(self, A, B, lang):
        """The join as it stands, and each way it may be mended: (its name, the caption before, the new one)."""
        m = marks(lang)
        body, low = m.cut(A)[0], self._lowered(B, lang)
        ways = [("keep", A, B), ("comma", body + m.comma, low), ("none", body, low)]
        if low != B and m.first(B).lower() in DIVINE.get(lang, ()):
            ways.append(("comma-cap", body + m.comma, B))
        return ways

    def _question(self, ask, b, A, new, src, ways=()):
        """What a question shows (scripts/join_judge.py): the captions before, the sentence or quotation on
        the screen, and the new caption, each with what was spoken. A: the caption before b, as it is asked
        about; new, src: b's words, perhaps with the next one's after them."""
        caps, i, m, heard = self._caps, self._caps.index(b), b.m, marks(b.src_lang)
        at = i - 1
        if ask == "quote":
            while at > max(0, i - QUOTATION) and m.open not in caps[at].cap.text:
                at -= 1
        else:
            while at > max(0, i - SENTENCE) and caps[at - 1].cap.lang == b.cap.lang and not m.end(caps[at - 1].cap.text):
                at -= 1
        lead = [x.cap.text for x in caps[at:i - 1]]
        body = {"ask": ask, "lang": b.cap.lang, "src_lang": b.src_lang,
                "earlier": m.gap.join(x.cap.text for x in caps[max(0, at - CONTEXT):at] if x.cap.lang == b.cap.lang),
                "on": m.gap.join([*lead, A]), "on_src": heard.gap.join(x.src for x in caps[at:i]), "new": new, "new_src": src}
        if ways:
            body["ways"] = [[way, m.gap.join(t for t in (*lead, x, y) if t)] for way, x, y in ways]
        return body

    # ---- what is done --------------------------------------------------------------------------------
    def _put(self, x, text):
        if text != x.cap.text:
            self._p.mend(x.cap, text, x.src)

    def _write(self, a, b, did, note):
        """In the record, with the new caption: what was thought of its join, what was done, and how long
        after it went up."""
        p, cap = self._p, b.cap
        note.update({**({"did": did} if did else {}), "ms": round(p.now - b.now)})
        p.kept(cap.row, cap.lang, cap.band).setdefault("joins", []).append(note)     # a row may hold two captions
        p.touch(cap.row)
        if did or note.get("would"):
            p.log("info", f"{self._tag}join: {', '.join(did) or 'would: ' + ', '.join(note['would'])} · "
                          f"{' '.join(a.cap.text.split()[-4:])} | {' '.join(cap.text.split()[:4])}")
