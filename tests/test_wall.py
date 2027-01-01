"""Captions on the server: the wall and its outputs (aron/outputs/)."""
import json
import tempfile
import os
import sys
import threading
import time
import unittest
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aron import engine as eng, hub, voice                           # noqa: E402
from aron.clock import FakeClock                                     # noqa: E402
from aron.outputs import propresenter, wall, web, worker, youtube    # noqa: E402
from support import FakeProPresenter, load_server, need_flask        # noqa: E402

quiet = lambda *a, **k: None                                         # noqa: E731


def until(cond, timeout=4):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


class Heard:
    def __init__(self):
        self.got = []

    def caption(self, c, a):
        self.got.append((c["cap"], c["text"], c["kind"]))

    def clear(self):
        self.got.append("clear")


class WallRules(unittest.TestCase):
    def setUp(self):
        self.clock, self.out, self.stored = FakeClock(), Heard(), []
        self.e = eng.Engine(self.clock, lambda s: hub.Hub(self.clock, s), log=quiet)
        self.w = wall.Wall(self.e, 60, [self.out], lambda: self.stored.append(1))

    def put(self, n, text, kind="final", **kw):
        self.w.put({"cap": f"s{n}", "text": text, "kind": kind, **kw})

    def shown(self):
        return [(s["id"], s["text"], s["done"]) for s in self.w.feed(-1).get("segs", [])]

    def test_growing_then_final(self):
        self.put(1, "Peace ", "partial")
        self.put(1, "Peace to you.")
        self.put(1, "Peace ", "partial")                     # never back
        self.assertEqual(self.shown(), [("s1", "Peace to you.", True)])
        self.assertEqual(self.out.got, [("s1", "Peace to you.", "final")])     # a partial is the projector's alone

    def test_the_beginning_of_a_long_one(self):
        """aron/pipeline/early.py: seconds pass before the rest, so it is no projector's alone."""
        self.put(1, "A rich man", "early", lang="en")
        self.assertEqual(self.shown(), [("s1", "A rich man", False)])
        self.put(1, "A rich man had a ", "partial")
        self.put(1, "A rich man had a steward.", lang="en")
        self.assertEqual(self.shown(), [("s1", "A rich man had a steward.", True)])
        self.assertEqual(self.out.got, [("s1", "A rich man", "early"), ("s1", "A rich man had a steward.", "final")])

    def test_a_language_learned_later_is_kept(self):
        """With one language a partial does not say its language, its final does: the page of
        one language alone (/projector?lang=ro) never showed it (2026-12-15)."""
        self.put(1, "Peace ", "partial")
        self.put(1, "Peace to you.", lang="en")
        self.put(1, "Peace to you", "fix")
        (seg,) = self.w.feed(-1)["segs"]
        self.assertEqual((seg["text"], seg["lang"]), ("Peace to you", "en"))

    def test_a_fix_replaces_in_place(self):
        self.put(1, "One.")
        self.put(2, "two.")
        self.put(1, "One", "fix")
        self.assertEqual([t for _, t, _ in self.shown()], ["One", "two."])

    def test_clear(self):
        self.put(1, "a")
        self.w.clear(5)
        self.put(3, "in flight when it was cleared")
        self.put(1, "a corrected", "edit")
        self.put(6, "new")
        self.assertEqual(self.shown(), [("s6", "new", True)])
        self.assertEqual(self.out.got, [("s1", "a", "final"), "clear", ("s6", "new", "final")])

    def test_clear_changes_the_epoch_even_twice_in_a_second(self):
        a = self.w.epoch
        self.w.clear()
        b = self.w.epoch
        self.w.clear()
        self.assertLess(a, b)
        self.assertLess(b, self.w.epoch)

    def test_stale_lines_go(self):
        self.put(1, "a")
        rev = self.w.rev
        self.clock.advance(61)
        self.assertEqual(self.w.feed(rev)["changed"], True)
        self.assertEqual(self.shown(), [])

    def test_the_feed_says_when_nothing_moved(self):
        self.put(1, "a")
        self.assertEqual(self.w.feed(self.w.rev), {"changed": False, "rev": self.w.rev, "epoch": self.w.epoch})

    def test_only_the_newest_are_kept(self):
        for i in range(100):
            self.put(i + 1, "x")
        self.assertEqual(len(self.shown()), wall.SEGS)
        for i in range(1000):
            self.put(i + 1000, "x", lang="en")
        self.assertLessEqual(len(self.w._meta), wall.REMEMBER)

    def test_a_caption_says_which_projectors_it_is_on_and_each_language_keeps_its_own(self):
        got = []
        for i in range(wall.SEGS + 5):
            self.put(2 * i + 1, f"en {i}", lang="en", on=["0"], band=0)
            self.put(2 * i + 2, f"hu {i}", lang="hu", on=["1", "2"], band=1)
        segs = self.w.feed(-1)["segs"]
        self.assertEqual([len([x for x in segs if k in x["on"]]) for k in "012"], [wall.SEGS] * 3)
        self.assertEqual(segs[-1], {"id": f"s{2 * wall.SEGS + 10}", "text": f"hu {wall.SEGS + 4}", "done": True, "on": ["1", "2"], "lang": "hu"})
        self.out.caption = lambda c, a: got.append(c)
        self.put(500, "egy", lang="hu", on=["1"], band=1)
        self.put(500, "Egy.", "fix")
        self.assertEqual((got[1]["band"], got[1]["on"], got[1]["lang"]), (1, ["1"], "hu"))       # the website's band stays with a fix
        self.put(501, "one", lang="en")                    # one that does not say: the first projector's
        self.assertEqual(self.w.feed(-1)["segs"][-1], {"id": "s501", "text": "one", "done": True, "on": ["0"], "lang": "en"})

    def test_a_language_that_leaves_a_projector_takes_its_lines_along_at_once(self):
        """2026-12-25: they stood there until a line in the other language came, a minute and more where that
        one was being spoken."""
        c = hub.Client("view")
        self.e.post("hello", client=c, hello={"protocol": 1, "client": "v", "topics": ["wall"], "since": None, "view": True})
        self.w.lay({"0": ["en", "ro"], "1": ["ro"], "pp": ["en"]})
        self.put(1, "One.", lang="en", on=["0", "pp"])
        self.put(2, "Doi.", lang="ro", on=["0", "1"])
        self.put(3, "a tool's")
        while self.e.step():
            pass
        self.w.lay({"0": ["en"], "1": ["ro"], "pp": []})
        self.assertEqual([(s["id"], s["on"]) for s in self.w.segs], [("s1", ["0"]), ("s2", ["1"]), ("s3", ["0"])])
        told = []
        while (t := c.take(0)) is not None:
            told.append(json.loads(t))
        self.assertEqual([(m["data"]["cap"], m["data"]["on"]) for m in told if m["type"] == "wall.caption"][-2:], [("s1", ["0"]), ("s2", ["1"])])
        self.out.caption = lambda c, a: self.out.got.append((c["text"], c["on"]))
        self.put(2, "Doi", "fix", on=["0", "1"])                         # set right later: not back where it no longer belongs
        self.assertEqual((self.w.segs[1]["on"], self.out.got[-1]), (["1"], ("Doi", ["1"])))
        rev = self.w.rev
        self.w.lay({"0": ["en"], "1": ["ro"], "pp": []})
        self.assertEqual(self.w.rev, rev)

    def test_a_caption_is_where_it_was_last_said_to_be(self):
        """The table changed while a line was coming: the wall kept the place it first heard of (2026-12-15)."""
        self.put(1, "Jó ", kind="partial", lang="hu", on=["1"])
        self.put(1, "Jó reggelt", lang="hu", on=["0"])
        self.put(2, "Jó ", kind="partial", lang="hu", on=["0"])
        self.put(2, "Jó estét", lang="hu", on=[])
        self.assertEqual([(s["text"], s["on"]) for s in self.w.segs], [("Jó reggelt", ["0"]), ("Jó estét", [])])

    def test_language_source_and_time_stay_with_a_fix(self):
        got = []
        self.out.caption = lambda c, a: got.append(c)
        self.put(1, "a", lang="EN", src="sursa", t=5.4)
        self.put(1, "b", "fix", src="other", t=9)
        self.assertEqual({k: got[1][k] for k in ("lang", "src", "t")}, {"lang": "en", "src": "sursa", "t": 5})

    def test_refused(self):
        for a in ({}, {"cap": "1", "kind": "final", "text": "x"}, {"cap": "s", "kind": "final", "text": "x"},
                  {"cap": "s1x", "kind": "final", "text": "x"}, {"cap": "s1", "kind": "x", "text": "x"},
                  {"cap": "s1", "kind": "final", "text": " "}, {"cap": "s1", "kind": "final", "text": 3},
                  {"cap": "s" + "1" * 40, "kind": "final", "text": "x"}, {"cap": "s١", "kind": "final", "text": "x"}):
            with self.assertRaises(ValueError, msg=a):
                self.w.put(a)
        for u in (-1, "5", True, 2 ** 60):
            with self.assertRaises(ValueError):
                self.w.clear(u)
        for a in ({"wps": "x"}, {"font": float("nan")}, {"lines": True}):
            with self.assertRaises(ValueError):
                self.w.set_pace(a)

    def test_a_page_without_the_socket(self):
        for d in ({"id": "s1", "text": "a", "done": False}, {"id": "s1", "text": "ab", "done": True},
                  {"id": "s1", "text": "a", "done": False}, {"type": "pace", "wps": 5}, {"id": "tool", "text": "x", "done": True}):
            self.w._old(d)
        self.assertEqual(self.shown(), [("s1", "ab", True), ("tool", "x", True)])
        self.assertEqual(self.w.pace["wps"], 5)
        self.assertEqual(self.out.got, [])                   # it sends the rest itself
        self.w._old({"action": "clear"})
        self.assertEqual(self.shown(), [])


