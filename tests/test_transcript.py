"""The transcript on the server (aron/transcript.py): the engine decides a "none, fast" or Router
stream, and the wall, the voice, the record and the page's view follow."""
import json
import os
import re
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aron import engine as eng, health, hub, record, transcript         # noqa: E402
from aron.clock import FakeClock                                       # noqa: E402

S, S2 = "session-2026-11-26_10-00-00", "session-2026-11-26_11-00-00"


def src(text):
    return [{"text": " " + w, "is_final": True, "language": "ro", "confidence": .9, "start_ms": 10, "end_ms": 400} for w in text.split()]


def xl(text):
    return [{"text": " " + w, "is_final": True, "language": "en", "translation_status": "translation"} for w in text.split()]


def tentative(text):
    """Words Soniox is not sure of, which no caption is made of (room noise, a far voice)."""
    return [{"text": " " + w, "is_final": False, "language": "ro", "confidence": .3} for w in text.split()]


def hello(**kw):
    voice = kw.pop("voice", {"on": False})
    return {"engine": {"client": "A", "session": S, "first": True, "resumed": False, "seq": 0, "rows": 0, "caps": 0, "home": "",
                       "langs": ["en", "ro"], "model": "none-fast", "router": False, "auto_flip": True, "min_chars": 25, "ears": [],
                       "voice": voice, "out": {"web": True}, **kw}}


class Src:
    """A page's audio socket's Soniox stream: what the engine asked of it."""

    def __init__(self):
        self.did = []

    def __getattr__(self, name):
        if name in ("open", "shut", "finalize", "reopen", "end", "packet"):
            return lambda *a: self.did.append((name, *a))
        raise AttributeError(name)


class Wall:
    def __init__(self):
        self.put_, self.cleared = [], []

    def put(self, a):
        self.put_.append(a)

    def clear(self, upto=None):
        self.cleared.append(upto)


class Voice:
    def __init__(self):
        self.said, self.watchers = [], []

    def say(self, job):
        self.said.append(job)


class Mic:
    def __init__(self):
        self.mode, self.watchers, self.did = "speaking", [], []
        self.flat = 0.0

    def flat_for(self):
        return self.flat

    def state(self):
        return {"mode": self.mode}

    def move(self, mode, why="music"):
        self.mode, self.did = mode, [("mode", {"mode": mode, "why": why})]
        for fn in self.watchers:
            fn(self.state(), False)


class EveryEffect(unittest.TestCase):
    def test_the_engine_has_a_hand_for_each_the_pipeline_names(self):
        import inspect
        from aron.pipeline import core
        named = set(re.findall(r'\("(\w+)"', core.__doc__.split("Inputs are")[0]))
        self.assertGreater(len(named), 20)
        self.assertEqual({k for k in named if not hasattr(transcript.Transcript, "_fx_" + k)}, set())
        self.assertTrue(inspect.isfunction(transcript.Transcript._fx_draft))


class Base(unittest.TestCase):
    def setUp(self):
        self.clock, self.asked, self.history, self.journal = FakeClock(), [], [], []
        self.answers = {"route": {"route": False, "why": "", "ms": 5}, "quote": {"act": ""},
                        "translate": {"text": "The model's"}}
        self.e = eng.Engine(self.clock, lambda s: hub.Hub(self.clock, s), log=lambda *a, **k: None)
        self.rec = record.Record(self.e)
        self.wall, self.voice, self.mic = Wall(), Voice(), Mic()
        self.told = []
        self.health = health.Health(self.e, self.told.append)

        def provider(what):
            def ask(body, dropped):
                self.asked.append((what, body))
                return self.answers[what]
            return ask
        self.t = transcript.Transcript(
            self.e, self.wall, self.rec, self.voice, self.mic,
            {**{w: provider(w) for w in ("route", "quote", "translate")}, "history": self.history.append},
            env=lambda: {"quote_judge": "off"}, journal=lambda k, d: self.journal.append((k, d)), log=lambda *a, **k: None,
            run=lambda fn: fn(), health=self.health)
        self.page = hub.Client("operator")
        self.e.post("hello", client=self.page, hello={"protocol": 1, "client": "A", "topics": ["transcript", "log", "voice"], "since": None})
        self.drain()
        self.events()
        self.src, self.conn = Src(), 0

    def drain(self):
        while self.e.step():
            pass

    def events(self, kind=None):
        out = []
        while True:
            t = self.page.take(0)
            if t is None:
                return [m for m in out if kind is None or m["type"] == kind]
            m = json.loads(t)
            if "seq" in m and m["type"] not in ("ack", "welcome"):
                out.append({"type": m["type"], **(m.get("data") or {})})

    def open(self, src=None, **kw):
        self.e.post("audio", ev="open", src=src or self.src, hello=hello(**kw))
        self.drain()

    def heard(self, ev, src=None, **d):
        self.e.post("heard", src=src or self.src, conn=self.conn, ev=ev, **d)
        self.drain()

    def stream(self, tap="tap1"):
        """Soniox's stream for the source is open."""
        self.conn += 1
        self.heard("open", tap=tap)

    def say(self, *tokens):
        self.heard("msg", msg={"tokens": [t for ts in tokens for t in ts]}, audio=(1000.0, 20.0))

    def cmd(self, name, **args):
        self.e.post("cmd", client=self.page, cid=str(id(args)), name=name, args=args)
        self.drain()

    def caps(self):
        return [(a["cap"], a["kind"], a["text"]) for a in self.wall.put_]

    def issue(self, key):
        """What the light says of `key` now (aron/health.py), or None."""
        return self.health.get(key)


