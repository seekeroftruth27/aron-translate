"""Where what is heard is cut into units for a translator (the page's sxCut, sxCutClf and
sxBounds). Quality outranks latency: a unit is a whole thought where the speaker gives one.

Two rules ship. The Pace rule reads Soniox's punctuation: the last sentence end, else at a
length a clause mark after which the speaker paused, else past a run of words a word they
paused after or a fixed count. The classifier (clf0) scores every gap between words from the
mark, the pause and the two words around it, within the Pace stop's word range. Its weights are
app/cut_models.json, given by whoever runs the pipeline; without them every stop cuts on
punctuation.

A cut is made only of words heard: the finals from the cursor, and of the tentative tail
whatever wet ink allows (wet.py). The words beyond it are read only for the pause after the
last.
"""
import re

from .. import js

# The Pace bar's stops: the dispatch floor (min, chars), a run-on's clause-mark length (comma)
# and the pause after a mark it cuts at (clause, ms), the silence that ends a sentence
# (pause), the hold on the newest tentative word (hold), the no-mark backstop (runon, words);
# and the classifier's word range. Soniox's stop is the Pace rule alone.
PACE = [
    {"name": "Soniox", "min": 20, "comma": 20, "clause": 300, "pause": 1300, "hold": 0, "runon": 24, "punct": True},
    {"name": "Pronto", "min": 20, "comma": 20, "clause": 300, "pause": 1300, "hold": 0, "runon": 24,
     "words": {"min": 3, "from": 6, "decay": 0, "cap": 18}},
    {"name": "Moderato", "min": 25, "comma": 60, "clause": 900, "pause": 1300, "hold": 0, "runon": 28,
     "words": {"min": 7, "from": 10, "decay": 0.05, "cap": 16}},
    {"name": "Lento", "min": 40, "comma": 100, "clause": 1200, "pause": 2200, "hold": 0, "runon": 28,
     "words": {"min": 10, "from": 14, "decay": 0.05, "cap": 21}},
]
VETO, HARD = True, 2               # a sentence end after a word none ends on is a clause mark; Hard: twice `comma`
# The classifier: a gap at least `min` words in scoring `thr` (less `decay` a word past `from`)
# is cut; at `cap` words the best so far; at a silence the last word if it scores `sil`; k0:
# the newest word on its mark alone; noEnd 2: never at a bare gap after a word no piece ends on.
CLF0 = {"model": "nosat", "thr": 0.85, "lo": None, "decay": 0, "from": 6, "min": 3, "cap": 18, "sil": 0.5,
        "k0": "tc", "noEnd": 2}

# Words that cannot end a sentence, Romanian and English: articles, prepositions, conjunctions,
# clitics, and nothing a real sentence ends on ("Așa e.", "I think so.").
NO_END = set(("un o unui unei unor niște acest această acești aceste acel acea acei acele "
              "al a ai ale alor de la în cu pe din pentru prin spre către fără până între dintre printre lângă despre asupra "
              "și sau dar iar însă ci că dacă deși fiindcă deoarece ca să nici ori precum încât "
              "îl îi le ne mă te se vă își îmi îți ți mi ni li va vor vom vei veți aș ar ați foarte prea "
              "a an the of to in on at for with from by as into onto than and but or nor because if while which who whose whom "
              "my your its our their very every each such whether although unless during among between through toward towards upon via per "
              "i'm you're we're they're he's she's it's that's there's what's gonna wanna").split(" "))
CONNECT = set(("and but or so because then which while whereas although though unless until if when where "
               "și dar iar însă ci deci căci fiindcă deoarece pentru dacă deși când unde apoi atunci care încât ca").split(" "))
# English a piece hardly ends on without a mark, beyond NO_END (the classifier's bare gaps only).
CLF_EN_NO_END = set(("will would shall should can could must may might be been being is was were "
                     "has had have do does did going got i we they he she that this these those so even really just not never").split(" "))

