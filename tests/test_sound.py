"""What the microphone hears, measured on the server (aron/sound.py), and the two models it runs
(aron/net.py). A praying room is told from one voice by how deeply the loudness dips between
syllables and how clean the pitch is; music by YAMNet's classes; who speaks by CAM++'s print."""
import base64
import io
import json
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aron import engine as eng, hub, net, sound, speaker, talk        # noqa: E402
from aron.clock import FakeClock                                     # noqa: E402
from support import load_server, need_flask                          # noqa: E402

SR = sound.SR
ANSWERS = os.path.join(ROOT, "validation", "golden", "sound", "onnxruntime.json")


# ---- sounds, each a formula, so any computer makes the same ----------------------------------------
def voice(seconds, rate=SR, amp=0.1):
    """One voice: 150 Hz and its harmonics, in syllables four times a second."""
    t = np.arange(int(seconds * rate)) / rate
    return amp * (t % 0.25 < 0.125) * sum(np.sin(2 * np.pi * 150 * k * t) / k for k in range(1, 6))


def room(seconds, amp=0.1):
    """A room praying aloud: no gaps between syllables and no one pitch."""
    n = np.arange(int(seconds * SR), dtype=np.float64)
    x = np.sin(n * 12.9898) * 43758.5453                              # a hash of the sample's number
    return amp * (2 * (x - np.floor(x)) - 1)


def chord(seconds, rate=SR, amp=0.08):
    """Three notes with their harmonics, held, swelling twice a second."""
    t = np.arange(int(seconds * rate)) / rate
    notes = sum(np.sin(2 * np.pi * f * k * t) / k for f in (196.0, 247.0, 294.0) for k in (1, 2, 3))
    return amp * notes * (0.6 + 0.4 * np.sin(2 * np.pi * 2 * t))


SOUNDS = {"voice": voice, "chord": chord, "room": room}


def pcm(x):
    return np.clip(np.round(x * 32768), -32768, 32767).astype("<i2").tobytes()


def wav(x, rate=48000, channels=1):
    import soundfile as sf
    out = io.BytesIO()
    sf.write(out, np.repeat(x[:, None], channels, 1), rate, format="WAV", subtype="PCM_16")
    return out.getvalue()


class Models(unittest.TestCase):
    """The vendored models on numpy give onnxruntime's own answers (validation/scripts/sound_answers.py)."""

    @unittest.skipUnless(os.path.isfile(ANSWERS), "needs validation/")
    def test_they_answer_as_onnxruntime_does(self):
        with open(ANSWERS, encoding="utf-8") as f:
            kept = json.load(f)
        for model, path, n, outputs in (("yamnet", sound.YAMNET, sound.YAM_WIN, 2), ("campp", speaker.MODEL_PATH, sound.VP_WIN, 1)):
            run = net.Net(path)
            for name, make in SOUNDS.items():
                x = make(n / SR).astype(np.float32)
                got = run(x if model == "yamnet" else x[None])[:outputs]
                for have, want in zip(got, kept[model][name], strict=True):
                    want = np.frombuffer(base64.b64decode(want), "<f4").reshape(have.shape)
                    off = float(np.abs(have - want).max())
                    self.assertLess(off, 5e-5 * max(1.0, float(np.abs(want).max())), (model, name))

    def test_a_file_that_is_not_a_model_is_refused(self):
        said = []
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".onnx", delete=False) as f:
            f.write(b"not a model at all")
        self.addCleanup(os.unlink, f.name)
        models = sound.Models(log=lambda *a, **k: said.append(a[0]))
        self.assertIsNone(models._get(f.name))
        self.assertIsNone(models._get(f.name + ".gone"))
        self.assertEqual(len(said), 2)
        self.assertIsNone(models._get(f.name))                       # not read again, nor said again
        self.assertEqual(len(said), 2)