class Speaking(Base):
    def test_a_segment_becomes_a_caption_everywhere(self):
        self.open(voice={"on": True, "params": {"tts_provider": "soniox", "sx_voice": "v"}, "clauses": True, "delay_s": 12})
        self.assertEqual(self.src.did, [("open",)])
        self.stream()
        self.say(src("Una zi"))
        self.say(xl("One day"))
        self.assertEqual(self.caps(), [("s1", "final", "One day")])
        put = self.wall.put_[0]
        self.assertEqual((put["lang"], put["src"], put.get("web")), ("en", "Una zi", True))
        cap = self.events("transcript.caption")[-1]
        self.assertEqual((cap["cap"], cap["n"], cap["text"], cap["said"] != [], cap["voice"].startswith("v")), ("s1", 1, "One day", True, True))
        job = self.voice.said[0]
        self.assertEqual((job["cap"], job["seg"], job["text"], job["target_lang"], job["sx_voice"], "voice_due_s" in job),
                         (cap["voice"], "s1", "One day", "en", "v", True))
        row = self.rec.get(S)["rows"][0]
        self.assertEqual((row["src"], row["tgt"], row["by"], row["why"]), ("Una zi", "One day", "Soniox", "soniox"))
        self.assertTrue(self.events("transcript.state")[-1]["listening"] if self.events("transcript.state") else self.t.listening)

    def test_the_live_row_and_its_tail(self):
        self.open()
        self.stream()
        self.heard("msg", msg={"tokens": [*src("Una"), {"text": " zi", "language": "ro"}]}, audio=None)
        live = self.events("transcript.live")[-1]
        self.assertEqual((live["seq"], live["text"].strip(), live["tail"]), (1, "Una", " zi"))
        self.assertEqual(self.t.snapshot()["live"]["seq"], 1)

    def test_what_an_older_stream_says_is_not_read(self):
        self.open()
        self.stream()
        self.conn -= 1                                   # the stream before it
        self.say(src("Alta"), xl("Other"))
        self.assertEqual(self.caps(), [])

    def test_speak_off_says_nothing(self):
        self.open(voice={"on": False})
        self.stream()
        self.say(src("Una"), xl("One"))
        self.assertEqual((self.voice.said, "voice" in self.events("transcript.caption")[-1]), ([], False))


class TheRouter(Base):
    def test_kept_and_sent_on(self):
        self.open(router=True, model="gpt-6-sol")
        self.stream()
        self.say(src("Una"), xl("One"))
        self.assertEqual([w for w, _ in self.asked], ["route"])
        self.assertEqual(self.caps(), [("s1", "final", "One")])
        self.assertEqual(self.history[-1]["src"], "Una")                 # Soniox's, kept: the translator's context
        self.answers["route"] = {"route": True, "why": "misheard", "ms": 5}
        self.say(src("Doi"), xl("Two"))
        self.assertEqual([w for w, _ in self.asked], ["route", "route", "translate"])
        self.assertEqual(self.asked[-1][1]["flagged"], {"en": "Two", "why": "misheard"})
        self.assertEqual(self.caps()[-1], ("s2", "final", "The model's"))
        cap = self.events("transcript.caption")[-1]
        self.assertEqual(cap["by"], "gpt-6-sol")
        self.assertEqual(self.t.state()["router"]["sent"], 1)

    def test_a_check_that_never_answers_keeps_sonioxs(self):
        self.open(router=True, model="gpt-6-sol")
        self.stream()
        self.t._run = lambda fn: None                    # the provider's answer never comes
        self.say(src("Una"), xl("One"))
        self.assertEqual(self.caps(), [])
        self.clock.advance(1.3)
        self.drain()
        self.assertEqual(self.caps(), [("s1", "final", "One")])
        self.assertEqual(self.rec.get(S)["rows"][0]["route"], {"timeout": True})

    def test_an_answer_for_another_sessions_pipeline_is_not_taken(self):
        self.open(router=True, model="gpt-6-sol")
        self.stream()
        self.t._run = lambda fn: None
        self.say(src("Una"), xl("One"))
        self.open(src=Src(), session=S2, router=True, model="gpt-6-sol")
        self.e.post("said", gen=1, call=1, data={"route": False})
        self.drain()
        self.assertEqual(self.caps(), [])


class TheMic(Base):
    def test_a_mute_shuts_the_stream_and_the_unmute_opens_it(self):
        self.open()
        self.stream()
        self.mic.move("singing")
        self.drain()
        self.assertEqual(self.src.did[-1], ("shut",))
        self.say(src("Cântăm"), xl("We sing"))           # what was on its way as it was shut
        self.assertEqual(self.caps(), [])
        self.mic.move("speaking", "")
        self.drain()
        self.assertEqual(self.src.did[-1], ("open",))
        self.stream()
        self.say(src("Una"), xl("One"))
        self.assertEqual(self.caps(), [("s1", "final", "One")])

    def test_started_while_muted(self):
        self.mic.move("singing")
        self.open()
        self.assertEqual(self.src.did, [("shut",)])