_CLOSE = "[\"'’”)\\]]?"
_MARK = re.compile("([.!?…,;:])" + _CLOSE + "\\Z")
_NUMBER = re.compile("[0-9][.,;:]" + _CLOSE + "\\Z")    # "120." with nothing after: a number still arriving
_TERM = re.compile("[.!?…]" + _CLOSE + "\\Z")
_CLAUSE = re.compile("[,;:]" + _CLOSE + "\\Z")
TURN_LETTERS, TURN_SHARE = 12, 0.8


def b_norm(w):
    """A word as the word lists have it."""
    w = w.lower().replace("ş", "ș").replace("ţ", "ț").replace("’", "'")
    return "".join(c for c in w if js.letnum(c) or c in "'-")


def bare(w):
    """The classifier's word: punctuation off, lower case."""
    return ("".join(c for c in w if js.letnum(c) or c in "_'-") or w).lower()


def u16(p, c):
    """Where offset c of p is, counted as JavaScript counts."""
    return js.length(p[:c])


class Bound:
    """A gap after a word of the pending text, and what is known of it."""
    __slots__ = ("c", "mark", "term", "veto", "gap", "word", "connect", "next", "after", "s", "e")

    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)


def turn(text, letters, going=""):
    """Where another speaker begins: a sentence ended, and from there it is another language, with
    enough of one on either side to go by. 0: nowhere. letters: [(language, how many)] a word.
    going: the language of the unit before, whose speaker's the first words are however few: the
    end of a sentence cut at its comma. A phrase quoted in another language is none: in a bilingual
    service of three hours the language changed 53 times after a sentence's end, each a speaker's
    turn, and 7 times within one, each a quotation (2026-12-15)."""
    spans, own = js.word_spans(text), {}
    for k, (lang, n) in enumerate(letters):
        was = max(own, key=own.get, default=None)
        if (lang and was and lang != was and own[was] >= max(0 if was == going else TURN_LETTERS, TURN_SHARE * sum(own.values()))
                and _TERM.search(text[:spans[k - 1][1]]) and _goes_on(letters[k:], lang)):
            return spans[k - 1][1]
        if lang:
            own[lang] = own.get(lang, 0) + n
    return 0


def _goes_on(letters, lang):
    so_far = 0
    for x, n in letters:
        if x and x != lang:
            return False
        so_far += n
        if so_far >= TURN_LETTERS:
            return True
    return False


