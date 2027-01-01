"""The wall: what the outputs show (V3-DESIGN.md §4, §7). The engine commits a caption
once; from here it reaches every output.

A caption is put as
    partial  a growing translation's whole words (projectors only)
    early    the beginning of a caption whose sentence is still being said (aron/pipeline/early.py): seconds
             pass before the rest, so the website has it too
    final    the caption, committed
    fix      a rewrite of one already shown (a seam, a quotation mark): not ProPresenter,
             whose Message only ever takes new lines
    edit     the operator's own correction

Each caption says which projectors it is `on` (aron/transcript.py _place): a projector page shows
those of its own window, the one at its port (aron/ports.py), and never two languages at once. A page
opened at /projector?lang=es shows Spanish alone instead, wherever that is, also as it was said.
ProPresenter takes those that are on "pp". The website offers its readers the languages that come
with a `band` (aron/pipeline/direction.py), so with several languages it gets that too.
"""
import collections
import threading

import os

from aron import wallpaper
from aron.config import _env_on, _pp_int_env, ENV_FOLDERS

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
# off the top. LATEST_ONLY=1 instead keeps ONLY the message being read, retiring
# earlier sentences -- off by default because retiring a short previous sentence
# mid-line makes the next one jump left.
CT_PROJECTOR_LATEST_ONLY = _pp_int_env("CT_PROJECTOR_LATEST_ONLY", 0, 0, 1)
CT_PROJECTOR_LINES = _pp_int_env("CT_PROJECTOR_LINES", 3, 1, 12)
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
# A picture behind the captions, and a dark strip under the words so they read over it. The picture
# is a path, or the name of one beside the .env. PICTURE is its id, "" when there is none, or none that
# can be shown (PICTURE_WHY).
PICTURE = PICTURE_PATH = PICTURE_WHY = ""
if (os.environ.get("CT_PROJECTOR_WALLPAPER") or "").strip():
    try:
        PICTURE_PATH, PICTURE = wallpaper.named(os.environ["CT_PROJECTOR_WALLPAPER"].strip(), ENV_FOLDERS)
    except ValueError as _exc:
        PICTURE_WHY = str(_exc)
STRIP = _env_on("CT_PROJECTOR_STRIP", "0")


KINDS = {"partial", "early", "final", "fix", "edit"}
SEGS, REMEMBER = 40, 500           # captions kept for the projectors, of each language; their languages and times
BANDS = 5                          # a band no caption for the room has: the website's, for one shown as it was said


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
        self.cleared_upto, self._screens = 0, None     # the table of projectors: {window: its languages}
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
        where = {"on": m.get("on", ["0"]), **({"lang": m["lang"]} if "lang" in m else {})}
        done = kind not in ("partial", "early")
        self._store(a["cap"], text, done, where)
        self._engine.hub.publish("wall", "wall.caption", {"cap": a["cap"], "text": text, "final": done, **where})
        if kind != "partial":
            c = {"cap": a["cap"], "text": text, "kind": kind, **m}
            for out in self._outputs:
                out.caption(c, a)

    def as_said(self, cap, lang, text, t=None, web=False, several=True, beside=False):
        """What was said in one of the service's languages, for those who read that one: on the website, and on a
        page of that language alone (/projector?lang=xx). No projector of the room has it, nor ProPresenter:
        there it is translated. cap: an id of its own, "r…", for the caption that is put again with its words
        set right. several: the website is told of a band only where it has a choice of languages to offer by it.
        beside: the website has another language too (WebText)."""
        lang, text = lang.lower()[:12], text[:2000]
        where = {"on": [], "lang": lang}
        self._store(cap, text, True, where, watch=False)
        self._engine.hub.publish("wall", "wall.caption", {"cap": cap, "text": text, "final": True, **where})
        c = {"cap": cap, "text": text, "kind": "final", "lang": lang, **({"band": BANDS} if several else {}), **({"t": t} if t else {})}
        for out in self._outputs:
            out.caption(c, {"web": web, **({"beside": True} if beside else {})})

    def _remember(self, a):
        m = self._meta.setdefault(a["cap"], {})
        lang, src, t, band, on = a.get("lang"), a.get("src"), a.get("t"), a.get("band"), a.get("on")
        if isinstance(lang, str) and lang.strip():
            m["lang"] = lang.strip().lower()[:12]
        if isinstance(on, list):                         # as last said: the table may change while it is coming
            m["on"] = self._has([k for k in on if isinstance(k, str)][:8], m.get("lang"))
        if a.get("kind") in ("partial", "early", "final"):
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

    def _has(self, on, lang):
        """Of these windows, those that have the language."""
        return on if self._screens is None or lang is None else [k for k in on if lang in self._screens.get(k, ())]

    def lay(self, screens):
        """The table of projectors is another one (Settings › Projector). A window that has lost a language
        loses its lines at once: they would stay until the next one came, and where that language's turn was
        the longer one, for a minute."""
        moved, self._screens = [], {k: [x.lower() for x in langs] for k, langs in screens.items()}
        with self._lock:
            for s in self.segs:
                on = self._has(s["on"], s.get("lang"))
                if on != s["on"]:
                    s["on"] = on
                    moved.append({"cap": s["id"], "text": s["text"], "final": s["done"], "on": on, "lang": s["lang"]})
            self.rev += bool(moved)
        for m in moved:
            self._engine.hub.publish("wall", "wall.caption", m)

    def _store(self, cap, text, done, where=None, watch=True):
        with self._lock:
            now = self._engine.clock.mono()
            seg = next((s for s in self.segs if s["id"] == cap), None)
            if seg is not None:
                if seg["done"] and not done:
                    return                              # never back to a partial
                seg.update(text=text, done=done, at=now, **(where or {}))
            else:
                lang = (where or {}).get("lang")
                self.segs.append({"id": cap, "text": text, "done": done, "at": now, **(where or {})})
                mine = [x for x in self.segs if x.get("lang") == lang]
                if len(mine) > SEGS:
                    self.segs.remove(mine[0])            # the oldest in its language
            self.rev += 1
        if text and watch:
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
        p = {"wps": num("wps", 0, 1000, 0), "highlight": num("highlight", 1, 12, 12),
             "lines": num("lines", 1, 12, self._lines), "font": num("font", 30, 300, 100)}
        pic = a.get("wallpaper")
        if pic is not None:          # the picture behind the captions (aron/wallpaper.py): its id, "" for none
            if not isinstance(pic, str) or len(pic) > 16 or not all(c in "0123456789abcdef" for c in pic):
                raise ValueError("wallpaper")
            p["wallpaper"] = pic
        # The dark band behind the captions and a line of its own for each language, both opt-in; a caption's last mark is not
        for k in ("strip", "own_line", "mark_waits"):
            if a.get(k) is not None:           # seen before the next words come, which may change it (aron/pipeline/joins.py)
                if not isinstance(a[k], bool):
                    raise ValueError(k)
                p[k] = a[k]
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
            self._store(cap, text, bool(data.get("done")), {"on": ["0"]})
            self._engine.hub.publish("wall", "wall.caption", {"cap": cap, "text": text, "final": bool(data.get("done")), "on": ["0"]})

    # ---- any thread ----------------------------------------------------------------
    def snapshot(self):
        with self._lock:
            self._prune()
            return {"rev": self.rev, "epoch": self.epoch, "pace": self.pace,
                    "segs": [{"id": s["id"], "text": s["text"], "done": s["done"], **{k: s[k] for k in ("on", "lang") if k in s}}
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