class Sockets(Base):
    def test_stop(self):
        self.open()
        self.stream()
        self.say(src("Una zi"))
        self.e.post("audio", ev="stop", src=self.src, why="stop")
        self.drain()
        self.assertFalse(self.t.listening)
        self.assertEqual(self.rec.get(S)["rows"][0]["src"], "Una zi")    # what was heard and never translated
        self.assertIn(("shut",), self.src.did)

    def test_a_page_that_goes_away_has_stopped_after_a_while(self):
        self.open()
        self.stream()
        self.e.post("audio", ev="close", src=self.src)
        self.drain()
        self.assertEqual((self.t.listening, self.src.did[-1]), (True, ("end",)))
        self.clock.advance(transcript.GONE_S)
        self.drain()
        self.assertEqual((self.t.listening, self.t.state()["stopped"]), (False, "the page went away"))

    def test_and_one_that_comes_back_carries_on(self):
        self.open()
        self.stream()
        self.say(src("Una"))
        self.e.post("audio", ev="close", src=self.src)
        self.drain()
        again = Src()
        self.open(src=again, first=False)
        self.assertEqual(again.did, [("open",)])
        self.clock.advance(transcript.GONE_S + 1)
        self.drain()
        self.assertTrue(self.t.listening)
        self.src = again
        self.stream()
        self.say(src("zi"), xl("One day"))
        self.assertEqual(self.caps(), [("s1", "final", "One day")])       # what was heard before is kept

    def test_the_newest_socket_wins(self):
        self.open()
        other = Src()
        self.open(src=other)
        self.assertEqual((self.src.did[-1], other.did), (("end",), [("open",)]))

    def test_a_server_that_restarted_goes_on_from_the_pages_numbers(self):
        self.open(first=False, rows=5, seq=7, caps=3)
        self.stream()
        self.say(src("Una"), xl("One"))
        self.assertEqual(self.caps(), [("s4", "final", "One")])
        rows = self.rec.get(S)["rows"]
        self.assertEqual((len(rows), rows[-1]["n"], rows[-1]["seq"]), (6, 6, 8))
        self.assertEqual(rows[0], {})                    # the page fills in what came before

    def test_rows_the_engine_wrote_stand(self):
        self.open()
        self.stream()
        self.say(src("Una"), xl("One"))
        self.cmd("record.put", id=S, new=True, rows=[[0, {"n": 1, "tgt": "stale"}]])
        self.assertEqual(self.rec.get(S)["rows"][0]["tgt"], "One")

    def test_a_soniox_stream_that_fails(self):
        self.open()
        self.stream()
        self.heard("lost", why="socket closed", tries=1, wait_ms=1000)
        log = self.events("log")
        self.assertEqual(log[-1]["msg"], "Soniox stream lost (socket closed) — reconnecting in 1 s (try 1)")
        self.assertEqual(self.t.state()["stream"]["state"], "reconnecting")
        self.stream()
        self.assertEqual(self.t.state()["stream"]["state"], "live")

    def test_a_session_left_running_stops(self):
        self.open()
        self.stream()
        self.clock.advance(transcript.IDLE_MIN * 60 + 20)
        self.drain()
        self.assertEqual((self.t.listening, self.t.state()["stopped"]), (False, "idle"))

    def test_an_input_dead_flat_for_twenty_minutes_stops(self):
        self.open()
        self.stream()
        self.say(src("Una"), xl("One"))
        self.mic.flat = transcript.FLAT_MIN * 60 - 1
        self.clock.advance(20)
        self.drain()
        self.assertTrue(self.t.listening)
        self.mic.flat = transcript.FLAT_MIN * 60 + 1
        self.clock.advance(20)
        self.drain()
        self.assertEqual((self.t.listening, self.t.state()["stopped"]), (False, "flat"))

    def test_held_with_sound_coming_in_it_waits_three_hours(self):
        self.open()
        self.stream()
        self.say(src("Una"), xl("One"))
        self.mic.move("singing")
        self.assertTrue(self.t.pipe.held)
        self.clock.advance((transcript.IDLE_MIN - 10) * 60)
        self.drain()
        self.assertTrue(self.t.listening)
        self.clock.advance(11 * 60)
        self.drain()
        self.assertEqual((self.t.listening, self.t.state()["stopped"]), (False, "idle"))


