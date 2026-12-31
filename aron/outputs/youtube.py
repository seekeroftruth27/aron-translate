"""YouTube: the log for the replay, and the live track."""

import os
import queue
import threading
import time

from synthesize import get_session as _get_http_session
from aron.config import LITE

# YouTube live captions: each finalized caption in CT_YOUTUBE_LANG is POSTed to the
# live stream's Captions Ingestion URL (YouTube Studio > Stream > Settings > Closed
# captions, "Post captions to URL" / HTTP), stamped with when its words were spoken,
# so YouTube lines it up with the video. YouTube takes one caption track per stream,
# and its own live auto-captions are English-only, so for a Romanian service this is
# the only live caption track. YouTube asks for Normal latency and a 30-60 s
# broadcast delay, and an accurate clock. The same captions are kept for the replay:
# GET /youtube/captions.srt?start=<epoch ms> times them from the stream's start.
#   CT_YOUTUBE_CAPTION_URL  the signed ingestion URL (empty = no live posting)
#   CT_YOUTUBE_LANG         the caption language to send (default en)
CT_YOUTUBE_CAPTION_URL = (os.environ.get("CT_YOUTUBE_CAPTION_URL") or "").strip()
CT_YOUTUBE_LANG = (os.environ.get("CT_YOUTUBE_LANG") or "en").strip().lower()
YOUTUBE_CAPABLE = CT_YOUTUBE_CAPTION_URL.startswith(("http://", "https://")) and not LITE


# ---- YouTube live captions (CT_YOUTUBE_CAPTION_URL) ----------------------------
# YouTube's HTTP caption format: POST text/plain to the ingestion URL plus &seq=N (N
# rising with each request), the body a UTC timestamp line then the caption, e.g.
#   2026-11-15T15:04:05.250
#   And God said, Let there be light.
# A caption posted live can't be changed, so each segment goes once, on its first
# finalized version; later fixes still reach the replay log. Best-effort like the
# website relay: posting runs on its own thread and a YouTube hiccup is only logged.
_YT_LOCK = threading.Lock()
_YT_LOG = {}                  # segment id -> {"t": epoch ms, "text": ...}, for the replay
_YT_SENT = set()              # segment ids already posted live
_YT_KEEP_MS = 12 * 3600 * 1000
_YT_Q = queue.Queue(maxsize=500)
_YT_STATE = {"posted": 0, "failed": 0, "err": "", "thread": None,
             # seq rises across restarts too (seconds since 2026), so a restart mid-stream
             # never sends a lower seq than before
             "seq": int(time.time()) - 1767225600}


def _yt_lang_ok(lang):
    """Only captions in CT_YOUTUBE_LANG; a caption with no language is let through."""
    lang = (lang or "").strip().lower().split("-")[0]
    want = CT_YOUTUBE_LANG.split("-")[0]
    return not lang or not want or lang == want


def _yt_stamp(ms):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(ms / 1000.0)) + ".%03d" % (int(ms) % 1000)


def _yt_post(ms, text):
    """One caption to YouTube. Returns (ok, error-or-None)."""
    with _YT_LOCK:
        _YT_STATE["seq"] += 1
        seq = _YT_STATE["seq"]
    url = CT_YOUTUBE_CAPTION_URL + ("&" if "?" in CT_YOUTUBE_CAPTION_URL else "?") + f"seq={seq}"
    body = f"{_yt_stamp(ms)}\n{text}\n".encode("utf-8")
    try:
        r = _get_http_session().post(url, data=body, timeout=8,
                                     headers={"Content-Type": "text/plain; charset=utf-8"})
        if r.status_code != 200:
            return False, f"YouTube HTTP {r.status_code}"
        return True, None
    except Exception as exc:
        return False, type(exc).__name__       # its text can hold part of the signed URL


def _yt_worker():
    while True:
        ms, text = _YT_Q.get()
        ok, err = _yt_post(ms, text)
        with _YT_LOCK:
            if ok:
                _YT_STATE["posted"] += 1
                _YT_STATE["err"] = ""
            else:
                _YT_STATE["failed"] += 1
                if err != _YT_STATE["err"]:
                    print(f"[youtube] ERROR: {err}", flush=True)
                _YT_STATE["err"] = err


def _yt_send(ms, text):
    with _YT_LOCK:
        if _YT_STATE["thread"] is None:
            _YT_STATE["thread"] = threading.Thread(target=_yt_worker, daemon=True)
            _YT_STATE["thread"].start()
    try:
        _YT_Q.put_nowait((ms, text))
    except queue.Full:
        pass


def _youtube_put(seg, text, lang=None, t=None):
    """One finalized caption. True if it went live, False if only the log took it, "lang"
    if it is not in YouTube's language, None if it is no caption."""
    text = " ".join(text.split())[:500]
    if not seg or not text:
        return None
    if not _yt_lang_ok(lang):
        return "lang"
    now = int(time.time() * 1000)
    try:
        t = int(t or 0)
    except (TypeError, ValueError):
        t = 0
    if not 0 < now - t < 10 * 60 * 1000:     # no time, or nonsense: now
        t = now
    with _YT_LOCK:
        if seg in _YT_LOG:
            _YT_LOG[seg]["text"] = text       # a fix: the replay gets it, the live track can't
        else:
            _YT_LOG[seg] = {"t": t, "text": text}
        for k in [k for k, v in _YT_LOG.items() if now - v["t"] > _YT_KEEP_MS]:
            del _YT_LOG[k]
        first = YOUTUBE_CAPABLE and seg not in _YT_SENT
        if first:
            _YT_SENT.add(seg)
        t = _YT_LOG[seg]["t"]
    if first:
        _yt_send(t, text)
    return first


def _srt_time(ms):
    ms = max(0, int(ms))
    return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)


def _yt_srt(start):
    """The kept captions as subtitles, from `start` (epoch ms: the video's 0:00; 0, the first
    caption). Each shows until the next one, for at most 7 s."""
    with _YT_LOCK:
        rows = sorted((v["t"], v["text"]) for v in _YT_LOG.values() if v["t"] >= start)
    if not start and rows:
        start = rows[0][0]
    out = []
    for i, (t, text) in enumerate(rows):
        nxt = rows[i + 1][0] if i + 1 < len(rows) else t + 7000
        end = max(t + 1000, min(nxt, t + 7000))
        out.append(f"{i + 1}\n{_srt_time(t - start)} --> {_srt_time(end - start)}\n{text}\n")
    return "\n".join(out)


class YouTube:
    """put(cap, text, lang, t): kept for the replay, and posted live once."""

    def __init__(self, put):
        self._put = put

    def caption(self, c, a):
        if c.get("band") and not c.get("lang") or c.get("kind") == "early":
            return                                       # one track: CT_YOUTUBE_LANG's, in whatever band it is; and whole lines
        self._put(c["cap"], c["text"], c.get("lang"), c.get("t"))

    def clear(self):
        pass