class Rates(unittest.TestCase):
    def test_every_rate_is_16000_samples_a_second_whatever_the_frames(self):
        """Not pitched: 44.1 kHz was 14700 a second in the page until 2026-12-08."""
        for rate in (16000, 22050, 44100, 48000, 96000):
            x, down, out, at, k = voice(5, rate), sound.Down(rate), [], 0, 0
            while at < len(x):
                n = (2048, 1, 777, 4096)[k % 4]
                out.append(down(x[at:at + n]))
                at, k = at + n, k + 1
            out = np.concatenate(out)
            self.assertEqual(len(out), 5 * SR, rate)
            whole = sound.Down(rate)(x)
            self.assertLess(float(np.abs(out - whole).max()), 1e-12)
            peak = int(np.argmax(np.abs(np.fft.rfft(out)))) / 5
            self.assertAlmostEqual(peak, 150, delta=5)

    def test_a_low_rate_is_left_as_it_is(self):
        x = voice(1, 8000)
        self.assertEqual(len(sound.Down(8000)(x)), 8000)

    def test_windows_by_how_much_was_heard(self):
        w, got, n = sound.Windows(100, 40), [], np.arange(1000.0)
        for a in range(0, 1000, 7):
            got += w.feed(n[a:a + 7])
        self.assertEqual([end for end, _ in got], list(range(100, 1001, 40)))
        for end, window in got:
            self.assertEqual((len(window), window[0], window[-1]), (100, end - 100, end - 1))
        w = sound.Windows(100, 250)                                  # further apart than they are long
        self.assertEqual([(e, v[0]) for e, v in w.feed(n)], [(100, 0), (350, 250), (600, 500), (850, 750)])


class PrayingRoom(unittest.TestCase):
    def hear(self, *sounds, p=None):
        p = p or sound.Prayer()
        return [r for x in sounds for r in p.feed(x)]

    def test_one_voice_dips_between_its_syllables_and_has_a_clean_pitch(self):
        r = self.hear(voice(6))[-1]
        self.assertGreater(r["depth"], 0.8)
        self.assertGreater(r["harm"], 0.6)

    def test_a_praying_room_does_neither(self):
        r = self.hear(room(6))[-1]
        self.assertLess(r["depth"], 0.5)
        self.assertLess(r["harm"], 0.5)

    def test_a_reading_a_second_once_two_seconds_are_in(self):
        self.assertEqual(len(self.hear(voice(6))), 5)                # at 2, 3, 4, 5 and 6 s
        p = sound.Prayer()
        self.assertEqual([len(p.feed(v)) for v in np.split(voice(6), 60)].count(1), 5)

    def test_frames_make_no_difference(self):
        x, p = voice(6), sound.Prayer()
        whole, parts = self.hear(x), []
        for a in range(0, len(x), 683):
            parts += p.feed(x[a:a + 683])
        self.assertEqual(whole, parts)

    def test_silence_is_not_judged_but_its_level_is_said(self):
        r = self.hear(np.zeros(3 * SR))[-1]
        self.assertEqual((r["depth"], r["harm"], r["db"] < -100), (None, None, True))

    def test_how_loud_it_is_does_not_matter(self):
        """2026-12-27: a congregation praying 36 dB under the song before it was taken for silence."""
        p = sound.Prayer()
        self.hear(chord(12, amp=0.3), p=p)
        loud = self.hear(room(6, 0.3))[-1]
        for amp, under in ((0.003, 40), (0.0001, 69.5)):             # the second on a feed 30 dB too low
            quiet = self.hear(room(6, amp), p=p)[-1]
            self.assertAlmostEqual(loud["db"] - quiet["db"], under, delta=0.5)
            for k in ("depth", "harm"):
                self.assertAlmostEqual(quiet[k], loud[k], delta=0.01)


class StandIn:
    """The two models, answering what a test says."""

    def __init__(self, music=0.02, speech=0.9, drums=0.0):
        self.music, self.speech, self.drums, self.yam, self.prints, self.none = music, speech, drums, 0, [], False

    def yamnet(self):
        def run(x):
            self.yam += 1
            scores, emb = np.zeros((1, 521), np.float32), np.zeros((2, 1024), np.float32)
            scores[0, [132, 0, 167]] = self.music, self.speech, self.drums
            emb[0, ::3], emb[1, ::3], emb[1, 5] = 2, 4, 6             # their mean: 3 at every third, and at 5
            return [scores, emb, None]
        return None if self.none else run

    def campp(self):
        def run(x):
            self.prints.append(x)
            v = np.resize(np.float32([1, -1]), 512) / np.sqrt(np.float32(512))
            return [v[None]]
        return None if self.none else run

    def print_of(self, take):
        return sound.Models.print_of(self, take)


