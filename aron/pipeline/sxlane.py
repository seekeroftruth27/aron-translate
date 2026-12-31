"""One language's own Soniox stream: multiple targets where the captions are Soniox's segments
("none, fast", the Decision Router, and a Model with Pace on Soniox; 2026-12-14).

A Soniox stream translates into one language. So each language Soniox writes has a stream of its
own, hearing the same audio and translating whatever it hears into that language (one way,
automatic source detection). Its segments are made as with one or two languages (core.py): a
segment's final words, then their translation in one message. Under "none, fast" that is the
caption. With the Router each is checked first, and a doubtful one goes to the Model picker's
translator; with Pace on Soniox each goes there. Words already in its language come marked "none" and are never translated: they are
not kept, so a stream idles while its own language is spoken.

The first supported target also supplies the original words that core.py cuts into rows. The
record keeps a caption with the row its last word was said in (Pipeline.row_at): two in one row
are joined. Its first words may have been said in the row before, so it notes where its own are,
and the page shows it beside them (packets.py). Its band is the one its language has while the
language its words were in is spoken (Pipeline.band_for). A language with no band then goes to
its own projector and the website, and to no band, nor the voice.

A language Soniox does not write has no stream: its translator writes every caption (pump.Lane),
and under "none, fast" it cannot be ticked.
"""
from .. import js
from . import fillers, quotes
from .gate import Gate
from .joins import Joins
from .model import Cap
from .router import Router
from .seams import Commits
from .stream import AGAIN, BARE_WORDS, DRY_WAIT_MS, NEAR, TIMES, begins, behind, unsure
from .words import Words, majority

_MARKS = ".,!?;:…"


