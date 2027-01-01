"""What the microphone hears, measured (V3-DESIGN.md §9): a praying room, music, a voice.

The page sends its microphone (/stt-stream), and what goes to Soniox is measured here too, at the
level it had before the page's Gain. Each reading reaches the engine as a sensor of the page that
listens:

    prayer      {depth, harm, db, voices}              every second, over the last two
    music       {music, speech, drums, emb, top}       every half second, over the last one
    voiceprint  {p, speech, music, db}                 every four seconds, when they are speech

Measuring only: the Mic decides what a reading means (aron/mic.py), and who is speaking is
aron/speaker.py's. Until 2026-12-24 the page measured, in JavaScript and onnxruntime-web; these are
the same measurements. They run on a thread of their own, so a slow computer's readings come late
and its captions do not.
"""
import base64
import io
import math
import os
import queue
import threading
import time

import numpy as np
import soundfile as sf
from numpy.lib.stride_tricks import sliding_window_view

from . import net as aron_net, speaker as aron_speaker

SR = 16000
YAMNET = os.path.join(os.path.dirname(aron_speaker.MODEL_PATH), "yamnet.onnx")


class Down:
    """Any rate down to 16 kHz: the mean of the samples in each 1/16000 s, across frames. Crude
    against aliasing, but what reads it is far coarser than what that leaves."""

    def __init__(self, rate):
        self.rate, self.out, self.gone, self.rest = max(SR, int(rate)), 0, 0, np.zeros(0)

    def __call__(self, x):
        x = np.concatenate((self.rest, x))
        out = (self.gone + len(x)) * SR // self.rate                    # as many are whole by now
        if out == self.out:
            self.rest = x
            return np.zeros(0)
        edges = -(-np.arange(self.out, out + 1, dtype=np.int64) * self.rate // SR) - self.gone
        self.out, self.gone, self.rest = out, self.gone + int(edges[-1]), x[edges[-1]:]
        return np.add.reduceat(x[:edges[-1]], edges[:-1]) / np.diff(edges)


class Windows:
    """The windows of a sound as it comes: `size` samples each, the first when there are so many and
    then one every `hop`. feed(x) -> [(where it ends, the window)]."""

    def __init__(self, size, hop):
        self.size, self.hop, self.next, self.end, self.kept = size, hop, size, 0, np.zeros(0)

    def feed(self, x):
        self.kept, self.end, out = np.concatenate((self.kept, x)), self.end + len(x), []
        while self.end >= self.next:
            to = len(self.kept) - (self.end - self.next)
            out.append((self.next, self.kept[to - self.size:to]))
            self.next += self.hop
        self.kept = self.kept[max(0, len(self.kept) - (self.end - self.next + self.size)):]
        return out


# ---- a praying room ---------------------------------------------------------------------------
# Communal prayer: the whole room praying aloud at once. Soniox latches onto the loudest voice and
# writes plausible text (confidence 0.83-0.95, about what a sermon dips to), and YAMNet calls it plain
# speech, so neither can gate it. The SOUND gives it away, through two plain measurements:
#   depth  how deeply the 300-3400 Hz loudness dips between syllables (std/mean of its envelope). One
#          talker dips to near nothing between syllables; fifty fill each other's gaps.
#   harm   how clean the pitch is (best normalised autocorrelation at 75-400 Hz, median over 40 ms
#          frames). One voice is periodic; a crowd is not.
# Each over a 2 s window, once a second, and both are ratios: how loud it is does not matter. An empty
# room (hiss, a hum, people sitting down) measures like a praying one, so a reading says as well whether
# there are voices in it (voices(), below). Until 2026-12-27 what was 26 dB under the loudest of the last
# five minutes was taken for empty: after a loud song that was the congregation praying, and Soniox wrote
# "Amin." 206 times. validation/results/2026-11-04-prayer-gate/ and 2026-12-27-prayer-after-a-song/.
WIN, HOP, FRAME, ENV_STEP = 2 * SR, SR, 640, 160
SILENT_RMS = 10 ** (-90 / 20)                      # digital silence: nothing to measure (a praying room on a feed 30 dB low: -85)


def _filter(kind, f0, q=0.707):
    """A second-order low or high pass at 16 kHz (the RBJ cookbook's): b0, b1, b2, a1, a2."""
    w = 2 * math.pi * f0 / SR
    c, a = math.cos(w), math.sin(w) / (2 * q)
    b0, b1 = ((1 - c) / 2, 1 - c) if kind == "low" else ((1 + c) / 2, -(1 + c))
    return [v / (1 + a) for v in (b0, b1, b0, -2 * c, 1 - a)]


def _click(filters, n):
    """What the filters, one after another, make of a click: n samples, past which nothing is left.
    Convolved with it, a sound comes out as through them."""
    x = [1.0] + [0.0] * (n - 1)
    for b0, b1, b2, a1, a2 in filters:
        y, x1, x2, y1, y2 = [], 0.0, 0.0, 0.0, 0.0
        for v in x:
            out = b0 * v + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
            x1, x2, y1, y2 = v, x1, out, y1
            y.append(out)
        x = y
    return np.array(x)


BAND = _click([_filter("high", 300)] * 2 + [_filter("low", 3400)] * 2, 512)
SWELL = _click([_filter("low", 20)] * 2, 4800)


class Prayer:
    def __init__(self):
        self.new = np.zeros(0)
        self.heard, self.loud = np.zeros(len(BAND) - 1), np.zeros(len(SWELL) - 1)    # what the filters remember
        self.raw, self.env = np.zeros(0), np.zeros(0)

    def feed(self, x):
        """16 kHz sound in; the readings it completes."""
        self.new, out = np.concatenate((self.new, x)), []
        while len(self.new) >= HOP:
            block, self.new = self.new[:HOP], self.new[HOP:]
            heard = np.concatenate((self.heard, block))
            loud = np.concatenate((self.loud, np.abs(np.convolve(heard, BAND, "valid"))))
            env = sliding_window_view(loud, len(SWELL))[ENV_STEP - 1::ENV_STEP] @ SWELL[::-1]
            self.heard, self.loud = heard[HOP:], loud[HOP:]
            self.raw = np.concatenate((self.raw, block))[-WIN:]
            self.env = np.concatenate((self.env, env))[-WIN // ENV_STEP:]
            if len(self.raw) == WIN:
                out.append(self._window())
        return out

    def _window(self):
        rms = math.sqrt(float(self.raw @ self.raw) / WIN)
        db = 20 * math.log10(rms + 1e-6)
        harm = self._pitch(rms) if rms >= SILENT_RMS else None
        if harm is None:
            return {"depth": None, "harm": None, "db": db}
        level = float(self.env.mean())
        return {"depth": float(self.env.std()) / level if level > 0 else 0.0, "harm": harm, "db": db}

    def _pitch(self, rms):
        """At 8 kHz (pairs averaged): 400 Hz is far below its Nyquist. Frames quieter than a quarter of
        the window's level are gaps, not voice: relative, so a quiet feed is judged like a hot one."""
        f = self.raw.reshape(-1, FRAME // 2, 2).mean(2)
        f -= f.mean(1, keepdims=True)
        power = (f * f).sum(1)
        voiced = (power > 0) & (np.sqrt(power / f.shape[1]) >= rms / 4)
        if voiced.sum() < 5:
            return None
        f, power = f[voiced], power[voiced]
        alike = np.fft.irfft(np.abs(np.fft.rfft(f, 512)) ** 2, 512)[:, SR // 2 // 400:SR // 2 // 75]
        best = np.sort(alike.max(1) / power)
        return float(best[len(best) >> 1])


# ---- music --------------------------------------------------------------------------------------
# Singing only. Prayer is not here: one person praying is ordinary speech, and a classifier for it
# would really be detecting "quieter and flatter", which is also how people read Scripture.
#
# YAMNet replaced a hand-rolled version (autocorrelation F0 + held-note detection) that strobed on
# real worship music: autocorrelation assumes ONE periodic source, and a band plus a congregation is
# polyphonic, so the "held note" collapsed exactly where it was meant to be strongest. YAMNet is
# trained on AudioSet (real, polyphonic, badly recorded audio) and does not care.
YAM_WIN, YAM_HOP = 15600, 8000                # exactly one of its frames a run, every half second
# Class indices, verified against app/models/yamnet_class_map.csv rather than taken from the model
# card, which says Singing=27, while the official map says 27 is "Chant" and Singing is 24.
# Drums, and the window's embedding (1024 numbers, YAMNet's second output), are for Gate music on
# Loose: whether someone is talking over the music (aron/talk.py).
YAM_CLASSES = {
    "music": [132, 133,                          # Music, Musical instrument
              24, 25, 27, 28, 29, 250,           # Singing, Choir, Chant, Mantra, Child singing, A capella
              253, 254,                          # Christian music, Gospel music
              134, 135, 136, 137, 138, 141,      # guitar family, Strum
              147, 148, 149, 150, 151, 152, 153, # keyboard, piano, organ, synth
              156, 157, 159],                    # Percussion, Drum kit, Drum
    "speech": [0, 1, 2, 3, 5],                   # Speech, Child speech, Conversation, Narration, Speech synthesizer
    "drums": [156, 157, 158, 159, 160, 161, 162, 163, 166, 167]}    # Percussion, Drum kit ... Cymbal, Hi-hat


def yamnet(net, x):
    """A window -> {music, speech, drums} (the most any of a kind's classes scored) and its embedding,
    packed as aron/talk.py unpacks it: `emb`, base64, a byte a number, round(v / top * 255); and `top`."""
    scores, emb = net(x.astype(np.float32))[:2]
    v = emb.mean(0)                              # never below 0
    top = float(v.max())
    packed = np.floor(v / top * 255 + 0.5) if top > 0 else np.zeros(len(v))
    return {**{kind: float(scores[:, at].max()) for kind, at in YAM_CLASSES.items()},
            "emb": base64.b64encode(packed.astype(np.uint8).tobytes()).decode("ascii"), "top": top}


# ---- voices, one or many --------------------------------------------------------------------------
SURE, LEVEL = 0.5, 10 ** (-25 / 20)           # a speaker's level, of full scale


def voices(net, runs, x):
    """How sure YAMNet is that there are voices in what was heard last (0 to 1). Its newest runs (their
    readings) say so for a speaker, and for a praying room that is loud enough. In a quiet one its scores
    fade, so it is asked once more, of the newest second x brought to a speaker's level. Not under music."""
    heard = max((r["speech"] for r in runs), default=0.0)
    rms = math.sqrt(float(x @ x) / len(x))
    if heard >= SURE or rms < SILENT_RMS or any(r["music"] >= SURE for r in runs):
        return heard
    scores = net(np.clip(x * (LEVEL / rms), -1, 1).astype(np.float32))[0]
    return max(heard, float(scores[:, YAM_CLASSES["speech"]].max()))


# ---- a voice ------------------------------------------------------------------------------------
VP_WIN = 4 * SR


def _spoken(window, end, runs):
    """What YAMNet's `runs` [(where it ends, reading)] made of a voiceprint's window, with its level:
    {speech, music, db}. None when that is not speech."""
    within = [r for at, r in runs if end - VP_WIN + YAM_WIN <= at <= end]
    if not within:
        return None
    heard = {**{k: sum(r[k] for r in within) / len(within) for k in ("speech", "music")},
             "db": 10 * math.log10(float(np.mean(window * window)) + 1e-12)}
    return heard if aron_speaker.speechy(heard) else None


def _voiceprint(net, window):
    return net(window.astype(np.float32)[None])[0][0]


class Models:
    """The two models (app/models), each read when it is first wanted. Any thread."""

    def __init__(self, log=print):
        self._log, self._lock, self._nets = log, threading.Lock(), {}

    def _get(self, path):
        """The model, or None: it could not be read."""
        with self._lock:
            if path not in self._nets:
                try:
                    self._nets[path] = aron_net.Net(path)
                except Exception as exc:              # noqa: BLE001 -- no file, or not one: that detector is off
                    self._log(f"[sound] {path} could not be read: {type(exc).__name__}: {str(exc)[:160]}", flush=True)
                    self._nets[path] = None
            return self._nets[path]

    def yamnet(self):
        return self._get(YAMNET)

    def campp(self):
        return self._get(aron_speaker.MODEL_PATH)

    def print_of(self, wav):
        """A speaker's voiceprint from a take of him (a capture, a Learn: a WAV): {print (unit: the
        mean of its speech), speech_s, of_s}. 4 s windows every 2 s, those YAMNet calls speech.
        With too little of it (a song under the take, a quiet room) print is None."""
        yam, campp = self.yamnet(), self.campp()
        if yam is None or campp is None:
            raise ValueError("the voiceprint model did not load")
        try:
            x, rate = sf.read(io.BytesIO(wav), always_2d=True)
        except RuntimeError as exc:                      # libsndfile's
            raise ValueError("not a WAV") from exc
        x = Down(rate)(x.mean(1))
        runs = [(end, yamnet(yam, w)) for end, w in Windows(YAM_WIN, YAM_HOP).feed(x)]
        prints = [_voiceprint(campp, w) for end, w in Windows(VP_WIN, VP_WIN // 2).feed(x) if _spoken(w, end, runs)]
        speech_s = (VP_WIN + (len(prints) - 1) * VP_WIN // 2) / SR if prints else 0.0
        total = np.sum(prints, axis=0) if speech_s >= aron_speaker.LEARN_MIN_S else None
        return {"print": None if total is None else [round(float(v), 5) for v in total / np.linalg.norm(total)],
                "speech_s": speech_s, "of_s": len(x) / SR}


# ---- the listening page's audio -------------------------------------------------------------------
class _Take:
    """One page's audio from Start to Stop, and what the detectors have of it."""

    def __init__(self, key):
        self.key, self.client = key, key[0]
        self.down, self.prayer = Down(key[2]), Prayer()
        self.yamnet, self.voice, self.runs = Windows(YAM_WIN, YAM_HOP), Windows(VP_WIN, VP_WIN), []


class Listener:
    """Hears the page that listens. open, gain, feed and stop are its socket's thread's; what it tells
    comes from the listener's own."""

    BEHIND = 70                        # frames waiting (3 s of them): YAMNet's runs are skipped until it catches up

    def __init__(self, tell, wanted=lambda: False, trouble=lambda: None, models=None, log=print):
        """tell(client, name, reading). wanted(): is a voiceprint of use now? trouble(): there is no
        music detector."""
        self._tell, self._wanted, self._trouble, self._log = tell, wanted, trouble, log
        self.models = models or Models(log=log)
        self._q, self._n, self._lock = queue.Queue(), 0, threading.Lock()
        self._voices = queue.Queue(1)
        self._on, self._take, self._full, self._said, self._started = 0, None, 32768.0, set(), False
        self.state = {"music": "loading", "heard": {}, "ms": None}       # replaced, never changed

    def start(self):
        """Read the models and wait for a page's audio. Once: the server does it as it starts, and
        again as a page's audio comes, for one not started by serve() (app/server.py)."""
        with self._lock:
            if self._started:
                return
            self._started = True
        for name, fn in (("sound", self._work), ("voiceprint", self._voices_work)):
            threading.Thread(target=fn, daemon=True, name=name).start()

    # ---- the socket's thread --------------------------------------------------------------------
    def open(self, client, session, rate, gain_db=0.0):
        """A page's audio is about to come; the newest page's is heard. -> its number, for the calls
        below. The same page and session go on from where their last socket broke off (the page's
        first has no session yet: the server names it)."""
        with self._lock:
            self._n += 1
            self._q.put((self._n, "open", (client, session, int(rate)), gain_db))
            return self._n

    def gain(self, n, db):
        self._q.put((n, "gain", db))

    def feed(self, n, pcm):
        self._q.put((n, "hear", pcm))

    def stop(self, n):
        self._q.put((n, "stop"))

    # ---- the listener's -------------------------------------------------------------------------
    def _work(self):
        net = self.models.yamnet()
        if net is not None:                              # its first run plans the others, and takes longer
            self._guarded("music", yamnet, net, np.zeros(YAM_WIN))
        ready = net is not None and "music" not in self._said
        self.state = {**self.state, "music": "ready" if ready else "error"}
        if not ready:
            self._trouble()
        while True:
            self.step()

    def step(self):
        """The next thing a page sent."""
        n, what, *args = self._q.get()
        if what == "open":
            self._on = n
        if n == self._on:                                # else a newer page's audio took its place
            self._guarded("sound", getattr(self, "_" + what), *args)

    def _guarded(self, what, fn, *args):
        """One detector's fault is not another's. Each is said once."""
        try:
            return fn(*args)
        except Exception as exc:                         # noqa: BLE001
            if what not in self._said:
                self._said.add(what)
                self._log(f"[sound] ERROR in {what}: {type(exc).__name__}: {str(exc)[:160]}", flush=True)
            return None

    def _open(self, key, gain_db):
        self._gain(gain_db)
        client, session, rate = self._take.key if self._take else (None, None, None)
        if (client, rate) != (key[0], key[2]) or session not in (None, key[1]):
            self._take = _Take(key)
        self._take.key = key

    def _gain(self, db):
        fits = isinstance(db, (int, float)) and not isinstance(db, bool) and abs(db) <= 60       # NaN fails too
        self._full = 32768.0 * 10 ** (db / 20 if fits else 0)

    def _stop(self):
        self._take = None
        self.state = {**self.state, "heard": {}}

    def _hear(self, pcm):
        take = self._take
        if take is None:
            return
        x = take.down(np.frombuffer(pcm, "<i2") / self._full)
        for what, fn in (("music", self._music), ("prayer", self._prayer), ("voiceprint", self._voice)):
            self._guarded(what, fn, take, x)

    def _heard(self, take, name, reading):
        shown = {k: v and round(v, 2) for k, v in reading.items() if k not in ("emb", "top")}
        self.state = {**self.state, "heard": {**self.state["heard"], name: shown}}
        self._tell(take.client, name, reading)

    def _prayer(self, take, x):
        for reading in take.prayer.feed(x):
            self._heard(take, "prayer", {**reading, "voices": self._guarded("music", self._voices_in, take)})

    def _voices_in(self, take):
        """None when nobody can say: no model, or this computer is too far behind to ask it."""
        net = self.models.yamnet()
        if net is None or self._q.qsize() > self.BEHIND:
            return None
        return voices(net, [r for end, r in take.runs[-2:] if end > take.yamnet.end - SR], take.prayer.raw[-YAM_WIN:])

    def _music(self, take, x):
        net = self.models.yamnet()
        for end, window in take.yamnet.feed(x):
            if net is None or self._q.qsize() > self.BEHIND:
                continue
            t = time.perf_counter()
            reading = yamnet(net, window)
            self.state = {**self.state, "ms": round((time.perf_counter() - t) * 1000)}
            take.runs = take.runs[-7:] + [(end, reading)]                  # the last 4 s, for a voiceprint
            self._heard(take, "music", reading)

    def _voice(self, take, x):
        for end, window in take.voice.feed(x):
            heard = _spoken(window, end, take.runs) if self._wanted() else None
            if heard:
                try:
                    self._voices.put_nowait((take, window, heard))
                except queue.Full:                       # one is running and one waits: this one is let go
                    pass

    def _voices_work(self):
        """CAM++ has a thread of its own: a run is long on a slow computer."""
        while True:
            self.voice_step()

    def voice_step(self):
        self._guarded("voiceprint", self._print, *self._voices.get())

    def _print(self, take, window, heard):
        net = self.models.campp()
        if net is not None and take is self._take:
            self._tell(take.client, "voiceprint", {
                "p": aron_speaker.encode(_voiceprint(net, window)), "speech": round(heard["speech"], 2),
                "music": round(heard["music"], 2), "db": round(heard["db"], 1)})