class Heard:
    """The pending text as the cut rules read it: the finals from the cursor, then the
    tentative tail, and the tokens under both (finals: words.toks; the tail's offsets are into
    the raw tail, of which the first `skip` characters were sent already)."""

    def __init__(self, words, tail, tail_toks, skip, audio_ms):
        self.fin, fl = words.text, len(words.text)
        self.full, self.audio_ms = self.fin + tail, audio_ms
        self.segs = [(t.a - words.sent, t.b - words.sent, t) for t in words.toks if t.b > words.sent]
        self.segs += [(fl + max(0, t.a - skip), fl + t.b - skip, t) for t in tail_toks if t.b > skip]

    def _time(self, a, b):
        """The earliest start and latest end of the letter-bearing tokens under [a, b): a mark
        has its own, later time and is not speech."""
        s = e = None
        for ga, gb, t in self.segs:
            if gb <= a or ga >= b or not js.has_letnum(self.full[max(ga, a):min(gb, b)]):
                continue
            if t.s is not None and (s is None or t.s < s):
                s = t.s
            if t.e is not None and (e is None or t.e > e):
                e = t.e
        return s, e

    def bounds(self, p, every):
        """The candidate gaps in p: every word ending in a mark, or with `every` each word."""
        words, out = js.word_spans(self.full), []
        for i, (a, b) in enumerate(words):
            if b > len(p):
                break
            w = self.full[a:b]
            pm = _MARK.search(w)
            if pm and i == len(words) - 1 and _NUMBER.search(w):
                continue
            if not pm and not every:
                continue
            term = bool(pm) and pm[1] in ".!?…"
            prev = (b_norm(w[:pm.start()]) or (b_norm(self.full[slice(*words[i - 1])]) if i > 0 else "")) if pm else b_norm(w)
            gap, (s, e) = None, self._time(a, b)
            if e is not None:
                if i + 1 < len(words):
                    ns = self._time(*words[i + 1])[0]
                    if ns is not None:
                        gap = ns - e
                elif self.audio_ms > e:
                    gap = self.audio_ms - e
            nxt = self.full[slice(*words[i + 1])] if i + 1 < len(words) else ""
            out.append(Bound(c=b, mark=bool(pm), term=term, veto=term and prev in NO_END, gap=gap, word=w,
                             connect=b_norm(nxt) in CONNECT, next=nxt, after=len(words) - 1 - i, s=s, e=e))
        return out

    def each(self, p, cut, key, better, spans=js.word_spans):
        """One value a word of p[:cut], from the tokens under it that bear a letter or a digit."""
        src, out = p[:cut], []
        for a, b in spans(src):
            v = None
            for ga, gb, t in self.segs:
                x = getattr(t, key)
                if gb <= a or ga >= b or x is None or not js.has_letnum(src[max(ga, a):min(gb, b)]):
                    continue
                if v is None or better(x, v):
                    v = x
            out.append(v)
        return out

    def said(self, p, cut):
        """When each word was said: its latest end."""
        return self.each(p, cut, "said", lambda n, o: n > o)

    def conf(self, p, cut):
        """Its least sure piece: one shaky syllable makes another word."""
        return self.each(p, cut, "conf", lambda n, o: n < o)

    def places(self, p, cut):
        """Where each word ended in the page's audio."""
        return self.each(p, cut, "at", lambda n, o: n > o)

    def starts(self, p, cut, spans=js.unit_spans):
        """Where each piece of it began that the Original may be cut at (js.unit_spans)."""
        return self.each(p, cut, "begun", lambda n, o: n < o, spans)

    def first(self, place):
        """The first word that ends after a place: where it begins, and its middle, or None."""
        t = next((t for a, b, t in self.segs if t.at is not None and t.at > place and None not in (t.s, t.e)
                  and js.has_letnum(self.full[max(a, 0):b])), None)
        return None if t is None else (t.at - (t.e - t.s), t.at - (t.e - t.s) / 2)

    def last(self):
        """Where the last word heard ends in the page's audio."""
        return max((t.at for a, b, t in self.segs if t.at is not None and js.has_letnum(self.full[max(a, 0):b])), default=0.0)

    def upto(self, p, place):
        """How much of p ends by there."""
        return max((b for (_, b), at in zip(js.word_spans(p), self.places(p, len(p))) if at is not None and at <= place), default=0)

    def langs(self, p, cut):
        return [x for x in self.each(p, cut, "lang", lambda n, o: False) if x]

    def letters(self, p, cut):
        """[(language, letters)] a word."""
        return list(zip(self.each(p, cut, "lang", lambda n, o: False), (js.letters(w) for w in js.words(p[:cut]))))

    def span(self, p, cut, tap):
        s = [v for v in self.each(p, cut, "s", lambda n, o: n < o) if v is not None]
        e = [v for v in self.each(p, cut, "e", lambda n, o: n > o) if v is not None]
        return {"tap": tap, "s": min(s), "e": max(e)} if s and e and tap is not None else None


def score(m, b, k, model="nosat"):
    """The classifier's belief that the piece may end at b, with k words heard after it."""
    w = m["models"].get(f"{model}_k{k}")
    if not w:
        return None
    x = [1 if _TERM.search(b.word) else 0, 1 if _CLAUSE.search(b.word) else 0, min(0 if b.gap is None else b.gap, 3000) / 1000]
    here, nxt = bare(b.word), bare(b.next or "")
    x += [1 if here == v else 0 for v in m["vocab"]]
    x += [1 if nxt == v else 0 for v in m["vocab"]]
    z = w["intercept"]
    for i, xi in enumerate(x):
        z += (xi - w["mean"][i]) / w["scale"][i] * w["coef"][i]
    return 1 / (1 + js.exp(-z))


