"""From what Soniox says to captions (V3-DESIGN.md §5). Ported from the page that decided
(validation/v2/index.html).

Where Soniox's own translation is the caption ("none, fast", and the Router), it translates in
segments: a segment's final words, then their translation in one message, then the next
segment's words. So each translation belongs to exactly the words finalised before it, and a
caption is committed beside them at once. Nothing tentative is ever shown, so no word on the
wall changes.

With a translator, what is heard is cut into units (cut.py), from the finals and the tentative
tail (wet.py), and the units go to the translator one call at a time (pump.py).

handle(now, wall, input, ...) takes one input and the time (ms, the engine's clock; epoch
ms), and gives back what is to be done, in order:

    ("row", j, here) ("live", seq, text, tail) ("held", seq, note)
                                                                 here: not cleared from the transcript
    ("caption", "final" or "fix" or "partial" or "edit", cap, text, lang, src, t, n)
                                                                 the wall and every output; n: whose row
    ("draft", n, text) ("failed", n, text)                       a translation coming in; what went wrong
    ("revised", seq, text)                                       a row's words as Soniox finalised them
    ("say", cap, text, lang, t) ("shown", cap, said)             the voice; when its words were said
    ("ask", call, what, body) ("drop", call)                     what: route, translate, quote; drop: not waited for
    ("timer", name, ms) ("cancel", name)
    ("history", body) ("packet", seq, text, prev)                the translator's context; the ears
    ("stream", "open" or "close" or "finalize" or "reopen")
    ("log", level, text) ("lat", key, ms) ("reason", why) ("light", state, text)
    ("cache", cache, model) ("home", lang) ("direction", lang) ("auto_flip", on)
    ("error", text)                                              the input was dropped

Inputs are the methods named _in_. A translator's answer comes line by line (pump.py).
"""
import re

from .. import js
from . import cut, fillers, quotes
from .direction import Direction
from .gate import Gate
from .model import Cap, Config, Row
from .pump import Pump
from .router import Router
from .seams import Commits, patch
from .wet import Wet
from .words import Token, Words, majority

LAG_STALE_MS = 1000                # no audio sent this long: there is no "behind the room" to measure
# Soniox's streams can stop punctuating for good. Healthy runs of words without a mark reach
# some 27; at this many the stream is finalized, and opened anew once that is answered.
BARE_WORDS, DRY_WAIT_MS = 40, 3000
QUOTE_MS, QUOTE_BEFORE = 3000, 3
HELD = {"singing": "(music — not translated)", "prayer": "(communal prayer — not translated)"}
_MARK = re.compile("[.,!?;:…]")


def _number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