class LeftRunning(Base):
    """2026-12-06: a session left running listened to an empty church for 15 hours, Soniox ending
    its stream at its five-hour limit three times; the old rule (no word of any kind for 3 h)
    never fired. Captions count now, the check also runs from Soniox's messages, and the
    length limit with nothing said for an hour ends it."""

    def stopped(self):
        return self.t.listening, self.t.state().get("stopped")

    def test_words_that_never_make_a_caption_do_not_keep_it_listening(self):
        self.open()
        self.stream()
        self.say(src("Una"), xl("One"))
        for _ in range(transcript.IDLE_MIN // 10):         # a tentative word every 10 minutes
            self.clock.advance(600)
            self.drain()
            self.say(tentative("mm"))
        self.clock.advance(30)
        self.drain()
        self.assertEqual(self.stopped(), (False, "idle"))
        self.assertEqual(self.issue("stopped")["level"], "warn")
        self.assertIn("listening stopped by itself: nothing captioned for 3 h", [m["msg"] for m in self.events("log")])

    def test_the_check_runs_from_sonioxs_messages_when_its_timer_has_gone(self):
        self.open()
        self.stream()
        self.say(src("Una"), xl("One"))
        self.e.cancel("transcript idle")                   # whatever stopped it, it is gone
        self.clock.advance(transcript.IDLE_MIN * 60 + 20)
        self.drain()
        self.assertTrue(self.t.listening)
        self.say()                                         # Soniox's next message, words or not
        self.assertEqual(self.stopped(), (False, "idle"))

    def test_sonioxs_length_limit_with_nothing_said_for_an_hour_ends_it(self):
        self.open()
        self.stream()
        self.say(src("Una"), xl("One"))
        self.clock.advance((transcript.LONG_QUIET_MIN + 1) * 60)
        self.drain()
        self.assertTrue(self.t.listening)
        self.heard("lost", why="Audio is too long.", tries=1, wait_ms=1000)
        self.assertEqual(self.stopped(), (False, "idle"))
        self.assertEqual(self.src.did[-1], ("shut",))      # no reconnect

    def test_sonioxs_length_limit_in_a_long_service_reconnects(self):
        self.open()
        self.stream()
        for k in range(60):                                # five hours, a caption every five minutes
            self.clock.advance(300)
            self.drain()
            self.say(src(f"Una {k}."), xl(f"One {k}."))       # punctuated: bare words reopen the stream
        self.heard("lost", why="Audio is too long.", tries=1, wait_ms=1000)
        self.assertTrue(self.t.listening)
        self.assertEqual(self.issue("stream")["level"], "error")
        self.stream()
        self.assertIsNone(self.issue("stream"))

    def test_a_quiet_stretch_is_said_and_unsaid(self):
        self.open()
        self.stream()
        self.say(src("Una"), xl("One"))
        self.clock.advance((transcript.QUIET_WARN_MIN + 1) * 60)
        self.drain()
        self.assertEqual(self.issue("quiet")["level"], "warn")
        self.say(src("Doi"), xl("Two"))
        self.clock.advance(10)
        self.drain()
        self.assertIsNone(self.issue("quiet"))

    def test_held_is_not_quiet_and_letting_go_starts_the_clock_again(self):
        self.open()
        self.stream()
        self.say(src("Una"), xl("One"))
        self.mic.move("singing")
        self.clock.advance(170 * 60)
        self.drain()
        self.assertIsNone(self.issue("quiet"))             # a choir set is not a quiet stretch
        self.mic.move("speaking", "speaker back")
        self.clock.advance(20 * 60)
        self.drain()
        self.assertTrue(self.t.listening)                  # 190 min since the caption, 20 since the hold
        self.assertIsNone(self.issue("quiet"))

    def test_start_again_clears_why_it_stopped(self):
        self.open()
        self.stream()
        self.clock.advance(transcript.IDLE_MIN * 60 + 20)
        self.drain()
        self.assertEqual(self.stopped(), (False, "idle"))
        self.open(src=Src())
        self.assertIsNone(self.issue("stopped"))


class TheOperator(Base):
    def test_clear(self):
        self.open()
        self.stream()
        self.say(src("Una"), xl("One"))
        self.cmd("transcript.clear", upto=0)
        self.assertEqual(self.wall.cleared, [1])                         # the captions it made, gone from the wall
        self.assertEqual(self.t.snapshot()["rows"], [])
        self.say(src("Doi"), xl("Two"))
        self.assertEqual(self.t.snapshot()["rows"][0]["tgt"], "Two")
        self.assertEqual(len(self.rec.get(S)["rows"]), 2)                # the record keeps every row

    def test_clear_the_wall_alone(self):
        self.open()
        self.stream()
        self.say(src("Una"), xl("One"))
        self.cmd("transcript.clear", upto=4, wall=True)
        self.assertEqual((self.wall.cleared, len(self.t.snapshot()["rows"])), ([4], 1))

    def test_swap(self):
        self.open()
        self.stream()
        self.cmd("direction.swap")
        self.assertEqual(self.t.state()["direction"], "ro")
        self.assertFalse(self.t.state()["auto_flip"])

    def test_start_fresh(self):
        self.open()
        self.stream()
        self.say(src("Una"), xl("One"))
        self.cmd("session.new", id=S)
        self.assertEqual((self.t.sid, self.t.snapshot()["rows"]), (None, []))


class TheVoice(Base):
    def test_a_failing_voice_is_on_the_light_until_one_speaks(self):
        self.open(voice={"on": True, "params": {}})
        self.stream()
        self.say(src("Una"), xl("One"))
        self.say(src("Doi"), xl("Two"))
        one, two = (j["cap"] for j in self.voice.said)
        for fn in self.voice.watchers:
            fn(one, None, False, "ElevenLabs TTS 401: invalid api key")
        self.drain()
        self.assertEqual(self.issue("voice")["level"], "error")
        self.assertIn("401", self.issue("voice")["text"])
        for fn in self.voice.watchers:
            fn(two, {"ttfb_ms": 200})
        self.drain()
        self.assertIsNone(self.issue("voice"))

    def test_its_timings_go_on_the_row(self):
        self.open(voice={"on": True, "params": {}})
        self.stream()
        self.say(src("Una"), xl("One"))
        vcap = self.voice.said[0]["cap"]
        self.clock.advance(0.5)
        for fn in self.voice.watchers:
            fn(vcap, {"in_ms": 3, "ttfb_ms": 300, "queue_ms": 2})
        self.clock.advance(1)
        for fn in self.voice.watchers:
            fn(vcap, None, True, "")
        v = self.rec.get(S)["rows"][0]["voice"]
        self.assertEqual((v["first"], v["in"], v["ttfb"], v["queue"], v["end"]), (500, 3, 300, 2, 1500))

    def test_each_clips_note_is_on_its_row(self):
        self.open(voice={"on": True, "params": {}})
        self.stream()
        self.say(src("Una"), xl("One"))
        self.say(src("Doi"), xl("Two"))
        one, two = (j["cap"] for j in self.voice.said)
        said = {"chars": 120, "behind": 8.2, "ms": 1300, "now": 70, "said": "Shorter.", "imp": 2.4}
        left = {"chars": 17, "behind": 14.1, "imp": 0.8, "left": True}
        for fn in self.voice.watchers:
            fn(one, {"ttfb_ms": 300})
            fn(one, None, True, "", [said])
            fn(two, None, False, "", [left])
        self.drain()
        rows = self.rec.get(S)["rows"]
        self.assertEqual(rows[0]["voice"]["clips"], [said])
        self.assertEqual(rows[1]["voice"]["clips"], [left])
        self.assertNotIn("err", rows[1]["voice"])
        self.assertIsNone(self.issue("voice"))                    # left out is not failing

    def test_the_players_queue_paces_it(self):
        self.open(voice={"on": True, "params": {}})
        self.e.post("sensor", client=self.page, name="voice.player", data={"queued_s": 2.5, "held_s": 1})
        self.drain()
        self.stream()
        self.say(src("Una"), xl("One"))
        self.assertEqual(self.voice.said[0]["voice_lag"], 3.5)


class TheJournal(Base):
    def test_its_inputs_replay_to_the_same(self):
        from aron.pipeline.core import Pipeline
        from aron.pipeline.model import Config
        self.open(router=True, model="gpt-6-sol")
        self.stream()
        self.say(src("Una"), xl("One"))
        self.mic.move("singing")
        self.drain()
        new = [d for k, d in self.journal if k == "pipe_new"][0]
        p = Pipeline(Config(**new["cfg"]), new["home"], new["caps"])
        p.lines, p._seq = new["lines"], new["seq"]
        fx = []
        for k, d in self.journal:
            if k == "pipe":
                fx += p.handle(d["now"], d["wall"], d["what"], **d["data"])
        self.assertEqual([e[3] for e in fx if e[0] == "caption"], ["One"])
        self.assertEqual(p.rows[1].j["route"]["sent"], False)


if __name__ == "__main__":
    unittest.main()


from unittest import mock                                               # noqa: E402

from support import load_server, need_flask                            # noqa: E402


@need_flask
class Server(unittest.TestCase):
    def load(self, **env):
        return load_server(**env)

    def test_a_service_through_the_real_sockets(self):
        """Soniox's words go to the engine, the caption to the wall and the page's view, and
        nothing comes down the audio socket but its first word."""
        import requests
        import threading
        from websockets.sync.client import connect
        from websockets.sync.server import serve
        from werkzeug.serving import make_server
        srv = self.load()
        heard = []

        def soniox(ws):
            heard.append(ws.request.headers.get("Authorization"))
            heard.append(json.loads(ws.recv()))
            ws.recv()                                      # audio
            ws.send(json.dumps({"tokens": src("Una zi")}))
            ws.send(json.dumps({"tokens": xl("One day")}))
            try:
                while True:
                    ws.recv()
            except Exception:                              # noqa: BLE001 -- it was shut
                pass
        fake = serve(soniox, "127.0.0.1", 0)
        httpd = make_server("127.0.0.1", 0, srv.app, threaded=True)
        for server in (fake, httpd):
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.shutdown)
        base = f"127.0.0.1:{httpd.server_port}"
        with mock.patch.object(srv, "SONIOX_WS_URL", f"ws://127.0.0.1:{fake.socket.getsockname()[1]}"), \
                mock.patch.object(srv, "HAS_SONIOX_KEY", True), mock.patch.dict(os.environ, {"SONIOX_API_KEY": "k"}), \
                mock.patch.object(srv, "_page_gone_later", lambda gen: None):
            with connect(f"ws://{base}/ws") as ws, connect(f"ws://{base}/stt-stream") as page:
                ws.send(json.dumps({"type": "hello", "protocol": 1, "client": "A", "topics": ["transcript"], "since": None}))
                page.send(json.dumps({**hello(), "hints": ["en", "ro"], "translate_to": "auto", "sample_rate": 16000}))
                self.assertEqual(json.loads(page.recv(timeout=5)), {"engine": True})
                page.send(b"\0" * 3200)
                caption = None
                end = time.time() + 5
                while caption is None and time.time() < end:
                    m = json.loads(ws.recv(timeout=5))
                    if m.get("type") == "transcript.caption":
                        caption = m["data"]
                self.assertEqual((caption["cap"], caption["text"], caption["n"]), ("s1", "One day", 1))
                feed = requests.get(f"http://{base}/caption-feed?since=0", timeout=5).json()
                self.assertEqual([(s["id"], s["text"]) for s in feed["segs"]], [("s1", "One day")])
                self.assertEqual(srv.RECORD.get(S)["rows"][0]["src"], "Una zi")
                # The key goes with the connection, never in a message (Soniox refuses that from
                # 2027-01-15): in the handshake's Authorization header, not in the start request.
                self.assertEqual(heard[0], "Bearer k")
                self.assertNotIn("api_key", heard[1])
                self.assertNotIn("k", heard[1].values())
                self.assertEqual(heard[1]["translation"], {"type": "two_way", "language_a": "en", "language_b": "ro"})
                with self.assertRaises(TimeoutError):
                    page.recv(timeout=0.3)                 # no tokens come down
                page.send(json.dumps({"type": "page", "engine": {**hello()["engine"], "router": True, "model": "gpt-6-sol"}}))
                end = time.time() + 5
                while not srv.parts.channel.TRANSCRIPT.pipe.cfg.router and time.time() < end:
                    time.sleep(0.02)
                self.assertEqual((srv.parts.channel.TRANSCRIPT.pipe.cfg.router, srv.parts.channel.TRANSCRIPT.pipe.cfg.model), (True, "gpt-6-sol"))
                page.send(json.dumps({"type": "stop", "why": "stop"}))
            end = time.time() + 5
            while srv.parts.channel.TRANSCRIPT.listening and time.time() < end:
                time.sleep(0.02)
            self.assertFalse(srv.parts.channel.TRANSCRIPT.listening)


