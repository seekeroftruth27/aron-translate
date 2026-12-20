"""The wall: what the outputs show (V3-DESIGN.md §4, §7). The engine commits a caption
once; from here it reaches every output.

A caption is put as
    partial  a growing translation's whole words (projectors only)
    final    the caption, committed
    fix      a rewrite of one already shown (a seam, a quotation mark): not ProPresenter,
             whose Message only ever takes new lines
    edit     the operator's own correction

The wall keeps each caption's language, so a projector can show one language alone
(/projector?lang=es: each language's own, under its tag on the page). With multiple targets
each caption has a band too (aron/pipeline/direction.py): a projector shows the bands it is
set to, one above the other; ProPresenter takes the first band alone.
"""
import collections
import threading

import os

from aron.config import _pp_int_env

# Networked projector strip: with CT_LAN=1 a SECOND computer -- e.g. the one running
# ProPresenter -- can open http://<operator-ip>:PORT/projector in a browser or a
# media/browser source and show the scrolling captions, from the wall below. Its look
# comes from these, through /caps. CT_PROJECTOR_W/H fix the strip's size (px,
# 0 = fill) so it drops cleanly into a ProPresenter media box; CT_PROJECTOR_BG sets
# its background (a CSS colour, or "transparent").
CT_PROJECTOR_W = _pp_int_env("CT_PROJECTOR_W", 0, 0, 8000)
CT_PROJECTOR_H = _pp_int_env("CT_PROJECTOR_H", 0, 0, 8000)
CT_PROJECTOR_BG = (os.environ.get("CT_PROJECTOR_BG") or "").strip()
# Caption text size on the projector, in pixels. 0 keeps the default that scales
# with the window height -- fine full-screen, but too small in a fixed media box,
# so set an explicit size there.
CT_PROJECTOR_FONT_PX = _pp_int_env("CT_PROJECTOR_FONT_PX", 0, 0, 400)
# Place the caption strip within a full-height (full-slide) projector page: lift it
# up from the bottom edge, and cap its height so it stays inside a lower-third band.
# Both in pixels of the page; 0 = default (hard to the bottom, no height cap).
CT_PROJECTOR_BOTTOM_PX = _pp_int_env("CT_PROJECTOR_BOTTOM_PX", 0, 0, 4000)
CT_PROJECTOR_MAX_H_PX = _pp_int_env("CT_PROJECTOR_MAX_H_PX", 0, 0, 4000)
# Left/right margins (the gutter between the text and the edges of the strip), in
# pixels; 0 = the default 6% of the window width on each side. Set them to line the
# caption up with a lower-third graphic, or to 0-with-a-value for a tighter box.
CT_PROJECTOR_LEFT_PX = _pp_int_env("CT_PROJECTOR_LEFT_PX", 0, 0, 4000)
CT_PROJECTOR_RIGHT_PX = _pp_int_env("CT_PROJECTOR_RIGHT_PX", 0, 0, 4000)
# Projector reveal scope + pacing. LINES is the rolling window: how many lines
# stay on the wall, the previous ones kept above the reading line until they scroll
# off the top. DWELL_MS holds each line a beat before it scrolls up, so a large
# paragraph does not fly past too fast to read (0 = off). LATEST_ONLY=1 instead
# keeps ONLY the message being read, retiring earlier sentences -- off by default
# because retiring a short previous sentence mid-line makes the next one jump left.
CT_PROJECTOR_LATEST_ONLY = _pp_int_env("CT_PROJECTOR_LATEST_ONLY", 0, 0, 1)
CT_PROJECTOR_LINES = _pp_int_env("CT_PROJECTOR_LINES", 3, 1, 12)
CT_PROJECTOR_DWELL_MS = _pp_int_env("CT_PROJECTOR_DWELL_MS", 1000, 0, 10000)
# How long a caption stays servable, in seconds. The store used to keep its last
# 40 segments until Clear, so a projector switched on at the start of the service
# opened on the sound check from twenty minutes earlier, and one opened after a
# break on the last words before it. Nothing on that wall is worth reading a
# minute after it was said: a segment older than this is dropped
# by the feed before anyone sees it. 0 keeps everything until Clear, as before.
CT_PROJECTOR_STALE_S = _pp_int_env("CT_PROJECTOR_STALE_S", 60, 0, 3600)
# How many of the most recent sentences stay BRIGHT; older ones on the wall are
# dimmed. 12 (default) is effectively "all" -- with the wall only a few lines tall,
# nothing dims, so the strip reads as one calm colour. Lower it (1/2/3) to keep only
# the last N sentences bright and dim the rest, for emphasis on the newest line(s).
CT_PROJECTOR_HIGHLIGHT = _pp_int_env("CT_PROJECTOR_HIGHLIGHT", 12, 1, 12)


