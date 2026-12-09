"""Who is speaking, by voiceprint, and the voice matched to him (aron/speaker.py; Settings › Voice ›
Voiceprint match). The rule's numbers come from a replay of six services
(validation/results/2026-12-08-voiceprint-match): his own speech found 97%, nobody else ever in his
voice. Here: readings made to score what the replay saw, through the real engine."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aron import engine as eng, hub, speaker                         # noqa: E402
from aron.clock import FakeClock                                     # noqa: E402
from support import load_server, need_flask                          # noqa: E402

AMOS, AMOS2, SILAS = "amosVoice00000000001", "amosVoice00000000002", "silasVoice0000000001"
rng = np.random.default_rng(7)
_basis = np.linalg.qr(rng.standard_normal((speaker.DIM, 12)))[0].T     # orthonormal directions


def person(i):
    return _basis[i].astype(np.float32)


def near(p, c, noise=10):
    """A unit vector scoring `c` against p (its noise along another of the basis directions)."""
    v = c * p + np.sqrt(1 - c * c) * _basis[noise]
    return (v / np.linalg.norm(v)).astype(np.float32)


class Prints(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "voiceprints.json")
        self.said = []

    def tearDown(self):
        self.dir.cleanup()

    def table(self):
        return speaker.Prints(self.path, log=lambda *a, **k: self.said.append(a[0]))

    def test_a_speaker_is_kept_under_his_name_and_read_back_next_service(self):
        t = self.table()
        sid = t.add("Pastor Amos", person(0).tolist(), "capture", 28.0, voices={"elevenlabs": AMOS})["id"]
        got = self.table().rows()                                    # from the file: the next service
        self.assertEqual([(r["id"], r["name"], r["voices"], r["from"], r["speech_s"]) for r in got],
                         [(sid, "Pastor Amos", {"elevenlabs": AMOS, "soniox": None}, "capture", 28.0)])
        self.assertGreater(float(got[0]["print"] @ person(0)), 0.9999)
        with open(self.path, encoding="utf-8") as f:
            saved = json.load(f)
        self.assertEqual((saved["model"], len(saved["speakers"][0]["print"])), (speaker.MODEL, speaker.DIM))
        self.assertNotIn("print", self.table().listing()[0])         # the page is not sent the prints

    def test_a_learned_speaker_has_no_voice_until_one_is_chosen(self):
        t = self.table()
        sid = t.add("Brother Silas", person(1).tolist(), "learn", 20.0)["id"]
        self.assertEqual(t.rows()[0]["voices"], {"elevenlabs": None, "soniox": None})
        t.update(sid, voices={"soniox": "Adrian"})
        t.update(sid, voices={"elevenlabs": SILAS})
        t.update(sid, voices={"soniox": None})
        self.assertEqual(self.table().rows()[0]["voices"], {"elevenlabs": SILAS, "soniox": None})

    def test_renamed_and_forgotten(self):
        t = self.table()
        sid = t.add("Adam Stone", person(0).tolist())["id"]
        t.update(sid, name="  Guest   preacher ")
        self.assertEqual(self.table().rows()[0]["name"], "Guest preacher")
        with self.assertRaises(ValueError):
            t.update(sid, name="   ")
        with self.assertRaises(KeyError):
            t.update("nobody", name="X")
        self.assertTrue(t.remove(sid))
        self.assertFalse(t.remove(sid))
        self.assertEqual(self.table().rows(), [])

    def test_unnamed_he_is_named_by_when_he_was_made_never_after_a_voice(self):
        t = self.table()
        row = t.add(None, person(0).tolist(), "capture", 28.0, voices={"elevenlabs": AMOS}, added="2026-12-08T18:42:11")
        self.assertEqual(row["name"], "2026-12-08 18:42")
        self.assertRegex(t.add(None, person(1).tolist())["name"], r"^\d{4}-\d\d-\d\d \d\d:\d\d$")

    def test_two_learns_are_two_speakers(self):
        t = self.table()
        t.add("Amos", person(0).tolist())
        t.add("Amos", person(0).tolist())
        self.assertEqual(len(t.rows()), 2)

    def test_a_deleted_voice_leaves_the_speaker_without_it(self):
        t = self.table()
        t.add("Amos", person(0).tolist(), voices={"elevenlabs": AMOS, "soniox": "amos-sx"})
        self.assertEqual(t.unmap("elevenlabs", AMOS), 1)
        self.assertEqual(t.unmap("elevenlabs", AMOS), 0)
        self.assertEqual(self.table().rows()[0]["voices"], {"elevenlabs": None, "soniox": "amos-sx"})

    def test_what_is_not_a_speaker_is_refused(self):
        t = self.table()
        for bad in ([0.1] * 100, ["x"] * speaker.DIM, [0.0] * speaker.DIM, [float("nan")] * speaker.DIM, None):
            with self.assertRaises(ValueError):
                t.add("Amos", bad)
        for name in ("", "  ", 3):
            with self.assertRaises(ValueError):
                t.add(name, person(0).tolist())
        for voices in ({"azure": AMOS}, {"elevenlabs": 3}, {"elevenlabs": "a\nb"}, {"elevenlabs": "x" * 200}, "x"):
            with self.assertRaises(ValueError):
                t.add("Amos", person(0).tolist(), voices=voices)
        self.assertEqual(t.rows(), [])

    def write(self, d):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(d, f)

    def test_a_table_of_another_model_is_not_used(self):
        self.write({"model": "ecapa", "speakers": [{"id": "a", "name": "Amos", "print": [0.1] * 192}]})
        self.assertEqual(self.table().rows(), [])
        self.assertIn("another model", self.said[-1])

    def test_a_bad_row_is_left_out_and_said(self):
        self.write({"model": speaker.MODEL, "speakers": [
            {"id": "a1", "name": "Amos", "print": person(0).tolist(), "voices": {"elevenlabs": AMOS}},
            {"id": "b2", "name": "Silas", "print": [1, 2]}]})
        self.assertEqual([r["name"] for r in self.table().rows()], ["Amos"])
        self.assertIn("left out", self.said[-1])

    def test_last_weeks_table_becomes_speakers_named_by_their_dates(self):
        """voiceprints.json as 3.0's Voiceprint match wrote it: one print for each voice."""
        self.write({"model": speaker.MODEL, "voices": [
            {"provider": "elevenlabs", "voice_id": AMOS, "name": "Pastor Amos Hill - 11-1-2026 · 01 Nov 11:16",
             "print": person(0).tolist(), "added": "2026-11-01T11:16:46", "from": "capture", "speech_s": 28.0},
            {"provider": "soniox", "voice_id": "Adam", "name": "Adam", "print": person(1).tolist(), "from": "learn"}]})
        got = self.table().rows()
        self.assertEqual([(r["name"], r["voices"], r["from"]) for r in got],
                         [("2026-11-01 11:16", {"elevenlabs": AMOS, "soniox": None}, "capture"),
                          ("Unnamed", {"elevenlabs": None, "soniox": "Adam"}, "learn")])
        self.assertIn("now speakers", self.said[-1])
        with open(self.path, encoding="utf-8") as f:
            saved = json.load(f)                                     # written back as speakers, ids kept
        self.assertEqual([r["id"] for r in saved["speakers"]], [r["id"] for r in got])
        self.assertEqual([r["id"] for r in self.table().rows()], [r["id"] for r in got])