class TheTranslatorsTurn(Base):
    def test_a_translators_stream_ends_the_engines_at_once(self):
        self.open()
        self.stream()
        self.say(src("Una zi"))
        self.e.post("audio", ev="other", src=None, hello={})
        self.drain()
        self.assertEqual((self.t.listening, self.t.state()["stopped"]), (False, "a translator's stream"))
        self.assertEqual(self.rec.get(S)["rows"][0]["src"], "Una zi")

    def test_and_after_it_the_engine_goes_on_from_the_pages_rows(self):
        self.open()
        self.stream()
        self.say(src("Una"), xl("One"))
        self.e.post("audio", ev="other", src=None, hello={})
        self.drain()
        self.cmd("record.put", id=S, new=True, rows=[[1, {"n": 2, "seq": 9, "tgt": "the page's"}]])
        self.open(src=Src(), rows=2, seq=9, caps=5)
        self.conn += 1
        self.e.post("heard", src=self.t.src, conn=self.conn, ev="open", tap="t2")
        self.drain()
        self.e.post("heard", src=self.t.src, conn=self.conn, ev="msg", msg={"tokens": src("Doi") + xl("Two")}, audio=None)
        self.drain()
        rows = self.rec.get(S)["rows"]
        self.assertEqual([(r["n"], r.get("tgt")) for r in rows], [(1, "One"), (2, "the page's"), (3, "Two")])
        self.assertEqual((rows[2]["seq"], self.caps()[-1][0]), (10, "s6"))
        more = [d for k, d in self.journal if k == "pipe_more"]
        self.assertEqual(more[0]["lines"][0]["tgt"], "the page's")