KINDS = {"partial", "final", "fix", "edit"}
SEGS, REMEMBER = 40, 500           # captions kept for the projectors, of each band; their languages and times
BANDS = 5                          # bands a projector may show one above the other


def _seg(cap):
    """A caption's id as the page makes it ("s" and a number that only rises)."""
    if not isinstance(cap, str) or not 2 <= len(cap) <= 24 or cap[0] != "s" or not cap[1:].isascii() \
            or not cap[1:].isdigit():
        raise ValueError("cap")
    return int(cap[1:])


class Wall:
    """Changed on the engine thread; feed() is any thread's."""

    def __init__(self, engine, stale_s=0.0, outputs=(), on_store=lambda: None, lines=3, metrics=None):
        self._engine, self._stale_s, self._outputs = engine, stale_s, outputs
        self._on_store, self._lines = on_store, lines
        self._lock = threading.Lock()
        self.segs, self.rev, self.epoch, self.pace = [], 0, engine.clock.wall_ms() // 1000, None
        self.cleared_upto = 0
        self._meta = collections.OrderedDict()         # cap -> {lang, src, t}
        engine.command("caption.put", self.put)
        engine.command("wall.clear", lambda a: self.clear(a.get("upto")))
        self.metrics = metrics
        if metrics is None:
            engine.command("wall.pace", self.set_pace)
        engine.on("caption_old", self._old)
        engine.snapshot("wall", self.snapshot)
        engine.sensor("reveal", self.reveal, views=True)

    # ---- the engine's thread ---------------------------------------------------
    def put(self, a):
        n, kind, text = _seg(a.get("cap")), a.get("kind"), a.get("text")
        if kind not in KINDS:
            raise ValueError("kind")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("text")
        if n <= self.cleared_upto:                     # wiped, and what was wiped stays wiped
            return
        text = text[:2000]
        m = self._remember(a)
        # its language, for a projector showing one alone (/projector?lang=es), and with three or
        # more its band
        where = {k: m[k] for k in ("band", "lang") if k in m}
        self._store(a["cap"], text, kind != "partial", where)
        self._engine.hub.publish("wall", "wall.caption", {"cap": a["cap"], "text": text, "final": kind != "partial", **where})
        if kind != "partial":
            c = {"cap": a["cap"], "text": text, "kind": kind, **m}
            for out in self._outputs:
                out.caption(c, a)

    def _remember(self, a):
        m = self._meta.setdefault(a["cap"], {})
        lang, src, t, band = a.get("lang"), a.get("src"), a.get("t"), a.get("band")
        if isinstance(lang, str) and lang.strip():
            m["lang"] = lang.strip().lower()[:12]
        if a.get("kind") in ("partial", "final"):        # the band it last said: they move as a language comes or goes
            m.pop("band", None)
        if isinstance(band, int) and not isinstance(band, bool) and 0 <= band < 16:
            m["band"] = band
        if isinstance(src, str) and src.strip() and "src" not in m:
            m["src"] = src.strip()[:2000]
        if isinstance(t, (int, float)) and not isinstance(t, bool) and 0 < t < 2 ** 53 and "t" not in m:
            m["t"] = round(t)
        while len(self._meta) > REMEMBER:
            self._meta.popitem(last=False)
        return m

    def _store(self, cap, text, done, where=None):
        with self._lock:
            now = self._engine.clock.mono()
            seg = next((s for s in self.segs if s["id"] == cap), None)
            if seg is not None:
                if seg["done"] and not done:
                    return                              # never back to a partial
                seg.pop("band", None)
                seg.update(text=text, done=done, at=now, **(where or {}))
            else:
                band = (where or {}).get("band", 0)
                self.segs.append({"id": cap, "text": text, "done": done, "at": now, **(where or {})})
                mine = [x for x in self.segs if x.get("band", 0) == band]
                if len(mine) > SEGS:
                    self.segs.remove(mine[0])            # the oldest of its band
            self.rev += 1
        if text:
            self._on_store()                             # a caption reached the wall (an empty one is none)

    def clear(self, upto=None):
        if upto is not None:
            if isinstance(upto, bool) or not isinstance(upto, int) or not 0 <= upto < 2 ** 53:
                raise ValueError("upto")
            self.cleared_upto = max(self.cleared_upto, upto)
        with self._lock:
            self.segs = []
            self.epoch = max(self.epoch + 1, self._engine.clock.wall_ms() // 1000)
            self.rev += 1
        self._engine.hub.publish("wall", "wall.clear", {"upto": self.cleared_upto, "epoch": self.epoch})
        for out in self._outputs:
            out.clear()

    def set_pace(self, a):
        def num(k, lo, hi, d):
            v = a.get(k)
            if v is None:
                v = d
            if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
                raise ValueError(k)
            return int(max(lo, min(hi, v)))
        p = {"wps": num("wps", 0, 1000, 0), "dwell": num("dwell", 0, 10000, 0),
             "highlight": num("highlight", 1, 12, 12), "lines": num("lines", 1, 12, self._lines),
             "font": num("font", 30, 300, 100), **({"bands": num("bands", 1, BANDS, 1)} if a.get("bands") is not None else {})}
        pic = a.get("wallpaper")
        if pic is not None:          # the picture behind the captions (aron/wallpaper.py): its id, "" for none
            if not isinstance(pic, str) or len(pic) > 16 or not all(c in "0123456789abcdef" for c in pic):
                raise ValueError("wallpaper")
            p["wallpaper"] = pic
        if a.get("strip") is not None:   # the dark band behind the captions, opt-in
            if not isinstance(a["strip"], bool):
                raise ValueError("strip")
            p["strip"] = a["strip"]
        with self._lock:
            if p == self.pace:
                return
            self.pace, self.rev = p, self.rev + 1
        self._engine.hub.publish("wall", "wall.pace", p)

    def reveal(self, d, t=None):
        """A projector on this computer drew these words: [[cap, word], ...], at `at`. For
        the operator's mic -> wall figure."""
        segs, at = d.get("segs"), d.get("at")
        if not isinstance(segs, list) or len(segs) > 2000 or isinstance(at, bool) or not isinstance(at, (int, float)):
            return
        ok = [s for s in segs if isinstance(s, list) and len(s) == 2 and isinstance(s[0], str) and len(s[0]) <= 24
              and isinstance(s[1], int)]
        if ok and self.metrics is not None:
            self.metrics.reveal(at, ok)
        elif ok:
            self._engine.hub.publish("status", "status.reveal", {"at": at, "segs": ok}, keep=False)

    def _old(self, data):
        """POST /caption: a tool on this computer. The projectors only."""
        if data.get("action") == "clear":
            with self._lock:
                self.segs = []
                self.epoch = max(self.epoch + 1, self._engine.clock.wall_ms() // 1000)
                self.rev += 1
            self._engine.hub.publish("wall", "wall.clear", {"upto": self.cleared_upto, "epoch": self.epoch})
        elif data.get("type") == "pace":
            self.set_pace({k: v for k, v in data.items() if v is not None})
        elif str(data.get("id") or ""):
            cap, text = str(data["id"])[:64], str(data.get("text") or "")[:2000]
            try:
                if _seg(cap) <= self.cleared_upto:
                    return
            except ValueError:
                pass                                    # a tool's own id
            self._store(cap, text, bool(data.get("done")))
            self._engine.hub.publish("wall", "wall.caption", {"cap": cap, "text": text, "final": bool(data.get("done"))})

    # ---- any thread ----------------------------------------------------------------
    def snapshot(self):
        with self._lock:
            self._prune()
            return {"rev": self.rev, "epoch": self.epoch, "pace": self.pace,
                    "segs": [{"id": s["id"], "text": s["text"], "done": s["done"], **{k: s[k] for k in ("band", "lang") if k in s}}
                             for s in self.segs]}

    def feed(self, since):
        """What a polling projector is told (/caption-feed)."""
        with self._lock:
            self._prune()
            if since == self.rev:
                return {"changed": False, "rev": self.rev, "epoch": self.epoch}
        s = self.snapshot()
        return {"changed": True, **s}

    def _prune(self):
        if self._stale_s:
            cut = self._engine.clock.mono() - self._stale_s
            keep = [s for s in self.segs if s["at"] >= cut]
            if len(keep) != len(self.segs):
                self.segs, self.rev = keep, self.rev + 1