class Readings(unittest.TestCase):
    def test_a_print_travels_as_int8_and_comes_back_within_a_thousandth(self):
        p = near(person(0), 0.7)
        q = speaker.decode(speaker.encode(p))
        self.assertGreater(float(q @ p), 0.999)

    def test_what_is_not_a_reading_is_nothing(self):
        for bad in (None, 3, "", "!!!", "AAAA", "A" * 5000):
            self.assertIsNone(speaker.decode(bad))



class Match(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.clock = FakeClock()
        self.e = eng.Engine(self.clock, lambda s: hub.Hub(self.clock, s), log=lambda *a, **k: None)
        self.prints = speaker.Prints(os.path.join(self.dir.name, "voiceprints.json"), log=lambda *a, **k: None)
        self.told = []
        self.s = speaker.Speaker(self.e, self.prints, self.told.append, log=lambda *a, **k: None)
        self.page = hub.Client("operator")
        self.e.post("hello", client=self.page, hello={"protocol": 1, "client": "A", "topics": ["status"], "since": None,
                                                     "view": False})
        self.drain()
        self.t = 10_000.0

    def drain(self):
        while self.e.step():
            pass

    def add(self, provider, vid, name, vec, added):
        row = self.prints.add(name, vec.tolist(), "capture", 30.0, voices={provider: vid}, added=added)
        self.drain()
        return row["id"]

    def hear(self, vec, n=1, every=4000, **over):
        """n readings of the room: each 4 s of speech scoring as `vec` does."""
        for _ in range(n):
            self.t += every
            data = {"p": speaker.encode(vec), "speech": 0.9, "music": 0.02, "db": -30.0, **over}
            self.e.post("sensor", client=self.page, name="voiceprint", t=self.t, data=data)
            self.drain()

    def amos_and_silas(self):
        self.amos = self.add("elevenlabs", AMOS, "Pastor Amos Hill", person(0), "2026-11-01T11:16:46")
        self.add("elevenlabs", SILAS, "Pastor Silas Reed", person(1), "2026-10-20T20:42:11")

    def test_his_voice_takes_over_once_12_s_of_him_score_over_the_bar_twice(self):
        self.amos_and_silas()
        self.hear(near(person(0), 0.78), 2)
        self.assertIsNone(self.s.state()["who"])               # 8 s: not yet the 12 s the rule wants
        self.hear(near(person(0), 0.78))
        st = self.s.state()
        self.assertEqual((st["who"], st["id"], st["voices"]), ("Pastor Amos Hill", self.amos, {"elevenlabs": AMOS, "soniox": None}))
        self.assertEqual(self.s.voice("elevenlabs")["voice_id"], AMOS)
        self.assertEqual(self.told[-1]["who"], "Pastor Amos Hill")

    def test_someone_nearer_his_print_than_the_bar_is_never_him(self):
        """2026-10-20: Silas, with his own capture held back, came out 0.45-0.50 against Amos's."""
        self.add("elevenlabs", AMOS, "Amos", person(0), "2026-11-01")
        self.hear(near(person(0), 0.55), 40)
        self.assertIsNone(self.s.state()["who"])
        self.assertIsNone(self.s.voice("elevenlabs"))

    def test_two_people_both_over_the_bar_but_too_close_is_nobody(self):
        self.amos_and_silas()
        both = person(0) * 0.71 + person(1) * 0.70
        self.hear(both / np.linalg.norm(both), 10)
        self.assertIsNone(self.s.state()["who"])

    def test_the_next_speakers_first_words_go_in_the_voice_picked(self):
        self.amos_and_silas()
        self.hear(near(person(0), 0.8), 4)
        self.assertIsNotNone(self.s.voice("elevenlabs"))
        self.hear(near(person(5), 0.9))                         # someone else's first 4 s
        self.assertIsNone(self.s.voice("elevenlabs"))           # the line he says is not in Amos's voice
        self.hear(near(person(5), 0.9))
        self.assertIsNone(self.s.state()["who"])                # and Amos hands back

    def test_a_song_or_a_silence_and_he_is_recognised_afresh(self):
        self.amos_and_silas()
        self.hear(near(person(0), 0.8), 4)
        self.assertIsNotNone(self.s.state()["who"])
        self.hear(near(person(0), 0.8), every=speaker.GAP_S * 1000 + 4000)
        self.assertIsNone(self.s.state()["who"])

    def test_after_a_song_or_stop_nobody_is_speaking(self):
        self.amos_and_silas()
        self.hear(near(person(0), 0.8), 4)
        self.clock.advance(speaker.GAP_S - 1)
        self.drain()
        self.assertIsNotNone(self.s.state()["who"])
        self.clock.advance(2)
        self.drain()
        self.assertIsNone(self.s.state()["who"])                # the page's name goes
        self.assertIsNone(self.told[-1]["who"])

    def test_music_and_quiet_readings_do_not_count(self):
        self.amos_and_silas()
        self.hear(near(person(0), 0.8), 6, music=0.8)
        self.hear(near(person(0), 0.8), 6, speech=0.2)
        self.hear(near(person(0), 0.8), 6, db=-60.0)
        self.assertEqual(self.s.readings, 0)
        self.assertIsNone(self.s.state()["who"])

    def test_his_captures_are_one_person_and_his_newest_speaks(self):
        self.amos_and_silas()
        self.add("elevenlabs", AMOS2, "Pastor Amos", near(person(0), 0.85, 11), "2026-11-29T11:03:29")
        self.hear(near(person(0), 0.8), 4)
        self.assertEqual(self.s.voice("elevenlabs")["voice_id"], AMOS2)
        self.assertEqual((self.s.state()["who"], self.s.state()["voices"]["elevenlabs"]), ("Pastor Amos", AMOS2))

    def test_his_newest_row_without_a_voice_falls_back_to_his_older_voice(self):
        self.amos_and_silas()
        self.prints.add("Pastor Amos", near(person(0), 0.85, 11).tolist(), "learn", 20.0, added="2026-12-08T10:00:00")
        self.drain()
        self.hear(near(person(0), 0.8), 4)
        self.assertEqual((self.s.state()["who"], self.s.voice("elevenlabs")["voice_id"]), ("Pastor Amos", AMOS))

    def test_named_but_no_voice_chosen_the_voice_picked_speaks(self):
        sid = self.prints.add("Guest", person(3).tolist(), "learn", 20.0)["id"]
        self.drain()
        self.hear(near(person(3), 0.8), 4)
        self.assertEqual(self.s.state()["who"], "Guest")             # named at the top of the page
        self.assertIsNone(self.s.voice("elevenlabs"))
        self.prints.update(sid, voices={"elevenlabs": SILAS}, name="Brother Paul")   # chosen in the table, while he speaks
        self.drain()
        self.assertEqual(self.s.voice("elevenlabs")["voice_id"], SILAS)
        self.assertEqual((self.told[-1]["who"], self.told[-1]["voices"]["elevenlabs"]), ("Brother Paul", SILAS))

    def test_a_voice_of_the_other_service_is_not_spoken(self):
        self.add("soniox", "amos-sx", "Amos", person(0), "2026-11-01")
        self.hear(near(person(0), 0.8), 4)
        self.assertIsNotNone(self.s.state()["who"])             # known all the same
        self.assertIsNone(self.s.voice("elevenlabs"))
        self.assertEqual(self.s.voice("soniox")["voice_id"], "amos-sx")

    def test_a_print_forgotten_while_he_speaks_hands_back(self):
        self.amos_and_silas()
        self.hear(near(person(0), 0.8), 4)
        self.prints.remove(self.amos)
        self.drain()
        self.assertIsNone(self.s.state()["who"])
        self.assertEqual(self.told[-1]["prints"], 1)

    def test_with_no_prints_nothing_is_heard(self):
        self.hear(near(person(0), 0.8), 6)
        self.assertEqual(self.s.state(), {"who": None, "id": None, "voices": None, "score": None, "prints": 0})
        self.assertIsNone(self.s.voice("elevenlabs"))

    def test_a_reading_that_is_not_one_is_dropped(self):
        self.amos_and_silas()
        self.e.post("sensor", client=self.page, name="voiceprint", t=self.t, data={"p": "nope", "speech": 0.9})
        self.drain()
        self.assertEqual(self.s.readings, 0)


class TheVoice(unittest.TestCase):
    """aron/tts.py: a live line asks Voiceprint match; a Replay or a Test never does."""

    def setUp(self):
        from aron import tts
        self.tts = tts
        self.voice = {"voice_id": AMOS, "name": "Pastor Amos Hill", "score": 0.8}
        p = mock.patch.object(tts, "SPEAKER", mock.Mock(voice=lambda provider: self.voice))
        p.start()
        self.addCleanup(p.stop)

    def opts(self, **data):
        return self.tts._matched({"tts_provider": "elevenlabs", **data},
                                  {"provider": "elevenlabs", "el_voice": "picked", "sx_voice": None})

    def test_on_his_line_is_in_his_voice(self):
        opts, got = self.opts(voiceprint_match=True)
        self.assertEqual((opts["el_voice"], got["name"]), (AMOS, "Pastor Amos Hill"))

    def test_off_or_nobody_known_the_voice_picked(self):
        self.assertEqual(self.opts(voiceprint_match=False), ({"provider": "elevenlabs", "el_voice": "picked", "sx_voice": None}, None))
        self.voice = None
        self.assertEqual(self.opts(voiceprint_match=True)[1], None)

    def test_his_voice_gone_from_the_account_the_voice_picked(self):
        with mock.patch.object(self.tts.VOICE_PICK, "pick", return_value=("other", "last")):
            self.assertEqual(self.opts(voiceprint_match=True)[1], None)


@need_flask
class Routes(unittest.TestCase):
    def setUp(self):
        self.server = load_server()
        self.c = self.server.app.test_client()
        prints = self.server.parts.channel.PRINTS
        for r in prints.rows():
            prints.remove(r["id"])

    def test_a_speaker_is_kept_named_given_voices_and_forgotten(self):
        r = self.c.post("/voiceprints", json={"name": "Amos", "print": person(0).tolist(), "speech_s": 28, "from": "learn"})
        self.assertEqual(r.status_code, 200, r.get_json())
        sid = r.get_json()["id"]
        r = self.c.patch("/voiceprints", json={"id": sid, "name": "Pastor Amos", "voices": {"elevenlabs": AMOS}})
        self.assertEqual(r.status_code, 200, r.get_json())
        got = self.c.get("/voiceprints").get_json()
        self.assertEqual((got["model"], [(v["id"], v["name"], v["voices"], v["from"]) for v in got["speakers"]]),
                         (speaker.MODEL, [(sid, "Pastor Amos", {"elevenlabs": AMOS, "soniox": None}, "learn")]))
        self.assertEqual(self.c.patch("/voiceprints", json={"id": "nobody", "name": "X"}).status_code, 404)
        self.assertEqual(self.c.delete(f"/voiceprints?id={sid}").get_json()["speakers"], [])

    def test_what_is_not_a_speaker_is_refused(self):
        r = self.c.post("/voiceprints", json={"name": "Amos", "print": [1, 2, 3]})
        self.assertEqual(r.status_code, 400)
        r = self.c.post("/voiceprints", json={"name": "  ", "print": person(0).tolist()})
        self.assertEqual(r.status_code, 400)
        r = self.c.post("/voiceprints", json={"name": "Amos", "model": "ecapa", "print": person(0).tolist()})
        self.assertEqual(r.status_code, 400)

    def test_a_speaker_sent_without_a_name_is_named_by_the_date(self):
        r = self.c.post("/voiceprints", json={"print": person(0).tolist(), "from": "capture", "voices": {"soniox": "Adrian"}})
        self.assertEqual(r.status_code, 200, r.get_json())
        got = r.get_json()["speakers"][0]
        self.assertRegex(got["name"], r"^\d{4}-\d\d-\d\d \d\d:\d\d$")
        self.assertEqual(got["voices"], {"elevenlabs": None, "soniox": "Adrian"})

    def test_the_page_is_told_the_model(self):
        self.assertEqual(self.c.get("/caps").get_json()["voiceprint"], speaker.MODEL_FILE)


if __name__ == "__main__":
    unittest.main()
