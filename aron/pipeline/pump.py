"""The units cut, and the translator (the page's queueUnit and pumpTranslate).

One call at a time, so the translator's rolling context stays in spoken order. While one is
out, the units cut pile up; the next call takes the leading run that shares a target, up to
BATCH_MAX_CHARS of source (the first unit always goes, whatever its length). The caption is
committed at the answer's "final" and the next call goes then; what follows is its voice, and a
failure there costs the voice alone.

A batch does not hang on one call, as a line before the wall does not (router.py). With no word of
it in twice the usual time it is asked again, over another connection, and a second later its
backup is asked too: at once where the Model fails, or says nothing. (Late answers are late with
their first word: of 500 calls 12 had none by 0.9 s, and none took over 0.45 s from there to the
last, 2026-12-28.) Each is a call as the first was, with the batch's voice on it. The first to say
a word has the batch, and the others are let go, so nothing is shown or said twice. After two such
batches in a row the backup is asked in the Model's place, and the Model beside it, unseen, until
it answers in time again. A call silent for STALL_MS is given up, and one still streaming at
TEXT_CAP_MS. With none left the batch is dropped: a gap in the captions rather than a wall that
stops, for here Soniox translates nothing that could stand in.

Now and then the Model only repeats what was said: about three captions an hour with Terra. The
server keeps such a reply from the wall and the voice, and says that it is one (as_said, translate.py);
then the backup is asked, or the Model once more. Whoever is second may leave the words as they are:
two of one mind have names before them.

A caption is asked for with the mark that belongs before it, and that mark is set as its first words
go up (joins.py): whether a sentence, or a quotation, ended with the caption before is known only then.

The answer comes as inputs: line {call, line} for each line of /translate's answer (delta,
audio_chunk, error, final); end {call} when it is over; answer {call, data} when it failed
(data None: no connection; {"error": why}, "HTTP 500" for one).

With three languages or more, each language translated into is a Lane: a pump of its own, so
each keeps its calls in spoken order and its context its own, and one language slow or failing
holds no other up. Each unit goes to every lane but the spoken language's, each in its band
(Direction.targets). The first band's caption is the row's, and the voice says it; the others'
are the row's `more`. Their captions carry their language and band, partials and fixes too, so
every output can tell them apart.
"""
from .. import js
from . import quotes
from .early import Early
from .joins import Joins, Line
from .model import Cap
from .router import AGAIN, BACKUP, BACKUP_MS, FIRST, HEAR_MODEL, WORD, against, brief, in_time
from .seams import Commits, Dispatched

STALL_MS, TEXT_CAP_MS, AUDIO_MS = 4000, 15000, 90000
RETRY_MS = 250                     # before a Model that failed is asked again
WELL_MS = 2500                     # a Model that was ill is well again if it has a whole batch by then
SOON_MS = 2000                     # a translator's first word is here by then, or something is wrong
BACKLOG_WARN = 3                   # units waiting before the log says so, once a backlog
BATCH_MAX_CHARS = 400              # about two units


class Unit:
    __slots__ = ("seq", "text", "row", "target", "spoke_at", "said", "conf", "span", "band", "after", "src", "begun", "up", "wall", "anew")

    def __init__(self, seq, text, row, target, spoke_at, said, conf, span, band=None, after=None, src=None, begun=(), up=None, wall=0, anew=False):
        self.seq, self.text, self.row, self.target = seq, text, row, target          # row: the source row's seq
        self.spoke_at, self.said, self.conf, self.span = spoke_at, said, conf, span
        self.band = band                                 # a lane's: the band its caption goes in
        self.after, self.src = after, src                # where the words before it ended in the page's audio; the language spoken
        self.begun = begun                               # where each of its own began
        self.up = up                                     # what of its caption is up already (early.Begun)
        self.wall, self.anew = wall, anew                # when it came (epoch ms); it goes on from nothing said before (joins.py)


