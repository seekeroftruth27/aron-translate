"""The line before the wall: what Soniox has translated is a caption once it has passed here.

With the Decision Router on, each Soniox segment is checked before it is shown, and a doubtful one
is translated again by the Model picker's translator. So is one that comes after a doubtful mark:
the translator writes the mark too, and both go up together (joins.py). With the Router off and
Pace on Soniox (Config.every) nobody is asked first: the Model writes every line.

One line, so captions keep their order: a segment sent on holds those behind it, though their
checks are already running. A check is capped, and running over shows Soniox's text; where it
gives no answer, a word Soniox was unsure of stands in for it.

Where the Model writes every line, none waits for Soniox's translation of it, which is only there
for want of a better one: the Model is asked when a segment's words are final (ahead).

A line does not hang on one request. Of 500 to Terra 7 took over 1.4 s, each of them alone: OpenAI had
begun on it, the connection was well, and the next was as quick as ever (2026-12-28). So one that
takes twice as long as usual is asked again, over another connection. A second later another
model is asked (Config.backups), and at once where the Model fails or says nothing that can be
shown. The first answer that can goes up; Soniox's text does where there is none. (Another Pace's
units go the same way, without Soniox's text: pump.py.)

The pipeline's own Router has its one stream; with three languages or more each language's
stream has a Router of its own (sxlane.py), its host, which shows what it decides and keeps no
ears. Its log lines name the language.
"""
import collections
import re

from .. import js
from . import quotes
from .seams import word_key

CTX, TIMEOUT_MS = 12, 1200
EAR_WAIT_MAX_MS = 1500
HEAR_MODEL = "gemini-3.6-flash"    # the one translator that takes the segment's audio
EVERY = "every"                    # why a line is sent on, where all are
FIRST, AGAIN, BACKUP = "first", "again", "backup"       # whom a line was asked of: the Model, the Model once more, another
WORD = "word"
USUAL_MS, KNOWN, RECENT = 600, 3, 15     # what an answer takes, until so many have come; then the middle one of the newest
SOONEST_MS, LATEST_MS = 800, 2000  # the Model is asked again after twice the usual, no sooner and no later than this
BACKUP_MS, GIVE_UP_MS = 1000, 2200       # so long after that the backup is asked, and Soniox's text goes up
LEAST_MS = 1000                    # what whoever is asked has, at the least
_KEY = re.compile(r"\b(?:sk|xai|AIza)[\w*-]{8,}|\S*\*{4,}\S*")       # as OpenAI has one in "Incorrect API key provided"
ILL, ILL_MS = 2, 1500              # so many lines in a row it was late with or failed: both are asked at once, and have no longer


