"""The Decision Router: each Soniox segment is checked before it is shown, and a doubtful one
is translated again by the Model picker's translator. So is one that comes after a doubtful mark:
the translator writes the mark too, and both go up together (joins.py).

One line, so captions keep their order: a segment sent on holds those behind it, though their
checks are already running. Both calls are capped, and either running over shows Soniox's
text. Where the check gives no answer, a word Soniox was unsure of stands in for it.

The pipeline's own Router checks its one stream; with three languages or more each language's
stream has a Router of its own (sxlane.py), its host, which shows what it decides and keeps no
ears. Its log lines name the language.
"""
import collections

from .. import js
from . import quotes

MT_MS, CTX, TIMEOUT_MS = 4000, 12, 1200
EAR_WAIT_MAX_MS = 1500
HEAR_MODEL = "gemini-3.6-flash"    # the one translator that takes the segment's audio


class _Segment:
    def __init__(self, at, ro, en, row, said, span, lang, conf, src_lang=None, begun=()):
        self.at, self.ro, self.en, self.row, self.begun = at, ro, en, row, begun
        self.said, self.span, self.lang, self.conf = said, span, lang, conf
        self.src_lang = src_lang                         # a language's own stream: what its words were in
        self.ctx = {"ro": ro, "en": en}                  # as later checks see it: in step with what was shown
        self.checked, self.verdict = False, None
        self.sent_at, self.model = None, ""
        self.call = None                                 # the provider's, while one is out
        self.anew, self.wall, self.spoken = False, 0, ""     # it goes on from nothing said before; when it came (epoch ms); in which language
        self.join, self.why, self.before = None, "", None    # Luna's score of the mark before it; why it is sent on; what of the screen the translator is told