class Asked:
    """Whom a batch was asked of, and how that went: what its calls share."""

    def __init__(self, model, backup, now, line, joined=None):
        self.model, self.backup, self.at = model, backup, now
        self.line, self.joined = line, joined            # as the marks see it (joins.Line); what became of the one before it, once that is set
        self.whom = []                                   # FIRST, AGAIN, BACKUP: those asked so far
        self.late = {}                                   # for the record, where one call was not enough
        self.bad = False                                 # it counts against the Model
        self.as_said = False                             # one of them left the words as they were said

    def left(self):
        """Who has not been asked yet: the Model once more, its backup."""
        return [x for x in (AGAIN, BACKUP) if x not in self.whom and (x == AGAIN or self.backup)]

    def told(self):
        """For the record: a batch that one call was not enough for."""
        return {"of": self.model, **self.late} if self.late else None


class Call:
    """One request to a translator, and how it stands."""

    def __init__(self, call, batch, row, n, text, target, who, asked, now, band=None):
        self.call, self.batch, self.row, self.n, self.text = call, batch, row, n, text
        self.who, self.asked, self.model = who, asked, asked.backup if who == BACKUP else asked.model
        self.seg, self.target, self.req_at = f"s{n}", target, now
        self.band = band                                 # None: the one translator's; a lane's: its band, 0 the first
        self.spoke_at = batch[0].spoke_at or 0
        self.said = [t for u in batch for t in u.said]
        self.up = batch[0].up                            # what of the caption was up before it was asked (early.Begun)
        self.full, self.why = "", ""                     # what came so far; why it was given up here
        self.mark = None                                 # the mark that belongs before it, as the answer has it
        self.delta = self.audio = self.committed = self.ended = False
        self.gate = True                                 # it holds the gate until its final
        self.shown = False                               # some of its caption is on the wall
        self.old = False                                 # from before the last Start: not sent again


class Lane:
    """One language of a service in three or more: its translator, and its captions' own
    marks, newest captions (what a reply may not restate) and last caption (its seams)."""

    def __init__(self, pipe, lang):
        self.lang, self.last = lang, None
        self.quotes, self.commits, self.joins = quotes.Quotes(pipe._edit, pipe.log), Commits(), Joins(pipe, self, f"[{lang}] ")
        self.pump = Pump(pipe, self)

    def still(self):
        return self.pump.still()