class Views(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.e = eng.Engine(self.clock, lambda s: hub.Hub(self.clock, s), log=quiet)
        self.w = wall.Wall(self.e, 60)

    def join(self, local, view=True, topics=("wall", "settings", "status"), since=None, name="v"):
        c = hub.Client("operator" if local else "view")
        self.e.post("hello", client=c, hello={"protocol": 1, "client": name, "topics": list(topics), "since": since, "view": view})
        while self.e.step():
            pass
        return c

    def got(self, c):
        while self.e.step():
            pass
        out = []
        while True:
            t = c.take(0)
            if t is None:
                return out
            out.append(json.loads(t))

    def test_a_projector_gets_the_wall_then_each_change(self):
        self.w.put({"cap": "s1", "text": "one", "kind": "final"})
        v = self.join(False)
        self.w.put({"cap": "s2", "text": "two", "kind": "final"})
        self.w.clear(2)
        m = self.got(v)
        self.assertEqual([x["type"] for x in m], ["welcome", "snapshot", "wall.caption", "wall.clear"])
        self.assertEqual([s["text"] for s in m[1]["data"]["segs"]], ["one"])
        self.assertEqual(m[3]["data"]["epoch"], self.w.epoch)

    def test_a_view_hears_nothing_but_the_wall_and_commands_nothing(self):
        for local in (True, False):
            v = self.join(local, name=f"v{local}")
            self.assertEqual((v.role, v.topics), ("view", ("wall",)))
            self.e.post("cmd", client=v, cid="1", name="wall.clear", args={})
            self.assertFalse([m for m in self.got(v) if m["type"] == "ack"][0]["ok"])
        remote = self.join(False, view=False, name="liar")
        self.assertEqual((remote.role, remote.topics), ("view", ("wall",)))

    def test_views_cannot_crowd_the_operator_out(self):
        for i in range(40):
            self.join(False, name=f"v{i}")
        self.assertEqual(len(self.e.hub.clients), hub.VIEWS_MAX)
        self.assertEqual(self.join(True, view=False, name="op").role, "operator")
        self.assertEqual(len(self.e.hub.clients), hub.VIEWS_MAX + 1)

    def test_drawn_words_are_reported_by_projectors_here_only(self):
        op = self.join(True, view=False, name="op")
        self.got(op)
        for c, n in ((self.join(True, name="here"), 1), (self.join(False, name="there"), 1)):
            self.e.post("sensor", client=c, name="reveal", data={"at": 5, "segs": [["s1", 0], "x", ["s1", "y"]]})
            self.assertEqual([m["data"] for m in self.got(op) if m["type"] == "status.reveal"],
                             [{"at": 5, "segs": [["s1", 0]]}] if c.local else [])


class Workers(unittest.TestCase):
    def test_in_order_and_one_slow_holds_only_itself(self):
        gate, a, b = threading.Event(), [], []
        slow = worker.Output("slow", lambda x: (gate.wait(5), a.append(x), True)[2], log=quiet)
        fast = worker.Output("fast", lambda x: (b.append(x), True)[1], log=quiet)
        t = time.time()
        for i in range(20):
            slow.put(i)
            fast.put(i)
        self.assertLess(time.time() - t, 0.5)
        self.assertTrue(until(lambda: b == list(range(20))))
        self.assertEqual(a, [])
        self.assertEqual(slow.state()["waiting"], 20)
        gate.set()
        self.assertTrue(until(lambda: a == list(range(20))))

    def test_coalesce_keeps_the_place_and_the_newest(self):
        gate, got = threading.Event(), []
        o = worker.Output("x", lambda x: (gate.wait(5), got.append(x), True)[2], coalesce=True, log=quiet)
        o.put("first", key="0")
        until(lambda: o.state()["waiting"] == 1 and not o._q)
        for k, v in (("a", 1), ("b", 1), ("a", 2)):
            o.put((k, v), key=k)
        gate.set()
        self.assertTrue(until(lambda: len(got) == 3))
        self.assertEqual(got, ["first", ("a", 2), ("b", 1)])

    def test_latest(self):
        gate, got = threading.Event(), []
        o = worker.Output("x", lambda x: (gate.wait(5), got.append(x), True)[2], latest=True, log=quiet)
        o.put(0)
        until(lambda: not o._q)
        for i in range(1, 6):
            o.put(i)
        gate.set()
        self.assertTrue(until(lambda: len(got) == 2))
        self.assertEqual(got, [0, 5])

    def test_full_drops_the_oldest_and_counts(self):
        gate, got = threading.Event(), []
        o = worker.Output("x", lambda x: (gate.wait(5), got.append(x), True)[2], maxlen=3, log=quiet)
        o.put(0)
        until(lambda: not o._q)
        for i in range(1, 8):
            o.put(i)
        gate.set()
        self.assertTrue(until(lambda: len(got) == 4))
        self.assertEqual((got, o.state()["dropped"]), ([0, 5, 6, 7], 4))

    def test_no_answer_is_tried_again_in_order_a_refusal_is_not(self):
        answers, got = [None, None, True, False, True], []
        o = worker.Output("x", lambda x: (got.append(x), answers.pop(0))[1], retry_s=5, wait_s=0.01, log=quiet)
        for i in range(3):
            o.put(i)
        self.assertTrue(until(lambda: len(got) == 5))
        self.assertEqual(got, [0, 0, 0, 1, 2])
        self.assertTrue(until(lambda: (o.state()["sent"], o.state()["failed"]) == (2, 1)))

    def test_it_is_not_tried_for_ever(self):
        got = []
        o = worker.Output("x", lambda x: (got.append(x), None)[1], retry_s=0.1, wait_s=0.02, log=quiet)
        o.put(1)
        self.assertTrue(until(lambda: o.state()["failed"] == 1))
        self.assertLess(len(got), 12)

    def test_the_newest_is_tried_until_it_is_taken_and_gives_way_at_once(self):
        got, up = [], []
        o = worker.Output("x", lambda x: (got.append(x), True if up else None)[1], latest=True, retry_s=60, wait_s=0.02, log=quiet)
        o.put("show")
        self.assertTrue(until(lambda: got.count("show") > 2))
        o._wait_s = 30                                       # however long it would wait
        o.put("hide")
        self.assertTrue(until(lambda: "hide" in got, 2))
        n = len(got)
        up.append(1)
        o.put("show")
        self.assertTrue(until(lambda: o.state()["sent"] == 1))
        self.assertEqual(got[n:], ["show"])

    def test_it_is_tried_ever_more_rarely(self):
        waits, o = [], worker.Output("x", lambda x: None, latest=True, retry_s=0.5, wait_s=0.01, log=quiet)
        real = o._cond.wait_for
        o._cond.wait_for = lambda f, t=None: (waits.append(t), real(f, t))[1]
        o.put(1)
        self.assertTrue(until(lambda: o.state()["failed"] == 1))
        self.assertEqual(waits[:4], [0.01, 0.02, 0.04, 0.08])

    def test_a_clear_gives_up_what_it_made_moot(self):
        got = []
        o = worker.Output("x", lambda x: (got.append(x), True if x == "clear" else None)[1], retry_s=60, wait_s=0.02, log=quiet)
        o.put("old")
        until(lambda: got)
        o.put("older")
        o.drop_waiting()
        o.put("clear")
        self.assertTrue(until(lambda: "clear" in got))
        self.assertNotIn("older", got)

    def test_a_crash_is_one_item(self):
        got = []

        def send(x):
            got.append(x)
            if x == 1:
                raise RuntimeError("x")
            return True
        o = worker.Output("x", send, log=quiet)
        for i in range(3):
            o.put(i)
        self.assertTrue(until(lambda: got == [0, 1, 2]))


class Each(unittest.TestCase):
    def test_web_text_only_when_on(self):
        got = []
        w = web.WebText(lambda p: (got.append(p), True)[1], log=quiet)
        w.caption({"cap": "s1", "text": "a", "kind": "final", "lang": "en"}, {"web": True})
        w.caption({"cap": "s2", "text": "b", "kind": "final"}, {})
        w.clear()
        self.assertTrue(until(lambda: {"action": "clear"} in got))
        self.assertNotIn("s2", [p.get("id") for p in got])

    def test_what_was_said_waits_for_a_website_that_can_keep_it_apart(self):
        got, can = [], None
        w = web.WebText(lambda p: (got.append(p["id"]), True)[1], log=quiet, apart=lambda: can)
        def line(cap, **a):
            w.caption({"cap": cap, "text": "a", "kind": "final", "lang": "en"}, {"web": True, **a})
        line("r1", beside=True)                          # it has not answered yet
        can = False
        line("r2", beside=True)
        line("r3")                                       # the website's only language
        can = True
        line("r4", beside=True)
        self.assertTrue(until(lambda: got == ["r3", "r4"]), got)

    def test_the_beginning_of_a_long_one_goes_to_the_website_and_nowhere_else(self):
        """aron/pipeline/early.py. ProPresenter's box and YouTube's track take whole lines."""
        web_, pp, yt = [], [], []
        outs = [web.WebText(lambda p: (web_.append(p), True)[1], log=quiet), youtube.YouTube(lambda *a: yt.append(a[1])),
                propresenter.ProPresenter(lambda t: (pp.append(t), (True, None))[1], lambda: (True, None), log=quiet)]
        for kind, text in (("early", "A rich man"), ("final", "A rich man had a steward.")):
            for o in outs:
                o.caption({"cap": "s1", "text": text, "kind": kind, "lang": "en", "on": ["pp"]}, {"web": True})
            self.assertTrue(until(lambda: web_ and web_[-1]["text"] == text))         # noqa: B023
        self.assertEqual([(p["id"], p["text"], p["done"]) for p in web_], [("s1", "A rich man", False), ("s1", "A rich man had a steward.", True)])
        self.assertTrue(until(lambda: pp), pp)
        self.assertEqual((pp, yt), (["A rich man had a steward."], ["A rich man had a steward."]))

    def test_the_website_gets_every_caption_after_it_was_down(self):
        """Drill D2: however long the host was away, it catches up in order."""
        up, got, now = [], [], [0.0]
        w = web.WebText(lambda p: (got.append(p["id"]), True)[1] if up else None, log=quiet)
        w.out._clock, w.out._wait_s = (lambda: now[0]), 0.01
        for i in range(1, 6):
            w.caption({"cap": f"s{i}", "text": f"line {i}", "kind": "final"}, {"web": True})
            now[0] += 30                                 # two and a half minutes with no answer
        time.sleep(0.1)
        up.append(1)
        self.assertTrue(until(lambda: got == ["s1", "s2", "s3", "s4", "s5"]), got)

    def test_propresenter_takes_lines_and_edits_not_fixes(self):
        got = []
        p = propresenter.ProPresenter(lambda t: (got.append(t), (True, None))[1], lambda: (got.append("hide"), (True, None))[1], log=quiet)
        for kind, text, on in (("final", "one", ["0", "pp"]), ("fix", "one!", ["pp"]), ("final", "no", ["0"]), ("final", "no", None),
                               ("final", "one", ["pp"]), ("edit", "ONE", ["pp"])):
            p.caption({"cap": "s1", "text": text, "kind": kind, **({"on": on} if on is not None else {})}, {})
            until(lambda: p.out.state()["waiting"] == 0)
        p.clear()
        self.assertTrue(until(lambda: got == ["one", "ONE", "hide"]), got)

    def test_following_the_mic_it_takes_no_text(self):
        got = []
        p = propresenter.ProPresenter(lambda t: (got.append(t), (True, None))[1], lambda: (True, None), follow_mic=True, log=quiet)
        p.caption({"cap": "s1", "text": "x", "kind": "final", "on": ["pp"]}, {})
        time.sleep(0.05)
        self.assertEqual(got, [])

    def test_following_the_mic_a_clear_leaves_the_box_up(self):
        """Issue 167: the captions in it are wiped by the wall's own clear; the box stayed down."""
        got = []
        p = propresenter.ProPresenter(lambda t: (True, None), lambda: (got.append("hide"), (True, None))[1], follow_mic=True, log=quiet)
        p.clear()
        time.sleep(0.05)
        self.assertEqual((got, p.out.state()["waiting"]), ([], 0))

    def test_the_typewriter_is_handed_each_line(self):
        class T:
            got = []

            def commit(self, t):
                self.got.append(t)

            def clear(self):
                self.got.append("clear")
        p = propresenter.ProPresenter(lambda t: (True, None), lambda: (True, None), T(), log=quiet)
        p.caption({"cap": "s1", "text": "a", "kind": "final", "on": ["pp"]}, {})
        p.caption({"cap": "s2", "text": "b", "kind": "final", "on": ["pp"]}, {})
        p.clear()
        self.assertEqual(T.got, ["a", "b", "clear"])

    def test_youtube_is_given_everything(self):
        got = []
        youtube.YouTube(lambda *a: got.append(a)).caption({"cap": "s1", "text": "a", "kind": "fix", "lang": "en", "t": 5}, {})
        self.assertEqual(got, [("s1", "a", "en", 5)])

    def test_youtube_takes_its_language_whatever_band_that_is_in(self):
        """YouTube's one track is CT_YOUTUBE_LANG's. Which band a language is in turns with who
        speaks: by the first band alone its captions came and went (2026-12-15)."""
        got = []
        y = youtube.YouTube(lambda *a: got.append(a))
        for c in ({"cap": "s1", "text": "Good morning", "lang": "en", "band": 0}, {"cap": "s2", "text": "Bună dimineața", "lang": "ro", "band": 1},
                  {"cap": "s3", "text": "Welcome", "lang": "en", "band": 1}, {"cap": "s4", "text": "no language said", "band": 1}):
            y.caption({**c, "kind": "final"}, {})
        self.assertEqual([(cap, lang) for cap, _, lang, _ in got], [("s1", "en"), ("s2", "ro"), ("s3", "en")])
        with mock.patch.object(youtube, "CT_YOUTUBE_LANG", "en"):
            self.assertEqual([youtube._yt_lang_ok(x) for x in ("en", "ro", "en-GB", None)], [True, False, True, True])


class Audio(unittest.TestCase):
    def setUp(self):
        self.clock, self.got = FakeClock(), []
        self.e = eng.Engine(self.clock, lambda s: hub.Hub(self.clock, s), log=quiet)
        self.w = web.WebAudio(self.e, lambda x: (self.got.append(x), True)[1], lambda b: b, 100, log=quiet)
        self.v = voice.Voice(self.e, lambda job, at: iter(()), log=quiet, web=self.w)

    def drain(self):
        while self.e.step():
            pass

    def speak(self, out, *data):
        for d in data:
            out.put(json.dumps({"type": "audio_chunk", "data": __import__("base64").b64encode(d).decode()}))

    def test_in_the_order_they_were_spoken(self):
        a, b = self.v.out("a", "s1"), self.v.out("b", "s2")
        self.speak(b, b"BB")
        b.put(None)
        self.drain()
        time.sleep(0.05)
        self.assertEqual(self.got, [])
        self.speak(a, b"A", b"A")
        a.put(None)
        self.drain()
        self.assertTrue(until(lambda: self.got == [("s1", b"AA"), ("s2", b"BB")]), self.got)

    def test_a_clip_the_website_did_not_take_is_kept_until_it_does(self):
        up, got = [], []
        w = web.WebAudio(self.e, lambda x: (got.append(x), True)[1] if up else None, lambda b: b, 100, log=quiet)
        w.out._wait_s = 0.01
        v = voice.Voice(self.e, lambda job, at: iter(()), log=quiet, web=w)
        for cap, seg, data in (("a", "s1", b"A"), ("b", "s2", b"B")):
            o = v.out(cap, seg)
            self.speak(o, data)
            o.put(None)
            self.drain()
        time.sleep(0.1)
        up.append(1)
        self.assertTrue(until(lambda: got == [("s1", b"A"), ("s2", b"B")]), got)

    def test_one_that_is_not_ready_holds_the_rest_only_so_long(self):
        a, b = self.v.out("a", "s1"), self.v.out("b", "s2")
        self.speak(b, b"B")
        b.put(None)
        self.drain()
        self.clock.advance(web.WebAudio.HOLD_S + 1)
        self.drain()
        self.assertTrue(until(lambda: self.got == [("s2", b"B")]))
        self.speak(a, b"A")
        a.put(None)
        self.drain()
        self.assertTrue(until(lambda: self.got[-1] == ("s1", b"A")))

    def test_nothing_spoken_too_big_or_not_for_the_web(self):
        for cap, seg, data in (("a", "s1", b""), ("b", "s2", b"x" * 200), ("c", None, b"C"), ("d", "s4", b"D")):
            o = self.v.out(cap, seg)
            if data:
                self.speak(o, data)
            o.put(None)
        self.drain()
        self.assertTrue(until(lambda: self.got))
        time.sleep(0.05)
        self.assertEqual(self.got, [("s4", b"D")])
        self.assertEqual(self.w._line, [])

    def test_phones_alone_each_language_in_its_order_none_waits_for_another(self):
        """Website › Speech in a language the room's voice is not saying (web.PhoneSpeech): each
        caption made whole and sent as its clip, a language's in the order they came."""
        slow, made = threading.Event(), []

        def make(text, params, lang):
            made.append((text, lang))
            if text == "hu 1":
                slow.wait(2)                                   # Hungarian's first takes its time
            return text.encode()
        p = web.PhoneSpeech(make, self.w.whole, log=quiet)
        for seg, text, lang in (("s1", "hu 1", "hu"), ("s2", "es 1", "es"), ("s3", "hu 2", "hu"), ("s4", "es 2", "es")):
            p.say(seg, text, lang, {"tts_provider": "soniox"})
        self.assertTrue(until(lambda: self.got == [("s2", b"es 1"), ("s4", b"es 2")]), self.got)   # Spanish goes on
        slow.set()
        self.assertTrue(until(lambda: self.got[2:] == [("s1", b"hu 1"), ("s3", b"hu 2")]), self.got)
        self.assertEqual((p.made, p.failed, p.dropped), (4, 0, 0))

    def test_phones_alone_a_failure_is_one_caption_and_a_clear_drops_what_waits(self):
        go, made = threading.Event(), []

        def make(text, params, lang):
            made.append(text)
            if text == "boom":
                raise RuntimeError("Soniox TTS 500")
            go.wait(2)
            return text.encode()
        p = web.PhoneSpeech(make, self.w.whole, log=quiet)
        p.say("s1", "boom", "es", {})
        p.say("s2", "one", "es", {})
        self.assertTrue(until(lambda: made == ["boom", "one"]))
        p.say("s3", "two", "es", {})                           # waiting behind "one"
        p.clear()                                              # Clear: "one" is moot, "two" is not made
        go.set()
        time.sleep(0.1)
        self.assertEqual((made, self.got, p.failed), (["boom", "one"], [], 1))

    def test_phones_alone_two_clips_are_made_at_a_time(self):
        """Soniox takes 7 voices at once for the whole account, and the room's comes first: five
        languages of phones asked for five at once (2026-12-15)."""
        go, now, most, lock = threading.Event(), [0], [0], threading.Lock()

        def make(text, params, lang):
            with lock:
                now[0] += 1
                most[0] = max(most[0], now[0])
            go.wait(2)
            with lock:
                now[0] -= 1
            return text.encode()
        p = web.PhoneSpeech(make, self.w.whole, log=quiet)
        for i, lang in enumerate(("ro", "hu", "es", "uk", "en")):
            p.say(f"s{i}", lang, lang, {})
        self.assertTrue(until(lambda: now[0] == web.PhoneSpeech.AT_ONCE))
        time.sleep(0.05)
        self.assertEqual(now[0], 2)
        go.set()
        self.assertTrue(until(lambda: len(self.got) == 5), self.got)
        self.assertEqual(most[0], 2)

    def test_phones_alone_far_behind_lets_the_oldest_go(self):
        go = threading.Event()
        p = web.PhoneSpeech(lambda text, params, lang: (go.wait(2), text.encode())[1], self.w.whole, log=quiet)
        n = web.PhoneSpeech.WAITING_MAX + 4
        for i in range(n):
            p.say(f"s{i}", f"t{i}", "ro", {})
        go.set()
        self.assertTrue(until(lambda: self.got and self.got[-1] == (f"s{n - 1}", f"t{n - 1}".encode())), self.got)   # the newest is said
        time.sleep(0.05)
        # WAITING_MAX waiting at most, and the one being made if the worker had taken it already
        self.assertIn(len(self.got), (web.PhoneSpeech.WAITING_MAX, web.PhoneSpeech.WAITING_MAX + 1))
        self.assertEqual(p.dropped + len(self.got), n)

    def test_a_clip_the_room_heard_shorter_comes_whole_in_its_place(self):
        """A translator's batch, three clips; the middle one said shorter in the room: the website
        gets the batch in order with that clip whole (aron/tts.py _say_whole), and the batch after
        it waits for it (HOLD_S at most), as for any caption not ready."""
        a, b = self.v.out("a", "s1"), self.v.out("b", "s2")
        self.speak(a, b"1")
        a.put(json.dumps({"type": "whole", "token": 5}))
        a.put(json.dumps({"type": "audio_chunk", "data": "c2hvcnQ=", "room": True}))      # "short", the room's
        self.speak(a, b"3")
        a.put(None)
        self.speak(b, b"B")
        b.put(None)
        self.drain()
        time.sleep(0.05)
        self.assertEqual(self.got, [])                                 # waiting for the whole clip
        self.e.post("voice_whole", token=5, data=b"2")
        self.drain()
        self.assertTrue(until(lambda: self.got == [("s1", b"123"), ("s2", b"B")]), self.got)

    def test_a_whole_clip_that_never_comes_holds_the_rest_only_so_long(self):
        a, b = self.v.out("a", "s1"), self.v.out("b", "s2")
        a.put(json.dumps({"type": "whole", "token": 6}))
        a.put(None)
        self.speak(b, b"B")
        b.put(None)
        self.drain()
        self.clock.advance(web.WebAudio.HOLD_S + 1)
        self.drain()
        self.assertTrue(until(lambda: self.got == [("s2", b"B")]), self.got)
        self.e.post("voice_whole", token=6, data=b"")                  # it failed: nothing to send
        self.drain()
        time.sleep(0.05)
        self.assertEqual(self.got, [("s2", b"B")])
        self.assertEqual(self.w._line, [])


class Host:
    """A stand-in for the website's host."""

    def __init__(self, delay=0.0, status=200, location=None):
        self.delay, self.status, self.got, self.tokens = delay, status, [], []
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                time.sleep(outer.delay)
                outer.got.append(body)
                outer.tokens.append(self.headers.get("X-Publish-Token"))
                self.send_response(outer.status)
                if location:
                    self.send_header("Location", location)
                self.send_header("Content-Length", "0")
                self.end_headers()

            do_GET = do_POST

            def log_message(self, *a):
                pass
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()


@need_flask
class Served(unittest.TestCase):
    def server(self, **env):
        srv = load_server(**env)
        self.client = hub.Client("operator")
        srv.ENGINE.post("hello", client=self.client, hello={"protocol": 1, "client": "p", "topics": [], "since": None})
        return srv

    def put(self, srv, n, text, kind="final", **kw):
        srv.ENGINE.post("cmd", client=self.client, cid=f"{n}{kind}{text}", name="caption.put",
                        args={"cap": f"s{n}", "kind": kind, "text": text, **kw})

    def test_one_command_reaches_every_output(self):
        host = Host()
        with FakeProPresenter() as pp, tempfile.TemporaryDirectory() as folder:
            srv = self.server(CT_PUBLISH_URL=host.url + "/publish.php", CT_PUBLISH_TOKEN="t", CT_PROPRESENTER_URL=pp.url,
                              CT_PROPRESENTER_MESSAGE="M", CT_RECORD_DIR=folder)
            srv.ENGINE.post("cmd", client=self.client, cid="t", name="settings.set", args={"changes": {"projectors": {"0": ["en"], "pp": ["en"]}}})
            self.put(srv, 1, "Peace.", lang="en", src="Pace.", t=int(time.time() * 1000) - 2000, web=True, on=["0", "pp"])
            captions = lambda: [x for x in host.got if "id" in x]      # noqa: E731 -- not what the website is asked of its files
            self.assertTrue(until(lambda: captions() and pp.requests and srv._YT_LOG))
            self.assertEqual({k: captions()[0][k] for k in ("id", "text", "done", "lang", "src")},
                             {"id": "s1", "text": "Peace.", "done": True, "lang": "en", "src": "Pace."})
            self.assertEqual(pp.requests[0][2], [{"name": "Caption", "text": {"text": "Peace."}}])
            self.assertEqual(srv._YT_LOG["s1"]["text"], "Peace.")
            feed = srv.app.test_client().get("/caption-feed").get_json()
            self.assertEqual([s["text"] for s in feed["segs"]], ["Peace."])

    def test_a_slow_website_delays_nothing_else(self):
        host = Host(delay=3)
        with FakeProPresenter() as pp:
            srv = self.server(CT_PUBLISH_URL=host.url, CT_PUBLISH_TOKEN="t", CT_PROPRESENTER_URL=pp.url, CT_PROPRESENTER_MESSAGE="M")
            t = time.time()
            for i in range(1, 9):
                self.put(srv, i, f"line {i}", web=True, on=["0", "pp"])
            self.assertTrue(until(lambda: srv.WALL.rev >= 8 and pp.requests and pp.requests[-1][2][0]["text"]["text"] == "line 8"))
            self.assertLess(time.time() - t, 2)
            self.assertEqual(host.got, [])
            q = srv.parts.channel._pipe_status()["queues"]["web_text"]
            self.assertGreaterEqual(q["waiting"], 7)

    def test_what_the_website_does_not_answer_is_tried_again(self):
        """Its captions and its clips alike (#226): no answer is not a refusal."""
        srv = load_server(CT_PUBLISH_URL="http://127.0.0.1:9/publish.php", CT_PUBLISH_TOKEN="t")
        outs = srv.parts.channel.OUTPUTS
        self.assertIsNone(outs["web_text"].out._send({"id": "s1", "text": "x"}))
        self.assertIsNone(outs["web_audio"].out._send(("s1", b"\xff\xf3" + bytes(100))))

    def test_the_token_never_follows_a_redirect(self):
        other = Host()
        host = Host(status=307, location=other.url)
        srv = load_server(CT_PUBLISH_URL=host.url, CT_PUBLISH_TOKEN="secret")
        self.assertFalse(srv.parts.web._relay_post(host.url, {"id": "s1"}, "publish", 3))
        self.assertEqual(other.got, [])
        self.assertIn("redirects to 127.0.0.1", srv.parts.web._RELAY_HEALTH["publish"]["err"])

    def test_errors_do_not_carry_addresses(self):
        srv = load_server(CT_YOUTUBE_CAPTION_URL="http://127.0.0.1:9/cc?cid=SECRETCID", CT_YOUTUBE_LANG="en")
        ok, err = srv.parts.youtube._yt_post(0, "x")
        self.assertFalse(ok)
        self.assertNotIn("SECRET", err)


if __name__ == "__main__":
    unittest.main()