class Voices(unittest.TestCase):
    """Is there anybody in a window that measures like a praying room? YAMNet says so, of a quiet one only
    once it is turned up."""

    def setUp(self):
        self.asked = []

    def net(self, x):
        """Hears speech in what is as loud as a speaker."""
        self.asked.append(20 * np.log10(np.sqrt(np.mean(x ** 2))))
        scores = np.zeros((1, 521), np.float32)
        scores[0, 0] = 0.9 if self.asked[-1] > -30 else 0.0
        return [scores, np.zeros((1, 1024), np.float32), None]

    def voices(self, x, *runs):
        return round(sound.voices(self.net, [{"speech": s, "music": m} for s, m in runs], x[-sound.YAM_WIN:]), 2)

    def test_its_newest_runs_are_enough_when_they_hear_speech(self):
        self.assertEqual((self.voices(room(1), (0.2, 0.0), (0.8, 0.0)), self.asked), (0.8, []))

    def test_a_quiet_room_is_turned_up_and_asked_again(self):
        for amp in (0.1, 0.005, 0.0005):
            self.assertEqual(self.voices(room(1, amp), (0.0, 0.0), (0.05, 0.0)), 0.9, amp)
        for db in self.asked:
            self.assertAlmostEqual(db, -25, delta=0.2)               # each as loud as a speaker, whatever it was

    def test_not_under_music_nor_in_digital_silence(self):
        self.assertEqual(self.voices(room(1, 0.005), (0.1, 0.9), (0.05, 0.3)), 0.1)
        self.assertEqual(self.voices(np.zeros(SR), (0.0, 0.0)), 0.0)
        self.assertEqual(self.asked, [])

    def test_a_click_in_the_silence_is_cut_to_full_scale(self):
        x = np.full(sound.YAM_WIN, 0.0002)
        x[5000] = 0.2
        seen = []
        sound.voices(lambda y: seen.append((y.dtype, float(np.abs(y).max()))) or self.net(y), [], x)
        self.assertEqual(seen, [(np.float32, 1.0)])


