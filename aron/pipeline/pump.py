"""The units cut, and the translator (the page's queueUnit and pumpTranslate).

One call at a time, so the translator's rolling context stays in spoken order. While one is
out, the units cut pile up; the next call takes the leading run that shares a target, up to
BATCH_MAX_CHARS of source (the first unit always goes, whatever its length). A call that says
nothing for STALL_MS is sent once more, at once; one still streaming at TEXT_CAP_MS, or failing
again, is dropped: a gap in the captions rather than a wall that stops. The caption is committed
at the answer's "final" and the next call goes then; what follows is its voice, and a failure
there costs the voice alone.

The answer comes as inputs: line {call, line} for each line of /translate's answer (delta,
audio_chunk, error, final); end {call} when it is over; answer {call, data} when it failed
(data None: no connection; {"error": why}, "HTTP 500" for one).
"""
from .. import js
from .model import Cap
from .router import HEAR_MODEL
from .seams import Dispatched

STALL_MS, TEXT_CAP_MS, AUDIO_MS = 4000, 15000, 90000
MAX_TRIES, RETRY_MS = 2, 250       # one resend, at once; then the batch is dropped
BACKLOG_WARN = 3                   # units waiting before the log says so, once a backlog
BATCH_MAX_CHARS = 400              # about two units


class Unit:
    __slots__ = ("seq", "text", "row", "target", "spoke_at", "said", "conf", "span")

    def __init__(self, seq, text, row, target, spoke_at, said, conf, span):
        self.seq, self.text, self.row, self.target = seq, text, row, target          # row: the source row's seq
        self.spoke_at, self.said, self.conf, self.span = spoke_at, said, conf, span


class Call:
    """One request to the translator, and how it stands."""

    def __init__(self, call, batch, row, n, text, target, model, now):
        self.call, self.batch, self.row, self.n, self.text = call, batch, row, n, text
        self.seg, self.target, self.model, self.req_at = f"s{n}", target, model, now
        self.spoke_at = batch[0].spoke_at or 0
        self.said = [t for u in batch for t in u.said]
        self.full, self.why = "", ""                     # what came so far; why it was given up here
        self.delta = self.audio = self.committed = self.ended = False
        self.gate = True                                 # it holds the gate until its final