class SxLane:
    def __init__(self, pipe, lang, taken=0.0):
        """taken: the place in the page's audio its captions begin at (Pipeline.taken)."""
        self._p, self.lang = pipe, lang
        self.base, self.taken, self._dry_to, self._from, self._caught = 0.0, taken, 0.0, taken, 0      # as the main stream's (core.py)
        self.router = Router(pipe, self)
        self.gate = Gate()                               # its own recognition confidence gate
        self.quotes, self.commits, self.joins = quotes.Quotes(pipe._edit, pipe.log), Commits(), Joins(pipe, self, f"[{lang}] ")
        self.last, self.stream, self.tap = None, False, None
        self.forget()

    def forget(self):
        """What was half said is gone with the stream it was said on."""
        self.words, self._xl, self._xl_src, self._in_run, self._join = Words(), "", None, False, True
        self._tail = self._own = None                    # where its first tentative word to translate begins; the end of those in its own language before it
        self._heard, self._told = 0, 0.0                 # the ms it has worked through; where the last word it told ends
        self._src_at = 0                                 # when its newest word was final
        self._bare = self._run = self._dry_at = 0
        self._fin = False
        self.router.forget()

    # ---- its stream ------------------------------------------------------------------------------
    def begin(self):
        """Start: the page's audio begins anew."""
        self.base = self.taken = self._from = self._dry_to = 0.0
        self._caught = 0

    def open(self, tap, base=None):
        """base: where in the page's audio it begins."""
        self.stream, self.tap, self._join = True, tap, True
        self._tail, self._own, self._heard, self._told = None, None, 0, 0.0
        self._bare = self._run = self._dry_at = 0
        self._fin = False
        if base is not None:
            self.base, self.taken = base, max(self.taken, base)
            self._from = self.taken

    def lost(self):
        """Gone: the next stream begins at the first word not translated, and hears it again."""
        self.taken = self.begins()
        self._tail, self._own, self._heard = None, None, 0
        self.stream = False
        self.words.take(len(self.words.text))
        self.words.langs = []
        self._xl, self._xl_src, self._in_run = "", None, False

    def begins(self):
        """As the main stream's (core.py). What was said in its own language is passed over, by its own account
        or the rows': it makes nothing of it."""
        first = self._first()
        taken = self.taken if first is not None else self._p.said_in(self.lang, max(self.taken, self._own or 0.0))
        return begins(taken, first, self.base + self._heard, self._fin, self._told)

    def unsure(self):
        return unsure(self.taken, self._first(), self.base + self._heard, self._told, self._p.now - self._src_at)

    def _first(self):
        """Where the first word waiting begins, or None."""
        first = self.words.first(len(self.words.text))
        return first[0] if first else self._tail

    def soniox(self, msg, audio):
        translated, final, first, total = False, False, True, msg.get("total_audio_proc_ms")
        self._tail = self._own = None
        if isinstance(total, (int, float)) and total > self._heard:
            self._heard = total
        for tk in msg.get("tokens") or ():
            tx = tk.get("text") or ""
            if tx == "<end>":
                continue
            if tx == "<fin>":
                if self._dry_at:
                    self._fin = True
                    break
                continue
            status = tk.get("translation_status")
            if status == "translation":
                translated = True
                if tk.get("is_final"):
                    if not self._in_run:
                        self._in_run, self._xl_src = True, self.words.end
                        if self._src_at and self.router.waits():
                            self._p.lat("sxmt", self._p.now - self._src_at)
                    self._xl += tx
                continue
            at = self._ends(tk)
            if js.has_letnum(tx):
                self._told = max(self._told, at or 0.0)
            if not tk.get("is_final"):
                if self._tail is None and at is not None and js.has_letnum(tx):
                    if status == "original":
                        self._tail = at - (tk["end_ms"] - tk.get("start_ms", tk["end_ms"]))
                    else:
                        self._own = at
                continue
            if status == "none":                         # in its own language already
                if at is not None and js.has_letnum(tx) and not js.trim(self.words.text):
                    self.taken = max(self.taken, at)
                continue
            if first and self._join and not js.space(tx[:1]) and self.words.open_ended():
                tx = " " + tx                            # a new stream's first word comes without its space
            first, final, self._join, self._in_run, self._src_at = False, True, False, False, self._p.now
            self.words.add(tx, tk, self._p._said(tk, audio), at)
            if at is None or at > self._dry_to:
                self._count(tx)
        if translated:
            self._in_run = False                         # a segment's translation is all in one message
            if self._xl_src is not None:
                self._commit()
        elif final:
            self._ahead()
        if self.lang != self._p.cfg.shared_target:
            # The original already manages finalization and reconnection for its socket.
            self._check_dry()
            self._check_late(audio)

    def _ends(self, tk):
        """Where a token ended in the page's audio."""
        end = tk.get("end_ms")
        return self.base + end if self._p.placed and end is not None else None

    def _count(self, tx):
        if any(m in tx for m in _MARKS):
            self._bare = 0
        elif js.space(tx[:1]) or not self._bare:
            self._bare += 1                              # a word's first piece
        self._run = max(self._run, self._bare)

    def _check_dry(self):
        """As the main stream: Soniox can stop punctuating for good."""
        p = self._p
        if not self.stream:
            return
        if not self._dry_at and self._run >= BARE_WORDS:
            self._dry_at, self._fin = p.now, False
            p.log("warn", f"[{self.lang}] Soniox: {self._run} words with no punctuation — finalizing, then re-opening its stream")
            p.emit("lane_stream", self.lang, "finalize")
        if self._dry_at and (self._fin or p.now - self._dry_at >= DRY_WAIT_MS):
            if p.placed:                                 # as the main stream (core.py)
                self._dry_to = max([self._dry_to] + [t.at for t in self.words.toks if t.at is not None])
                self.lost()
            self._bare = self._run = self._dry_at = 0
            self._fin = self.stream = False
            p.log("info", f"[{self.lang}] Soniox re-opened — punctuation had stopped")
            p.emit("lane_stream", self.lang, "reopen")

    def _check_late(self, audio):
        """As the main stream: it has fallen behind."""
        late = behind(audio, self._heard)
        if late is False:
            self._caught = 0
        elif (late and self._p.placed and self.stream and not self._dry_at and self._caught < TIMES and self.taken > self._from + NEAR
              and not self.unsure() and self.base + self._heard - self.begins() < AGAIN):
            self._caught += 1
            self.lost()
            self._p.log("info", f"[{self.lang}] Soniox re-opened — catching up")
            self._p.emit("lane_stream", self.lang, "reopen")

    # ---- a segment ---------------------------------------------------------------------------------
    def _ahead(self):
        """As the main stream's (core.py)."""
        w, n = self.words, len(self.words.text)
        if majority(w.word_langs(n)) != self.lang:
            self.router.ahead(js.trim(w.text), w.said(n), w.span(n, self.tap), self.lang, w.conf(n))

    def _commit(self):
        p, w = self._p, self.words
        n, text = w.cut(self._xl_src), fillers.drop(js.trim(self._xl))
        self._xl, self._xl_src = "", None
        said, span, conf, langs, letters = w.said(n), w.span(n, self.tap), w.conf(n), w.word_langs(n), w.lang_letters(n)
        end, begun = w.place(n), p.told(w.starts(n))
        if text and p.cfg.shared_target and self.lang != p.cfg.shared_target:
            p.offer_reply(w, n, end)
        self.taken = max(self.taken, end or 0.0)
        src = js.trim(w.take(n))
        w.langs = []
        if not text:
            return
        # A shared socket may have replayed earlier audio for the original transcript.
        if self.lang == p.cfg.shared_target and self.base < self._from and end is not None and end <= self._from:
            return
        src_lang = majority(langs) or ""
        if src_lang == self.lang:
            return                                       # its own language: nothing was translated
        held, would = self.gate.tongues(letters, conf, p.cfg, p.now)
        if would:
            p.log("info", f"[{self.lang}] tongues gate would hold [{would['code']} {would['detail']}] (watch only)")
        held = held or self.gate.repeats(src, said, p.wall)
        if held:
            p.log("info", f"[{self.lang}] held [{held['code']} {held.get('detail', '')}] {js.clip(src, 50)}")
            return
        row = p.row_at(max((t for t in said if t is not None), default=None), end)
        if p.cfg.in_line():
            self.router.commit(src, text, row, said, span, self.lang, conf, src_lang, begun)
        else:
            self.show(text, row, said, self.lang, "soniox", src_lang=src_lang, src=src, begun=begun)

    # ---- the Router's host -------------------------------------------------------------------------
    def ear_clues(self, *seqs):
        return {}                                        # the ears hear the main stream's rows

    def ears_used(self, seqs, readings):
        pass

    def still(self):
        """No caption is on its way up."""
        return self.router.idle()

    def entry(self, row, lang, src_lang=None):
        return self._p.kept(row, lang, self._p.band_for(lang, src_lang))

    def show(self, text, row, said, lang, why, by="", src_lang=None, src="", begun=()):
        """To the wall, the website and (the first band) the voice."""
        p = self._p
        if p.sx.get(self.lang) is not self:
            return                                       # taken away meanwhile
        band, by = p.band_for(lang, src_lang), by or "Soniox"
        text = self.quotes.fix(text, lang)
        j, into = row.j, self.entry(row, lang, src_lang)
        times = sorted(t for t in said or () if t is not None)
        shown, alone = js.js_round(p.wall), not into.get("tgt")
        p.keep(into, row, lang, text, f"s{p.caps + 1}", begun, src, p.named(by))
        into.update(by=by, why=why, shown=shown, **({"lang": lang} if into is j else {"band": band}))
        if times:
            j["spoke"] = js.js_round(min(times[0], j.get("spoke") or times[0]))
            into["word_lag_ms"] = js.js_round(shown - times[len(times) >> 1])
        p.touch(row)
        p.caps += 1
        cap = Cap(p.caps, row, lang, text, band)
        p.note_spoken(cap.id, src_lang)
        t = js.js_round(times[0]) if times else j.get("spoke")
        p.emit("caption", "final", cap.id, text, lang, j.get("src"), t, j["n"], band, by)
        self.commits.note(text)
        p.seam(text, lang, self)
        self.last = cap
        self.quotes.bind(cap)
        p.emit("shown", cap.id, said)
        p.segments += 1
        p.emit("reason", why)
        p.wrote(cap, why, by, alone, f"[{lang}] ")
        if band == 0:
            p.emit("say", cap.id, text, lang, t)
        self.joins.up(cap, src)