class Listening(unittest.TestCase):
    """The page's audio through the detectors, its frames as they come; no threads."""

    def setUp(self):
        self.models, self.got, self.wanted, self.said, self.sad = StandIn(), [], False, [], 0
        self.l = sound.Listener(lambda *a: self.got.append(a), lambda: self.wanted, None, self.models,
                                log=lambda *a, **k: self.said.append(a[0]))

    def settle(self):
        while self.l._q.qsize():
            self.l.step()
            while self.l._voices.qsize():
                self.l.voice_step()

    def hear(self, n, x, frame=2048):
        data = pcm(x)
        for a in range(0, len(data), frame * 2):
            self.l.feed(n, data[a:a + frame * 2])
            self.settle()

    def named(self, name):
        return [d for _, what, d in self.got if what == name]

    def test_music_every_half_second_once_a_second_is_in(self):
        n = self.l.open("A", "s", 48000, 0)
        self.models.drums = 0.4
        self.hear(n, voice(2.49, 48000))
        self.assertEqual(len(self.named("music")), 4)                # at 0.975, 1.475, 1.975 and 2.475 s
        r = self.named("music")[-1]
        self.assertEqual([round(r[k], 2) for k in ("music", "speech", "drums", "top")], [0.02, 0.9, 0.4, 3])
        packed = base64.b64decode(r["emb"])
        self.assertEqual((len(packed), list(packed[:7])), (1024, [255, 0, 0, 255, 0, 255, 255]))
        self.assertEqual(round(float(talk.unpack(r["emb"], r["top"])[0]), 2), 3)    # as aron/talk.py reads it
        self.assertEqual({c for c, _, _ in self.got}, {"A"})

    def test_a_prayer_reading_says_whether_there_are_voices(self):
        n = self.l.open("A", "s", 48000, 0)
        self.hear(n, voice(4, 48000))
        self.assertEqual([round(r["voices"], 2) for r in self.named("prayer")], [0.9] * 3)
        self.assertEqual(self.models.yam, len(self.named("music")))  # the music detector's own runs said so
        self.models.speech = 0.1
        self.hear(n, voice(4, 48000))
        self.assertGreater(self.models.yam, len(self.named("music")))        # asked again
        self.assertEqual(round(self.named("prayer")[-1]["voices"], 2), 0.1)
        self.models.none = True
        self.hear(n, voice(1, 48000))
        self.assertIsNone(self.named("prayer")[-1]["voices"])        # nobody can say

    def test_a_run_from_before_a_gap_says_nothing_of_now(self):
        n = self.l.open("A", "s", 16000, 0)
        self.hear(n, voice(3))
        self.assertEqual(self.l._take.runs[-1][1]["speech"], np.float32(0.9))
        self.l._take.runs = [(end - 2 * SR, r) for end, r in self.l._take.runs]      # its music runs were skipped since
        self.models.speech = 0.2
        self.assertAlmostEqual(self.l._voices_in(self.l._take), 0.2, places=5)

    def test_a_voiceprint_every_four_seconds_of_speech_when_somebody_is_known(self):
        n = self.l.open("A", "s", 44100, 0)
        self.hear(n, voice(8.05, 44100))
        self.assertEqual((self.named("voiceprint"), self.models.prints), ([], []))    # no table: not even run
        self.wanted = True
        self.hear(n, voice(8.05, 44100))
        r = self.named("voiceprint")
        self.assertEqual((len(r), self.models.prints[0].shape), (2, (1, 64000)))
        self.assertAlmostEqual(float(speaker.decode(r[0]["p"])[0]), 1 / np.sqrt(512), places=3)
        self.assertEqual((r[0]["speech"], r[0]["music"], r[0]["db"] > -50), (0.9, 0.02, True))

    def test_no_voiceprint_over_music_or_a_quiet_room(self):
        self.wanted, n = True, self.l.open("A", "s", 16000, 0)
        self.models.music, self.models.speech = 0.9, 0.05
        self.hear(n, voice(8.05))
        self.models.music, self.models.speech = 0.02, 0.9
        self.hear(self.l.open("A", "t", 16000, 0), voice(8.05, amp=0.001))
        self.assertEqual((self.named("voiceprint"), self.models.prints), ([], []))

    def test_the_pages_gain_is_taken_out_again(self):
        """Its control changes what Soniox hears, not what the Gates judge."""
        n = self.l.open("A", "s", 16000, 0)
        self.hear(n, voice(3))
        want = self.named("prayer")[-1]
        self.l.gain(n, 12)
        self.hear(n, voice(3) * 10 ** (12 / 20))
        got = self.named("prayer")[-1]
        for k in want:
            self.assertAlmostEqual(got[k], want[k], delta=0.01)
        m = self.l.open("B", "s", 16000, -6)                         # and one said as the socket opens
        self.hear(m, voice(3) * 10 ** (-6 / 20))
        self.assertAlmostEqual(self.named("prayer")[-1]["db"], want["db"], delta=0.02)
        for bad in (None, "6", True, float("nan"), 900):
            m = self.l.open("C", "s", 16000, bad)
            self.hear(m, voice(3))
            self.assertAlmostEqual(self.named("prayer")[-1]["db"], want["db"], delta=0.02)
        self.assertEqual(self.said, [])

    def test_a_dropped_socket_goes_on_where_it_was(self):
        n = self.l.open("A", "s", 16000, 0)
        self.hear(n, voice(1.5))
        self.assertEqual(self.named("prayer"), [])
        n = self.l.open("A", "s", 16000, 0)
        self.hear(n, voice(0.6))
        self.assertEqual(len(self.named("prayer")), 1)               # 2.1 s in all

    def test_so_does_one_dropped_in_a_pages_first_service(self):
        n = self.l.open("A", None, 16000, 0)                         # it has no session until the server names it
        self.hear(n, voice(1.5))
        for _ in range(2):
            n = self.l.open("A", "s", 16000, 0)
            self.hear(n, voice(0.6))
        self.assertEqual(len(self.named("prayer")), 1)               # 2.7 s in all
        self.hear(self.l.open("A", None, 16000, 0), voice(1.5))      # another service, begun without a Stop
        self.assertEqual(len(self.named("prayer")), 1)

    def test_after_stop_or_with_another_page_it_begins_again(self):
        for stop, client, session in ((True, "A", "s"), (False, "B", "s"), (False, "B", "t")):
            n = self.l.open("A", "s", 16000, 0)
            self.hear(n, voice(1.9))
            if stop:
                self.l.stop(n)
            n = self.l.open(client, session, 16000, 0)
            self.hear(n, voice(1.5))
            self.assertEqual(self.named("prayer"), [])
            self.l.stop(n)
            self.settle()

    def test_the_newest_page_is_heard(self):
        old = self.l.open("A", "s", 16000, 0)
        new = self.l.open("B", "t", 16000, 0)
        self.hear(old, voice(3))
        self.l.stop(old)
        self.assertEqual(self.got, [])
        self.hear(new, voice(2.1))
        self.assertEqual({c for c, _, _ in self.got}, {"B"})

    def test_far_behind_it_lets_music_go_and_nothing_else(self):
        n = self.l.open("A", "s", 16000, 0)
        data = pcm(voice(20))
        for a in range(0, len(data), 4096):
            self.l.feed(n, data[a:a + 4096])
        self.settle()
        self.assertEqual(len(self.named("prayer")), 19)
        self.assertEqual(len(self.named("music")), 18)               # of 39: those in the last 9 s of 20
        self.assertEqual([r["voices"] is None for r in self.named("prayer")], [True] * 10 + [False] * 9)     # nor is it asked of voices

    def test_one_detectors_fault_is_not_anothers_and_is_said_once(self):
        self.models.yamnet = lambda: (lambda x: 1 / 0)
        n = self.l.open("A", "s", 16000, 0)
        self.hear(n, voice(5))
        self.assertEqual((len(self.named("prayer")), self.named("music")), (4, []))
        self.assertEqual(len(self.said), 1)
        self.assertIn("ZeroDivisionError", self.said[0])

    def test_what_it_shows_the_page(self):
        self.assertEqual(self.l.state, {"music": "loading", "heard": {}, "ms": None})
        n = self.l.open("A", "s", 16000, 0)
        self.hear(n, voice(2.1))
        heard = self.l.state["heard"]
        self.assertEqual((set(heard["music"]), set(heard["prayer"])), ({"music", "speech", "drums"}, {"depth", "harm", "db", "voices"}))
        self.assertLess(len(json.dumps(self.l.state)), 200)          # it goes to every page each second
        self.hear(n, np.zeros(3 * SR))
        self.assertIsNone(self.l.state["heard"]["prayer"]["depth"])
        self.l.stop(n)
        self.settle()
        self.assertEqual(self.l.state["heard"], {})

    def test_a_take_makes_a_print_and_one_with_the_band_under_it_does_not(self):
        got = self.models.print_of(wav(voice(30, 48000), 48000, 2))
        self.assertEqual((got["speech_s"], got["of_s"], len(got["print"]), len(self.models.prints)), (30, 30, 512, 14))
        self.assertAlmostEqual(sum(v * v for v in got["print"]), 1, places=2)
        self.assertEqual(self.models.print_of(wav(voice(11, 48000)))["print"], None)       # too short
        self.models.music, self.models.speech = 0.9, 0.1
        got = self.models.print_of(wav(voice(30, 48000)))
        self.assertEqual((got["print"], got["speech_s"]), (None, 0))
        for bad in (b"", b"RIFF", b"\0" * 5000):
            with self.assertRaisesRegex(ValueError, "not a WAV"):
                self.models.print_of(bad)
        self.models.none = True
        with self.assertRaisesRegex(ValueError, "did not load"):
            self.models.print_of(wav(voice(1)))