class ATranslator(Base):
    """A translator's stream is the engine's too (Phase 9c): its calls answered line by line, its
    batch's voice riding on the call."""

    def setUp(self):
        super().setUp()
        self.runs, self.bodies, self.lines = [], [], []

        def stream(body, dropped):
            self.bodies.append(body)
            self.dropped = dropped
            if isinstance(self.lines, Exception):
                raise self.lines
            return iter(self.lines)
        self.t._providers["translate_stream"] = stream
        self.t._run = self.runs.append                   # each call made when the test says

    def unit(self, **voice):
        self.open(model="gpt-6-sol", router=False, langs=["en"], **voice)
        self.stream()
        self.say(src("Domnul este păstorul meu."))

    def answer(self, *lines):
        self.lines = list(lines)
        self.runs.pop(0)()
        self.drain()

    def test_it_is_the_engines(self):
        self.assertTrue(transcript.decides(hello(model="gpt-6-sol")))
        self.assertFalse(transcript.decides({"hints": ["en"]}))

    def test_what_waits_for_the_translator_is_told(self):
        """The header's "· 1 waiting": a unit queued behind a call still out, until the next
        call takes it."""
        self.unit()
        self.say(src("Nimic nu-mi va lipsi."))
        self.say(src("El mă paște în pășuni verzi."))
        self.assertEqual(max(m["waiting"] for m in self.events() if m["type"] == "transcript.state"), 1)
        self.answer({"type": "final", "text": "The Lord is my shepherd.", "seconds": .6})
        self.assertEqual(self.t.state()["waiting"], 0)

    def test_a_unit_its_answer_its_caption_and_its_row(self):
        self.unit()
        self.answer({"type": "delta", "text": "The Lord is "}, {"type": "final", "text": "The Lord is my shepherd.", "seconds": .6})
        self.assertEqual(self.bodies[0]["text"], "Domnul este păstorul meu.")
        self.assertEqual(self.caps(), [("s1", "partial", "The Lord is "), ("s1", "final", "The Lord is my shepherd.")])
        got = self.events()
        self.assertEqual([m for m in got if m["type"] == "transcript.draft"][-1]["text"], "The Lord is ")
        cap = [m for m in got if m["type"] == "transcript.caption"][-1]
        self.assertEqual((cap["text"], cap["editable"], cap["voiced"], "voice" in cap), ("The Lord is my shepherd.", True, False, False))
        row = self.rec.get(S)["rows"][0]
        self.assertEqual((row["tgt"], row["by"], row["why"], row["mt_s"]), ("The Lord is my shepherd.", "gpt-6-sol", "translator", .6))

    def test_its_voice_rides_on_the_call_and_is_told_first(self):
        self.unit(voice={"on": True, "params": {"tts_provider": "soniox", "sx_voice": "v"}, "clauses": True, "delay_s": 12})
        told = self.events("transcript.voice")[-1]
        self.answer({"type": "final", "text": "The Lord is my shepherd."})
        body = self.bodies[0]
        self.assertEqual((body["tts"], body["voice_cap"], body["sx_voice"], "voice_due_s" in body), (True, told["voice"], "v", True))
        self.assertEqual((told["cap"], told["n"], told["lang"]), ("s1", 1, "en"))
        self.assertTrue(self.events("transcript.caption")[-1]["voiced"])
        self.assertEqual(self.voice.said, [])            # not a second time

    def test_a_call_that_never_began_ends_its_voice_and_is_sent_again(self):
        self.unit(voice={"on": True, "params": {}})
        vid = self.events("transcript.voice")[-1]["voice"]
        self.lines = RuntimeError("no connection")
        self.runs.pop(0)()
        self.drain()
        done = [m for m in self.events("voice.done") if m["cap"] == vid]
        self.assertEqual((len(done), done[0]["spoke"]), (1, False))
        self.clock.advance(.3)
        self.drain()
        self.assertEqual(len(self.runs), 1)              # sent once more

    def test_silent_for_4_seconds_it_is_given_up(self):
        self.unit()
        self.clock.advance(4.1)
        self.drain()
        self.assertTrue(self.dropped.is_set() if hasattr(self, "dropped") else self.t._calls == {})
        self.assertIn("resending", self.events("transcript.failed")[-1]["text"])

    def test_an_edit_is_made_everywhere(self):
        self.unit()
        self.answer({"type": "final", "text": "The Lord is my sheperd."})
        self.cmd("transcript.edit", cap="s1", text="The Lord is my shepherd.")
        self.assertEqual(self.caps()[-1], ("s1", "edit", "The Lord is my shepherd."))
        row = self.rec.get(S)["rows"][0]
        self.assertEqual((row["tgt"], row["edits"][0]["from"]), ("The Lord is my shepherd.", "The Lord is my sheperd."))
        self.assertEqual(self.t.snapshot()["editable"], {1: "s1"})

    def test_what_soniox_finalised_where_wet_ink_sent_otherwise(self):
        self.open(model="gpt-6-sol", router=False, langs=["en"])
        self.stream()
        self.heard("msg", msg={"tokens": [{"text": " " + w, "language": "ro"} for w in "Vorbesc foarte sincer acum.".split()]}, audio=None)
        self.say(src("Vorbesc foarte sincere acum."))
        self.assertEqual(self.events("transcript.revised")[-1], {"type": "transcript.revised", "seq": 1, "text": "Vorbesc foarte sincere acum."})


