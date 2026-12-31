"""The Mic on the server: aron/mic.py and ProPresenter's box with it, against the page's own
deciders, on the engine, and end to end through the real channel."""
import base64
import itertools
import json
import math
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aron import engine as eng, health, hub, mic, settings, talk, talk_weights   # noqa: E402
from aron.clock import FakeClock                                     # noqa: E402
from aron.js import js_round, to_fixed                               # noqa: E402
from mic_cases import BoxCases, HeldBackCases, PrayerCases           # noqa: E402
from mic_page import MiniRacer, PageMic, ServerBox, ServerMic        # noqa: E402

SCRIPTS = os.path.join(ROOT, "validation", "scripts")
need_js = unittest.skipUnless(MiniRacer, "needs mini-racer (pip install -r requirements-dev.txt)")
need_golden = unittest.skipUnless(os.path.isdir(SCRIPTS), "needs validation/")
CID = itertools.count()


class PrayerGateOnTheServer(PrayerCases, unittest.TestCase):
    make = ServerMic


class SpeakerHeldBackOnTheServer(HeldBackCases, unittest.TestCase):
    make = ServerMic


class FollowTheMicOnTheServer(BoxCases, unittest.TestCase):
    make = ServerBox

    def test_a_held_stretch_is_not_silence(self):
        self.listen()
        self.mute()
        self.b.set(now=100)
        self.unmute()
        self.seconds(109)
        self.assertEqual(self.calls(), ["show", "clear", "show"])
        self.seconds(111)
        self.assertEqual(self.calls(), ["show", "clear", "show", "clear"])

    def test_another_page_listening_is_another_start(self):
        """Whatever the box was, the new session asks for it once."""
        self.listen()
        self.b.f.mic({"page": "another", "mode": "speaking"})
        self.assertEqual(self.calls(), ["show", "show"])


class Arithmetic(unittest.TestCase):
    def test_as_javascript_does_it(self):
        """Each checked against node."""
        self.assertEqual([js_round(x) for x in (2.5, -2.5, 0.49999999999999994, 0.5, 1.4999, 99.5)], [3, -2, 0, 1, 1, 100])
        self.assertEqual([to_fixed(x, 2) for x in (0.125, 1.005, 0.995, -0.001, 2.675, 0.7, 0)],
                         ["0.13", "1.00", "0.99", "-0.00", "2.67", "0.70", "0.00"])