class Answers:
    """How the models have been answering: what each usually takes, and the lines in a row it was late with or failed."""

    def __init__(self):
        self.forget()

    def forget(self):
        self._took, self._bad = {}, collections.Counter()

    def took(self, model, ms, what=""):
        """what: "" a whole line; WORD, the first word of a longer answer (pump.py)."""
        self._took.setdefault((model, what), collections.deque(maxlen=RECENT)).append(ms)

    def twice(self, model, what=""):
        """Twice what it usually takes. By then it is late."""
        took = sorted(self._took.get((model, what), ()))
        return min(max(SOONEST_MS, 2 * (took[len(took) // 2] if len(took) >= KNOWN else USUAL_MS)), LATEST_MS)

    def patience(self, model, wait=0):
        """How long a line waits for it: until it is asked again (None: it is not), and until it is given up.
        wait: for the ears, before it is asked at all."""
        if self.ill(model):
            return None, wait + ILL_MS
        again = wait + self.twice(model)
        return again, again + GIVE_UP_MS

    def ill(self, model, lines=ILL):
        """It was late with so many lines in a row, or failed them."""
        return self._bad[model] >= lines

    def bad(self, model):
        """One it was late with, or failed. Is it ill from this one on?"""
        self._bad[model] += 1
        return self._bad[model] == ILL

    def well(self, model):
        """It answered in time. Was it ill until now?"""
        return self._bad.pop(model, 0) >= ILL


class _Segment:
    def __init__(self, at, ro, en, row, said, span, lang, conf, src_lang=None, begun=()):
        self.at, self.ro, self.en, self.row, self.begun = at, ro, en, row, begun
        self.said, self.span, self.lang, self.conf = said, span, lang, conf
        self.src_lang = src_lang                         # a language's own stream: what its words were in
        self.ctx = {"ro": ro, "en": en}                  # as later checks see it: in step with what was shown
        self.checked, self.verdict = False, None
        self.sent_at, self.model, self.backup = None, "", ""
        self.call = None                                 # its check, while that is out
        self.anew, self.wall, self.spoken = False, 0, ""     # it goes on from nothing said before; when it came (epoch ms); in which language
        self.join, self.why, self.before = None, "", None    # Luna's score of the mark before it; why it is sent on; what of the screen the translator is told
        self.every = False                               # nobody was asked first
        self.body, self.wait, self.until = {}, 0, 0      # what the Model is asked; how long the ears are waited for first; when it is given up
        self.asked, self.out, self.timer = {}, {}, None  # whom it was asked of: when; those still out: their call; when more is done
        self.unfit = []                                  # answers that cannot be shown: (whose, it, what is wrong)
        self.bad = self.up = False                       # it counts against the Model; it is on the wall
        self.line = self.got = None                      # asked ahead: the segment it became; its answer, where that was here first
        self.late = {}                                   # for the record, where one request was not enough


class Router:
    def __init__(self, pipe, host=None):
        """host: who shows what is decided, and gives the ears' part of a request (the pipeline,
        or one language's stream)."""
        self._p, self._line, self._ctx, self._ahead = pipe, collections.deque(), [], None
        self._h = host or pipe
        self._tag = "" if host is None else f"[{host.lang}] "
        self.clear()

    def clear(self):
        self.tally = {"checks": 0, "slow": 0, "sent": 0, "why": {}, "mtFail": 0, "again": 0, "backup": 0, "earAsk": 0, "earGot": 0}

    def forget(self):
        """What was said before is not the next check's context. Segments in line still go up."""
        self._ctx = []
        self._give_up_ahead()

    def idle(self):
        """No segment is on its way up."""
        return not self._line

    def waiting(self):
        """How many stand behind the first."""
        return max(0, len(self._line) - 1)

    # ---- a segment comes ------------------------------------------------------------------
    def commit(self, ro, en, row, said, span, lang, conf, src_lang=None, begun=()):
        p = self._p
        s = _Segment(p.now, ro, en, row, said, span, lang, conf, src_lang, begun)
        s.anew, s.wall = self._h.joins.anew(), p.wall
        ctx, before = [dict(c) for c in self._ctx], list(self._line)
        self._ctx = [*self._ctx, s.ctx][-CTX:]
        self._line.append(s)
        if not ro:
            s.checked = True
            return
        src = s.spoken = src_lang or row.j.get("src_lang") or next((c for c in p.cfg.pair() or () if c != lang), "")
        if p.cfg.every:
            s.checked = s.every = True
            return
        self._give_up_ahead()                            # the Router was turned on just now
        self.tally["checks"] += 1
        join = self._h.joins.question(s, before)
        s.call = p.ask("route", {"ro": ro, "en": en, "ctx": ctx, "lang": lang, "src_lang": src, **({"conf": conf} if conf else {}),
                                 **({"join": join} if join else {}), **p.cfg.told()},
                       self._timeout(), lambda d, late: self._checked(s, d))

    def _timeout(self):
        return self._p.cfg.router_timeout_ms or TIMEOUT_MS

    # ---- what comes back --------------------------------------------------------------------
    def _checked(self, s, d):
        p = self._p
        s.checked, s.verdict = True, d if isinstance(d, dict) and "error" not in d else None
        if s.verdict is None:
            self.tally["slow"] += 1
            p.log("info", f"{self._tag}Router: check over {js.num(self._timeout())} ms, Soniox kept")
            return
        s.join = d["join"] if isinstance(d.get("join"), (int, float)) and not isinstance(d.get("join"), bool) else None
        p.lat("route", p.now - s.at)
        if isinstance(d.get("ms"), (int, float)):
            p.lat("route_srv", d["ms"])                  # the provider's calls alone

    # ---- the line ---------------------------------------------------------------------------
    def run(self):
        """The first in line as soon as its check is back, and those behind it that only waited."""
        while self._line and self._line[0].checked and self._line[0].sent_at is None:
            s = self._line[0]
            if s.verdict is None and not s.every:
                s.verdict = stand_in(s.conf, self._p.cfg.router_unsure)
            if s.every:
                s.why = EVERY
            elif s.verdict is not None and s.verdict.get("route"):
                s.why = s.verdict.get("why", "undefined")
            else:
                s.why = self._h.joins.doubted(s)
            if s.why:
                self._send_on(s)
            else:
                self._show(s, None)

    def _send_on(self, s):
        p, why, t = self._p, s.why, self.tally
        t["sent"] += 1
        t["why"][why] = t["why"].get(why, 0) + 1
        clues = self._h.ear_clues(s.row.seq)
        if clues:
            t["earAsk"] += 1
        self._request(s, clues)
        early = self._asked_ahead(s)
        s.sent_at = early.sent_at if early else p.now
        again, until = p.answers.patience(s.model, s.wait)
        s.until = s.sent_at + until
        if early:
            early.line, s.asked[FIRST], s.out[FIRST] = s, s.sent_at, early.out[FIRST]
        else:
            self._ask(s, FIRST)
        if again:
            s.timer = p.rest(max(0, s.sent_at + again - p.now), lambda *_: self._overdue(s))
        elif s.backup:
            self._ask(s, BACKUP)
        if early and early.got:
            self._came(s, FIRST, *early.got)

    def _request(self, s, clues):
        """What the Model is asked for a segment."""
        p, why = self._p, s.why
        s.before = self._h.joins.before(s)
        s.model, s.backup = p.cfg.model, p.cfg.backups.get(s.lang, "")
        hear, pair, wait = s.model == HEAR_MODEL, p.cfg.pair(), max(0, min(EAR_WAIT_MAX_MS, p.cfg.ear_wait_ms or 0))
        told = {**({} if s.every else {"en": s.en}), **({"why": why} if why not in ("undefined", EVERY) else {}), **({"before": s.before} if s.before else {})}
        s.body = body = {"text": s.ro, "target_lang": s.lang, "model": s.model, "tts": False, **({"flagged": told} if told else {}),
                         **({"pair": pair} if pair else {}), **({"conf": s.conf} if s.conf else {}), **clues, **p.cfg.told()}
        if hear and s.span:
            body["hear"] = True
        if clues and why == "misheard" and wait:
            body["ear_wait_ms"] = s.wait = wait          # only a mis-hear gained by waiting for the ears
        if s.span and (hear or clues):
            body["audio"] = s.span

    # ---- a segment's words are there, Soniox's translation is not yet -----------------------
    def waits(self):
        """Does a line wait for Soniox's translation of it? With every line the Model's own only for the ears' sake: they
        are told of a line once it is cut."""
        return not self._p.cfg.every or bool(self._h.ear_clues(0))

    def ahead(self, ro, said, span, lang, conf):
        """These words are final. Their translation comes some 40 ms later (of 5,805 segments half; 9 in 10 within 55), and to 99
        in 100 no word is added until then. So where no other is before it the Model is asked now. If the segment is what it
        looked like, the request is its own; if not it is asked anew."""
        p = self._p
        self._give_up_ahead()
        if self.waits() or self._line:
            return
        s = self._ahead = _Segment(p.now, ro, ro, None, said, span, lang, conf)
        s.anew, s.wall, s.every, s.why, s.sent_at = self._h.joins.anew(peek=True), p.wall, True, EVERY, p.now
        self._request(s, {})
        s.out[FIRST] = p.ask("translate", s.body, max(LEAST_MS, p.answers.patience(s.model)[1]), lambda m, late: self._came_ahead(s, m, late))

    def _asked_ahead(self, s):
        """The same request, already made, or None."""
        early = self._ahead
        if early and early.body == s.body:
            self._ahead = None
            return early
        self._give_up_ahead()
        return None

    def _came_ahead(self, early, m, late):
        if early.line:
            self._came(early.line, FIRST, m, late)
        else:
            early.got = m, late

    def _give_up_ahead(self):
        if self._ahead:
            self._p.unask(self._ahead.out[FIRST])
            self._ahead = None

    def _ask(self, s, who):
        p, body = self._p, s.body
        s.asked[who] = p.now
        if who != FIRST:
            s.late[who] = js.js_round(p.now - s.sent_at)
        if who == AGAIN:
            self.tally["again"] += 1
            body = {k: v for k, v in body.items() if k != "ear_wait_ms"}      # they have been waited for
        if who == BACKUP:                                # the line alone, and the mark before it where it sets them well
            mark = s.before if p.cfg.sets_marks(s.backup) else None
            body = {**{k: body[k] for k in ("text", "target_lang", "tts", "pair", "conf", "about") if k in body}, "model": s.backup, "backup": True,
                    **({"flagged": {"before": mark}} if mark else {})}
        s.out[who] = p.ask("translate", body, max(LEAST_MS, s.until - p.now), lambda m, late: self._came(s, who, m, late))

    # ---- an answer comes, or does not --------------------------------------------------------
    def _overdue(self, s):
        """The Model has taken twice its usual time; then a second more, and its other try with it. That second is not
        waited where the line before was late as well."""
        p, s.timer = self._p, None
        if AGAIN not in s.asked:
            self._ask(s, AGAIN)
            if not p.answers.ill(s.model, 1):
                s.timer = p.rest(BACKUP_MS, lambda *_: self._overdue(s))
                return
        self._bad(s, "late")
        if s.backup and BACKUP not in s.asked:
            p.light("held", f"{s.model} is late with the last line sent on: {s.backup} writes it")
            self._ask(s, BACKUP)

    def _came(self, s, who, m, late):
        p, model, took = self._p, s.backup if who == BACKUP else s.model, self._p.now - s.asked[who]
        del s.out[who]
        if who != BACKUP:                                # its light says how the Model is doing, whoever writes the line
            self._heard(s, model, m, late, took, took - (s.wait if who == FIRST else 0))
        if s.up:
            return                                       # the backup's was first: this was only to hear whether the Model is well again
        got, wrong = self._read(s, who, model, m, late)
        if got and not wrong:
            return self._settle(s, who, got)
        s.unfit.append((who, got, wrong))
        s.late.setdefault("why", brief(wrong))
        if s.backup and BACKUP not in s.asked and not late:
            self._ask(s, BACKUP)
        elif not s.out:
            self._settle(s, *self._best(s))

    def _heard(self, s, model, m, late, took, own):
        """The Model answered, or did not. took: how long that was; own: without the wait for the ears."""
        p = self._p
        if late:
            p.light("held", f"{model} ran past {js.num(took / 1000)} s on the last line sent on" + ("" if s.backup else "; Soniox kept"))
        elif isinstance(m, dict) and "error" in m:
            p.light("error", f"{model}: {m['error'] or 'failed'}")
        elif isinstance(m, dict):
            p.lat("mt", took)
            p.light("live", f"{model} answered the last line sent on")
            p.answers.took(model, own)
            in_time(p, s)
            return
        self._bad(s, "late" if late else m["error"] or "failed" if isinstance(m, dict) else "no answer")

    def _read(self, s, who, model, m, late):
        """((the text, the ears' readings it was given, the mark it set before it or None) or None, what is wrong with it)."""
        p = self._p
        if late or not isinstance(m, dict):
            return None, "late" if late else "no answer"
        if "error" in m:
            return None, m["error"] or "failed"
        if m.get("clue_cut"):
            p.log("warn", f"{model} copied the Decision Router clue: {js.num(m['clue_cut'])} word(s) cut before display")
        if m.get("clue_dropped"):
            p.log("warn", f"{model} ran past the caption on a line the Router sent on: dropped" + ("" if s.backup else ", Soniox kept"))
        if who != BACKUP:                                # asked now and then, it never finds its prompt in the cache
            p.emit("cache", m.get("cache"), model)
        text = js.trim(m["text"]) if isinstance(m.get("text"), str) else ""
        if not text or m.get("runaway"):
            return None, "ran past the caption" if m.get("clue_dropped") or m.get("runaway") else "said nothing"
        got = text, m["ears"] if isinstance(m.get("ears"), dict) else None, m["mark"] if s.before and isinstance(m.get("mark"), str) else None
        return got, self._unfit(s, text)

    def _unfit(self, s, text):
        """Why an answer is no caption for this line, or ""."""
        return "only a mark" if js.has_letnum(s.ro) and not js.has_letnum(text) else "not translated" if untranslated(text, s.ro, s.en) else ""

    def _bad(self, s, why):
        against(self._p, s, why, "Soniox")

    def _best(self, s):
        """No answer is fit to be shown: (whose, it) of one that may be all the same, or (None, None) for Soniox's text."""
        some = [x for x in s.unfit if x[1]]
        if some and (some[0][2] == "only a mark" and s.why not in (EVERY, "join", "quote")       # "...": of a line that was doubted anyway
                     or len(some) > 1 and all(x[2] == "not translated" for x in some)):          # two models leave it as it is: names
            return some[0][:2]
        return None, None

    def _settle(self, s, who, got):
        p, s.up = self._p, True
        p.unask(s.timer)
        for x, call in list(s.out.items()):
            if not (who == BACKUP and AGAIN not in s.asked and x == FIRST):      # that one is heard out: is the Model well again?
                p.unask(call)
                del s.out[x]
        if who == BACKUP:
            self.tally["backup"] += 1
        self._show(s, got, s.backup if who == BACKUP else s.model)

    def _unask(self, s):
        for call in (s.call, s.timer, *s.out.values()):
            self._p.unask(call)
        s.out = {}

    # ---- another makes the captions from here (Pipeline._give_over) -------------------------
    def drop(self, langs):
        """These languages are not wanted any more: what is in line for them goes nowhere."""
        if self._ahead and self._ahead.lang in langs:
            self._give_up_ahead()
        for s in [s for s in self._line if s.lang in langs]:
            self._line.remove(s)
            self._unask(s)

    def flush(self):
        """What is in line goes up now, in its order, as Soniox wrote it."""
        self._give_up_ahead()
        while self._line:
            s = self._line[0]
            self._unask(s)
            if s.verdict is None or s.verdict.get("route"):
                s.verdict = None                         # no check, or no translation, that came to anything
            s.why = ""
            self._show(s, None)

    def _show(self, s, got, by=""):
        """got: (the translator's text, the ears' readings it was given, the mark it set before it or None), or None
        for Soniox's. by: which translator."""
        self._line.popleft()
        p, d = self._p, s.verdict
        text, why, note = s.en, "soniox", {}
        try:
            if s.why:
                if got and got[1] is not None:
                    self.tally["earGot"] += 1
                    self._h.ears_used(s.row.seq, got[1])
                if got:
                    text = quotes.unopened(got[0], s.ro, s.en, s.lang) if s.before else quotes.follow_source(got[0], s.ro, s.lang)
                    why = EVERY if s.every else "router-" + (s.why or "translation")
                    p.log("info", f"{self._tag}{'' if s.every else 'Router → '}{by}: {js.clip(got[0], 60)}" + (" (with an ear's reading)" if got[1] is not None else ""))
                else:
                    self.tally["mtFail"] += 1
                    p.log("warn", f"{self._tag}{s.model + ': ' + s.late.get('why', 'late') if s.every else 'Router: translator failed or slow'}, Soniox kept")
            p.lat("route_hold", p.now - s.at)
            self._note(s, why)
            note = self._h.joins.put(s, text, got[2] if got else None)
            self._remember(s, got)
            if why != "soniox":
                s.ctx["en"] = text
            self._say(s, why)
        except Exception as exc:                         # noqa: BLE001 -- an answer of no known shape
            text, why = s.en, "soniox"
            p.log("warn", f"{self._tag}Router: {exc}")
            self._h.entry(s.row, s.lang, s.src_lang)["route"] = {"error": str(exc)}
        last = self._h.last
        self._h.show(text, s.row, s.said, s.lang, why, by if why != "soniox" else "Soniox", s.src_lang, s.ro, s.begun)
        self._h.joins.wrote(s, why != "soniox", note)
        told, up = got[0] if got else s.en, self._h.last
        if p.cfg.marks() and up is not last and up.text != told:        # the translator is told what the screen says, marks and all
            pair = p.cfg.pair()
            p.emit("history_fix", {"src": s.ro, "tgt": up.text, "target_lang": s.lang, **({"pair": pair} if pair else {})})

    def _remember(self, s, got):
        """The translators' context: what was said, and what it became."""
        pair = self._p.cfg.pair()
        self._p.emit("history", {"src": s.ro, "tgt": got[0] if got else s.en, "target_lang": s.lang, **({"pair": pair} if pair else {})})

    def _note(self, s, why):
        d, j = s.verdict, self._h.entry(s.row, s.lang, s.src_lang)   # where the caption is kept
        j["hold_ms"] = js.js_round(self._p.now - s.at)
        if s.late:
            j["late"] = {"of": s.model, **s.late}
        if s.every:
            pass
        elif d is None:
            j["route"] = {"timeout": True, **({"sent": True, "why": s.why} if s.why else {})}
        elif d.get("standin"):
            j["route"] = {"timeout": True, "low": d["low"], "sent": True, "why": d["why"]}
        else:
            j["route"] = {**{k: d[k] for k in ("bad", "sens", "sl", "div", "low", "ms") if k in d}, "sent": bool(s.why), "why": s.why if s.why != "undefined" else ""}
        if why != "soniox":
            j["soniox_en"] = s.en
        elif s.why and not s.every:
            j["route"]["kept"] = "translator failed or slow"

    def _say(self, s, why):
        d = s.verdict
        if d is None:
            return
        if d.get("standin"):
            return self._p.log("info", f"{self._tag}Router: no answer in time, word at {js.to_fixed(d['low'], 2)} → misheard")
        f = lambda k: "-" if d.get(k) is None else js.to_fixed(d[k], 2)          # noqa: E731
        self._p.log("info", f"{self._tag}Router {js.num(d.get('ms', 'undefined'))}ms bad {f('bad')} sens {f('sens')} sl {f('sl')} div {f('div')} low {f('low')}"
                    + (f" join {js.to_fixed(s.join, 2)}" if s.join is not None else "")
                    + (f" → {s.why}" + (" (kept)" if why == "soniox" else "") if s.why else ""))


def against(p, s, why, or_else=""):
    """The Model is late with a line (or a batch of units, pump.py), or fails it. or_else: who has its lines meanwhile
    where it has no backup; "": nobody."""
    if not s.bad:
        s.bad = True
        if p.answers.bad(s.model):
            p.emit("trouble", s.model, brief(why), s.backup or or_else)


def in_time(p, s):
    """It answered as it should. Was it ill until now?"""
    if not s.bad and p.answers.well(s.model):
        p.emit("trouble", s.model, "", "")


def stand_in(conf, bar):
    """No answer in time: a word under the bar is a likely mis-hear."""
    sure = [c for c in conf or () if c is not None]
    if not bar or not sure or min(sure) >= bar:
        return None
    return {"route": True, "why": "misheard", "low": min(sure), "bad": None, "sens": None, "sl": None, "ms": None, "standin": True}


def brief(why):
    """What a provider says of a failure, for the record: its first words, and nothing of the key it was asked with."""
    return js.clip(_KEY.sub("(hidden)", js.string(why)), 90)


def untranslated(text, said, theirs):
    """An answer in the words that were spoken, where Soniox's translation is not. (Of 5,175 answers 15; 14 rightly.)"""
    a, b, c = ({word_key(w) for w in js.words(t)} for t in (text, said, theirs))
    return bool(a) and len(a & b) >= .8 * len(a) and len(c & b) < .5 * len(c)