class Pump:
    def __init__(self, pipe):
        self._p = pipe
        self.units, self.backlog_warned, self.in_flight_since = 0, False, 0
        self.calls = {}
        self.reset()

    def reset(self):
        """Start: the last session's units are not this one's."""
        self.pending, self.translating, self.retry, self.tries = [], False, None, 0
        self.dispatched = Dispatched()

    # ---- the units ------------------------------------------------------------------------
    def queue(self, text, row, said, conf, span):
        """A unit cut. Its target is stamped now: a turn while it waits does not move it."""
        p = self._p
        if not text:
            return
        again, gap = self.dispatched.repeated(text, said)
        if again:
            p.log("warn", f"unit dropped — identical text was already dispatched, same audio ({js.length(text)}c)")
            return
        if gap is not None:
            p.log("info", f"repeat captioned — same words as a recent unit, spoken again {js.to_fixed(gap, 1)}s later")
        self.units += 1
        self.pending.append(Unit(self.units, text, row, p.target(), p.spoke_at, list(said or ()), list(conf or ()), span))
        if len(self.pending) >= BACKLOG_WARN and not self.backlog_warned:
            self.backlog_warned = True
            now, first = p.now, self.pending[0].spoke_at
            waited = js.to_fixed((now - (first or now)) / 1000, 1)
            state = (f"a call has been out {js.to_fixed((now - self.in_flight_since) / 1000, 1)}s" if self.in_flight_since
                     else "GATE STUCK — closed with no call out" if self.translating else "nothing in flight")
            p.log("warn", f"translator backlog: {len(self.pending)} unit(s) waiting, oldest spoken {waited}s ago ({state})")
        self.pump()

    def pump(self):
        p = self._p
        if self.translating or (not self.pending and not self.retry):
            return
        self.translating = True
        if self.retry:
            (batch, row, n), self.retry = self.retry, None   # the same row and caption: it replaces what failed
        else:
            self.pending.sort(key=lambda u: u.seq)
            target = self.pending[0].target
            cut = next((i for i, u in enumerate(self.pending) if u.target != target), len(self.pending))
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
                p.log("info", f"batch split at {'size cap' if capped else 'direction change'} → {target}"
                              f" ({len(batch)} unit(s), {len(self.pending)} held)")
            row = n = None
        row = row or p.rows.get(batch[0].row) or p.add_row(src="")
        if n is None:
            p.caps += 1
            n = p.caps
        text, conf = " ".join(u.text for u in batch), []
        for u in batch:
            k = len(js.words(u.text))
            conf += [None if v is None else js.js_round(v * 100) / 100 for v in u.conf] if len(u.conf) == k else [None] * k
        c = Call(p.new_call(), batch, row, n, text, batch[0].target or p.target(), p.cfg.model, p.now)
        p.emit("shown", c.seg, c.said)
        spans = [u.span for u in batch]
        audio = ({"tap": spans[0]["tap"], "s": min(x["s"] for x in spans), "e": max(x["e"] for x in spans)}
                 if all(x and x["tap"] == spans[0]["tap"] for x in spans) else None)
        self.calls[c.call] = c
        p.arm(f"stall {c.call}", STALL_MS)
        p.arm(f"cap {c.call}", TEXT_CAP_MS)
        self.in_flight_since = p.now
        hear, clues, pair = c.model == HEAR_MODEL, p.ear_clues(*(u.row for u in batch)), p.cfg.pair()
        body = {"text": text, "target_lang": c.target, "model": c.model, "tts": False, **({"pair": pair} if pair else {}),
                **({"conf": conf} if any(v is not None for v in conf) else {}), **({"hear": True} if hear else {}), **clues,
                **({"audio": audio} if audio and (hear or clues) else {})}
        p.emit("ask", c.call, "translate", body)       # the voice is the engine's to add

    # ---- the answer ---------------------------------------------------------------------------
    def line(self, call, m):
        c, p = self.calls.get(call), self._p
        if c is None:
            return
        if not c.committed:
            p.arm(f"stall {call}", STALL_MS)            # any line is progress
        kind = m.get("type") if isinstance(m, dict) else None
        if kind == "delta":
            if not c.delta:
                c.delta = True
                p.lat("mt", p.now - c.req_at)
                p.light("live", f"{c.model} responding")
            c.full += js.string(m.get("text"), "text" not in m)
            p.emit("draft", c.row.j["n"], c.full)
            whole = c.full[:c.full.rfind(" ") + 1]       # whole words only: no word grows on the wall
            if js.trim(whole):
                p.emit("caption", "partial", c.seg, whole, None, None, None, c.row.j["n"])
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
        if c is not None:
            if what != "audio":
                c.why = {"stall": "stalled", "cap": "too slow"}[what]
            self._p.emit("drop", call)                   # given up: no more of it is read
            self._failed(c, "timed out")

    def _final(self, c, m):
        """The caption: on the wall, in the transcript, and the context for what follows."""
        p, row = self._p, c.row
        c.full, seconds = m.get("text"), m.get("seconds")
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
        txt, dropped = p.commits.drop_restated(c.full)
        if dropped:
            p.log("warn", f"caption de-duplicated — dropped {dropped} leading sentence(s) already on screen")
        txt = p.quotes.fix(txt, c.target)
        p.done(row, c.said, tgt=txt, by=c.model, why="translator", lang=c.target, mt_s=seconds,
               batch=len(c.batch) if len(c.batch) > 1 else None, tag=m.get("tag"), cache=m.get("cache"),
               replayed=m.get("replayed"), e2e_ms=js.js_round(p.now - c.spoke_at) if c.spoke_at else None)
        for u in c.batch[1:]:
            r = p.rows.get(u.row)
            if r is not None and r.j is not row.j:
                r.j["joined"] = row.j["n"]
                p.touch(r)
        if c.spoke_at and txt:
            p.lat("e2e_cap", p.now - c.spoke_at)
        p.emit("caption", "final", c.seg, txt, c.target, c.text, row.j.get("spoke"), row.j["n"])
        p.commits.note(txt)
        p.log("info", f"MT [{c.target}] {c.model} {js.string(seconds) if js.truthy(seconds) else '?'}s ×{len(c.batch)}")
        if txt:
            p.seam(txt, c.target)
            cap = Cap(c.n, row, c.target, txt)
            p.editable[c.seg] = cap
            p.last = cap
            p.quotes.bind(cap)
        c.committed, self.tries = True, 0
        p.cancel(f"stall {c.call}")
        p.cancel(f"cap {c.call}")
        p.arm(f"audio {c.call}", AUDIO_MS)
        self._release(c)
        if self.pending:
            self.pump()

    def _failed(self, c, message):
        """Before its final there is no translation: one resend, then the batch is dropped.
        After it, only the voice is lost."""
        p = self._p
        self.calls.pop(c.call, None)
        c.ended = True
        if c.why:
            message = f"translator {c.why} ({js.to_fixed((p.now - c.req_at) / 1000, 1)}s)"
        if c.committed:
            p.log("warn", f"MT [{c.target}] caption kept, audio stopped: {message}")
            self._over(c)
            return
        if c.why != "too slow":
            self.tries += 1
            if self.tries < MAX_TRIES:
                p.emit("failed", c.row.j["n"], f"⚠ {message} — resending…")
                self.retry = (c.batch, c.row, c.n)
                p.log("warn", f"MT [{c.target}] {message} — resending once")
                p.light("reconnecting", "Resending")
                p.arm(f"retry {c.call}", RETRY_MS)
                self._over(c)
                return
        self.tries = 0
        p.light("error", message)
        p.emit("failed", c.row.j["n"], f"⚠ {message} — dropped so the captions keep moving; original remains in the Original panel")
        p.done(c.row, None, by=c.model, error=message)
        p.log("warn", f"MT [{c.target}] {message} — dropped {len(c.batch)} unit(s), the next goes now")
        self._over(c)
        if self.pending:
            self.pump()

    def _over(self, c):
        for t in ("stall", "cap", "audio"):
            self._p.cancel(f"{t} {c.call}")
        self._release(c)

    def _release(self, c):
        """The gate. Once a call has handed it on at its final, the next call holds it."""
        if c.gate:
            c.gate, self.translating, self.in_flight_since = False, False, 0