class Router:
    def __init__(self, pipe, host=None):
        """host: who shows what is decided, and gives the ears' part of a request (the pipeline,
        or one language's stream)."""
        self._p, self._line, self._ctx = pipe, collections.deque(), []
        self._h = host or pipe
        self._tag = "" if host is None else f"[{host.lang}] "
        self.clear()

    def clear(self):
        self.tally = {"checks": 0, "slow": 0, "sent": 0, "why": {}, "mtFail": 0, "earAsk": 0, "earGot": 0}

    def forget(self):
        """What was said before is not the next check's context. Segments in line still go up."""
        self._ctx = []

    def idle(self):
        """No segment is on its way up."""
        return not self._line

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
        self.tally["checks"] += 1
        src = s.spoken = src_lang or row.j.get("src_lang") or next((c for c in p.cfg.pair() or () if c != lang), "")
        join = self._h.joins.question(s, before)
        s.call = p.ask("route", {"ro": ro, "en": en, "ctx": ctx, "lang": lang, "src_lang": src, **({"conf": conf} if conf else {}),
                                 **({"join": join} if join else {})},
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

    def _translated(self, s, m, late):
        p, text, ears, mark = self._p, "", None, None
        if late:
            p.light("held", f"{s.model} ran past {js.num(MT_MS / 1000)} s on the last line sent on; Soniox kept")
        elif isinstance(m, dict) and "error" in m:
            p.light("error", f"{s.model}: {m['error'] or 'failed'}")
        elif isinstance(m, dict):
            p.lat("mt", p.now - s.sent_at)
            p.light("live", f"{s.model} answered the last line sent on")
            if m.get("clue_cut"):
                p.log("warn", f"{s.model} copied the Decision Router clue: {js.num(m['clue_cut'])} word(s) cut before display")
            if m.get("clue_dropped"):
                p.log("warn", f"{s.model} ran past the caption on a line the Router sent on: dropped, Soniox kept")
            p.emit("cache", m.get("cache"), s.model)
            text, ears = js.trim(m["text"]) if isinstance(m.get("text"), str) else "", m.get("ears")
            mark = m["mark"] if s.before and isinstance(m.get("mark"), str) else None
        self._show(s, (text, ears if isinstance(ears, dict) else None, mark) if text else None)

    # ---- the line ---------------------------------------------------------------------------
    def run(self):
        """The first in line as soon as its check is back, and those behind it that only waited."""
        while self._line and self._line[0].checked and self._line[0].sent_at is None:
            s = self._line[0]
            if s.verdict is None:
                s.verdict = stand_in(s.conf, self._p.cfg.router_unsure)
            if s.verdict is not None and s.verdict.get("route"):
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
        s.before = self._h.joins.before(s)
        s.model, s.sent_at = p.cfg.model, p.now
        clues, hear = self._h.ear_clues(s.row.seq), s.model == HEAR_MODEL
        if clues:
            t["earAsk"] += 1
        pair, wait = p.cfg.pair(), max(0, min(EAR_WAIT_MAX_MS, p.cfg.ear_wait_ms or 0))
        body = {"text": s.ro, "target_lang": s.lang, "model": s.model, "tts": False, "flagged": {"en": s.en, **({"why": why} if why != "undefined" else {}), **({"before": s.before} if s.before else {})},
                **({"pair": pair} if pair else {}), **({"conf": s.conf} if s.conf else {}), **clues}
        if hear and s.span:
            body["hear"] = True
        if clues and why == "misheard" and wait:
            body["ear_wait_ms"] = wait                   # only a mis-hear gained by waiting for the ears
        if s.span and (hear or clues):
            body["audio"] = s.span
        s.call = p.ask("translate", body, MT_MS, lambda m, late: self._translated(s, m, late))

    # ---- another makes the captions from here (Pipeline._give_over) -------------------------
    def drop(self, langs):
        """These languages are not wanted any more: what is in line for them goes nowhere."""
        for s in [s for s in self._line if s.lang in langs]:
            self._line.remove(s)
            self._p.unask(s.call)

    def flush(self):
        """What is in line goes up now, in its order, as Soniox wrote it."""
        while self._line:
            s = self._line[0]
            self._p.unask(s.call)
            if s.verdict is None or s.verdict.get("route"):
                s.verdict = None                         # no check, or no translation, that came to anything
            s.why = ""
            self._show(s, None)

    def _show(self, s, got):
        """got: (the translator's text, the ears' readings it was given, the mark it set before it or None), or None
        for Soniox's."""
        self._line.popleft()
        p, d = self._p, s.verdict
        text, why, by, note = s.en, "soniox", "Soniox", {}
        try:
            if s.why:
                if got and got[1] is not None:
                    self.tally["earGot"] += 1
                    self._h.ears_used(s.row.seq, got[1])
                if got and s.why in ("join", "quote") and not js.has_letnum(got[0]):
                    got = (s.en, *got[1:])               # "...": of a line that nobody doubted, Soniox's words stay
                if got:
                    text = quotes.unopened(got[0], s.ro, s.en, s.lang) if s.before else quotes.follow_source(got[0], s.ro, s.lang)
                    why, by = "router-" + (s.why or "translation"), s.model
                    p.log("info", f"{self._tag}Router → {s.model}: {js.clip(got[0], 60)}" + (" (with an ear's reading)" if got[1] is not None else ""))
                else:
                    self.tally["mtFail"] += 1
                    p.log("warn", f"{self._tag}Router: translator failed or slow, Soniox kept")
            p.lat("route_hold", p.now - s.at)
            self._note(s, why)
            note = self._h.joins.put(s, text, got[2] if got else None)
            if why == "soniox":
                pair = p.cfg.pair()
                p.emit("history", {"src": s.ro, "tgt": s.en, "target_lang": s.lang, **({"pair": pair} if pair else {})})
            else:
                s.ctx["en"] = text
            self._say(s, why)
        except Exception as exc:                         # noqa: BLE001 -- an answer of no known shape
            text, why, by = s.en, "soniox", "Soniox"
            p.log("warn", f"{self._tag}Router: {exc}")
            self._h.entry(s.row, s.lang, s.src_lang)["route"] = {"error": str(exc)}
        last = self._h.last
        self._h.show(text, s.row, s.said, s.lang, why, by, s.src_lang, s.ro, s.begun)
        self._h.joins.wrote(s, why != "soniox", note)
        told, up = got[0] if got else s.en, self._h.last
        if p.cfg.marks() and up is not last and up.text != told:        # the translator is told what the screen says, marks and all
            pair = p.cfg.pair()
            p.emit("history_fix", {"src": s.ro, "tgt": up.text, "target_lang": s.lang, **({"pair": pair} if pair else {})})

    def _note(self, s, why):
        d, j = s.verdict, self._h.entry(s.row, s.lang, s.src_lang)   # where the caption is kept
        j["hold_ms"] = js.js_round(self._p.now - s.at)
        if d is None:
            j["route"] = {"timeout": True, **({"sent": True, "why": s.why} if s.why else {})}
        elif d.get("standin"):
            j["route"] = {"timeout": True, "low": d["low"], "sent": True, "why": d["why"]}
        else:
            j["route"] = {**{k: d[k] for k in ("bad", "sens", "sl", "div", "low", "ms") if k in d}, "sent": bool(s.why), "why": s.why if s.why != "undefined" else ""}
        if why != "soniox":
            j["soniox_en"] = s.en
        elif s.why:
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


def stand_in(conf, bar):
    """No answer in time: a word under the bar is a likely mis-hear."""
    sure = [c for c in conf or () if c is not None]
    if not bar or not sure or min(sure) >= bar:
        return None
    return {"route": True, "why": "misheard", "low": min(sure), "bad": None, "sens": None, "sl": None, "ms": None, "standin": True}