class Threads(unittest.TestCase):
    """The real models, on the listener's own threads."""

    def test_from_a_pages_audio_to_its_readings(self):
        import queue
        import threading
        got = queue.Queue()
        ours, before = lambda: {t for t in threading.enumerate() if t.name in ("sound", "voiceprint")}, set()
        l, before = sound.Listener(lambda *a: got.put(a), log=self.fail), ours()
        l.start()
        l.start()                                                    # again, as a page's audio comes
        self.assertEqual(sorted(t.name for t in ours() - before), ["sound", "voiceprint"])
        n, seen = l.open("A", "s", 48000, 0), {}
        data = pcm(chord(2.2, 48000))
        for a in range(0, len(data), 4096):
            l.feed(n, data[a:a + 4096])
        while len(seen) < 2:
            client, name, reading = got.get(timeout=20)
            seen[name] = reading
        self.assertEqual((set(seen), l.state["music"]), ({"music", "prayer"}, "ready"))
        self.assertGreater(seen["music"]["music"], 0.3)              # held notes are music
        self.assertLess(seen["music"]["speech"], 0.1)

    def test_no_model_and_the_light_says_so(self):
        import threading
        told, models = threading.Event(), StandIn()
        models.none = True
        l = sound.Listener(lambda *a: None, trouble=told.set, models=models, log=lambda *a, **k: None)
        l.start()
        self.assertTrue(told.wait(5))
        self.assertEqual(l.state["music"], "error")