class AfterARestart(Base):
    def test_the_page_is_asked_for_the_rest_of_the_record_first(self):
        self.open(first=False, rows=2, seq=2, caps=2)
        self.stream()
        self.say(src("Trei"), xl("Three"))
        self.assertEqual(self.put(rows=[[0, {"n": 1}]]), "unknown")       # the page sends it all
        self.assertEqual(self.put(new=True, rows=[[0, {"n": 1, "tgt": "One"}], [1, {"n": 2, "tgt": "Two"}], [2, {"n": 3, "tgt": "stale"}]]), "ok")
        self.assertEqual([r.get("tgt") for r in self.rec.get(S)["rows"]], ["One", "Two", "Three"])

    def put(self, **a):
        self.page.clear() if hasattr(self.page, "clear") else None
        self.events()
        self.e.post("cmd", client=self.page, cid=str(id(a)), name="record.put", args={"id": S, **a})
        self.drain()
        out = None
        while True:
            t = self.page.take(0)
            if t is None:
                return out
            m = json.loads(t)
            if m["type"] == "ack":
                out = m.get("error") or "ok"


class Numbering(Base):
    def test_its_captions_go_on_from_the_pages_count(self):
        """The page counts its captions from the time it loaded, so no id is used twice across
        reloads, sessions and restarts: the engine goes on from that count."""
        self.open(caps=1_795_704_156_514)
        self.stream()
        self.say(src("Una"), xl("One"))
        self.assertEqual(self.caps(), [("s1795704156515", "final", "One")])

    def test_a_page_opened_again_counts_from_later_and_the_engine_goes_past_it(self):
        self.open(caps=1000)
        self.stream()
        self.say(src("Una"), xl("One"))
        self.e.post("audio", ev="close", src=self.src)
        self.drain()
        self.open(src=Src(), first=True, caps=5000)       # reloaded: its count began at its load
        self.src = self.t.src
        self.cmd("transcript.clear", upto=5000, wall=True)
        self.stream()
        self.say(src("Doi"), xl("Two"))
        self.assertEqual(self.caps()[-1], ("s5001", "final", "Two"))
        more = [d for k, d in self.journal if k == "pipe_more"]
        self.assertEqual(more[-1]["caps"], 5000)


