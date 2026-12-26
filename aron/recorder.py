#!/usr/bin/env python3
"""Stage 3½: keep every spoken clip, so a service can be saved off afterwards.

The live path throws its audio away: `_tts_chunk_lines` relays the provider's
mp3 bytes to the browser and forgets them. This module is the tap on that path.
Each finished clip is appended to an in-memory buffer together with the SENTENCE
it speaks, the source line it was translated from, and two timestamps -- so the
saved file is not just an hour of audio but an hour of audio you can search.

Why here and not in the browser:
  * the bytes already exist on this side -- recording them costs one reference,
    while shipping them back would double the traffic;
  * a tab that is closed, crashed or reloaded takes a browser-side buffer with
    it, and this app is closed by closing its window;
  * "auto-save on exit" then means what it says: the process writes the session
    out on the way down (atexit + SIGTERM/SIGINT/SIGHUP), with nothing for the
    operator to remember. Áron Lite writes it as the service goes on, too
    (aron/channel.py, _keep_voice).

Two timelines per clip, because they answer different questions:
  `t`     seconds into the SAVED FILE. Exact -- summed from the mp3's own frame
          headers (see mp3_duration), not estimated from bitrate or measured by
          a decoder -- so a cue lands where the words are, in any player.
  `wall`  when it was spoken, wall-clock. This is the one that lines a clip up
          with the service's own recording, the stream, or the order of events.
The gap between them grows all service: the file holds only the spoken parts,
so silence between sentences exists in `wall` and not in `t`.

Concatenated mp3 frames are a valid mp3 -- each frame is independently
decodable, which is exactly why the browser can splice them into one
MediaSource -- so "save" is a join, with no re-encode and no decoder here.

Env:
  CT_RECORD           "0" to keep the buffer off entirely (default on)
  CT_RECORD_AUTOSAVE  "0" to disable writing the buffer out on exit (default on)
  CT_RECORD_DIR       where saved sessions land (default <project>/recordings)
  CT_RECORD_MAX_MB    stop buffering past this much audio (default 512 ≈ 9h)
"""
import io
import itertools
import json
import os
import sys
import threading
import time
import zipfile
from datetime import datetime

# ---- mp3 frame arithmetic ---------------------------------------------------
# Layer III only: both backends emit Layer III (see scripts/synthesize.py), and
# a table that covers what we actually produce is easier to trust than one that
# covers everything we don't.
_V1_L3 = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, None)
_V2_L3 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, None)
_RATES = {3: (44100, 48000, 32000),    # MPEG 1
          2: (22050, 24000, 16000),    # MPEG 2
          0: (11025, 12000, 8000)}     # MPEG 2.5


def _id3_len(data):
    """Length of a leading ID3v2 tag, so frame scanning starts at real audio."""
    if len(data) >= 10 and data[:3] == b"ID3":
        size = 0
        for b in data[6:10]:
            size = (size << 7) | (b & 0x7F)      # syncsafe: 7 bits per byte
        return 10 + size
    return 0