class Pipeline:
    def __init__(self, cfg=None, home="", caps=0, models=None):
        """home: the room's language, from services before. caps: the last caption's number.
        models: the cut classifier's weights (app/cut_models.json), or None: then every stop
        cuts on punctuation, as the page does without them."""
        self.cfg, self.now, self.wall = cfg or Config(), 0, 0
        self._fx, self._calls, self._call, self._armed = [], {}, 0, set()
        self.cutter = cut.Cutter(self.cfg, models)
        self.tail_toks, self.audio_ms, self.bare_words = [], 0, BARE_WORDS
        self._idle, self._depth, self._xl_run, self.editable = None, 0, False, {}
        self.wet, self.pump = Wet(self), Pump(self)
        self.gate, self.direction, self.router = Gate(home), Direction(), Router(self)
        self.quotes, self.commits = quotes.Quotes(self._edit, self.log), Commits()
        self.lines, self.rows = [], {}                   # every row as the record has it; those in the transcript
        self.page, self.dead = 0, 0                      # counts the clears; the newest caption wiped
        self.last, self.caps = None, caps                # the newest caption
        self.mode, self.listening, self.held, self.stream = "speaking", False, False, False
        self.segments, self.spoke_at = 0, 0
        self._seq, self._unit_at, self._gap, self._ear_prev = 0, 0, 0, ""
        self._join, self._src_at = False, 0
        self._bare, self._run, self._dry_at, self._fin = 0, 0, 0, False
        self._forget()
        self.direction.set_langs((), self.cfg)

    # ---- in and out --------------------------------------------------------------------------
    def handle(self, now, wall, what, /, **data):
        self.now, self.wall = now, wall
        try:
            getattr(self, "_in_" + what)(**data)
            self.router.run()                            # after the input, as a promise waits for the script
        except Exception as exc:                         # noqa: BLE001 -- what was done stands
            self.emit("error", f"{what}: {type(exc).__name__}: {exc}")
        fx, self._fx = self._fx, []
        return fx

    def emit(self, *effect):
        self._fx.append(effect)

    def log(self, level, text):
        self.emit("log", level, text)

    def light(self, state, text):
        self.emit("light", state, text)

    def lat(self, key, ms):
        if ms is not None and 0 <= ms < float("inf"):
            self.emit("lat", key, ms)

    def new_call(self):
        self._call += 1
        return self._call

    def ask(self, what, body, ms, done):
        """done(answer, late) once: the provider's answer, or None; late when `ms` ran out."""
        call = self.new_call()
        self._calls[call] = done
        self.emit("timer", f"call {call}", ms)
        self.emit("ask", call, what, body)

    def arm(self, name, ms):
        self._armed.add(name)
        self.emit("timer", name, ms)

    def cancel(self, name):
        if name in self._armed:
            self._armed.discard(name)
            self.emit("cancel", name)

    def _in_answer(self, call, data):
        """data: what the provider gave; {"error": why}; None for nothing."""
        if call in self.pump.calls:
            self.pump.answer(call, data)
            return
        done = self._calls.pop(call, None)
        if done:
            self.emit("cancel", f"call {call}")
            done(data, False)

    def _in_line(self, call, line):
        """One line of a translator's answer."""
        self.pump.line(call, line)

    def _in_end(self, call):
        self.pump.end(call)

    def _in_timer(self, name):
        what, _, n = name.partition(" ")
        self._armed.discard(name)
        if what == "call":
            done = self._calls.pop(int(n), None)
            if done:
                self.emit("drop", int(n))
                done(None, True)
        elif what == "idle":
            self._idle_rang()
        elif what == "wet":
            if self.wet_on():
                self._cut("size", keep_idle=True)        # the idle timer's count goes on
        else:
            self.pump.timer(what, int(n))

    # ---- a session ---------------------------------------------------------------------------
    def _forget(self):
        """What was half said is gone with the stream it was said on."""
        self.words, self._live, self.tap = Words(), None, None       # _live: the row of what is being heard
        self._xl, self._xl_src, self._in_run, self._lang = "", None, False, ""
        self.tail_toks, self._xl_run = [], False
        self._cancel_idle()
        self.wet.reset()
        self.router.forget()

    def caption_mode(self):
        """Soniox's segments make the captions: "none", or the Router."""
        return self.cfg.model in ("none", "none-fast") or bool(self.cfg.router)

    def wet_on(self):
        return not self.caption_mode()

    def target(self):
        """The language a unit cut now is translated into."""
        return self.direction.other(self.cfg)

    def _in_start(self):
        self._forget()
        self.pump.reset()
        self._unit_at = self._gap = self.segments = self.audio_ms = 0
        self.spoke_at = self.now
        self.direction.reset(self.cfg)
        self.held, self.listening = False, True
        if self.mode == "speaking":
            self.emit("stream", "open")
        else:
            self._hold("session started while held")

    def _in_stop(self):
        self.listening = self.stream = False
        self.emit("stream", "close")
        self._cut("stop")
        self.log("info", f"stopped · {self.segments} segment(s)")

    def _in_mic(self, mode, why=""):
        """The Mic moved. Muted, the stream is closed: what is sung costs nothing."""
        self.mode = mode
        if not self.listening:
            return
        if mode != "speaking" and not self.held:
            self._hold(why)
        elif mode == "speaking" and self.held:
            self.held, self.spoke_at = False, self.now   # the held stretch is not silence
            self.log("info", "pipeline resumed — reconnecting Soniox" + (f" ({why})" if why else ""))
            self.emit("stream", "open")

    def _hold(self, why):
        self.held, self.stream = True, False
        self._forget()
        self.emit("stream", "close")
        self.log("info", "pipeline held — Soniox socket closed" + (f" ({why})" if why else ""))

    # ---- the stream --------------------------------------------------------------------------
    def _in_open(self):
        self.stream = self._join = True
        self._bare = self._run = self._dry_at = 0

    def _in_tap(self, tap):
        """The stream's audio, as the ears and the hearing translator ask for it."""
        self.tap = tap

    def _in_lost(self):
        self.stream = False
        if self.listening and not self.held:
            self.wet.lost(again=True)                    # its tail went with it; the next hears what it owed

    def _in_soniox(self, msg, audio=None):
        """One message. audio: (how much this stream was sent, ms; how long ago the last went)."""
        starting, before, caption = not js.trim(self.words.text), self.spoke_at, self.caption_mode()
        tail, active, translated, final, end, first = "", False, False, False, 0, True
        self.tail_toks = []                              # the tentative tail is new every message
        total = msg.get("total_audio_proc_ms")
        if _number(total) and total > self.audio_ms:
            self.audio_ms = total
        for tk in msg.get("tokens") or ():
            tx = tk.get("text") or ""
            if tx == "<end>":                            # a pause: the tail first, as this message has it
                if self.wet_on() or self.wet.debt > 0:
                    self.wet.sync(tail)
                self._cut("endpoint")
                active = True
                continue
            if tx == "<fin>":
                if self._dry_at:
                    self._fin = True                     # what follows is heard again by the next stream
                    break
                continue
            if tk.get("translation_status") == "translation":
                if caption:
                    self._translation(tk, tx)
                    active = translated = True
                elif tk.get("is_final") and not self._xl_run:
                    self._xl_run = active = True         # a segment ended: the cut looks again now
                continue
            if first and self._join and not js.space(tx[:1]) and self.words.open_ended():
                tx = " " + tx                            # a new stream's first word comes without its space
            first = False
            self._unit_at = self._unit_at or self.now
            if tk.get("is_final"):
                self._join, self._xl_run, final = False, False, True
                self._final(tk, tx, audio)
                end = max(end, tk.get("end_ms") or 0)
            else:
                self.tail_toks.append(Token(len(tail), len(tail) + len(tx), tk, self._said(tk, audio)))
                tail += tx
            active = True
        if active:
            if starting:
                self._gap = self.now - before
            self.spoke_at = self.now
        if end > 0 and audio and audio[1] < LAG_STALE_MS:
            self.lat("stt", audio[1] + (audio[0] - end))
        wet = self.wet_on()
        if wet or self.wet.debt > 0:                     # every message can complete a sentence
            self.wet.sync(tail)
        else:
            self.wet.tail, self.wet.skip_chars = tail, 0
        if final or (wet and active):
            self._cut("size")
        if wet and active:
            self._arm_hold()
        if active:
            self._show_live(self.wet.tail)
        if translated:
            self._in_run = False                         # a segment's translation is all in one message
            if self._xl_src is not None:
                self._commit()
        if active and js.trim(self.words.text + (self.wet.tail if wet else "")):
            self._arm_idle()                             # the backstop, once speech stops
        self._check_dry()

    def _said(self, tk, audio):
        """When a token's last sound was made: epoch ms, from where it ends in the stream's audio."""
        end = tk.get("end_ms")
        return self.wall - audio[1] - (audio[0] - end) if audio and end is not None else None

    def _final(self, tk, tx, audio):
        self._in_run, self._src_at = False, self.now     # a source word closes the translation before it
        self.words.add(tx, tk, self._said(tk, audio))
        if _MARK.search(tx):
            self._bare = 0
        elif js.space(tx[:1]) or not self._bare:
            self._bare += 1                              # a word's first piece
        self._run = max(self._run, self._bare)

    def _translation(self, tk, tx):
        if tk.get("language"):
            self._lang = tk["language"]
        if not tk.get("is_final"):
            return
        if not self._in_run:
            self._in_run, self._xl_src = True, self.words.end
            if self._src_at:
                self.lat("sxmt", self.now - self._src_at)
        self._xl += tx

    def _check_dry(self):
        if not self.stream:
            return
        if not self._dry_at and self._run >= self.bare_words:
            self._dry_at, self._fin = self.now, False
            self.log("warn", f"Soniox: {self._run} words with no punctuation — finalizing, then re-opening the stream")
            self.emit("stream", "finalize")
        if self._dry_at and (self._fin or self.now - self._dry_at >= DRY_WAIT_MS):
            waited, how = js.js_round(self.now - self._dry_at), "finalized" if self._fin else "no <fin>"
            self._bare = self._run = self._dry_at = 0
            self._fin = self.stream = False
            if self.wet.debt > 0:
                self.wet.lost()
            self.log("info", f"Soniox re-opened — punctuation had stopped ({how} after {waited} ms)")
            self.emit("stream", "reopen")

    # ---- rows --------------------------------------------------------------------------------
    def add_row(self, **j):
        row = Row(j.get("seq"), {"n": len(self.lines) + 1, "opened": self.wall, **j}, self.page)
        self.lines.append(row.j)
        self.touch(row)
        return row

    def done(self, row, spoken, **o):
        """A row settled: who made its caption and how (the page's jDone)."""
        j = row.j
        for k, v in o.items():
            if v is not None and v != "":
                j[k] = v
        j["shown"] = shown = js.js_round(self.wall)
        w = sorted(t for t in spoken or () if t is not None)
        if w:
            j["spoke"], j["word_lag_ms"] = js.js_round(w[0]), js.js_round(shown - w[len(w) >> 1])
        self.touch(row)

    def revised(self, seq, text):
        """A row's words as Soniox finalised them, where wet ink sent them otherwise: the
        transcript's line. The record keeps what was sent."""
        if seq in self.rows:
            self.emit("revised", seq, text)

    def touch(self, row):
        self.emit("row", row.j, row.page == self.page)

    def _open_row(self):
        self._seq += 1
        row = self.rows[self._seq] = self.add_row(seq=self._seq)
        return row

    def _show_live(self, tail):
        if js.trim(self.words.text + tail):
            self._live = self._live or self._open_row()
            self.emit("live", self._live.seq, self.words.text, tail)

    def _seal(self, text, lang):
        """The live row is what was heard."""
        row, self._live = self._live or self._open_row(), None
        row.j.update(src=text, heard=self.wall, **({"src_lang": lang} if lang else {}))
        self.touch(row)
        prev, self._ear_prev = self._ear_prev, text
        if self.cfg.ears and self.stream:
            self.emit("packet", row.seq, text, prev)
        return row

    def _hold_row(self, row, why, text):
        self.emit("held", row.seq, why["note"])
        self.log("info", f"translator held [{why['code']}" + (" " + why["detail"] if why.get("detail") else "")
                 + f"] {js.length(text)}c · {js.clip(text, 50)}")

    def _in_ear(self, seq, name, text):
        """One ear's reading of a row. The first stands: it may be what a translator was given."""
        row = self.rows.get(seq)
        if row and text and name not in row.ears:
            row.ears.add(name)
            row.j.setdefault("ears", {})[self.cfg.ear_labels.get(name) or name] = text
            self.touch(row)

    def ear_clues(self, *seqs):
        """The ears' part of a translator's request, for these rows."""
        return {"readings": True, "ears": list(self.cfg.ears), "packets": list(seqs)} if self.cfg.ears and seqs else {}

    def ears_used(self, seqs, readings):
        """What a translator was given of each ear: on the first of its rows still here."""
        row = next((self.rows[s] for s in (seqs if isinstance(seqs, list) else [seqs]) if s in self.rows), None)
        if row:
            for name, text in readings.items():
                row.ears.add(name)
                row.j.setdefault("ears_sent", {})[self.cfg.ear_labels.get(name) or name] = text
            self.touch(row)

    # ---- a segment ---------------------------------------------------------------------------
    def _commit(self):
        w, n, text = self.words, self.words.cut(self._xl_src), fillers.drop(js.trim(self._xl))
        self._xl, self._xl_src = "", None
        said, span, conf, langs, letters = w.said(n), w.span(n, self.tap), w.conf(n), w.word_langs(n), w.lang_letters(n)
        src, row = js.trim(w.take(n)), None
        if n:
            self._unit_at = self.now if js.trim(w.text) else 0   # what is left has waited since now
        if src:
            lang, w.langs = majority(w.langs), []
            row = self._seal(src, lang)
            if js.trim(w.text):
                self._show_live("")                      # what is left starts the next row
        held = self._tongues(letters, conf)
        self._heard(langs)
        if src and not held:
            held = self.gate.repeats(src, said, self.wall)
        if held:
            if row:
                self._hold_row(row, held, src)
        elif text:
            row = row or self.add_row(src="")
            lang = self._lang or self.cfg.langs[0]
            if self.cfg.router:
                self.router.commit(src, text, row, said, span, lang, conf)
            else:
                self.show(text, row, said, lang, "soniox")

    def _tongues(self, letters, conf):
        held, would = self.gate.tongues(letters, conf, self.cfg, self.now)
        if would:
            self.log("info", f"tongues gate would hold [{would['code']} {would['detail']}] (watch only)")
        return held

    def _heard(self, langs):
        if self.gate.heard(langs, self.cfg):
            self.emit("home", self.gate.home)

    # ---- a unit, cut from what is heard ----------------------------------------------------
    def _cut(self, reason, keep_idle=False):
        """flushSonioxThought: a unit off the front of what is heard, if one is whole. Under
        Soniox's segments only Stop cuts: what was heard and never translated is a row of its own."""
        if not keep_idle:
            self._cancel_idle()
        if self.caption_mode() and reason != "stop":
            return
        w, wet = self.words, self.wet
        fin = w.text
        pend = fin + wet.eligible(reason)
        heard = cut.Heard(w, wet.tail, self.tail_toks, wet.skip_chars, self.audio_ms)
        n = self.cutter.cut(reason, pend, heard)
        if n <= 0:
            return
        text = js.trim(pend[:n])
        said, conf, span = heard.said(pend, n), heard.conf(pend, n), heard.span(pend, n, self.tap)
        langs, letters = heard.langs(pend, n), heard.letters(pend, n)
        owed = pend[len(fin):n] if n > len(fin) else ""  # what of it was the tail's
        del wet.words[:len(js.words(fin if owed else fin[:n]))]
        w.take(min(n, len(fin)))                         # the cursor first: it is the whole defence against saying twice
        if not js.has_letter(text):
            if owed:
                wet.book(owed, 0, "")                    # nothing went, but the tail's words are spent
            if not js.trim(w.text):
                self._live, w.langs, self._unit_at = None, [], 0
            return
        now = self.now
        held_ms = now - self._unit_at if self._unit_at else None
        tail_ms = now - self.spoke_at if self.spoke_at else None
        self.lat("accum", held_ms)
        self.lat("tail", tail_ms)
        self.emit("reason", reason)
        self._turn(text, langs, reason)                  # the direction, before the unit's target is stamped
        lang = majority(langs)
        row = self._seal(text, lang)
        self.segments += 1
        if owed:
            wet.book(owed, row.seq, fin)
        algo = self.cutter.algo()
        self.log("info", f"Soniox unit [{lang or '?'}] ({reason}{'' if algo == 'pace' else ' · rule ' + algo}, {js.length(text)}c"
                 + (f", {js.length(js.trim(owed))}c wet" if owed else "")
                 + f", held {'NaN' if held_ms is None else js.js_round(held_ms)}ms"
                 + (f", {js.js_round(tail_ms)}ms of it waiting for the pause" if tail_ms is not None and tail_ms >= 50 else "")
                 + f") · {js.clip(text, 50)}")
        on = self.mode == "speaking"
        held = (self._tongues(letters, conf) or self.gate.same_language(text, langs, self.cfg)
                or self.gate.repeats(text, said, self.wall)) if on else {"code": self.mode, "note": HELD[self.mode]}
        if held:
            self._hold_row(row, held, text)
        elif not self.caption_mode():
            self.pump.queue(text, row.seq, said, conf, span)
        if on:
            self._heard(langs)
        left = js.trim(w.text + (wet.tail if self.wet_on() else ""))
        if not left:
            w.langs = []
        self._unit_at = now if left else 0              # what is left has waited since now
        if reason == "size" and left and algo == "clf0" and self._depth < 6:
            self._depth += 1                             # the classifier decides gap by gap: one burst can close two
            try:
                self._cut("size", keep_idle)
            finally:
                self._depth -= 1

    def _arm_idle(self):
        self._cancel_idle()
        self._idle = "soft"
        self.arm("idle", max(700, self.cutter.stop()["pause"]))

    def _cancel_idle(self):
        if self._idle:
            self._idle = None
            self.cancel("idle")

    def _idle_rang(self):
        """Nothing came: what is whole goes, then a while later whatever is left."""
        was, self._idle = self._idle, None
        if was == "soft":
            self._cut("idle")
            if js.trim(self.words.text + (self.wet.tail if self.wet_on() else "")):
                self._idle = "hard"
                self.arm("idle", max(1500, self.cutter.stop()["pause"]))
        elif was == "hard":
            self._cut("hardidle")

    def _arm_hold(self):
        """A cut blocked by the hold on the newest words alone is looked at again when it turns."""
        self.cancel("wet")
        if not self.wet_on() or not js.trim(self.wet.tail):
            return
        hold, wait = self.cutter.stop()["hold"], 0
        for _, heard in self.wet.words:
            wait = max(wait, hold - (self.now - heard))
        if wait > 0:
            self.arm("wet", wait + 10)

    def _turn(self, text, langs, reason):
        d, c = self.direction, self.cfg
        turned = d.consider(text, langs, c, self.now)
        if turned:
            self.log("info", f"direction → {c.name(d.src)} → {c.name(d.other(c))} (whole packet, {js.js_round(turned[0] * 100)}% of {turned[1]} tokens"
                     + (f", after {js.js_round(self._gap)}ms pause" if self._gap else "") + f" · {reason})")
            self.emit("direction", d.src)

    # ---- a caption ---------------------------------------------------------------------------
    def show(self, text, row, said, lang, why, by=""):
        """To the wall, the voice and every output."""
        was, before = self.quotes.open, self.last        # a quotation this caption may go on with
        text = self.quotes.fix(text, lang)
        j, times = row.j, sorted(t for t in said or () if t is not None)
        shown = js.js_round(self.wall)                   # the page's Math.round(epochNow())
        j.update({k: v for k, v in (("tgt", text), ("by", by or "Soniox"), ("why", why), ("lang", lang)) if v}, shown=shown)
        if times:
            j.update(spoke=js.js_round(times[0]), word_lag_ms=js.js_round(shown - times[len(times) >> 1]))
        self.touch(row)
        self.caps += 1
        cap = Cap(self.caps, row, lang, text)
        self.emit("caption", "final", cap.id, text, lang, j.get("src"), j.get("spoke"), j["n"])
        self.commits.note(text)
        self.seam(text, lang)
        self.last = cap
        self.quotes.bind(cap)
        if was and (self.quotes.open is was or self.quotes.shut):
            self._ask_quote(was, before, cap, self.quotes.shut)
        self.emit("shown", cap.id, said)
        self.segments += 1
        self.emit("reason", why)
        self.log("info", ("Soniox" if why == "soniox" else "Router → " + why) + f" caption [{js.length(text)}c] {js.clip(text, 60)}")
        self.emit("say", cap.id, text, lang, j.get("spoke"))

    def _up(self, cap):
        """Still in the transcript, and not wiped from the wall."""
        return cap.row.page == self.page and cap.n > self.dead

    def _edit(self, cap, fn):
        """A caption already on the wall, changed in place."""
        if not cap.text or not self._up(cap):
            return False
        text = js.one_space(fn(cap.text))
        if text == js.trim(cap.text):
            return False
        cap.text = text
        self.emit("caption", "fix", cap.id, text, None, None, None, cap.row.j["n"])
        return True

    def seam(self, text, lang):
        c = self.last
        if not c or c.lang != lang or not self._up(c):
            return
        fixed = patch(js.trim(c.text), text)
        if fixed != js.trim(c.text):
            c.text = fixed
            self.emit("caption", "fix", c.id, fixed, lang, None, None, c.row.j["n"])
            self.log("info", "seam: dropped the previous caption's full stop")

    # ---- the quotation judge, one caption later ----------------------------------------------
    def _ask_quote(self, o, before, cap, shut):
        """Is this caption still the quoted words? The recogniser often closes a quotation one to
        four captions late, over the preacher's own."""
        mode = self.cfg.quote_judge
        if mode in (None, "", "off") or not before or before.lang != cap.lang:
            return
        a, z = self._place(o.cap.row.j), self._place(cap.row.j)
        if a is None or z is None or z <= a:
            return
        own = lambda j: j.get("tgt") and j.get("lang") == cap.lang                # noqa: E731
        first = []
        for j in reversed(self.lines[:a]):
            if len(first) == QUOTE_BEFORE:
                break
            if own(j):
                first.insert(0, j)
        lines = first + [j for i, j in enumerate(self.lines[a:z + 1], a) if i in (a, z) or own(j)]
        self.ask("quote", {"lines": [{"ro": j.get("src") or "", **({"en": j["tgt"]} if "tgt" in j else {})} for j in lines], "at": len(first)}, QUOTE_MS,
                 lambda d, late: self._judged(mode, o, before, cap, shut, d))

    def _place(self, j):
        return next((i for i in reversed(range(len(self.lines))) if self.lines[i] is j), None)

    def _judged(self, mode, o, before, cap, shut, d):
        if not isinstance(d, dict) or isinstance(d.get("qin"), bool) or not isinstance(d.get("qin"), (int, float)):
            return
        j, qin = cap.row.j, float(js.to_fixed(d["qin"], 2))
        j["quote"] = q = {"qin": qin, "act": d.get("act") or "", **({"ms": d["ms"]} if "ms" in d else {})}
        self.touch(cap.row)
        if d.get("act") != "close":
            return
        if mode != "on":
            self.log("info", f"quote judge (log only): the quotation ended on the caption before ({js.num(qin)})")
        elif not self.last or self.last.row is not cap.row:
            q["late"] = True                             # a newer caption is up: leave it
        else:
            self.quotes.close_back(o, before, cap, shut, js.num(qin))
            q["done"] = True

    # ---- the operator --------------------------------------------------------------------------
    def _in_set(self, **changes):
        before = self.cfg.langs
        self.cfg.set(**changes)
        if "langs" in changes:
            self.direction.set_langs(before, self.cfg)

    def _in_swap(self):
        c, d = self.cfg, self.direction
        if not c.pair():
            return
        d.swap(c, self.now)
        was, c.auto_flip = c.auto_flip, False            # by hand takes it off Auto
        if was:
            self.emit("auto_flip", False)
        self.log("info", f"direction swapped → {c.name(d.src)} → {c.name(d.other(c))}"
                 + (" (auto-flip off until Auto is tapped)" if was else " (manual)"))
        self.emit("direction", d.src)

    def _in_edit(self, cap, text):
        """The operator corrected a translator's caption: everywhere it shows, and in the record."""
        c = self.editable.get(cap)
        if c is None or c.row.page != self.page or not isinstance(text, str):
            return
        cur, val = js.trim(c.text), js.trim(text)
        if not val or val == cur:
            return
        j = c.row.j
        j.setdefault("edits", []).append({"at": self.wall, "from": cur, "to": val})
        j["tgt"] = c.text = val
        self.touch(c.row)
        self.emit("caption", "edit", cap, val, c.lang, None, None, j["n"])
        self.log("info", "translation edited — projector + export updated")

    def _in_clear(self):
        """The transcript and the wall. The record keeps its rows."""
        self._wipe()
        self._turn_page()
        self.log("info", "captions cleared")

    def _in_clear_wall(self):
        self._wipe()
        self.log("info", "wall cleared (transcript kept)")

    def _wipe(self):
        self.dead = self.caps                            # what is in flight stays off it too
        self.router.clear()

    def _in_fresh(self):
        """A new record, and an empty transcript. The wall stays."""
        self._turn_page()
        self.lines = []

    def _turn_page(self):
        self.page += 1
        self.rows, self._live, self.editable = {}, None, {}   # the sentence in progress goes on in a new row
