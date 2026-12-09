"""The voice on the channel: aron/voice.py, /translate's voice_cap, voice.say."""
import json
import os
import sys
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aron import engine as eng, hub, voice                           # noqa: E402
from aron.clock import FakeClock                                     # noqa: E402
from support import load_server, need_flask                          # noqa: E402


def line(**kw):
    return json.dumps({"type": "audio_chunk", **kw}) + "\n"


class Web:
    """aron/outputs/web.py WebAudio's side, recorded."""
    def __init__(self):
        self.calls, self.filled = [], []

    def opened(self, cap, seg):
        self.calls.append(("opened", cap, seg))

    def slice(self, cap, data):
        self.calls.append(("slice", cap))

    def done(self, cap):
        self.calls.append(("done", cap))

    def hole(self, cap):
        self.calls.append(("hole", cap))
        return [None]

    def fill(self, place, data):
        place[0] = data
        self.filled.append(data)


class VoiceRules(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.e = eng.Engine(self.clock, lambda snap: hub.Hub(self.clock, snap), log=lambda *a, **k: None)
        self.prepared = []
        self.v = voice.Voice(self.e, self.prepare, log=lambda *a, **k: None)
        self.e.command("voice.say", self.v.say)
        self.lines = {}

    def prepare(self, job, at):
        self.prepared.append(job["cap"])
        got = self.lines.get(job["cap"], [])
        if isinstance(got, Exception):
            raise got
        return iter(got)

    def join(self, since=None):
        c = hub.Client("operator")
        self.e.post("hello", client=c, hello={"protocol": 1, "client": "p", "topics": ["voice"], "since": since})
        self.drain()
        return c

    def drain(self):
        while self.e.step():
            pass

    def got(self, c):
        self.drain()
        out = []
        while True:
            t = c.take(0)
            if t is None:
                return out
            m = json.loads(t)
            if m["type"].startswith("voice") or m["type"] == "ack":
                out.append((m["type"][6:] or "ack", m.get("data") or m))

    def say(self, c, cap, text="hi"):
        self.e.post("cmd", client=c, cid=cap, name="voice.say", args={"cap": cap, "text": text})
        self.drain()

    def settle(self, n):
        end = time.time() + 3
        while time.time() < end and len(self.prepared) < n:
            time.sleep(0.01)
        time.sleep(0.05)
        self.drain()

    def test_audio_then_exactly_one_done(self):
        self.v.start()
        c = self.join()
        self.lines["a"] = [line(seq=0, data="QQ==", text="hi", in_ms=3), line(seq=1, data="QQ==", last=True)]
        self.say(c, "a")
        self.settle(1)
        ev = [(k, d) for k, d in self.got(c) if k in ("audio", "done")]
        self.assertEqual([k for k, _ in ev], ["audio", "audio", "done"])
        self.assertEqual([d.get("i") for _, d in ev], [0, 1, None])
        self.assertEqual(ev[0][1]["in_ms"], 3)
        self.assertTrue(ev[2][1]["spoke"])

    def test_nothing_spoken_an_error_and_a_crash_still_end(self):
        self.v.start()
        c = self.join()
        self.lines = {"none": [], "err": [json.dumps({"type": "error", "error": "quota"})], "boom": RuntimeError("x")}

        def broken():
            yield line(seq=0, data="QQ==")
            raise RuntimeError("x")
        self.lines["half"] = broken()
        for cap in ("none", "err", "boom", "half"):
            self.say(c, cap)
        self.settle(4)
        done = {d["cap"]: d for k, d in self.got(c) if k == "done"}
        self.assertEqual({k: (d["spoke"], bool(d.get("err"))) for k, d in done.items()},
                         {"none": (False, False), "err": (False, True), "boom": (False, True), "half": (True, True)})

    def test_each_clips_note_ends_its_caption_and_is_never_audio(self):
        self.v.start()
        c = self.join()
        ends = []
        self.v.watchers.append(lambda cap, line, *end: ends.append((cap, end)) if line is None else None)
        left = {"chars": 17, "behind": 14.2, "imp": 0.9, "left": True}
        said = {"chars": 120, "behind": 2.0, "imp": 2.4}
        self.lines["a"] = [json.dumps({"type": "note", **left}) + "\n"]
        self.lines["b"] = [line(seq=0, data="QQ==", last=True), json.dumps({"type": "note", **said}) + "\n"]
        self.say(c, "a")
        self.say(c, "b")
        self.settle(2)
        ev = [(k, d) for k, d in self.got(c) if k in ("audio", "done")]
        self.assertEqual([(k, d["cap"]) for k, d in ev], [("done", "a"), ("audio", "b"), ("done", "b")])
        done = {d["cap"]: d for k, d in ev if k == "done"}
        self.assertEqual((done["a"]["spoke"], done["a"]["notes"]), (False, [left]))
        self.assertEqual((done["b"]["spoke"], done["b"]["notes"]), (True, [said]))
        self.assertNotIn("err", done["a"])
        self.assertEqual(ends, [("a", (False, "", [left])), ("b", (True, "", [said]))])

    def test_the_website_gets_a_clip_whole_in_its_place_not_the_rooms_shorter_one(self):
        web = Web()
        self.v = voice.Voice(self.e, self.prepare, log=lambda *a, **k: None, web=web)
        self.e.command("voice.say", self.v.say)
        self.v.start()
        c = self.join()
        self.lines["a"] = [json.dumps({"type": "whole", "token": 7}) + "\n",
                           line(seq=0, data="QQ==", room=True, last=True),          # the room's shorter line
                           json.dumps({"type": "note", "chars": 90, "now": 50}) + "\n"]
        self.e.post("cmd", client=c, cid="a", name="voice.say", args={"cap": "a", "text": "hi", "web": True, "seg": "s1"})
        self.drain()
        self.settle(1)
        ev = [(k, d) for k, d in self.got(c) if k in ("audio", "done")]
        self.assertEqual([k for k, _ in ev], ["audio", "done"])            # the room still hears its line
        self.assertNotIn("room", ev[0][1])
        self.assertEqual(web.calls, [("opened", "a", "s1"), ("hole", "a"), ("done", "a")])   # no slice from the room
        self.e.post("voice_whole", token=7, data=b"WHOLE")
        self.drain()
        self.assertEqual(web.filled, [b"WHOLE"])
        self.e.post("voice_whole", token=7, data=b"again")                   # once only
        self.drain()
        self.assertEqual(web.filled, [b"WHOLE"])

    def test_captions_reach_the_voice_in_the_order_they_came(self):
        c = self.join()
        for i in range(50):
            self.say(c, f"c{i}")
        self.v.start()
        self.settle(50)
        self.assertEqual(self.prepared, [f"c{i}" for i in range(50)])

    def test_one_slow_caption_does_not_hold_the_next(self):
        gate = threading.Event()

        def slow():
            gate.wait(5)
            yield line(seq=0, data="QQ==", last=True)
        self.lines = {"slow": slow(), "next": [line(seq=0, data="QQ==", last=True)]}
        self.v.start()
        c = self.join()
        self.say(c, "slow")
        self.say(c, "next")
        self.settle(2)
        self.assertEqual([d["cap"] for k, d in self.got(c) if k == "done"], ["next"])
        gate.set()
        time.sleep(0.1)
        self.assertEqual([d["cap"] for k, d in self.got(c) if k == "done"], ["slow"])

    def test_refusals(self):
        c = self.join()
        for args in ({}, {"cap": "", "text": "x"}, {"cap": "x" * 65, "text": "x"}, {"cap": 3, "text": "x"},
                     {"cap": "a", "text": ""}, {"cap": "a", "text": "x" * 5000}, {"cap": "a\n", "text": "x"}):
            with self.assertRaises(ValueError, msg=args):
                self.v.say(args)
        self.say(c, "a")
        with self.assertRaises(ValueError):
            self.v.say({"cap": "a", "text": "again"})
        for i in range(voice.OPEN_MAX):
            try:
                self.v.say({"cap": f"x{i}", "text": "x"})
            except ValueError as e:
                self.assertIn("behind", str(e))
        self.assertEqual(len(self.v._open), voice.OPEN_MAX)

    def test_a_page_that_was_away_gets_the_dones_but_not_the_audio(self):
        c = self.join()
        at = (self.e.hub.epoch, self.e.hub.seq)
        self.e.post("bye", client=c)
        o = self.v.out("a")
        for i in range(3):
            o.put(line(seq=i, data="QQ=="))
        o.put(None)
        self.drain()
        ev = self.got(self.join(since=at))
        self.assertEqual([k for k, _ in ev], ["done"])

    def test_audio_is_not_kept(self):
        self.join()
        o = self.v.out("a")
        for i in range(500):
            o.put(line(seq=i, data="Q" * 10000))
        self.drain()
        self.assertLess(sum(len(t or "") for _, _, t in self.e.hub._ring), 10000)

    def test_one_that_never_ends_is_ended(self):
        c = self.join()
        o = self.v.out("a")
        self.drain()
        self.clock.advance(voice.GIVE_UP_S + 1)
        self.assertEqual([k for k, _ in self.got(c)], ["done"])
        o.put(line(seq=0, data="QQ=="))
        o.put(None)
        self.assertEqual(self.got(c), [])

    def test_the_snapshot_says_what_is_still_open(self):
        self.v.out("a")
        self.drain()
        c = hub.Client("operator")
        self.e.post("hello", client=c, hello={"protocol": 1, "client": "q", "topics": ["voice"], "since": None})
        self.drain()
        c.take(0)
        self.assertEqual(json.loads(c.take(0))["data"], {"open": ["a"]})


@need_flask
class Served(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from werkzeug.serving import make_server
        cls.srv = load_server(SONIOX_API_KEY="x", CT_SX_VOICE_MODE="clips")
        cls.httpd = make_server("127.0.0.1", 0, cls.srv.app, threaded=True)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def setUp(self):
        from websockets.sync.client import connect
        self.ws = connect(f"ws://127.0.0.1:{self.httpd.server_port}/ws")
        self.addCleanup(self.ws.close)
        self.ws.send(json.dumps({"type": "hello", "protocol": 1, "client": "t", "topics": ["voice"], "since": None}))
        while json.loads(self.ws.recv(timeout=5))["type"] != "snapshot":
            pass
        self.hold = threading.Event()
        self.hold.set()
        self.said = []

        def voice_(text, stats=None, **kw):
            self.said.append(text)
            self.hold.wait(5)
            yield b"abc"
            yield b"def"

        def reply(*a, **k):
            yield "Peace to you. "
            yield "Amen."
        for name, val in (("synthesize_stream", voice_), ("_bump_usage", lambda **k: None)):
            p = mock.patch.object(self.srv.parts.tts, name, val)
            p.start()
            self.addCleanup(p.stop)

    def events(self, n_done=1, timeout=6):
        out, end = [], time.time() + timeout
        while time.time() < end and sum(m["type"] == "voice.done" for m in out) < n_done:
            m = json.loads(self.ws.recv(timeout=timeout))
            if m["type"].startswith("voice"):
                out.append(m)
        return out

    def test_say(self):
        self.ws.send(json.dumps({"type": "cmd", "cid": "1", "name": "voice.say", "args": {
            "cap": "t.1", "text": "Peace.", "target_lang": "en", "tts_provider": "soniox"}}))
        ev = self.events()
        self.assertEqual([m["type"] for m in ev], ["voice.audio", "voice.audio", "voice.done"])
        self.assertEqual(ev[0]["data"]["text"], "Peace.")
        self.assertIn("in_ms", ev[0]["data"])

    def answer(self, body):
        """A translator's answer as the engine reads it (server.py translate_lines)."""
        return [json.loads(x) for chunk in self.srv.parts.translate.translate_lines(body, time.monotonic(), self.srv.parts.channel.VOICE)
                for x in chunk.splitlines() if x.strip()]

    def test_an_empty_translate_ends_its_cap(self):
        self.answer({"text": "", "tts": True, "voice_cap": "t.3"})
        self.assertFalse(self.events()[-1]["data"]["spoke"])

    def translate(self, cap, **kw):
        return self.answer({"text": "Pace vouă. Amin.", "target_lang": "en", "model": "claude-haiku-4-5", "tts": True,
                            "tts_provider": "soniox", "voice_cap": cap, **kw})

    def patched(self, fn):
        p = mock.patch.object(self.srv.parts.translate, "claude_translate_stream", fn)
        p.start()
        self.addCleanup(p.stop)

    def test_a_translation_ends_at_final_and_is_spoken_on_the_socket(self):
        self.patched(lambda *a, **k: iter(["Peace to you. ", "Amen."]))
        self.hold.clear()                                  # the voice is stuck
        t = time.time()
        lines = self.translate("t.4")
        self.assertLess(time.time() - t, 3)                # the answer does not wait for it
        self.assertEqual(lines[-1]["type"], "final")
        self.assertNotIn("audio_chunk", [x["type"] for x in lines])
        self.hold.set()
        ev = [m for m in self.events() if m["data"]["cap"] == "t.4"]
        self.assertEqual(ev[-1]["type"], "voice.done")
        self.assertTrue(ev[-1]["data"]["spoke"])
        self.assertEqual("".join(m["data"].get("text") or "" for m in ev[:-1]).replace(" ", ""), "Peacetoyou.Amen.")
        self.assertEqual([m["data"]["i"] for m in ev[:-1]], list(range(len(ev) - 1)))

    def test_a_failed_translation_ends_its_cap_unspoken(self):
        def fails(*a, **k):
            raise RuntimeError("overloaded")
            yield
        self.patched(fails)
        self.assertEqual(self.translate("t.5")[-1]["type"], "error")
        self.assertFalse(self.events()[-1]["data"]["spoke"])

    def test_without_a_cap_nothing_changes(self):
        self.patched(lambda *a, **k: iter(["Peace to you."]))
        types = [x["type"] for x in self.translate(None)]
        self.assertEqual(types[-1], "audio_chunk")

    def test_a_bad_cap_is_refused(self):
        with self.assertRaises(ValueError):
            self.srv.parts.translate.translate_lines({"text": "x", "voice_cap": ""}, time.monotonic(), self.srv.parts.channel.VOICE)


if __name__ == "__main__":
    unittest.main()