def mp3_duration(data):
    """Exact playing time of `data` in seconds, summed frame by frame.

    Walks the frame headers rather than dividing bytes by a nominal bitrate:
    the providers emit CBR today, but a VBR clip (or a stray tag between
    sentences) would silently skew every timestamp after it, and a cue that
    drifts is worse than no cue. Unparseable bytes are skipped, never guessed
    at -- a clip that yields nothing readable is reported as 0 rather than as
    a plausible-looking wrong number.
    """
    n = len(data)
    i = _id3_len(data)
    total = 0.0
    while i + 4 <= n:
        if data[i] != 0xFF or (data[i + 1] & 0xE0) != 0xE0:
            i += 1                                # not a sync word -- resync
            continue
        h1, h2, h3 = data[i + 1], data[i + 2], data[i + 3]
        ver = (h1 >> 3) & 0x03                    # 3=MPEG1, 2=MPEG2, 0=MPEG2.5
        layer = (h1 >> 1) & 0x03                  # 1 = Layer III
        br_i = (h2 >> 4) & 0x0F
        sr_i = (h2 >> 2) & 0x03
        pad = (h2 >> 1) & 0x01
        if ver == 1 or layer != 1 or sr_i == 3 or br_i in (0, 15):
            i += 1                                # reserved/free-form: false sync
            continue
        rate = _RATES[ver][sr_i]
        kbps = (_V1_L3 if ver == 3 else _V2_L3)[br_i]
        if not kbps:
            i += 1
            continue
        # Layer III: 1152 samples per frame on MPEG 1, 576 on MPEG 2/2.5.
        samples = 1152 if ver == 3 else 576
        length = (samples // 8) * kbps * 1000 // rate + pad
        if length <= 4:
            i += 1
            continue
        total += samples / rate
        i += length
    return round(total, 3)


def _first_frame(data):
    """(header bytes, frame seconds, frame bytes, side-info bytes) of the first
    Layer III frame in `data`, or None. The voice track builds its silence from it,
    so the gaps match the clips' own sample rate, bitrate and channels."""
    n = len(data)
    i = _id3_len(data)
    while i + 4 <= n:
        if data[i] != 0xFF or (data[i + 1] & 0xE0) != 0xE0:
            i += 1
            continue
        h1, h2, h3 = data[i + 1], data[i + 2], data[i + 3]
        ver, layer = (h1 >> 3) & 0x03, (h1 >> 1) & 0x03
        br_i, sr_i = (h2 >> 4) & 0x0F, (h2 >> 2) & 0x03
        if ver == 1 or layer != 1 or sr_i == 3 or br_i in (0, 15):
            i += 1
            continue
        rate = _RATES[ver][sr_i]
        kbps = (_V1_L3 if ver == 3 else _V2_L3)[br_i]
        samples = 1152 if ver == 3 else 576
        length = (samples // 8) * kbps * 1000 // rate          # padding off
        mono = (h3 >> 6) & 0x03 == 3
        side = (17 if mono else 32) if ver == 3 else (9 if mono else 17)
        # no CRC (protection bit set), no padding; the rest of the header as found
        header = bytes((0xFF, h1 | 0x01, h2 & 0xFD, h3))
        return header, samples / rate, length, side
    return None


def silence(frame, seconds):
    """`seconds` of digital silence as mp3 frames shaped like `frame` (see
    _first_frame): a header, then side information and audio data all zero, which
    every decoder plays as silence. Rounded to whole frames (~26 ms at 44.1 kHz)."""
    header, fsec, length, _side = frame
    count = max(0, int(round(seconds / fsec)))
    one = header + bytes(length - len(header))
    return one * count, count * fsec


def _info_frame(data, i):
    """Is the frame at data[i] a Xing/Info/VBRI header (an encoder's note of the
    file's length and seek table, carrying no audio)?"""
    h1, h3 = data[i + 1], data[i + 3]
    ver, mono, crc = (h1 >> 3) & 0x03, (h3 >> 6) & 0x03 == 3, not (h1 & 0x01)
    side = (17 if mono else 32) if ver == 3 else (9 if mono else 17)
    o = i + 4 + (2 if crc else 0) + side
    return data[o:o + 4] in (b"Xing", b"Info") or data[i + 36:i + 40] == b"VBRI"


def bare_frames(data):
    """`data` as audio frames only: ID3 tags, Xing/Info/VBRI header frames and stray
    bytes taken out. A clip of one sentence is a complete mp3 whose header frame
    gives ITS length; joined to other sentences, that header sits at the start of a
    longer file and states the wrong length, and a player that trusts it (iPhone
    Safari does, for duration and seeking) can end early or seek back and repeat.
    Plain frames make no such claim, so players count them instead."""
    out, i, n = [], 0, len(data)
    while i + 4 <= n:
        if data[i:i + 3] == b"ID3" and i + 10 <= n:
            size = 0
            for b in data[i + 6:i + 10]:
                size = (size << 7) | (b & 0x7F)
            i += 10 + size
            continue
        if data[i] != 0xFF or (data[i + 1] & 0xE0) != 0xE0:
            i += 1
            continue
        h1, h2 = data[i + 1], data[i + 2]
        ver, layer = (h1 >> 3) & 0x03, (h1 >> 1) & 0x03
        br_i, sr_i, pad = (h2 >> 4) & 0x0F, (h2 >> 2) & 0x03, (h2 >> 1) & 0x01
        if ver == 1 or layer != 1 or sr_i == 3 or br_i in (0, 15):
            i += 1
            continue
        samples = 1152 if ver == 3 else 576
        length = (samples // 8) * (_V1_L3 if ver == 3 else _V2_L3)[br_i] * 1000 // _RATES[ver][sr_i] + pad
        if length <= 4:
            i += 1
            continue
        if not _info_frame(data, i):
            out.append(data[i:i + length])
        i += length
    return b"".join(out)


# ---- the buffer -------------------------------------------------------------

def _env_flag(name, default=True):
    val = os.environ.get(name)
    if val is None or val == "":
        return default
    return val.strip().lower() not in ("0", "false", "no", "off")


def _ts(epoch):
    return datetime.fromtimestamp(epoch).strftime("%Y-%m-%d_%H-%M-%S")


def _clock(seconds, comma=True):
    """SRT/VTT timestamp: HH:MM:SS,mmm (SRT) or HH:MM:SS.mmm (WebVTT)."""
    ms = int(round(max(0.0, seconds) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{',' if comma else '.'}{ms:03d}"


def _esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


class Recording:
    """The service's spoken audio, piling up clip by clip.

    Thread-safe: clips arrive from the per-request TTS workers while the
    operator's status polls and a save both read. One lock, held only around
    list mutation and snapshotting -- never around a file write.
    """

    def __init__(self, mime="audio/mpeg"):
        self.mime = mime
        self._lock = threading.Lock()
        self._clips = []          # [{i, text, src, lang, provider, wall, t, dur, off, n}]
        self._blobs = []          # the mp3 bytes, parallel to _clips
        self._bytes = 0
        self._seconds = 0.0
        self._started = None      # epoch of the first clip in this buffer
        self._full = False        # hit the size cap: recording, but not buffering
        self.enabled = _env_flag("CT_RECORD", True)
        self.autosave = _env_flag("CT_RECORD_AUTOSAVE", True)
        try:
            self.max_bytes = int(float(os.environ.get("CT_RECORD_MAX_MB") or 512) * 1024 * 1024)
        except ValueError:
            self.max_bytes = 512 * 1024 * 1024
        self.dir = os.environ.get("CT_RECORD_DIR") or ""
        self._saved = None        # path of the last save, for the UI to show
        self._saved_clips = -1    # how many clips that save covered (see save)
        self._disk = threading.RLock()       # one save at a time; reentrant, as Ctrl-C may interrupt the exit's own
        self._service = None      # whose audio this is (see service)
        # (session, or None for the newest) -> {filename: bytes}: files saved and zipped
        # beside the audio (the server sets it to the session's record: session.json + .html).
        self.extras = None

    def _extra_files(self, sid=None):
        try:
            return dict(self.extras(sid)) if self.extras else {}
        except Exception as exc:                           # never cost the audio its save
            print(f"[rec] ERROR building extra files: {exc}", flush=True)
            return {}

    # -- capture --------------------------------------------------------------
    def add(self, audio, text="", src="", lang="", provider="", spoke_at=None, heard=None, out=""):
        """Append one finished clip. Never raises: this runs inside the live
        speech path, where a bookkeeping slip must not cost the room its audio.
        `heard`: what the room heard instead, when the voice was far behind and
        said it shorter ("" when it was left out): the recording keeps every
        clip whole (aron/tts.py _say_whole). `out`: the output of this computer it
        was said on, by its name."""
        if not self.enabled or not audio:
            return
        try:
            dur = mp3_duration(audio)
            with self._lock:
                if self._bytes + len(audio) > self.max_bytes:
                    if not self._full:
                        self._full = True
                        print(f"[rec] buffer full at {self._bytes // (1024 * 1024)} MB"
                              " -- save and clear to keep recording", flush=True)
                    return
                self._full = False
                wall = spoke_at or time.time()
                if self._started is None:
                    self._started = wall
                self._clips.append({
                    "i": len(self._clips),
                    "text": text.strip(),
                    "src": (src or "").strip(),
                    "lang": lang or "",
                    "provider": provider or "",
                    "wall": round(wall, 3),
                    "at": round(wall - self._started, 3),   # s since the buffer opened
                    "t": round(self._seconds, 3),           # s into the saved mp3
                    "dur": dur,
                    "off": self._bytes,                     # byte offset in the mp3
                    "n": len(audio),
                    **({"heard": heard} if heard is not None else {}), **({"out": out} if out else {}),
                })
                self._blobs.append(audio)
                self._bytes += len(audio)
                self._seconds += dur
        except Exception as exc:                            # never break the live path
            print(f"[rec] ERROR buffering clip: {exc}", flush=True)

    # -- state ----------------------------------------------------------------
    def status(self):
        with self._lock:
            return {
                "enabled": self.enabled,
                "autosave": self.autosave,
                "clips": len(self._clips),
                "bytes": self._bytes,
                "seconds": round(self._seconds, 1),
                "started": self._started and datetime.fromtimestamp(self._started).isoformat(timespec="seconds"),
                "full": self._full,
                "max_bytes": self.max_bytes,
                "saved": self._saved,
                # …and whether that save still covers everything in the buffer.
                # Once a line has been spoken since, it does not, and the UI must
                # stop claiming the service is safely on disk.
                "saved_current": bool(self._saved) and self._saved_clips == len(self._clips),
                "dir": self.save_dir(),
            }

    def clear(self):
        with self._lock:
            self._empty()

    def _empty(self):
        self._clips, self._blobs = [], []
        self._bytes, self._seconds, self._started, self._full = 0, 0.0, None, False
        self._saved_clips = -1

    def service(self, sid):
        """Each service's audio by itself: at another one's beginning what the buffer holds is written
        out, on a thread of its own, and the buffer begins again."""
        with self._lock:
            was, self._service = self._service, sid
            if was in (None, sid) or not self._clips or not (self.autosave or self._full):
                return                                      # with Autosave off it goes on, until it is full
            held, had = (self._clips, self._blobs, self._started), self._saved_clips
            saved = self._saved if len(self._clips) == had else None
            self._empty()
            if not self.autosave:
                return

        def write():
            try:
                with self._disk:
                    files = self._extra_files(was)
                    self._write(saved, files) if saved else self._keep(*held, files, "the next service", had)
            except Exception as exc:                        # noqa: BLE001 -- the next service goes on
                print(f"[rec] ERROR saving the last service: {exc}", flush=True)
        threading.Thread(target=write, name="recording").start()

    def empty(self):
        with self._lock:
            return not self._clips

    def _snapshot(self):
        with self._lock:
            return list(self._clips), list(self._blobs), self._started

    @staticmethod
    def _tracks(clips, blobs):
        """The files' names and what is in each: [(suffix, clips, blobs)]. One, with no suffix, as the room heard
        it; and one for each language where two were spoken at the same time, on two outputs."""
        span = {}                                          # (language, output) -> its first clip and its last
        for i, c in enumerate(clips):
            k = c["lang"], c.get("out", "")
            span[k] = span.get(k, (i, i))[0], i
        if not any(a[0] != b[0] and a[1] != b[1] and s[0] <= t[1] and t[0] <= s[1]
                   for (a, s), (b, t) in itertools.combinations(span.items(), 2)):
            return [("", clips, blobs)]
        out = []
        for lang in dict.fromkeys(c["lang"] for c in clips):
            mine, t, off = [], 0.0, 0
            for c, b in zip(clips, blobs):
                if c["lang"] == lang:
                    mine.append(({**c, "t": round(t, 3), "off": off}, b))
                    t, off = t + c["dur"], off + len(b)
            out.append((f"-{lang}", [c for c, _ in mine], [b for _, b in mine]))
        return out

    def _texts(self, suffix, clips, started):
        """What goes beside a track's audio: {filename: bytes}."""
        return {f"captions{suffix}.srt": self.srt(clips).encode("utf-8"),
                f"captions{suffix}.vtt": self.vtt(clips).encode("utf-8"),
                f"segments{suffix}.json": self.segments_json(clips, started, f"audio{suffix}.mp3").encode("utf-8"),
                f"transcript{suffix}.html": self.transcript_html(clips, started).encode("utf-8")}

    # -- rendering ------------------------------------------------------------
    def name(self, started=None):
        return "service-" + _ts(started or self._started or time.time())

    def mp3(self):
        """The whole buffer as one file: a plain join of the clips' frames."""
        return b"".join(self._snapshot()[1])

    def segments_json(self, clips=None, started=None, audio="audio.mp3"):
        clips = self._clips if clips is None else clips
        started = started if started is not None else self._started
        return json.dumps({
            "app": "Aron / Church Translate",
            "mime": self.mime,
            "started": started and datetime.fromtimestamp(started).isoformat(timespec="seconds"),
            "clips": len(clips),
            "seconds": round(sum(c["dur"] for c in clips), 3),
            # `t` is the position in the audio file, `wall`/`at` are when it was said.
            # `off`/`n` locate the clip's own bytes inside it, so a single
            # sentence can be cut back out of the file without a decoder.
            "fields": {"t": f"seconds into {audio}", "dur": "clip length, s",
                       "at": "seconds since the recording opened (wall clock)",
                       "wall": "unix time the clip was voiced", "off": f"byte offset in {audio}",
                       "n": "byte length", "text": "spoken translation",
                       "src": "source line it came from", "lang": "target language",
                       "heard": "what the room heard instead, the voice far behind: a shorter line, or "
                                "\"\" for nothing (only on such clips)"},
            "segments": clips,
        }, ensure_ascii=False, indent=1)

    def voice_track(self, start, keep=None):
        """The voice on the stream's timeline: one mp3 from `start` (epoch seconds,
        the video's 0:00), each clip placed when it was voiced (`wall`) with
        silence in between, so it can be uploaded to the replay as an extra audio
        language. A clip voiced while the one before it was still playing follows
        it, as it did in the room. A clip the room heard shorter or not at all is
        here whole. `keep(clip)` picks which clips (one language of a bilingual
        service). Returns (mp3 bytes, clips placed)."""
        clips, blobs, _ = self._snapshot()
        out, pos, placed = [], 0.0, 0
        for c, blob in sorted(zip(clips, blobs), key=lambda cb: cb[0]["wall"]):
            if c["wall"] < start or (keep and not keep(c)):
                continue
            frame = _first_frame(blob)
            if frame is None:
                continue
            gap = c["wall"] - start - pos
            if gap > 0:
                pad, secs = silence(frame, gap)
                out.append(pad)
                pos += secs
            audio = bare_frames(blob) or blob   # no tag or length header mid-track
            out.append(audio)
            pos += mp3_duration(audio)          # what was appended, so nothing drifts
            placed += 1
        return b"".join(out), placed

    def srt(self, clips=None):
        clips = self._clips if clips is None else clips
        out = []
        for n, c in enumerate(clips, 1):
            out.append(f"{n}\n{_clock(c['t'])} --> {_clock(c['t'] + c['dur'])}\n{c['text']}\n")
        return "\n".join(out)

    def vtt(self, clips=None):
        clips = self._clips if clips is None else clips
        out = ["WEBVTT\n"]
        for n, c in enumerate(clips, 1):
            out.append(f"{n}\n{_clock(c['t'], False)} --> {_clock(c['t'] + c['dur'], False)}\n{c['text']}\n")
        return "\n".join(out)

    def transcript_html(self, clips=None, started=None):
        """Side-by-side source/translation with both clocks -- the same table the
        app's HTML export gives, plus where each line sits in the audio."""
        clips = self._clips if clips is None else clips
        started = started if started is not None else self._started
        when = datetime.fromtimestamp(started).strftime("%d %b %Y, %H:%M") if started else ""
        rows = "\n".join(
            "<tr><td class=t>{}</td><td class=t>{}</td><td>{}</td><td>{}</td></tr>".format(
                _clock(c["t"], False)[:-4],
                datetime.fromtimestamp(c["wall"]).strftime("%H:%M:%S"),
                _esc(c["src"]), _esc(c["text"]))
            for c in clips)
        return ("<!doctype html>\n<html><head><meta charset=\"utf-8\">"
                "<title>Áron · Service transcript — " + _esc(when) + "</title>"
                "<style>body{font:16px/1.55 system-ui,-apple-system,sans-serif;margin:2rem;color:#111}"
                "h1{font-size:1.3rem;margin:0 0 .2rem}p{color:#666;margin:0 0 1rem}"
                "table{border-collapse:collapse;width:100%}"
                "th,td{border:1px solid #ccc;padding:.45rem .6rem;vertical-align:top;text-align:left}"
                "th{background:#f0f0f0}td.t{white-space:nowrap;color:#777;font-variant-numeric:tabular-nums;width:1%}"
                "</style></head><body><h1>Áron · Service transcript</h1>"
                "<p>" + _esc(when) + " · " + str(len(clips)) + " spoken lines · "
                + _clock(sum(c["dur"] for c in clips), False)[:-4] + " of audio</p>"
                "<table><thead><tr><th>In audio</th><th>Spoken at</th>"
                "<th>Original</th><th>Translation</th></tr></thead><tbody>\n"
                + rows + "\n</tbody></table></body></html>")

    def zip_bytes(self):
        """Everything for one service in a single download: the audio, the same
        cues in the two formats players actually read, the machine-readable map,
        and a transcript to open in a browser. Stored, not deflated -- mp3 is
        already compressed, and this runs on the operator's machine mid-service."""
        clips, blobs, started = self._snapshot()
        base = self.name(started)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
            for suffix, mine, audio in self._tracks(clips, blobs):
                z.writestr(f"{base}/audio{suffix}.mp3", b"".join(audio))
                for fn, data in self._texts(suffix, mine, started).items():
                    z.writestr(f"{base}/{fn}", data)
            for fn, data in self._extra_files().items():
                z.writestr(base + "/" + fn, data)
        return buf.getvalue()

    # -- disk -----------------------------------------------------------------
    def save_dir(self):
        """Where saved services land. CT_RECORD_DIR wins; otherwise
        <project>/recordings -- and in a frozen build that means next to the
        .exe, never __file__, which points inside PyInstaller's temp extraction
        dir and is deleted the moment the app closes."""
        if self.dir:
            return os.path.abspath(self.dir)
        if getattr(sys, "frozen", False):
            root = os.path.dirname(os.path.abspath(sys.executable))
        else:
            root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return os.path.join(root, "recordings")

    @staticmethod
    def _write(out, parts):
        os.makedirs(out, exist_ok=True)
        for fn, data in parts.items():
            tmp = os.path.join(out, fn + ".part")
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, os.path.join(out, fn))     # never a half-written file

    def save(self, reason="manual"):
        """Write the buffer out as a folder of files. Returns the folder, or
        None when there was nothing to save. Saved again as the service goes on,
        it is the same folder, and only the new audio is written."""
        with self._disk:
            clips, blobs, started = self._snapshot()
            if not clips:
                return None
            had, files = self._saved_clips, self._extra_files()
            if len(clips) == had and self._saved:
                # Nothing spoken since the last save: closing the window after saving
                # by hand must not rewrite the audio -- only the session record, which
                # goes on changing without speech.
                self._write(self._saved, files)
                return self._saved
            out = self._keep(clips, blobs, started, files, reason, had)
            with self._lock:
                if self._started == started:                # else emptied meanwhile: clear, or service
                    self._saved, self._saved_clips = out, len(clips)
            return out

    def _keep(self, clips, blobs, started, files, reason, had=0):
        """These clips and files as a folder of their own; its path. The audio of the first `had`
        clips is there, if the file still is what it was."""
        out = os.path.join(self.save_dir(), self.name(started))
        parts, tracks = {}, self._tracks(clips, blobs)
        for suffix, mine, audio in tracks:
            name = f"audio{suffix}.mp3"
            path, old = os.path.join(out, name), sum(c["i"] < had for c in mine)
            if old and os.path.isfile(path) and os.path.getsize(path) == sum(map(len, audio[:old])):
                with open(path, "ab") as f:
                    f.write(b"".join(audio[old:]))
            else:
                parts[name] = b"".join(audio)
            parts.update(self._texts(suffix, mine, started))
        self._write(out, {**parts, **files})
        if len(tracks) > 1:                                # a second output since the last save: the one file of before is these now
            for fn in ("audio.mp3", *self._texts("", [], started)):
                if os.path.isfile(os.path.join(out, fn)):
                    os.remove(os.path.join(out, fn))
        mins = sum(c["dur"] for c in clips) / 60
        print(f"[rec] saved {len(clips)} clips ({mins:.1f} min) -> {out} [{reason}]", flush=True)
        return out