class Cutter:
    """sxCut: where to cut the pending text p, given why it is looked at now: "size" (a word
    came), "endpoint" (Soniox heard a pause), "idle" and "hardidle" (nothing came), "stop"."""

    def __init__(self, cfg, models):
        self.cfg, self.models, self.veto = cfg, models, VETO

    def stop(self):
        return PACE[max(0, min(len(PACE) - 1, self.cfg.pace))]

    def algo(self):
        return "clf0" if self.models and not self.stop().get("punct") else "pace"

    def cut(self, reason, p, heard):
        if not js.has_letter(p):
            return 0
        if reason in ("stop", "hardidle"):
            return len(p)
        if self.algo() == "clf0":
            return self._clf(reason, p, heard)
        return self._pace(p, heard)

    def _pace(self, p, heard):
        st = self.stop()
        floor, comma, ro, pz = self.cfg.min_chars, st["comma"], st["runon"], st["clause"]
        nw = len(js.words(p))
        bs = heard.bounds(p, ro > 0 and nw > ro)

        def whole(b):
            return js.length(js.trim(p[:b.c])) >= floor

        term = None                          # 1. a sentence: the last end, if what it closes is long enough
        for b in bs:
            if b.mark and b.term and not (self.veto and b.veto):
                term = b
        if term and whole(term):
            return term.c
        if js.length(p) > comma:             # 2. a run-on: the last clause mark the speaker paused after
            last = paused = None
            for b in bs:
                if not (b.mark and (not b.term or (self.veto and b.veto))) or u16(p, b.c) <= 20 or not whole(b):
                    continue
                last = b
                if pz > 0 and b.gap is not None and b.gap >= pz:
                    paused = b
            if paused:
                return paused.c
            if last and (pz == 0 or js.length(p) > comma * HARD):
                return last.c
        if ro > 0 and nw > ro:               # 3. no mark at all: a word paused after, or `runon` words in
            def ok(b):
                return u16(p, b.c) > 20 and whole(b)

            def back(i):                     # never on a word no sentence ends on
                while i > 0 and b_norm(bs[i].word) in NO_END and ok(bs[i - 1]):
                    i -= 1
                return i
            at = -1
            for k, b in enumerate(bs):
                if ok(b) and pz > 0 and b.gap is not None and b.gap >= pz:
                    at = k
            if at >= 0:
                i = back(at)
                if ok(bs[i]):
                    return bs[i].c
            i = back(min(ro, len(bs)) - 1)
            if ok(bs[i]):
                return bs[i].c
        return 0

    def _clf(self, reason, p, heard):
        r, m = {**CLF0, **(self.stop().get("words") or {})}, self.models
        bs = heard.bounds(p, True)
        if not bs:
            return 0
        last = bs[-1]
        # A silence is no proof of an end: the last word goes only on a mark, not after a word
        # none ends on, and if the classifier, reading the silence as the pause, agrees.
        if reason in ("idle", "endpoint") and last.after == 0 and last.mark and len(bs) >= r["min"] and b_norm(last.word) not in NO_END:
            p0 = score(m, last, 1)
            if p0 is not None and p0 >= r["sil"]:
                return last.c
        best = None
        for i in range(r["min"] - 1, len(bs)):
            b = bs[i]
            if b.after < 1:
                break                        # no word heard after it yet
            if r["noEnd"] and not b.mark and (b_norm(b.word) in NO_END or (r["noEnd"] == 2 and b_norm(b.word) in CLF_EN_NO_END)):
                continue
            bar = r["thr"] - r["decay"] * max(0, (i + 1) - r["from"])
            p1 = score(m, b, 1, r["model"])
            if p1 is None:
                continue
            if p1 >= bar:
                return b.c
            if r["lo"] is not None and p1 > r["lo"] and b.after >= 2:
                p2 = score(m, b, 2, r["model"])
                if p2 is not None and p2 >= bar:
                    return b.c
            if best is None or p1 > best[0]:
                best = (p1, b.c)
        if (r["k0"] and last.after == 0 and last.mark and len(bs) >= r["min"] and b_norm(last.word) not in NO_END
                and ("t" if last.term else "c") in r["k0"]):
            return last.c                    # a mark Soniox shows with nothing after it is already the final one
        if best and len(bs) + last.after >= r["cap"]:
            return best[1]
        return 0