class TheReverseShadow(Base):
    """A session through the engine, journalled for real, and run again by the page's own code
    beside the port (validation/scripts/pipeline_replay.py --engine)."""

    def test_the_pages_code_does_as_the_engine_did(self):
        import tempfile
        from aron import journal
        from mic_page import MiniRacer
        if MiniRacer is None or not os.path.isdir(os.path.join(ROOT, "validation", "scripts")):
            self.skipTest("needs mini-racer and validation/")
        sys.path.insert(0, os.path.join(ROOT, "validation", "scripts"))
        import pipeline_replay
        tmp = tempfile.mkdtemp(prefix="aron-reverse-")
        j = journal.Journal(lambda: tmp, "test")
        j.session(S)
        self.t._journal = lambda k, d: j.add(k, **d)
        self.answers["route"] = {"route": False, "why": "", "ms": 5}
        self.open(router=True, model="gpt-6-sol")
        self.stream()

        def words(*pairs):
            for ro, en in pairs:
                self.clock.advance(0.7)
                self.say(src(ro))
                self.clock.advance(0.3)
                self.say(xl(en))
        words(("Una zi", "One day"), ("Doi", "Two"))
        self.answers["route"] = {"route": True, "why": "misheard", "ms": 5}
        words(("Trei", "Three"))
        self.answers["route"] = {"route": False, "why": "", "ms": 5}
        self.mic.move("singing")
        self.drain()
        self.clock.advance(5)
        self.mic.move("speaking", "")
        self.drain()
        self.clock.advance(0.5)
        self.stream()
        words(("Patru", "Four"))
        self.heard("lost", why="socket closed", tries=1, wait_ms=1000)
        self.clock.advance(1.5)
        self.stream()
        words(("Patru și", "Four and"))
        self.e.post("audio", ev="close", src=self.src)                  # the page reloaded: its new socket opens at once
        self.drain()
        self.clock.advance(0.4)
        self.open(src=Src(), first=True, router=True, model="gpt-6-sol")
        self.src = self.t.src
        self.clock.advance(0.2)
        self.stream()
        words(("Cinci", "Five"))
        self.cmd("transcript.clear", upto=0)
        self.cmd("direction.swap")
        words(("Șase", "Six"))
        self.e.post("audio", ev="other", src=None, hello={})            # a translator's turn
        self.drain()
        self.cmd("record.put", id=S, new=True, rows=[[len(self.rec.get(S)["rows"]), {"n": len(self.rec.get(S)["rows"]) + 1, "src": "a", "tgt": "b"}]])
        self.clock.advance(2)
        self.open(src=Src(), first=False, rows=len(self.rec.get(S)["rows"]), router=True, model="gpt-6-sol")
        self.src = self.t.src
        self.clock.advance(0.3)
        self.stream()
        words(("Șapte", "Seven"))
        self.e.post("audio", ev="stop", src=self.src, why="stop")
        self.drain()
        j.close()
        got = pipeline_replay.engined(os.path.join(tmp, S))
        self.assertEqual([w for w, _ in got], [None], got)
        self.assertIn("8 captions", got[0][1])

    def test_a_translators_session_too(self):
        import tempfile
        from aron import journal
        from mic_page import MiniRacer
        if MiniRacer is None or not os.path.isdir(os.path.join(ROOT, "validation", "scripts")):
            self.skipTest("needs mini-racer and validation/")
        sys.path.insert(0, os.path.join(ROOT, "validation", "scripts"))
        import pipeline_replay
        tmp = tempfile.mkdtemp(prefix="aron-reverse-")
        j = journal.Journal(lambda: tmp, "test")
        j.session(S)
        self.t._journal = lambda k, d: j.add(k, **d)
        runs = []
        self.t._providers["translate_stream"] = lambda body, dropped: iter([{"type": "delta", "text": "[t] "},
                                                                            {"type": "final", "text": "[t] " + body["text"], "seconds": .4}])
        self.t._run = runs.append
        self.open(router=False, model="gpt-6-sol", langs=["en"])
        self.stream()

        def unit(ro):
            self.clock.advance(0.7)
            self.say(src(ro))
            self.clock.advance(0.5)
            self.drain()
            while runs:
                runs.pop(0)()
                self.drain()
        unit("Domnul este păstorul meu.")
        unit("Nu voi duce lipsă de nimic.")
        self.mic.move("singing")
        self.drain()
        self.clock.advance(5)
        self.mic.move("speaking", "")
        self.drain()
        self.clock.advance(0.5)
        self.stream()
        unit("El mă paște în pășuni verzi.")
        self.cmd("transcript.edit", cap="s2", text="I shall not want.")
        self.heard("lost", why="socket closed", tries=1, wait_ms=1000)
        self.clock.advance(1.5)
        self.stream()
        unit("Îmi înviorează sufletul meu.")
        self.cmd("transcript.clear", upto=0)
        unit("Mă povățuiește pe cărările drepte.")
        self.e.post("audio", ev="stop", src=self.src, why="stop")
        self.drain()
        j.close()
        got = pipeline_replay.engined(os.path.join(tmp, S))
        self.assertEqual([w for w, _ in got], [None], got)
        self.assertIn("5 captions", got[0][1])
        self.assertEqual(self.rec.get(S)["rows"][1]["edits"][0]["to"], "I shall not want.")


class LostStreamAdvice(unittest.TestCase):
    def test_what_to_do_about_it(self):
        from aron.transcript import _advice
        for why, do in (("socket closed", "the network"), ("Audio data decode timeout", "the network"),
                        ("Incorrect API key provided. You can get an API key at https://console.soniox.com", ".env"),
                        ("Organization balance exhausted. Please either add funds manually or enable autopay.", "console.soniox.com")):
            self.assertIn(do, _advice(why), why)