@need_golden
class Goldens(unittest.TestCase):
    """A whole recorded service's readings, and what v2 made of them (validation/golden/mic)."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, SCRIPTS)
        try:
            import mic_replay
        finally:
            sys.path.remove(SCRIPTS)
        cls.r = mic_replay

    def check(self, make):
        self.assertGreaterEqual(len(self.r.names()), 2)
        for name in self.r.names():
            for scenario, (steps, did) in self.r.golden(name).items():
                self.assertEqual(self.r.did_on(make(), steps), did, (name, scenario))

    def test_the_server(self):
        self.check(ServerMic)

    @need_js
    def test_the_page(self):
        self.check(PageMic)

    @need_js
    def test_invented_readings_and_a_busy_operator_step_by_step(self):
        for seed in range(4):
            bad, moves = self.r.differ(self.r.invented(seed, 2500), [None])
            self.assertEqual(bad, [], seed)
            self.assertGreater(moves, 5)


class Engine(unittest.TestCase):
    def setUp(self):
        self.said = []
        self.setup()

    def setup(self, **kw):
        self.clock = FakeClock()
        self.e = eng.Engine(self.clock, lambda s: hub.Hub(self.clock, s), log=lambda *a, **k: self.said.append(a[0]))
        self.m = mic.Mic(self.e, **kw)
        self.t = 5000.0                                  # the page's clock

    def drain(self):
        while self.e.step():
            pass

    def page(self, name="A", since=None, view=False):
        c = hub.Client("operator")
        self.e.post("hello", client=c, hello={"protocol": 1, "client": name, "topics": ["mic"], "since": since, "view": view})
        self.drain()
        return c

    def leave(self, c):
        self.e.post("bye", client=c)
        self.drain()

    def got(self, c, type_="mic.changed"):
        out = []
        try:
            while (text := c.take(0)) is not None:
                out.append(json.loads(text))
        except EOFError:
            pass
        return [m for m in out if m["type"] == type_]

    def cmd(self, c, name, **args):
        cid = str(next(CID))
        self.e.post("cmd", client=c, cid=cid, name=name, args={"t": self.t, **args})
        self.drain()
        out, self.last = [], []
        while (text := c.take(0)) is not None:
            out.append(json.loads(text))
        self.last = [m["data"] for m in out if m["type"] == "mic.changed"]
        return [m for m in out if m["type"] == "ack" and m["cid"] == cid][0]

    def start(self, c, **args):
        return self.cmd(c, "listen.start", gates={"music": True, "prayer": True}, **args)

    def read(self, c, name, n=1, every=500, **data):
        for _ in range(n):
            self.t += every
            self.e.post("sensor", client=c, name=name, t=self.t, data=data)
        self.drain()

    def song(self, c, n=6):
        self.read(c, "music", n, music=0.95, speech=0.02)

    def speech(self, c, n=6):
        self.read(c, "music", n, music=0.02, speech=0.95)


class Listening(Engine):
    def test_a_page_is_told_what_happened_and_why(self):
        a = self.page()
        self.start(a)
        self.assertEqual(self.last[-1]["page"], "A")
        self.song(a, 12)
        ev = [m["data"] for m in self.got(a) if m["data"]["did"]]
        self.assertEqual(ev[0]["did"], [{"kind": "mode", "mode": "singing", "why": "music — 4 music windows", "by": "music"}])
        self.assertEqual({k: ev[0][k] for k in ("mode", "by", "manual", "hears", "gates")},
                         {"mode": "singing", "by": "music", "manual": False, "hears": "music", "gates": {"music": True, "prayer": True}})
        self.assertEqual([m["kind"] for m in self.m.moves], ["mode"])

    def test_a_quick_mute_names_its_windows_not_the_median(self):
        a = self.page()
        self.start(a)
        self.speech(a, 9)
        self.song(a, 4)                                  # the median of the newest nine is still speech's
        self.assertEqual(self.m.moves[-1]["why"], "music — 4 music windows")

    def test_a_slow_mute_gives_the_median(self):
        a = self.page()
        self.start(a)
        self.speech(a, 9)
        self.read(a, "music", 10, music=0.7, speech=0.3)  # never four sure ones
        self.assertEqual(self.m.moves[-1]["why"], "music 70%")

    def test_nothing_is_said_when_nothing_changed(self):
        a = self.page()
        self.start(a)
        self.speech(a, 10)
        self.got(a)
        self.speech(a, 50)
        self.assertEqual(self.got(a), [])

    def test_the_snapshot_is_the_state(self):
        a = self.page()
        self.start(a)
        self.song(a, 12)
        b = self.page("B")
        snap = self.got(b, "snapshot")[0]["data"]
        self.assertEqual((snap["mode"], snap["page"]), ("singing", "A"))
        self.assertNotIn("did", snap)

    def test_only_the_listening_pages_readings_count(self):
        a, b = self.page("A"), self.page("B")
        self.song(a, 12)                                  # not listening yet
        self.assertEqual(self.m.d.mode, "speaking")
        self.start(a)
        self.read(b, "music", 12, music=0.95, speech=0.02)
        self.read(b, "prayer", 20, 1000, depth=0.2, harm=0.2, db=-30.0)
        self.assertEqual((self.m.d.mode, self.m.d.music.raw, self.m.d.prayer.hist), ("speaking", [], []))

    def test_the_readings_own_times_decide_not_when_they_arrive(self):
        a = self.page()
        self.start(a)
        self.t += 6000                                    # past the guard
        for _ in range(8):                                # 70%: a song that must last 2.5 s
            self.read(a, "music", music=0.7, speech=0.3)
            self.clock.advance(5)                         # the link is slow
        self.assertEqual(self.m.d.mode, "singing")        # 3.5 s of it by the page's own clock
        self.assertEqual(self.m.d.last_at - self.m.d.music.on_since, 2500)

    def test_malformed_readings_are_dropped(self):
        a = self.page()
        self.start(a)
        for d in ({}, {"music": 2, "speech": 0}, {"music": "x", "speech": 0}, {"music": True, "speech": 0}, {"music": -1, "speech": 0},
                  {"music": float("nan"), "speech": 0}, {"music": 0.5}, {"music": None, "speech": None}, {"music": [], "speech": {}}):
            self.read(a, "music", **d)
        for d in ({}, {"depth": 1, "harm": None, "db": 0}, {"depth": None, "harm": None, "db": None}, {"depth": 1e9, "harm": 0, "db": 0},
                  {"depth": float("inf"), "harm": 0, "db": 0}, {"depth": 1, "harm": 1, "db": "x"}):
            self.read(a, "prayer", **d)
        self.assertEqual((self.m.d.music.raw, self.m.d.prayer.hist, self.e.errors), ([], [], 0))

    def test_without_readings_it_stays_and_says_so(self):
        a = self.page()
        self.start(a)
        self.song(a, 12)
        self.got(a)
        for _ in range(8):
            self.clock.advance(1)
            self.drain()
        self.assertEqual(self.m.d.mode, "singing")
        self.assertEqual(self.got(a)[-1]["data"]["deaf"], ["music", "prayer"])
        self.read(a, "prayer", depth=1.0, harm=0.7, db=-30.0)
        self.song(a, 1)
        self.clock.advance(1)
        self.drain()
        self.assertEqual(self.got(a)[-1]["data"]["deaf"], [])
        self.cmd(a, "listen.stop")
        self.clock.advance(30)
        self.drain()
        self.assertEqual(self.m.state()["deaf"], [])

    def test_stopped(self):
        a = self.page()
        self.start(a)
        self.song(a, 12)
        self.cmd(a, "listen.stop")
        self.assertEqual((self.last[-1]["page"], self.last[-1]["mode"], self.last[-1]["hears"]), (None, "singing", ""))
        self.start(a)                                     # started muted, the Gates in charge
        self.assertEqual((self.last[-1]["mode"], self.last[-1]["manual"]), ("singing", False))
        self.t += 5000
        self.speech(a, 4)
        self.assertEqual(self.m.d.mode, "speaking")


class WhatEndsAPrayerHold(Engine):
    """A clear voice ends a hold; one voice loud over a room still praying does not (#233)."""
    ROOM = {"depth": 0.30, "harm": 0.33, "db": -50.0}

    def setUp(self):
        super().setUp()
        self.a = self.page()
        self.start(self.a)
        self.read(self.a, "prayer", 12, 1000, **self.ROOM)
        self.assertEqual(self.m.d.mode, "prayer")

    def windows(self, *ws):
        for depth, harm, db in ws:
            self.read(self.a, "prayer", 1, 1000, depth=depth, harm=harm, db=db)

    def test_one_voice_loud_over_the_praying_room_keeps_it(self):
        """2026-11-29, morning: 8-12 dB over the room, its pitch blurred by the room under it."""
        self.windows((1.07, 0.35, -45.0), (1.04, 0.42, -40.1), (1.03, 0.35, -41.3), (0.33, 0.33, -50.6),
                     (1.33, 0.55, -37.7), (1.34, 0.52, -37.7))
        self.read(self.a, "prayer", 2, 1000, **self.ROOM)
        self.assertEqual(self.m.d.mode, "prayer")

    def test_a_speaker_back_ends_it_at_once(self):
        self.windows((None, None, -58.0), (None, None, -59.0), (None, None, -60.0), (2.20, 0.71, -27.0))
        self.assertEqual((self.m.d.mode, self.m.moves[-1]["why"].split(",")[0]), ("speaking", "speaker back"))

    def test_a_voice_that_is_never_clear_ends_it_after_five_windows(self):
        """A preacher with a blurred pitch (0.46 in the middle) was held back for a minute and more. Their
        loudness dips between syllables in every window; over a praying room a leader's does not."""
        self.windows(*[(1.10, 0.46, -25.0), (0.92, 0.40, -26.0)] * 2, (0.30, 0.33, -48.0))
        self.windows(*[(1.10, 0.46, -25.0)] * 4)
        self.assertEqual(self.m.d.mode, "prayer")
        self.windows((0.95, 0.44, -25.0))
        self.assertEqual((self.m.d.mode, self.m.moves[-1]["why"]), ("speaking", "one voice — 5 windows, score 0.91"))

    def test_a_speaker_at_the_rooms_level_ends_it_soon(self):
        """2026-11-29, evening: the room stopped, and the voice went on at its level."""
        self.windows((0.99, 0.59, -49.0), (0.75, 0.68, -49.0), (0.74, 0.63, -52.0), (1.08, 0.63, -46.0))
        self.assertEqual((self.m.d.mode, self.m.moves[-1]["why"].split(",")[0]), ("speaking", "prayer ended"))


class APrayingRoomHoweverQuiet(Engine):
    """2026-12-27, right after a loud song: the congregation prayed 36 dB under it, the Mic stayed on, and
    Soniox made 238 captions of it, 210 of them "Amen."."""
    ROOM = {"depth": 0.25, "harm": 0.32, "db": -48.0}

    def setUp(self):
        super().setUp()
        self.a = self.page()
        self.start(self.a)
        self.t += 5000

    def prayer(self, n, **r):
        self.read(self.a, "prayer", n, 1000, **r)
        return self.m.d.mode

    def test_it_is_held_after_a_song(self):
        self.song(self.a, 60)
        self.assertEqual(self.m.d.mode, "singing")
        self.speech(self.a, 12)
        self.prayer(8, depth=1.0, harm=0.68, db=-27.0, voices=1.0)
        self.assertEqual(self.prayer(5, **self.ROOM, voices=0.95), "speaking")
        self.assertEqual(self.prayer(3, **self.ROOM, voices=0.95), "prayer")

    def test_an_empty_room_is_not(self):
        """It measures the same. Nobody is there: the Mic stays on for who comes next, and says no prayer."""
        self.assertEqual(self.prayer(60, **self.ROOM, voices=0.05), "speaking")
        self.assertEqual(self.m.state()["hears"], "")

    def test_voices_count_on_average(self):
        for v in (0.95, 0.1, 0.9, 0.2, 0.97, 0.9, 0.05, 0.99):       # a quiet room's scores come and go
            mode = self.prayer(1, **self.ROOM, voices=v)
        self.assertEqual(mode, "prayer")

    def test_a_speakers_pause_is_no_prayer(self):
        """2026-10-09, a sermon: eight seconds of nothing but hiss."""
        for _ in range(5):
            self.prayer(10, depth=1.1, harm=0.62, db=-25.0, voices=1.0)
            self.assertEqual(self.prayer(8, depth=0.18, harm=0.2, db=-52.0, voices=0.03), "speaking")

    def test_not_known_is_not_none(self):
        """No model, a slow computer, or no number at all: held by the sound's two measures alone."""
        for v in (None, "0.1", True, float("nan"), -1, 7):
            self.setUp()
            self.assertEqual(self.prayer(8, **self.ROOM, voices=v), "prayer", v)

    def test_a_noise_in_an_empty_room_is_nobody_held_back(self):
        """Muted by hand: the Mic pulses for a voice, not for a chair."""
        self.cmd(self.a, "mic.set", mode="singing", t=self.t)
        self.prayer(6, depth=1.4, harm=0.2, db=-60.0, voices=0.1)
        self.assertFalse(self.m.state()["held_back"])
        self.prayer(3, depth=1.4, harm=0.2, db=-60.0, voices=0.9)
        self.assertTrue(self.m.state()["held_back"])

    def test_the_thresholds(self):
        """So a change to them has to change this test too. The others are in tests/mic_cases.py."""
        self.assertEqual((mic.PG_VOICES, mic.PG_ONE_N), (0.5, 5))


class TheInputsLevel(Engine):
    def level(self, c, db, s):
        """s seconds of the page's readings at this level, one a second."""
        for _ in range(s):
            self.clock.advance(1.0)
            self.read(c, "prayer", 1, 1000, depth=None, harm=None, db=db)

    def test_an_input_dead_flat_is_timed(self):
        a = self.page()
        self.start(a)
        self.level(a, -120.0, 600)                       # nothing plugged in
        self.assertAlmostEqual(self.m.flat_for(), 599, delta=0.01)
        self.level(a, -40.0, 1)                          # it moved
        self.assertEqual(self.m.flat_for(), 0)
        for db in (-41.0, -39.5, -42.5, -38.0) * 30:      # a room's hum, within 3 dB
            self.level(a, db, 1)
        self.assertAlmostEqual(self.m.flat_for(), 120, delta=0.01)

    def test_without_readings_it_says_nothing(self):
        a, b = self.page("A"), self.page("B")
        self.start(a)
        self.clock.advance(30 * 60)
        self.drain()
        self.assertEqual(self.m.flat_for(), 0)
        self.level(b, -120.0, 5)                         # not the listening page's
        self.assertEqual(self.m.flat_for(), 0)
        self.level(a, -120.0, 5)
        self.clock.advance(30 * 60)
        self.drain()
        self.assertEqual(self.m.flat_for(), 0)          # its readings stopped: deaf, not flat


class NoSoundComingIn(TheInputsLevel):
    """2026-12-06 19:28-19:32: the church's feed went silent (its livestream too), and Aron was
    restarted four times. The light says so after SILENT_S of no sound, listening and not held."""

    def setUp(self):
        self.said = []
        self.told = []
        self.setup()

    def setup(self, **kw):
        self.clock = FakeClock()
        self.e = eng.Engine(self.clock, lambda s: hub.Hub(self.clock, s), log=lambda *a, **k: self.said.append(a[0]))
        self.h = health.Health(self.e, self.told.append)
        self.m = mic.Mic(self.e, health=self.h, **kw)
        self.t = 5000.0

    def test_digital_silence_is_on_the_light_and_off_again(self):
        a = self.page()
        self.start(a)
        self.level(a, -35.0, 20)                         # a sermon
        self.assertIsNone(self.h.get("input"))
        self.level(a, -120.0, int(mic.SILENT_S) - 1)
        self.assertIsNone(self.h.get("input"))
        self.level(a, -120.0, 2)
        self.assertEqual(self.h.get("input")["level"], "error")
        self.level(a, -32.0, 1)                          # the sound is back
        self.assertIsNone(self.h.get("input"))

    def test_a_quiet_room_is_not_silence(self):
        a = self.page()
        self.start(a)
        self.level(a, -72.0, 60)
        self.assertIsNone(self.h.get("input"))

    def test_held_or_stopped_it_is_not_said(self):
        a = self.page()
        self.start(a)
        self.cmd(a, "mic.set", mode="singing")
        self.level(a, -120.0, 20)
        self.assertIsNone(self.h.get("input"))
        self.cmd(a, "mic.set", mode="speaking")
        self.level(a, -120.0, 1)
        self.assertEqual(self.h.get("input")["level"], "error")    # silent all along
        self.cmd(a, "listen.stop")
        self.assertIsNone(self.h.get("input"))

    def test_a_page_that_stops_reading_is_deaf_on_the_light(self):
        a = self.page()
        self.start(a)
        self.level(a, -35.0, 3)
        self.clock.advance(mic.DEAF_S + 1)
        self.drain()
        self.assertEqual(self.h.get("deaf")["level"], "warn")
        self.level(a, -35.0, 2)                          # its readings again: the next second's look clears it
        self.assertIsNone(self.h.get("deaf"))


class Commands(Engine):
    def test_by_hand_then_auto(self):
        a = self.page()
        self.start(a)
        self.cmd(a, "mic.set", mode="singing", why="key")
        self.assertEqual([d["kind"] for d in self.last[-1]["did"]], ["manual", "mode"])
        self.assertEqual((self.last[-1]["by"], self.last[-1]["manual"], self.last[-1]["did"][1]["why"]), ("operator", True, "key"))
        self.cmd(a, "mic.auto")
        self.assertEqual((self.last[-1]["by"], self.last[-1]["manual"], self.last[-1]["did"]), ("music", False, [{"kind": "auto"}]))
        self.cmd(a, "mic.manual")
        self.assertEqual((self.last[-1]["manual"], self.last[-1]["did"]), (True, [{"kind": "manual", "mode": "singing"}]))
        self.cmd(a, "gates.set", music=False, prayer=False)
        self.assertEqual((self.last[-1]["manual"], self.last[-1]["gates"]), (False, {"music": False, "prayer": False}))

    def test_refused(self):
        a = self.page()
        self.start(a)
        for name, args in (("mic.set", {}), ("mic.set", {"mode": "loud"}), ("mic.set", {"mode": ["speaking"]}), ("mic.set", {"mode": "singing", "why": "x" * 99}),
                           ("gates.set", {}), ("gates.set", {"music": 1, "prayer": 0}), ("gates.set", {"music": True}),
                           ("listen.start", {"gates": []}), ("listen.start", {"gates": {"music": 1, "prayer": True}}),
                           ("listen.start", {"mic": {}}), ("listen.start", {"mic": {"mode": "x", "by": "music", "manual": True, "since": 0}}),
                           ("listen.start", {"mic": {"mode": "singing", "by": True, "manual": True, "since": 0}}),
                           ("listen.start", {"mic": {"mode": "singing", "by": "music", "manual": True, "since": "x"}})):
            self.assertFalse(self.cmd(a, name, **args)["ok"], (name, args))
            self.assertEqual((self.m.d.mode, self.m.d.manual, self.m.page), ("speaking", False, "A"))
        self.assertEqual(self.e.errors, 0)

    def test_a_view_may_do_none_of_it(self):
        a, v = self.page(), self.page("V", view=True)
        self.start(a)
        for name, args in (("mic.set", {"mode": "singing"}), ("mic.auto", {}), ("mic.manual", {}), ("gates.set", {"music": False, "prayer": False}),
                           ("listen.start", {}), ("listen.stop", {})):
            self.assertFalse(self.cmd(v, name, **args)["ok"], name)
        self.read(v, "music", 12, music=0.95, speech=0.0)
        self.assertEqual((self.m.d.mode, self.m.page, self.got(v)), ("speaking", "A", []))

    def test_a_bad_time_is_no_time(self):
        a = self.page()
        self.start(a)
        for t in (None, "x", True, float("nan"), float("inf"), [], {}):
            self.assertTrue(self.cmd(a, "mic.set", t=t, mode="singing")["ok"], t)
            self.assertTrue(math.isfinite(self.m.d.last_at))
            self.cmd(a, "mic.set", mode="speaking")

    def test_another_window_moves_it_and_its_clock_does_not(self):
        """B's page has been open for hours: its clock says nothing about A's guard."""
        a, b = self.page("A"), self.page("B")
        self.start(a)
        self.read(a, "music", 4, music=0.02, speech=0.9)
        self.clock.advance(2)
        self.cmd(b, "mic.set", t=9e7, mode="singing")
        self.assertEqual(self.m.d.mode, "singing")
        self.assertEqual(round(self.m.d.last_at - self.t), 2000)         # two seconds after A last spoke
        self.assertEqual(self.got(a)[-1]["data"]["mode"], "singing")
        self.cmd(b, "mic.auto", t=9e7)
        self.t += 2000
        self.speech(a, 9)
        self.assertEqual(self.m.d.mode, "singing")                       # the guard, by A's clock
        self.speech(a, 2)
        self.assertEqual(self.m.d.mode, "speaking")

    def test_moves_are_bounded(self):
        a = self.page()
        self.start(a)
        for i in range(mic.MOVES_KEEP + 50):
            self.cmd(a, "mic.set", mode="singing" if i % 2 else "speaking")
        self.assertEqual(len(self.m.moves), mic.MOVES_KEEP)

    def test_noise_never_stops_it(self):
        rnd = random.Random(4)
        a, b = self.page("A"), self.page("B")
        values = [None, True, False, 0, 1, -1, 0.5, 1e300, float("nan"), float("-inf"), "", "speaking", "singing", "prayer", "key", [], {}, [1], {"music": True},
                  {"music": True, "prayer": False}, {"mode": "singing", "by": "music", "manual": False, "since": 3}]
        keys = ["mode", "why", "t", "music", "prayer", "gates", "mic", "speech", "depth", "harm", "db", "x"]
        for i in range(4000):
            c, data = rnd.choice((a, b)), {rnd.choice(keys): rnd.choice(values) for _ in range(rnd.randint(0, 5))}
            if rnd.random() < 0.6:
                self.e.post("cmd", client=c, cid=f"n{i}", name=rnd.choice(["mic.set", "mic.auto", "mic.manual", "gates.set", "listen.start", "listen.stop"]), args=data)
            else:
                self.e.post("sensor", client=c, name=rnd.choice(["music", "prayer"]), t=rnd.choice([None, i, -i, 1e14]), data=data)
            self.drain()
            c.clear()
            if i % 50 == 0:
                self.clock.advance(rnd.random() * 10)
        self.assertEqual((self.e.errors, self.said), (0, []))
        self.assertIn(self.m.d.mode, mic.MODES)
        json.dumps(self.m.state(), allow_nan=False)


class Pages(Engine):
    def test_a_page_that_opens_alone_finds_the_mic_on(self):
        a = self.page()
        self.start(a)
        self.cmd(a, "mic.set", mode="singing")
        self.leave(a)
        self.assertEqual(self.m.d.mode, "singing")
        b = self.page("B")
        self.assertEqual((self.m.d.mode, self.m.d.manual, self.m.page), ("speaking", False, None))
        self.assertEqual(self.m.d.gates, {"music": True, "prayer": True})        # the Gates stay as they were
        out = []
        while (text := b.take(0)) is not None:
            out.append(json.loads(text))
        self.assertEqual([m["type"] for m in out], ["welcome", "snapshot"])      # at once: it never sees the mute
        self.assertEqual(out[1]["data"]["mode"], "speaking")

    def test_a_second_window_changes_nothing(self):
        a = self.page()
        self.start(a)
        self.cmd(a, "mic.set", mode="singing")
        self.page("B")
        self.assertEqual((self.m.d.mode, self.m.d.manual, self.m.page), ("singing", True, "A"))

    def test_nor_does_a_projector(self):
        a = self.page()
        self.start(a)
        self.cmd(a, "mic.set", mode="singing")
        self.leave(a)
        self.page("V", view=True)
        self.assertEqual(self.m.d.mode, "singing")

    def test_a_blip_changes_nothing(self):
        a = self.page()
        self.start(a)
        self.cmd(a, "mic.set", mode="singing")
        seq = self.e.hub.seq
        self.leave(a)
        self.clock.advance(20)
        self.drain()
        a = self.page(since=(self.e.hub.epoch, seq))
        self.clock.advance(60)
        self.drain()
        self.assertEqual((self.m.d.mode, self.m.d.manual, self.m.page), ("singing", True, "A"))
        self.cmd(a, "mic.auto")
        self.t += 5000
        self.speech(a, 6)
        self.assertEqual(self.m.d.mode, "speaking")              # its readings still count

    def test_a_page_away_for_long_has_stopped(self):
        a = self.page()
        self.start(a)
        gone = []
        self.m.watchers.append(lambda s, g: gone.append((s["page"], g)))
        self.leave(a)
        self.clock.advance(mic.GONE_S + 1)
        self.drain()
        self.assertEqual((self.m.page, gone[-1]), (None, (None, True)))
        self.assertIsNone(self.e.due())                          # and nothing of it ticks on

    def test_a_restarted_server_goes_on_with_what_the_page_had(self):
        """An operator's mute outlives the server."""
        self.setup()
        a = self.page(since=("an epoch before this one", 7))
        self.start(a, mic={"mode": "singing", "by": "operator", "manual": True, "since": 3000.0})
        self.assertEqual((self.last[-1]["mode"], self.last[-1]["by"], self.last[-1]["manual"], self.last[-1]["did"]), ("singing", "operator", True, []))
        self.speech(a, 60)
        self.assertEqual(self.m.d.mode, "singing")
        self.assertEqual(self.m.moves[0]["kind"], "resume")

    def test_a_gates_mute_outlives_it_too_and_still_ends_with_speech(self):
        a = self.page(since=("before", 7))
        self.start(a, mic={"mode": "singing", "by": "music", "manual": False, "since": self.t - 60000})
        self.assertEqual(self.m.d.mode, "singing")
        self.speech(a, 4)
        self.assertEqual(self.m.d.mode, "speaking")

    def test_the_guard_outlives_it(self):
        a = self.page(since=("before", 7))
        self.start(a, mic={"mode": "singing", "by": "music", "manual": False, "since": self.t - 1000})
        self.speech(a, 7)
        self.assertEqual(self.m.d.mode, "singing")
        self.speech(a, 1)
        self.assertEqual(self.m.d.mode, "speaking")

    def test_the_newest_listener_is_the_one(self):
        a, b = self.page("A"), self.page("B")
        self.start(a)
        self.song(a, 12)
        self.start(b, t=77.0)
        self.assertEqual((self.m.page, self.m.d.mode), ("B", "singing"))
        self.song(a, 12)
        self.assertEqual(self.m.d.music.raw, [])
        self.cmd(a, "listen.stop")                               # not its to stop
        self.assertEqual(self.m.page, "B")
        self.cmd(b, "listen.stop")
        self.assertIsNone(self.m.page)


    def test_another_listeners_clock_takes_over_where_the_last_one_stopped(self):
        """The guard's five seconds are five seconds, whichever page counts them."""
        a, b = self.page("A"), self.page("B")
        self.start(a)
        self.t += 5000
        self.song(a, 4)
        self.assertEqual(self.m.d.mode, "singing")
        self.clock.advance(1)
        self.t = 50.0                                            # B was opened a moment ago
        self.start(b)
        self.speech(b, 7)                                        # 4.5 s after the move
        self.assertEqual(self.m.d.mode, "singing")
        self.speech(b, 1)
        self.assertEqual(self.m.d.mode, "speaking")


class Gates(Engine):
    def setUp(self):
        self.said, self.files = [], []
        self.clock = FakeClock()
        self.e = eng.Engine(self.clock, lambda s: hub.Hub(self.clock, s), log=lambda *a, **k: self.said.append(a[0]))
        self.s = settings.Settings(self.e, {"at": 1, "settings": {"autoMode": True}, "keys": {}}, self.files.append)
        gates = lambda v: (v.get("autoMode") is True, v.get("autoPrayer") is True)       # noqa: E731
        self.m = mic.Mic(self.e, keep=lambda m, p: self.s.set({"autoMode": m, "autoPrayer": p}), gates=gates(self.s.values))
        self.s.watchers.append(lambda v: self.m.set_gates(*gates(v)))
        self.t = 5000.0

    def test_they_are_settings(self):
        self.assertEqual(self.m.d.gates, {"music": True, "prayer": False})
        a = self.page()
        self.cmd(a, "gates.set", music=True, prayer=True)
        self.assertEqual((self.s.values["autoPrayer"], self.files[-1]["settings"]["autoPrayer"]), (True, True))
        self.e.post("cmd", client=a, cid="s1", name="settings.set", args={"changes": {"autoMode": False}})
        self.drain()
        self.assertEqual(self.m.d.gates, {"music": False, "prayer": True})

    def test_the_settings_count_not_what_a_starting_page_thinks(self):
        a = self.page()
        self.cmd(a, "listen.start", gates={"music": False, "prayer": True})
        self.assertEqual(self.m.d.gates, {"music": True, "prayer": False})

    def test_switched_off_from_anywhere_it_lets_go(self):
        a = self.page()
        self.cmd(a, "listen.start")
        self.t += 5000
        self.song(a, 12)
        self.assertEqual(self.m.d.mode, "singing")
        self.s.set({"autoMode": False})
        self.drain()
        self.assertEqual(self.m.d.mode, "speaking")
        self.assertEqual(self.m.moves[-1]["why"], "gate music switched off")

    def test_a_gate_switched_on_before_any_page_has_spoken(self):
        """The server may have been up for hours, and the page opened a moment ago."""
        for wait in (0, 36000):
            self.setUp()
            self.clock.advance(wait)
            self.s.set({"autoMode": False, "autoPrayer": False})
            self.s.set({"autoMode": True, "autoPrayer": True})
            self.drain()
            a = self.page()
            self.clock.advance(20)
            self.t = 4000.0
            self.cmd(a, "listen.start")
            self.song(a, 12)
            self.assertEqual(self.m.d.mode, "singing", wait)

    def test_a_clock_that_goes_back_does_not_freeze_the_gates(self):
        """A computer that slept: whatever the stamps say, five seconds is the most the guard lasts."""
        a = self.page()
        self.cmd(a, "listen.start")
        self.t += 5000
        self.song(a, 12)
        self.assertEqual(self.m.d.mode, "singing")
        self.t -= 3000000
        self.speech(a, 20)
        self.assertEqual(self.m.d.mode, "speaking")

    def test_another_setting_is_not_a_gate(self):
        a = self.page()
        self.cmd(a, "listen.start")
        was = self.m.d.last_at
        self.got(a)
        self.e.post("cmd", client=a, cid="s1", name="settings.set", args={"changes": {"gain": 3}})
        self.drain()
        self.assertEqual((self.got(a), self.m.d.last_at), ([], was))


def packed(on, top=1.0):
    """An embedding as the page sends it: a byte a number, 255 where `on`."""
    return {"emb": base64.b64encode(bytes(255 if x else 0 for x in on)).decode("ascii"), "top": top}


TALK = packed([w > 0 for w in talk_weights.W])                         # what the head hears as talk
SONG = packed([w < 0 for w in talk_weights.W])                         # and as a song


class Loose(Engine):
    """Gate music on Loose: someone talking over soft music stays on."""

    def setUp(self):
        self.said = []
        self.setup(loose=True)
        self.a = self.page()
        self.start(self.a)
        self.t += 5000                                   # past the guard of the start

    def over_music(self, n, voice=TALK, **more):
        self.read(self.a, "music", n, music=0.9, speech=0.05, **voice, **more)

    def test_the_head_hears_talk_and_song(self):
        self.assertGreater(talk.talk(**TALK), 0.99)
        self.assertLess(talk.talk(**SONG), 0.01)
        for emb, top in ((None, None), ("not base64!", 1.0), (base64.b64encode(bytes(10)).decode(), 1.0), (TALK["emb"], -1),
                         (TALK["emb"], float("nan")), (TALK["emb"], True), (TALK["emb"], "1")):
            self.assertIsNone(talk.talk(emb, top), (emb, top))

    def test_talk_over_music_stays_on_and_says_so(self):
        self.over_music(20)
        self.assertEqual((self.m.d.mode, self.m.state()["hears"]), ("speaking", "talk"))

    def test_tight_mutes_the_same(self):
        self.m.set_loose(False)
        self.over_music(20)
        self.assertEqual((self.m.d.mode, self.m.state()["hears"]), ("singing", "music"))

    def test_a_song_mutes(self):
        self.over_music(20, SONG)
        self.assertEqual(self.m.d.mode, "singing")
        self.assertEqual(self.m.moves[-1]["why"], "music — 4 music windows")

    def test_drums_mean_a_song(self):
        self.over_music(20, drums=0.5)
        self.assertEqual(self.m.d.mode, "singing")
        self.over_music(25)                              # 10 s after the last drums, talk again
        self.assertEqual(self.m.d.mode, "speaking")

    def test_without_an_embedding_it_is_tight(self):
        for voice in ({}, {"emb": "?", "top": 1.0}, {"emb": TALK["emb"], "top": "x"}):
            self.setUp()
            self.over_music(20, voice)
            self.assertEqual(self.m.d.mode, "singing", voice)
        self.setUp()
        self.over_music(1, drums="loud")                 # a reading with a malformed extra still counts
        self.assertEqual(len(self.m.d.music.raw), 1)

    def test_sure_music_mutes_inside_the_guard_on_loose_only(self):
        for loose, want in ((True, "singing"), (False, "speaking")):
            self.setUp()
            self.m.set_loose(loose)
            self.speech(self.a, 2)
            self.m.d.last_at = self.t                    # the Mic moved just now
            self.over_music(4, SONG)
            self.assertEqual(self.m.d.mode, want, loose)

    def test_switched_while_it_plays(self):
        self.over_music(20)
        self.m.set_loose(False)
        self.over_music(8)
        self.assertEqual(self.m.d.mode, "singing")       # Tight's newest votes were there already
        self.t += 5000
        self.m.set_loose(True)
        self.over_music(8)
        self.assertEqual(self.m.d.mode, "speaking")

    def test_a_praying_room_is_not_held_over_talk_and_music(self):
        self.setup(loose=True)
        a = self.page()
        self.start(a)
        self.t += 5000
        for _ in range(20):
            self.read(a, "music", 2, music=0.9, speech=0.05, **TALK)
            self.read(a, "prayer", 1, 1000, depth=0.2, harm=0.2, db=-30.0)
        self.assertEqual(self.m.d.mode, "speaking")

    def test_a_new_page_and_a_restart_keep_it(self):
        self.cmd(self.a, "listen.stop")
        self.start(self.a)
        self.assertTrue(self.m.d.loose and self.m.d.music.loose)


class LooseIsASetting(Gates):
    def setUp(self):
        super().setUp()
        loose = lambda v: v.get("musicGate") == "loose"                 # noqa: E731
        self.s.watchers.append(lambda v: self.m.set_loose(loose(v)))

    def test_it_follows_the_settings(self):
        self.assertFalse(self.m.d.loose)                 # never chosen: Tight
        a = self.page()
        self.e.post("cmd", client=a, cid="s1", name="settings.set", args={"changes": {"musicGate": "loose"}})
        self.drain()
        self.assertEqual((self.m.d.loose, self.files[-1]["settings"]["musicGate"]), (True, "loose"))
        for bad in ("Loose", "medium", True, None):
            with self.assertRaises(ValueError):
                settings.check({"musicGate": bad})


@need_js
class EndToEnd(unittest.TestCase):
    """The page, the channel and the server together (tests/mic_rig.py)."""

    def setUp(self):
        from mic_rig import Rig
        self.r = Rig()
        self.addCleanup(self.r.close)
        self.a = self.r.page()

    def gates(self, p, music=True, prayer=True):
        p.do("RIG.gates(%s,%s)" % (json.dumps(music), json.dumps(prayer)))
        self.r.pump()

    def listen(self, p=None, on=True):
        (p or self.a).do("RIG.listen(%s)" % json.dumps(on))
        self.r.pump()

    def windows(self, n, m, s, p=None):
        for _ in range(n):
            self.r.wait(0.5)
            self.r.hear(p or self.a, "music", music=m, speech=s, drums=0)
            self.r.pump()

    def song(self, n=12):
        self.windows(n, 0.95, 0.02)

    def speech(self, n=12):
        self.windows(n, 0.02, 0.95)

    def agree(self, p=None):
        """Nothing under way, and the page shows what the server has."""
        self.r.wait(3)
        n, s = (p or self.a).now(), self.r.mic.state()
        self.assertEqual((n["mode"], n["by"], n["manual"], n["wait"], n["own"], n["telling"]), (s["mode"], s["by"], s["manual"], 0, False, False))
        if n["listening"]:
            self.assertEqual((s["page"], n["held"], n["nudge"], n["held_back"]), ("A", False, s["nudge"], s["held_back"]))
        return n

    def test_a_song_mutes_it_and_speech_unmutes_it(self):
        self.gates(self.a)
        self.listen()
        self.song()
        self.assertEqual((self.a.now()["mode"], self.a.now()["chip"]), ("singing", "Music"))
        self.speech()
        self.assertEqual(self.agree()["mode"], "speaking")
        self.assertEqual([(k, d.get("by")) for k, d in self.a.events()], [("mode", "detector"), ("mode", "detector")])

    def seconds(self, n, depth, harm, db=-30.0):
        for _ in range(n):
            self.r.wait(1)
            self.r.hear(self.a, "prayer", depth=depth, harm=harm, db=db)
            self.r.pump()

    def test_a_praying_room_mutes_it_and_a_speaker_unmutes_it(self):
        self.gates(self.a)
        self.listen()
        self.seconds(8, 1.1, 0.7)
        self.seconds(12, 0.3, 0.35)
        n = self.agree()
        self.assertEqual((n["mode"], n["by"], n["chip"]), ("prayer", "prayer", "Prayer"))
        self.seconds(4, 1.1, 0.7, -18.0)
        self.assertEqual(self.agree()["mode"], "speaking")
        self.assertEqual([(k, d.get("by")) for k, d in self.a.events()], [("mode", "prayer detector"), ("mode", "prayer detector")])

    def test_held_back_by_hand(self):
        self.listen()
        self.a.do("RIG.click()")
        self.r.pump()
        self.assertFalse(self.agree()["held_back"])
        self.seconds(4, 1.1, 0.7)
        self.assertTrue(self.agree()["held_back"])
        self.a.do("RIG.click()")
        self.assertFalse(self.agree()["held_back"])
        self.assertEqual([k for k, _ in self.a.events()], ["mode", "held_back", "mode"])

    def test_by_hand_it_shows_at_once(self):
        self.gates(self.a)
        self.listen()
        self.a.do("RIG.click()")
        n = self.a.now()                                          # nothing has travelled yet
        self.assertEqual((n["mode"], n["manual"], n["held"], n["wait"]), ("singing", True, False, 1))   # the server is told
        self.agree()
        self.assertEqual(self.a.events(), [("manual", {"mode": "singing"}), ("mode", {"mode": "singing", "why": "operator", "by": "operator"})])
        self.a.do("RIG.key('1')")
        self.agree()
        self.a.do("RIG.key('3')")
        self.assertFalse(self.agree()["manual"])
        self.assertEqual([k for k, _ in self.a.events()], ["mode", "auto"])

    def test_the_pipeline_is_never_bounced_by_an_older_word_of_the_servers(self):
        self.gates(self.a)
        self.listen()
        self.song(3)
        self.r.stalled = True                                     # what it hears next it will say late
        self.windows(1, 0.95, 0.02)
        self.a.do("RIG.click();RIG.click();RIG.click()")
        self.r.stalled = False
        n = self.a.js.eval("MODES_N")
        self.r.pump()
        self.assertEqual(self.a.js.eval("MODES_N"), n)
        self.assertEqual(self.agree()["mode"], "singing")

    def test_one_tap_after_another_before_any_is_answered(self):
        self.gates(self.a)
        self.listen()
        self.r.stalled = True
        self.a.do("RIG.click()")                                  # mute...
        self.a.do("RIG.chip()")                                   # ...and let Gate music have it
        n = self.a.now()
        self.assertEqual((n["mode"], n["by"], n["manual"]), ("singing", "music", False))
        self.r.stalled = False
        n = self.agree()
        self.assertEqual((n["mode"], n["by"], n["manual"]), ("singing", "music", False))
        self.assertEqual(self.a.js.eval("MODES_N"), 1)

    def test_stopped_and_started_while_the_link_was_down(self):
        self.gates(self.a)
        self.listen()
        self.a.do("RIG.chip()")                                   # Manual
        self.agree()
        self.a.cut_link()
        self.listen(on=False)
        self.listen()                                             # a new session: the Gates are in charge
        self.a.up = True
        self.assertFalse(self.agree()["manual"])
        self.song()
        self.assertEqual(self.agree()["mode"], "singing")

    def test_stopping_is_not_hearing_again(self):
        self.gates(self.a, True, False)
        self.listen()
        self.r.wait(8)
        self.listen(on=False)
        said = [m for _, m in json.loads(self.a.js.eval("JSON.stringify(SAID)"))]
        self.assertEqual(sum("no readings" in m for m in said), 1)
        self.assertFalse(any("hear again" in m for m in said))

    def test_muted_while_the_link_is_down(self):
        self.gates(self.a)
        self.listen()
        self.a.cut_link()
        self.a.do("RIG.click()")
        n = self.a.now()                                          # at once, and no audio goes meanwhile
        self.assertEqual((n["mode"], n["held"], n["manual"], n["own"], n["on"]), ("singing", True, True, True, False))
        self.r.wait(8)
        self.a.up = True
        self.assertEqual(self.agree()["mode"], "singing")
        self.assertTrue(self.r.mic.state()["manual"])
        self.speech(20)
        self.assertEqual(self.agree()["mode"], "singing")         # it is the operator's
        self.assertEqual([k for k, _ in self.a.events()], ["manual", "mode"])       # once

    def test_taken_to_manual_while_the_link_is_down(self):
        """Nothing moved, so there is only the operator's word for it."""
        self.gates(self.a)
        self.listen()
        self.a.cut_link()
        self.a.do("RIG.chip()")
        self.a.up = True
        self.assertTrue(self.agree()["manual"])
        self.song()
        self.assertEqual(self.agree()["mode"], "speaking")
        self.a.cut_link()
        self.a.do("RIG.chip()")                                   # and back
        self.a.up = True
        self.assertFalse(self.agree()["manual"])

    def test_with_the_link_down_the_mic_stays_where_it_is(self):
        """The Gates are the server's, and it hears nothing meanwhile. Back, the readings go on
        and the Gates act on them."""
        self.gates(self.a)
        self.listen()
        self.windows(12, 0.02, 0.95)
        self.a.cut_link()
        self.song()
        self.assertEqual((self.a.now()["mode"], self.a.now()["held"]), ("speaking", False))
        self.assertEqual(self.r.mic.d.mode, "speaking")
        self.a.up = True
        self.song()
        self.assertEqual(self.agree()["mode"], "singing")
        self.speech()
        self.assertEqual(self.agree()["mode"], "speaking")
        self.assertEqual(len(self.a.events()), 2)

    def test_the_server_restarts_while_it_is_muted_by_hand(self):
        self.gates(self.a)
        self.listen()
        self.a.do("RIG.click()")
        self.agree()
        self.r.restart()
        self.r.wait(6)
        self.assertEqual(self.agree()["manual"], True)
        self.assertEqual(self.r.mic.state()["mode"], "singing")
        self.assertEqual(self.a.now()["mode"], "singing")
        self.assertEqual(self.r.mic.d.gates, {"music": True, "prayer": True})

    def test_and_while_a_gate_mutes_it(self):
        self.gates(self.a)
        self.listen()
        self.song()
        n = self.a.js.eval("MODES_N")
        self.r.restart()
        self.r.wait(6)
        self.assertEqual(self.agree()["by"], "music")
        self.assertEqual(self.a.js.eval("MODES_N"), n)            # it never came unmuted meanwhile
        self.speech()
        self.assertEqual(self.agree()["mode"], "speaking")

    def test_an_engine_that_does_not_answer(self):
        self.gates(self.a)
        self.listen()
        self.agree()
        self.a.events()
        self.r.stalled = True
        self.a.do("RIG.click()")
        self.assertEqual(self.a.now()["mode"], "singing")
        self.r.wait(5)                                            # no answer: it stands all the same, told again
        n = self.a.now()
        self.assertEqual((n["mode"], n["held"], n["wait"]), ("singing", False, 0))   # the audio after it waits behind it there
        self.r.stalled = False
        self.assertEqual(self.agree()["mode"], "singing")
        self.assertIn(("mode", {"mode": "singing", "why": "operator", "by": "operator"}), self.a.events())

    def test_a_refusal_is_undone(self):
        self.listen()
        self.a.do("micAsk('mic.set',{mode:'loud'},{mode:'singing'})")
        self.assertEqual(self.a.now()["mode"], "singing")
        self.assertEqual(self.agree()["mode"], "speaking")

    def test_two_windows(self):
        self.gates(self.a)
        b = self.r.page("B")
        self.listen()
        b.do("RIG.click()")
        self.r.pump()
        self.assertEqual((self.a.now()["mode"], self.a.now()["manual"]), ("singing", True))
        self.a.do("RIG.key('1')")
        self.r.pump()
        self.assertEqual(b.now()["mode"], "speaking")
        self.agree()

    def test_a_window_opened_later_shows_it(self):
        self.listen()
        self.a.do("RIG.click()")
        self.r.pump()
        b = self.r.page("B")
        self.assertEqual(b.now()["mode"], "singing")
        self.assertEqual(self.agree()["mode"], "singing")

    def test_stopped_while_the_link_was_down(self):
        self.listen()
        self.a.cut_link()
        self.listen(on=False)
        self.a.up = True
        self.r.wait(6)
        self.assertIsNone(self.r.mic.page)

    def test_muted_before_start_with_the_link_down(self):
        self.a.cut_link()
        self.a.do("RIG.key('2')")
        self.a.up = True
        self.r.wait(6)
        self.assertEqual(self.r.mic.state()["mode"], "singing")
        self.listen()
        self.assertEqual(self.agree()["mode"], "singing")

    def test_a_gate_says_when_it_cannot_hear(self):
        self.gates(self.a, True, False)
        self.listen()
        self.song(4)
        self.r.wait(8)
        self.assertEqual(self.a.now()["deaf"], "Gate music")
        self.assertEqual(self.a.now()["light"], "")          # no readings of any kind: no sound, and that light is the server's
        self.song(2)
        self.r.wait(1.5)
        self.assertEqual(self.a.now()["deaf"], "")

    def test_whatever_happens_they_come_to_agree(self):
        """Links cut, servers restarted and stalled, two windows, songs, prayers and an operator
        who cannot leave it alone. An act by hand is always felt at once, and on Manual nothing
        but a hand moves it."""
        from mic_rig import Rig
        for seed in range(6):
            rnd = random.Random(seed)
            self.r = r = Rig()
            try:
                a = self.a = r.page()
                b = r.page("B")
                self.gates(a)
                self.listen()
                kind = "speech"
                for step in range(120):
                    x = rnd.random()
                    if x < 0.5:
                        kind = rnd.choice(["speech", "song", "prayer", kind, kind])
                        for _ in range(rnd.randint(1, 5)):
                            r.wait(0.5)
                            m, s = {"speech": (.02, .9), "song": (.95, .02), "prayer": (.03, .8)}[kind]
                            r.hear(a, "music", music=m, speech=s, drums=0)
                            if rnd.random() < .5:
                                d, h = {"speech": (1.1, .7), "song": (.4, .5), "prayer": (.3, .35)}[kind]
                                r.hear(a, "prayer", depth=d, harm=h, db=-30.0)
                            r.pump()
                    elif x < 0.72:
                        before = a.now()
                        act = rnd.choice(["click", "key1", "key2", "chip", "key3"])
                        a.do({"click": "RIG.click()", "chip": "RIG.chip()"}.get(act, f"RIG.key('{act[-1]}')"))
                        want = {"click": "singing" if before["mode"] == "speaking" else "speaking", "key1": "speaking", "key2": "singing"}.get(act)
                        if want:
                            self.assertEqual(a.now()["mode"], want, (seed, step, act))
                    elif x < 0.77:
                        b.do(rnd.choice(["RIG.click()", "RIG.chip()"]))
                    elif x < 0.82:
                        a.do("RIG.gates(%s,%s)" % (json.dumps(rnd.random() < .7), json.dumps(rnd.random() < .7)))
                    elif x < 0.88 and a.up:
                        a.cut_link()
                    elif x < 0.93:
                        a.up = True
                    elif x < 0.95:
                        r.restart()
                    elif x < 0.97:
                        r.stalled = not r.stalled
                    elif x < 0.985:
                        self.listen(on=not a.now()["listening"])
                    if rnd.random() < 0.4:
                        r.pump()
                    if step % 20 == 19:
                        a.up, r.stalled = True, False
                        r.wait(7)
                        n = self.agree()
                        if n["listening"] and n["manual"]:
                            self.speech(8)
                            self.song(8)
                            self.assertEqual(self.agree()["mode"], n["mode"], (seed, step))
                self.assertEqual([x for x in r.kept if "ERROR" in x or "slow" in x], [], seed)
            finally:
                r.close()


if __name__ == "__main__":
    unittest.main()