class Readings(unittest.TestCase):
    """What was measured reaches the engine as the page's that was heard."""

    def test_a_reading_is_the_pages_sensor(self):
        kept, got = [], []
        clock = FakeClock()
        e = eng.Engine(clock, lambda s: hub.Hub(clock, s, "9"), journal=lambda kind, data: kept.append((kind, data)),
                       log=lambda *a, **k: None)
        e.sensor("music", lambda data, t: got.append((data, t, e.by)))
        e.post("reading", client="A", name="music", data={"music": 0.9, "speech": 0.1})
        while e.step():
            pass
        self.assertEqual(got, [({"music": 0.9, "speech": 0.1}, None, "A")])
        self.assertIn(("sensor", {"client": "A", "name": "music", "t": None, "data": {"music": 0.9, "speech": 0.1}}), kept)
        self.assertIsNone(e.by)


@need_flask
class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = load_server(SONIOX_API_KEY="k")
        cls.c = cls.server.app.test_client()

    def test_a_take_is_measured_and_nothing_kept(self):
        r = self.c.post("/voiceprints/measure", data=wav(voice(5, 48000)), content_type="audio/wav")
        self.assertEqual((r.status_code, r.get_json()["print"], r.get_json()["of_s"]), (200, None, 5))
        self.assertEqual(self.c.get("/voiceprints").get_json()["speakers"], [])
        r = self.c.post("/voiceprints/measure", data=b"nothing", content_type="audio/wav")
        self.assertEqual((r.status_code, r.get_json()), (400, {"error": "not a WAV"}))

    def test_the_audio_socket_feeds_the_detectors(self):
        import threading

        from websockets.sync.client import connect
        from werkzeug.serving import make_server
        calls, stopped = [], threading.Event()

        class Heard:
            def start(self):
                calls.append(("start",))

            def open(self, *a):
                calls.append(("open", *a))
                return 7

            def gain(self, *a):
                calls.append(("gain", *a))

            def feed(self, n, data):
                calls.append(("feed", n, len(data)))

            def stop(self, n):
                calls.append(("stop", n))
                stopped.set()
        httpd = make_server("127.0.0.1", 0, self.server.app, threaded=True)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.shutdown)
        was, self.server.SOUND = self.server.SOUND, Heard()
        self.addCleanup(setattr, self.server, "SOUND", was)
        with connect(f"ws://127.0.0.1:{httpd.server_port}/stt-stream") as page:
            page.send(json.dumps({"client": "A", "session": "2026-12-24-1", "sample_rate": 48000, "gain": 3}))
            self.assertEqual(json.loads(page.recv(timeout=5)), {"engine": True})
            page.send(b"\0" * 4096)
            page.send(json.dumps({"type": "gain", "db": 6}))
            page.send(b"\0" * 4096)
            page.send(json.dumps({"type": "stop", "why": "stop"}))
            self.assertTrue(stopped.wait(5))
        self.assertEqual(calls, [("start",), ("open", "A", "2026-12-24-1", 48000, 3), ("feed", 7, 4096),
                                 ("gain", 7, 6), ("feed", 7, 4096), ("stop", 7)])


if __name__ == "__main__":
    unittest.main()