class Pump:
    def __init__(self, pipe, lane=None):
        self._p, self.lane = pipe, lane
        self._home = lane or pipe                        # whose quotes, commits and last caption these are
        self.backlog_warned, self.in_flight_since = False, 0
        self.calls, self.model = {}, ""                  # model: the one its units were last cut for
        self.early = Early(self)                         # the caption of what is being said, begun before its end
        self.reset()

    def reset(self):
        """Start: the last session's units are not this one's."""
        self.pending, self.translating, self.retry = [], False, None
        self.dispatched = Dispatched()
        for c in self.calls.values() if self._p.placed else ():
            c.gate, c.old = False, True                  # one still out may finish, and holds up nothing

    def still(self):
        """No caption is on its way up."""
        return not (self.pending or self.retry or any(not c.committed for c in self.calls.values()))

    # ---- the units ------------------------------------------------------------------------
    def fresh(self, text, said):
        """Not the same words from the same audio as a unit already sent on."""
        again, gap = self.dispatched.repeated(text, said)
        if again:
            self._p.log("warn", f"unit dropped — identical text was already dispatched, same audio ({js.length(text)}c)")
            return False
        if gap is not None:
            self._p.log("info", f"repeat captioned — same words as a recent unit, spoken again {js.to_fixed(gap, 1)}s later")
        return True

    def queue(self, text, row, said, conf, span, band=None, after=None, src=None, target=None, again=False, begun=()):
        """A unit cut. Its target is stamped now: a turn while it waits does not move it. A lane's
        was found fresh once, before it went to every lane (Pipeline._queue). again: it was cut
        while another made this language's captions."""
        p = self._p
        if not text or (self.lane is None and not again and not self.fresh(text, said)):
            return
        self.model = p.cfg.model
        p.units += 1                                     # one count for every pump: they hand units on
        target = self.lane.lang if self.lane is not None else target or p.target()
        self.pending.append(Unit(p.units, text, row, target, p.spoke_at, list(said or ()), list(conf or ()), span, band, after, src, begun,
                                 None if again else self.early.take(), p.wall, self._home.joins.anew()))
        if len(self.pending) >= BACKLOG_WARN and not self.backlog_warned:
            self.backlog_warned = True
            now, first = p.now, self.pending[0].spoke_at
            waited = js.to_fixed((now - (first or now)) / 1000, 1)
            state = (f"a call has been out {js.to_fixed((now - self.in_flight_since) / 1000, 1)}s" if self.in_flight_since
                     else "GATE STUCK — closed with no call out" if self.translating else "nothing in flight")
            p.log("warn", f"translator backlog{'' if self.lane is None else ' [' + self.lane.lang + ']'}: {len(self.pending)} unit(s)"
                          f" waiting, oldest spoken {waited}s ago ({state})")
        self.pump()

    def pump(self):
        p = self._p
        if self.translating or (not self.pending and not self.retry):
            return
        self.translating = True
        if self.retry:
            (batch, row, n, shown, asked), self.retry = self.retry, None      # the same row and caption: it replaces what failed
            self._ask(AGAIN, asked, batch, row, n, shown)
            return
        self.pending.sort(key=lambda u: u.seq)
        target, band = self.pending[0].target, self.pending[0].band
        cut = next((i for i, u in enumerate(self.pending) if u.target != target or u.band != band or i and (u.up or self.pending[0].up)),
                   len(self.pending))                    # one whose caption is begun goes by itself
        chars, capped = 0, False
        for i in range(cut):
            chars += js.length(self.pending[i].text) + (1 if i else 0)
            if i and chars > BATCH_MAX_CHARS:
                cut, capped = i, True
                break
        batch, self.pending = self.pending[:cut], self.pending[cut:]
        if not self.pending:
            self.backlog_warned = False
        else:
            p.log("info", f"batch split at {'size cap' if capped else 'a caption begun' if self.pending[0].target == target and self.pending[0].band == band else 'direction change'} → {target}"
                          + ("" if band is None else f" · band {band + 1}")
                          + f" ({len(batch)} unit(s), {len(self.pending)} held)")
        row, up = p.row_of(batch[0].row) or p.add_row(src=""), batch[0].up
        if not up:
            p.caps += 1
        model = self.model if p.placed and p.cfg.none() else p.cfg.model     # "none" was picked since: these are still the Model's
        backup = p.cfg.backups.get(batch[0].target or p.target(), "")
        first = batch[0]
        line = Line(first.target or p.target(), [t for u in batch for t in u.said], first.wall, first.anew, " ".join(u.text for u in batch))
        asked = Asked(model, "" if up and not p.cfg.goes_on(backup) else backup, p.now, line, up.joined if up else None)
        ill = bool(asked.backup) and p.answers.ill(model)
        body = self._ask(BACKUP if ill else FIRST, asked, batch, row, up.n if up else p.caps, bool(up))
        if ill:
            self._listen(asked, body)

    def _ask(self, who, asked, batch, row, n, shown=False):
        """A batch goes to the Model, to it once more, or to its backup. What was asked."""
        p, text, conf = self._p, " ".join(u.text for u in batch), []
        for u in batch:
            k = len(js.words(u.text))
            conf += [None if v is None else js.js_round(v * 100) / 100 for v in u.conf] if len(u.conf) == k else [None] * k
        c = Call(p.new_call(), batch, row, n, text, batch[0].target or p.target(), who, asked, p.now, batch[0].band)
        c.shown = shown
        asked.whom.append(who)
        if who != FIRST:
            asked.late[who] = js.js_round(p.now - asked.at)
        if who == AGAIN:
            p.router.tally["again"] += 1                 # one count, whoever cuts
        p.note_spoken(c.seg, batch[0].src)
        p.owns(c.call, self)
        p.emit("shown", c.seg, c.said)
        spans = [u.span for u in batch]
        audio = ({"tap": spans[0]["tap"], "s": min(x["s"] for x in spans), "e": max(x["e"] for x in spans)}
                 if all(x and x["tap"] == spans[0]["tap"] for x in spans) else None)
        self.calls[c.call] = c
        p.arm(f"stall {c.call}", STALL_MS)
        p.arm(f"cap {c.call}", TEXT_CAP_MS)
        self._watch(c)
        self.in_flight_since = self.in_flight_since or p.now
        hear, clues, pair = c.model == HEAR_MODEL, p.ear_clues(*(u.row for u in batch)) if who != BACKUP else {}, p.cfg.pair()
        before = self._home.joins.before(asked.line) if asked.joined is None and p.cfg.sets_marks(c.model) else None
        body = {"text": text, "target_lang": c.target, "model": c.model, "tts": False, **({"pair": pair} if pair else {}),
                **({"conf": conf} if any(v is not None for v in conf) else {}), **({"hear": True} if hear else {}), **clues,
                **({"audio": audio} if audio and (hear or clues) else {}), **({"backup": True} if who == BACKUP else {}),
                **({"early": c.up.asks()} if c.up else {}), **({"flagged": {"before": before}} if before else {}),
                **({"may_stay": True} if p.placed and (asked.as_said or row.j.get("src_lang") == c.target) else {}), **p.cfg.told()}      # as it was said
        p.emit("ask", c.call, "translate", body)       # the voice is the engine's to add
        return body

    # ---- the Model is late ----------------------------------------------------------------------
    def _watch(self, c):
        """So long may it say nothing, from the start or in the middle; then another is asked beside it."""
        p, a = self._p, c.asked
        if p.placed and not c.old and (a.left() or not a.bad):
            p.arm(f"late {c.call}", BACKUP_MS if c.who == AGAIN and not c.delta else p.answers.twice(c.model, WORD))

    def _late(self, c):
        """Nothing in twice the usual time: the Model is asked once more, and a second later its backup is asked too. That
        second is not waited where the batch before was late as well."""
        p, a = self._p, c.asked
        if c.old:                                        # not asked again
            return
        if AGAIN in a.left():
            self._ask(AGAIN, a, c.batch, c.row, c.n, c.shown)
            if BACKUP in a.whom or not p.answers.ill(a.model, 1):
                return
        against(p, a, "late")
        if BACKUP in a.left():
            p.light("held", f"{a.model} is late with this caption: {a.backup} is asked too")
            self._ask(BACKUP, a, c.batch, c.row, c.n, c.shown)

    def _beside(self, c):
        """The others the same batch was asked of that are still out."""
        return [x for x in self.calls.values() if x.asked is c.asked and x is not c]

    def _speaks(self, c):
        """It has something to say: the batch is its own, and the others are let go."""
        p = self._p
        for x in self._beside(c):
            del self.calls[x.call]
            p.emit("drop", x.call)
            self._over(x)
        if not c.delta:
            p.answers.took(c.model, p.now - c.req_at, WORD)
            if c.who != BACKUP:
                in_time(p, c.asked)

    def _listen(self, a, body):
        """The Model has been late with batch after batch, or failed them, and its backup writes. It is asked too, and
        nobody sees what it says, until it answers in time again."""
        p = self._p

        def heard(m, late):
            if isinstance(m, dict) and "error" not in m:
                in_time(p, a)
        p.ask("translate", {k: v for k, v in {**body, "model": a.model}.items() if k != "backup"}, WELL_MS, heard)

    # ---- the answer ---------------------------------------------------------------------------
    def line(self, call, m):
        c, p = self.calls.get(call), self._p
        if c is None:
            return
        if not c.committed:
            p.arm(f"stall {call}", STALL_MS)            # any line is progress
        kind = m.get("type") if isinstance(m, dict) else None
        if kind == "delta":
            self._speaks(c)
            if not c.delta:
                c.delta = True
                p.lat("mt", p.now - c.req_at)
                p.light("live", f"{c.model} responding")
            if not c.committed:
                self._watch(c)
            c.full += js.string(m.get("text"), "text" not in m)
            c.mark = m["mark"] if isinstance(m.get("mark"), str) else c.mark
            p.emit("draft", c.row.j["n"], c.full, *self._which(c))
            whole = c.full[:c.full.rfind(" ") + 1]       # whole words only: no word grows on the wall
            if js.trim(whole) and not (c.up and js.length(whole) <= js.length(c.up.text)):        # nor goes back
                c.shown = True
                self._join(c, whole)
                p.emit("caption", "partial", c.seg, whole, *self._lang(c, None), None, None, c.row.j["n"], *self._band(c))
        elif kind == "audio_chunk":
            if m.get("ttfb_ms") is not None:
                p.lat("tts", m["ttfb_ms"])
                p.lat("tts_queue", m.get("queue_ms") or 0)
            if not c.audio:
                c.audio = True
                if c.spoke_at:
                    p.lat("e2e", p.now - c.spoke_at)
        elif kind == "error":
            if m.get("stage") == "tts":                  # that sentence goes unspoken; the stream goes on
                p.log("warn", f"TTS [{c.target}] {js.string(m.get('error'), 'error' not in m)}")
            else:
                p.light("error", m.get("error"))
                self._failed(c, "" if "error" not in m else js.string(m["error"]))
        elif kind == "final":
            self._final(c, m)

    def end(self, call):
        """The answer is over: its voice too."""
        c = self.calls.pop(call, None)
        if c is not None:
            c.ended = True
            self._over(c)
            if self.pending:
                self.pump()

    def answer(self, call, data):
        """It failed: no connection (None), or the server said why."""
        c = self.calls.get(call)
        if c is not None:
            self._failed(c, data["error"] if isinstance(data, dict) and isinstance(data.get("error"), str) else "network")

    def timer(self, what, call):
        if what == "retry":
            self.pump()
            return
        c = self.calls.get(call)
        if c is not None and what == "late":
            self._late(c)
        elif c is not None:
            if what != "audio":
                c.why = {"stall": "stalled", "cap": "too slow"}[what]
            self._p.emit("drop", call)                   # given up: no more of it is read
            self._failed(c, "timed out")

    # A lane's captions say which language they are in and which band they go in; the one
    # translator's are said as they always were.
    def _which(self, c):
        return () if c.band is None else (c.target, c.band)

    def _lang(self, c, lang):
        return (lang,) if c.band is None else (c.target,)

    def _band(self, c):
        return () if c.band is None else (c.band,)

    def _final(self, c, m):
        """The caption: on the wall, in the transcript, and the context for what follows."""
        p, row, home, a = self._p, c.row, self._home, c.asked
        unfit = self._unfit(c, m)
        if unfit:
            p.emit("drop", c.call)
            self._failed(c, unfit, unfit=True)
            return
        self._speaks(c)
        c.full, seconds = m.get("text"), m.get("seconds")
        if c.who != BACKUP:                              # asked now and then, it never finds its prompt in the cache
            p.emit("cache", m.get("cache"), c.model)
        if js.truthy(m.get("replayed")):
            p.log("warn", f"translation restated {js.string(m['replayed'])} word(s) of earlier captions — dropped before display")
        if js.truthy(m.get("tag")):
            p.log("info", f"voice [{js.string(m['tag'])}] {js.clip(js.string(m['text'] if js.truthy(m.get('text')) else ''), 60)}")
        ears = m.get("ears")
        if isinstance(ears, dict):
            p.ears_used([u.row for u in c.batch], ears)
            for name, heard in ears.items():
                p.log("info", f"{p.cfg.ear_labels.get(name) or name} heard «{js.string(heard)}»")
        p.lat("mt_total", p.now - c.req_at)
        if not isinstance(c.full, str):
            self._failed(c, "no text")                   # an answer of no known shape: as a failed one
            return
        txt, dropped = (js.trim(c.full), 0) if c.up else home.commits.drop_restated(c.full, c.text)     # what is up stays
        if dropped:
            p.log("warn", f"caption de-duplicated — dropped {dropped} leading sentence(s) already on screen")
        c.mark = m["mark"] if isinstance(m.get("mark"), str) else c.mark
        if txt:
            self._join(c, txt)
        txt = home.quotes.fix(txt, c.target)
        alone = not p.kept(row, c.target, c.band).get("tgt")
        if c.who == BACKUP:
            p.router.tally["backup"] += 1
        p.done(row, c.said, c.target, c.band, tgt=txt, cap=c.seg, begun=[at for u in c.batch for at in u.begun], src=c.text,
               named=c.model if c.who == BACKUP else "", by=c.model, why="translator", late=a.told(),
               mt_s=seconds, batch=len(c.batch) if len(c.batch) > 1 else None, tag=m.get("tag"), cache=m.get("cache"),
               replayed=m.get("replayed"), e2e_ms=js.js_round(p.now - c.spoke_at) if c.spoke_at else None,
               early=c.up.steps if c.up else None)
        for u in c.batch[1:]:
            r = p.row_of(u.row)
            if r is not None and r.j is not row.j:
                p.kept(r, c.target, c.band)["joined"] = row.j["n"]
                p.touch(r)
        if c.spoke_at and txt and not c.band:
            p.lat("e2e_cap", p.now - c.spoke_at)
        p.emit("caption", "final", c.seg, txt, c.target, c.text, row.j.get("spoke"), row.j["n"], *self._band(c))
        home.commits.note(txt)
        self.early.learned(c.text, txt)
        p.log("info", f"MT [{c.target}] {c.model} {js.string(seconds) if js.truthy(seconds) else '?'}s ×{len(c.batch)}")
        if txt:
            p.seam(txt, c.target, home)
            cap = Cap(c.n, row, c.target, txt, c.band)
            if alone:
                p.editable[c.seg] = cap
            home.last = cap
            home.quotes.bind(cap)
            home.joins.up(cap, c.text)
            home.joins.wrote(a.line, True, a.joined)
        c.committed = True
        for t in ("stall", "cap", "late"):
            p.cancel(f"{t} {c.call}")
        p.arm(f"audio {c.call}", AUDIO_MS)
        self._release(c)
        if self.pending:
            self.pump()

    def _join(self, c, text):
        """The mark before a caption is set as its first words go up: the Model says which belongs there (joins.py)."""
        if c.asked.joined is None:
            c.asked.joined = self._home.joins.put(c.asked.line, text, c.mark)

    def _unfit(self, c, m):
        """Why its answer is no caption, or "": it is one, or nobody else is left to ask for a better. (One from before the last
        Start is not asked for again. Better a gap than words that nobody translated.)"""
        a, text, beside = c.asked, m.get("text"), self._beside(c)
        if not isinstance(text, str) or not js.has_letnum(c.text):
            return ""
        if not js.has_letnum(text):                      # words were said, and it has none for them
            other = BACKUP in a.left() if c.who != BACKUP else a.whom == [BACKUP]
            return "said nothing" if not c.old and (other or beside) else ""
        if m.get("as_said") and not a.as_said and (c.old or a.left() or beside):
            a.as_said = True
            return "not translated"
        return ""

    def _failed(self, c, message, unfit=False):
        """Before its final there is no translation: its backup is asked, or the Model once more, and with nobody left
        the batch is dropped. After it, only the voice is lost. unfit: it answered, with nothing in it."""
        p, a = self._p, c.asked
        self.calls.pop(c.call, None)
        c.ended = True
        if c.why:
            message = f"translator {c.why} ({js.to_fixed((p.now - c.req_at) / 1000, 1)}s)"
        if c.committed:
            p.log("warn", f"MT [{c.target}] caption kept, audio stopped: {message}")
            self._over(c)
            return
        if p.placed and not c.old and c.who != BACKUP:
            why = "late" if c.why else message
            a.late.setdefault("why", brief(why))
            if unfit:
                in_time(p, a)
            else:
                against(p, a, why)
        if c.why != "too slow" and not c.old:
            if BACKUP in a.left():
                p.light("error", message)
                p.log("warn", f"MT [{c.target}] {message} — {a.backup} is asked")
                self._ask(BACKUP, a, c.batch, c.row, c.n, c.shown)
                self._over(c)
                return
            if AGAIN in a.left():                        # nobody else is out: before a second is asked the Model has been, once more
                p.emit("failed", c.row.j["n"], f"⚠ {message} — resending…", *self._which(c))
                self.retry = (c.batch, c.row, c.n, c.shown, a)
                p.log("warn", f"MT [{c.target}] {message} — resending once")
                p.light("reconnecting", "Resending")
                p.arm(f"retry {c.call}", RETRY_MS)
                self._over(c)
                return
        if self._beside(c):                              # they are still at it
            self._over(c)
            return
        p.light("error", message)
        if c.up and not c.old:                           # its beginning is up, and stays as it is
            p.log("warn", f"MT [{c.target}] {message} — it ends where it was begun")
            self.calls[c.call], c.delta = c, True        # it is no answer of the Model's
            self._final(c, {"text": c.up.text})
            self.end(c.call)
            return
        p.emit("failed", c.row.j["n"], f"⚠ {message} — dropped so the captions keep moving; original remains in the Original panel",
               *self._which(c))
        p.done(c.row, None, c.target, c.band, by=a.model, error=message, late=a.told())
        p.log("warn", f"MT [{c.target}] {message} — dropped {len(c.batch)} unit(s), the next goes now")
        self._over(c)
        if self.pending:
            self.pump()

    def _over(self, c):
        for t in ("stall", "cap", "late", "audio"):
            self._p.cancel(f"{t} {c.call}")
        self._release(c)

    def _release(self, c):
        """The gate. Once a call has handed it on at its final, the next call holds it."""
        if c.gate:
            c.gate, self.translating, self.in_flight_since = False, False, 0
            self._hold()

    def _hold(self):
        """Closed while a call holds it: more than one can, when another pump's was handed on."""
        out = [c.req_at for c in self.calls.values() if c.gate] if self._p.placed else []
        if out:
            self.translating, self.in_flight_since = True, min(out)

    # ---- another takes over (Pipeline._give_over) -----------------------------------------------
    def langs(self):
        """The languages it has something to translate into."""
        return list(dict.fromkeys([u.target for u in self.pending] + ([self.retry[0][0].target] if self.retry else [])
                                  + [c.target for c in self.calls.values() if not c.committed]))

    def calling(self):
        """The languages it has a caption on its way in."""
        return {c.target for c in self.calls.values() if not c.committed}

    def _coming(self, c):
        """Its caption is coming in, or was asked for just now: it is this translator's, whoever makes the next."""
        return c.committed or any(x.delta or x.shown or self._p.now - x.req_at < SOON_MS for x in (c, *self._beside(c)))

    def _part(self, lang, begun=True):
        """What it has for a language, gone from here: (units waiting, a batch to send again or None,
        calls out). begun False: not what is coming (_coming)."""
        units = [u for u in self.pending if u.target == lang]
        self.pending = [u for u in self.pending if u.target != lang]
        retry = self.retry if self.retry and self.retry[0][0].target == lang and (begun or not self.retry[3]) else None
        if retry:
            self.retry = None
        calls = [c for c in self.calls.values() if c.target == lang and not c.committed and (begun or not self._coming(c))]
        for c in calls:
            del self.calls[c.call]
        self.translating, self.in_flight_since = False, 0
        self._hold()
        return units, retry, calls

    def give(self, lang, to):
        """Another pump goes on with what it has for a language: a pair became three, or three a pair."""
        units, retry, calls = self._part(lang)
        to.pending, to.model = to.pending + units, self.model or to.model
        if retry and to.retry:
            to.pending += retry[0]                       # it has one to send again: these go as new
        elif retry:
            to.retry = retry
        for c in calls:
            to.calls[c.call] = c
            self._p.owns(c.call, to)
        to._hold()

    def drop(self, lang, begun=True):
        """It makes no more of a language's captions. Returns where the first words dropped began
        in the page's audio, or None."""
        units, retry, calls = self._part(lang, begun)
        for c in calls:
            self._p.emit("drop", c.call)
            c.gate = False
            self._over(c)
            units += c.batch
        units += retry[0] if retry else []
        self._p.pump.dispatched.forget([u.text for u in units])
        return min((u.after for u in units if u.after is not None), default=None)

    def unbegun(self):
        """Where the first word begins that it would leave to Soniox (drop), in the page's audio: [place] or []."""
        units = self.pending + (self.retry[0] if self.retry and not self.retry[3] else [])
        for c in self.calls.values():
            units = units + ([] if self._coming(c) else c.batch)
        return [min(x)] if (x := [u.after for u in units if u.after is not None]) else []

    def settled(self):
        """The languages or the maker of their captions changed. Each caption goes to its language's
        band as it is now; one whose first words are on the wall ends where it began, while there is
        such a band. And what waits goes on."""
        p, out = self._p, [c for c in self.calls.values() if not c.committed]
        bands = len(p.direction.targets(p.cfg)) if p.cfg.several() else 0
        for begun, units in [(False, self.pending), *([(self.retry[3], self.retry[0])] if self.retry else []), *((c.shown, c.batch) for c in out)]:
            for u in units:
                if not begun or u.band is None or u.band >= bands:
                    u.band = p.band_of(u.target, u.src)
        for c in out:                                    # its units' is kept too: it may have to be sent again
            c.band = c.batch[0].band
        self.pump()
