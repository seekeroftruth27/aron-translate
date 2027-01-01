"""The transcript on the server (aron/transcript.py): the engine decides a "none, fast" or Router
stream, and the wall, the voice, the record and the page's view follow."""
import json
import os
import re
import sys
import threading
import time
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aron import engine as eng, health, hub, record, transcript         # noqa: E402
from aron.clock import FakeClock                                       # noqa: E402
from aron.outputs import wall                                          # noqa: E402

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
        self.put_, self.cleared, self.own = [], [], []      # own: what was shown as it was said, to its language's readers

    def put(self, a):
        self.put_.append(a)

    def as_said(self, cap, lang, text, t=None, web=False, several=True, beside=False):
        self.own.append((cap, lang, text, web, several))
        self.beside = beside                            # the website has another language too

    def set_pace(self, a):
        self.pace = a

    def lay(self, screens):
        self.table = screens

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
        self.clock, self.asked, self.history, self.mended, self.journal = FakeClock(), [], [], [], []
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
            {**{w: provider(w) for w in ("route", "quote", "join", "translate")}, "history": self.history.append, "history_fix": self.mended.append},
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

    def stream(self, tap="tap1", **kw):
        """Soniox's stream for the source is open."""
        self.conn += 1
        self.heard("open", tap=tap, **kw)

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


class Phones:
    def __init__(self):
        self.said, self.cleared = [], 0

    def say(self, seg, text, lang, params):
        self.said.append((seg, text, lang, params.get("sx_voice")))

    def clear(self):
        self.cleared += 1


class EachLanguagesWebsite(Base):
    """The page says, language by language, what goes to the website (out.text, out.speech)."""
    ROOM = {"on": True, "params": {"tts_provider": "soniox", "sx_voice": "v"}, "clauses": False}

    def setUp(self):
        super().setUp()
        self.phones = self.t._phones = Phones()

    def one(self, **kw):
        self.open(**kw)
        self.stream()
        self.say(src("Una zi"), xl("One day"))

    def test_captions_only_in_the_languages_ticked_for_the_website(self):
        self.one(out={"web": True, "text": ["ro"], "speech": []})
        self.assertEqual((self.caps(), self.wall.put_[0].get("web")), ([("s1", "final", "One day")], None))
        self.t._page["out"] = {"web": True, "text": ["en"], "speech": []}
        self.say(src("Doi"), xl("Two"))
        self.assertTrue(self.wall.put_[-1]["web"])

    def test_the_room_voice_carries_the_phones_speech_when_it_says_that_language(self):
        self.one(voice=self.ROOM, out={"web": True, "text": ["en"], "speech": ["en"]})
        self.assertEqual((self.voice.said[0].get("web"), self.phones.said), (True, []))

    def test_speech_off_for_a_language_the_room_voice_says_sends_none(self):
        self.one(voice=self.ROOM, out={"web": True, "text": ["en"], "speech": []})
        self.assertEqual((self.voice.said[0].get("web"), self.phones.said), (None, []))

    def test_with_the_room_voice_off_the_phones_get_it_spoken_for_them(self):
        self.one(voice={"on": False, "params": {"sx_voice": "v"}}, out={"web": True, "text": ["en"], "speech": ["en"]})
        self.assertEqual((self.voice.said, self.phones.said), ([], [("s1", "One day", "en", "v")]))
        self.cmd("transcript.clear")
        self.assertEqual(self.phones.cleared, 1)                     # what was still to be told, not made

    def test_no_speech_for_a_language_whose_captions_are_not_there(self):
        """A phone plays a clip beside its caption: with the captions off it was made, paid for and
        never heard (2026-12-15)."""
        for voice in (self.ROOM, {"on": False, "params": {"sx_voice": "v"}}):
            self.one(voice=voice, out={"web": True, "text": [], "speech": ["en"]})
        self.assertEqual(([j.get("web") for j in self.voice.said], self.phones.said), ([None], []))

    def test_a_fix_goes_where_its_caption_went(self):
        """A full stop dropped, a quotation mark: with one or two languages a fix says no language,
        and the website never had it (2026-12-15)."""
        self.open(out={"web": True, "text": ["en"], "speech": []})
        self.stream()
        self.say(src("Una zi."), xl("One day."))
        self.t._page["out"] = {"web": True, "text": [], "speech": []}                 # switched off meanwhile
        self.say(src("și"), xl("and another day."))
        self.assertEqual([(a["cap"], a["kind"], a["text"], a["lang"], a.get("web")) for a in self.wall.put_],
                         [("s1", "final", "One day.", "en", True), ("s2", "final", "and another day.", "en", None),
                          ("s1", "fix", "One day", "en", True)])
        self.t._page["out"] = {"web": True, "text": ["en"], "speech": []}             # and on again: not one it never had
        self.say(src("și încă"), xl("and one more."))
        self.assertEqual([(a["cap"], a["kind"], a.get("web")) for a in self.wall.put_[3:]], [("s3", "final", True), ("s2", "fix", None)])

    def test_a_page_from_before_sends_the_room_voice_and_never_speech_of_its_own(self):
        self.one(voice=self.ROOM, out={"web": True})
        self.assertEqual((self.wall.put_[0].get("web"), self.voice.said[0].get("web")), (True, True))
        self.t._page["voice"] = {"on": False}
        self.say(src("Doi"), xl("Two"))
        self.assertEqual(self.phones.said, [])

    def test_a_voice_that_cannot_say_the_language_is_not_asked(self):
        self.t._can_say = lambda params, lang: lang != "en"
        self.one(voice={"on": False}, out={"web": True, "text": ["en"], "speech": ["en"]})
        self.assertEqual(self.phones.said, [])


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

    def test_the_model_writes_every_line(self):
        """Pace on Soniox. Nobody is asked first; the page names who wrote a line only where it was another; and a click corrects it."""
        self.open(every=True, model="gpt-6-sol", backups={"en": "claude-haiku-4-5"}, voice={"on": True, "params": {"tts_provider": "soniox", "sx_voice": "v"}})
        self.stream(base=0.0)
        self.say(src("Una"), xl("One"))
        self.assertEqual([(w, body["model"]) for w, body in self.asked], [("translate", "gpt-6-sol")])
        cap = self.events("transcript.caption")[-1]
        self.assertEqual((cap["text"], "by" in cap, cap["editable"], self.voice.said[0]["text"]), ("The model's", False, True, "The model's"))
        self.assertEqual(self.history[-1]["tgt"], "The model's")         # kept as it was shown
        self.assertEqual(self.t.snapshot()["editable"], {1: "s1"})
        self.cmd("transcript.edit", cap="s1", text="The first")
        self.assertEqual((self.caps()[-1], self.rec.get(S)["rows"][0]["tgt"]), (("s1", "edit", "The first"), "The first"))
        ask = self.t._providers["translate"]
        self.t._providers["translate"] = lambda body, dropped: {"text": "Haiku's"} if body["model"].startswith("claude") else (ask(body, dropped), {"error": "HTTP 500"})[1]
        self.say(src("Doi"), xl("Two"))
        self.assertEqual(self.events("transcript.caption")[-1]["by"], "claude-haiku-4-5")
        row = self.rec.get(S)["rows"][1]
        self.assertEqual((row["by"], row["late"]["why"], row["packets"][0]["by"]), ("claude-haiku-4-5", "HTTP 500", "claude-haiku-4-5"))
        self.assertIsNone(self.issue("translator.model"))                # once is nothing
        self.say(src("Trei"), xl("Three"))
        light = self.issue("translator.model")
        self.assertEqual((light["level"], light["text"]), ("warn", "gpt-6-sol is failing (HTTP 500). claude-haiku-4-5 writes its lines meanwhile"))
        self.t._providers["translate"] = ask
        self.say(src("Patru"), xl("Four"))
        self.assertEqual((self.caps()[-1][2], self.issue("translator.model")), ("The model's", None))
        self.assertIn("gpt-6-sol answers in time again", [x["msg"] for x in self.events("log")])

    def test_what_the_light_says_goes_with_the_service(self):
        self.answers["translate"] = {"error": "HTTP 401: no such key"}
        self.open(every=True, model="gpt-6-sol")                         # nobody to step in
        self.stream()
        for word in ("Una", "Doi"):
            self.say(src(word), xl("One"))
        self.assertEqual((self.caps()[-1][2], self.issue("translator.model")["text"]),
                         ("One", "gpt-6-sol is failing (HTTP 401: no such key). Soniox translates its lines meanwhile"))
        self.e.post("audio", ev="stop", src=self.src, why="stop")
        self.drain()
        self.assertIsNone(self.issue("translator.model"))

    def test_a_full_stop_in_mid_sentence_is_taken_off_everywhere(self):
        """The mark before a line comes with it, from the Model: on the wall, the page and the website, in the record, and in
        what the translator is told was said."""
        self.t._env = lambda: {"quote_judge": "off", "join_judge": "on"}
        self.answers.update(route={"route": False, "join": 1, "ms": 5}, translate={"text": "so that none went hungry.", "mark": ","})
        self.open(router=True, model="gpt-6-sol", voice={"on": True, "params": {"tts_provider": "soniox", "sx_voice": "v"}}, out={"web": True})
        self.stream()
        self.say(src("Le-a dat pâine."), xl("He gave them bread."))
        self.say(src("Ca nimeni să nu flămânzească."), xl("So that none went hungry."))
        self.assertEqual([(w, "join" in body) for w, body in self.asked], [("route", False), ("route", True), ("translate", False)])
        self.assertEqual(self.asked[-1][1]["flagged"]["before"], {"text": "He gave them bread.", "mark": ".", "quote": False})
        self.assertEqual(self.caps(), [("s1", "final", "He gave them bread."), ("s1", "fix", "He gave them bread,"), ("s2", "final", "so that none went hungry.")])
        self.assertEqual([c["text"] for c in self.events("transcript.caption") if c["kind"] == "fix"], ["He gave them bread,"])
        self.assertEqual([(m["src"], m["tgt"]) for m in self.mended], [("Le-a dat pâine.", "He gave them bread,")])
        self.assertEqual([(r["tgt"], r.get("went_up")) for r in self.rec.get(S)["rows"]], [("He gave them bread,", "He gave them bread."), ("so that none went hungry.", None)])
        self.assertEqual(self.rec.get(S)["rows"][1]["joins"][0]["did"], ["comma"])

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

    def test_what_to_do_about_it(self):
        self.open()
        self.stream()
        for why, do in (("socket closed", "the network"), ("Audio data decode timeout", "the network"),
                        ("Incorrect API key provided. You can get an API key at https://console.soniox.com", ".env"),
                        ("Organization balance exhausted. Please either add funds manually or enable autopay.", "console.soniox.com")):
            self.heard("lost", why=why, tries=1, wait_ms=1000)
            self.assertIn(why, self.issue("stream")["text"])
            self.assertIn(do, self.issue("stream")["hint"])
            self.stream()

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


class TapeSrc(Src):
    """One that keeps the page's audio, and begins a stream where the engine says (aron/soniox.py)."""
    since = None

    def follow(self, last):
        self.did.append(("follow", last))


class OneTape(Base):
    """The page's audio goes on from socket to socket, and so do its words (2026-12-15)."""

    def setUp(self):
        super().setUp()
        self.src = TapeSrc()

    def words(self, text, at):
        return [{"text": " " + w, "is_final": True, "language": "ro", "start_ms": at + 300 * k, "end_ms": at + 300 * k + 250} for k, w in enumerate(text.split())]

    def test_the_next_socket_goes_on_from_the_last_word_captioned(self):
        for closed in (True, False):                     # the page opens its next before or after the last one is known gone
            self.setUp()
            self.open()
            self.stream(base=0.0)
            self.say(self.words("Una zi", 1000), xl("One day"))
            self.say(self.words("două zile", 2000))      # final, and not translated yet
            if closed:
                self.e.post("audio", ev="close", src=self.src)
                self.drain()
            last, self.src = self.src, TapeSrc()
            self.open(first=False)
            self.assertEqual((self.src.did, self.src.since), ([("follow", last), ("open",)], 1880.0), closed)      # just before them
            self.stream(base=1880.0)
            self.say(self.words("două zile", 120), xl("two days"))
            self.assertEqual(self.caps(), [("s1", "final", "One day"), ("s2", "final", "two days")], closed)
            self.assertEqual([r["src"] for r in self.rec.get(S)["rows"]], ["Una zi", "două zile"], closed)

    def test_not_past_a_stop_nor_into_another_session(self):
        for stop, session in ((True, S), (False, S2)):
            self.setUp()
            self.open()
            self.stream(base=0.0)
            if stop:
                self.e.post("audio", ev="stop", src=self.src, why="stop")
            self.e.post("audio", ev="close", src=self.src)
            self.drain()
            self.src = TapeSrc()
            self.open(session=session)
            self.assertEqual((self.src.did[-1], [d for d in self.src.did if d[0] == "follow"], self.src.since), (("open",), [], 0.0), (stop, session))

    def test_what_the_last_socket_still_says_is_not_read(self):
        self.open()
        self.stream(base=0.0)
        last = self.src
        self.src = TapeSrc()
        self.open(first=False)
        self.heard("msg", src=last, msg={"tokens": self.words("Una zi", 1000) + xl("One day")}, audio=(1000.0, 20.0))
        self.assertEqual(self.caps(), [])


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
        self.events()
        self.cmd("transcript.clear")
        self.assertEqual(self.events("transcript.state")[-1]["from"], 2)      # in every window: nothing before it is shown
        self.assertEqual(self.wall.cleared, [1])                         # the captions it made, gone from the wall
        self.assertEqual(self.t.snapshot()["rows"], [])
        self.say(src("Doi"), xl("Two"))
        self.assertEqual(self.t.snapshot()["rows"][0]["tgt"], "Two")
        self.assertEqual(len(self.rec.get(S)["rows"]), 2)                # the record keeps every row

    def test_clear_the_wall_alone(self):
        self.open()
        self.stream()
        self.say(src("Una"), xl("One"))
        self.cmd("transcript.clear", wall=True)
        self.assertEqual((self.wall.cleared, len(self.t.snapshot()["rows"])), ([1], 1))

    def test_swap(self):
        self.open()
        self.stream()
        self.cmd("direction.swap")
        self.assertEqual(self.t.state()["direction"], "ro")
        self.assertFalse(self.t.state()["auto_flip"])

    def test_the_pages_hear_of_a_swap_at_once(self):
        """The page turns its own badge, and its settings (Auto off) go by the other socket: what it was
        told of those said the old direction, and the next word of it came with the next caption."""
        self.open(model="gpt-6-sol")
        self.stream()
        self.cmd("direction.swap")
        self.assertEqual([m["direction"] for m in self.events("transcript.state")][-1], "ro")
        self.cmd("direction.swap")
        self.assertEqual([m["direction"] for m in self.events("transcript.state")], ["en"])

    def test_a_held_row_heard_again_is_held_no_more(self):
        """A page opened later wrote the reason over the caption the row has since."""
        self.open()
        self.t._fx_held(3, "(not a language of this service)")
        self.assertEqual(self.t.snapshot()["held"], {3: "(not a language of this service)"})
        self.t._fx_held(3, "")
        self.assertEqual(self.t.snapshot()["held"], {})

    def test_start_fresh(self):
        self.open()
        self.stream()
        self.say(src("Una"), xl("One"))
        self.cmd("session.new", id=S)
        self.assertEqual((self.t.sid, self.t.snapshot()["rows"]), (None, []))


class OtherWindows(Base):
    """A window counts its captions from the moment it was opened. The server's are the ones made, and
    their numbers only rise, whichever window starts a service or clears it (2026-12-15)."""
    LATER = 1_781_000_000_000

    def setUp(self):
        super().setUp()
        self.real = wall.Wall(self.e)                    # the wall itself: what it takes, the screens and the website get
        self.t._wall = self.real

    def shown(self):
        return [(s["id"], s["text"]) for s in self.real.segs]

    def test_one_opened_later_clears_and_the_service_goes_on(self):
        """Its number was past every caption still to come: none reached a screen again."""
        for wall_alone in (False, True):
            self.open()
            self.stream()
            self.say(src("Una"), xl("One"))
            self.cmd("transcript.clear", upto=self.LATER, wall=wall_alone)
            self.assertEqual(self.shown(), [])
            self.say(src("Doi"), xl("Two"))
            self.assertEqual([text for _, text in self.shown()], ["Two"], wall_alone)

    def test_one_opened_earlier_takes_the_service_over(self):
        """It counted from below what the last window's service had wiped."""
        self.open(caps=self.LATER)
        self.stream()
        self.say(src("Una"), xl("One"))
        self.cmd("transcript.clear")
        older = Src()
        self.open(src=older, client="B", session="session-2026-11-25_11-00-00", caps=5)
        self.conn += 1
        self.heard("open", src=older, tap="tap2")
        self.e.post("heard", src=older, conn=self.conn, ev="msg", msg={"tokens": src("Doi") + xl("Two")}, audio=(1000.0, 20.0))
        self.drain()
        self.assertEqual(self.shown(), [(f"s{self.LATER + 2}", "Two")])


class TheSourceByHand(Base):
    """With Auto off the language spoken is the operator's, through a Start too. A Start begins at
    the first ticked, and until 2026-12-15 it undid a Swap made before it."""

    def test_it_is_kept_by_a_start(self):
        for auto, source, want in ((False, "ro", "ro"), (False, "en", "en"), (False, "xx", "en"), (False, 7, "en"), (True, "ro", "en")):
            self.setUp()
            self.open(model="gpt-6-sol", langs=["en", "ro"], auto_flip=auto, source=source)
            self.assertEqual((self.t.state()["direction"], self.t.state()["auto_flip"]), (want, auto), (auto, source))

    def test_and_by_a_server_started_again_in_mid_service(self):
        self.open(model="gpt-6-sol", langs=["en", "ro", "hu"], auto_flip=False, source="hu", first=False)
        self.assertEqual((self.t.state()["direction"], self.t.state()["bands"]), ("hu", ["ro", "en"]))

    def test_the_pages_next_socket_does_not_move_it(self):
        self.open(model="gpt-6-sol", langs=["en", "ro"], auto_flip=False, source="ro")
        self.cmd("direction.swap")
        self.open(src=Src(), model="gpt-6-sol", langs=["en", "ro"], auto_flip=False, source="ro", first=False)   # written before it heard
        self.assertEqual(self.t.state()["direction"], "en")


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

    def test_the_rows_end_where_the_voice_cut_its_clips(self):
        """In the record and on the page: a long sentence due before its full stop is said in two."""
        self.open(voice={"on": True, "params": {}})
        self.stream(base=0.0)
        self.say(src("Dacă iubești,"), xl("If you love,"))
        self.say(src("arăți calea."), xl("you show it."))
        one, two = (j["seg"] for j in self.voice.said)
        self.assertEqual([r["packets"][0].get("ends") for r in self.rec.get(S)["rows"]], [None, [12]])
        self.events()
        self.e.post("voice_clip", parts=[(one, 0, 12)])
        self.drain()
        self.assertEqual([(m["row"]["n"], m["row"]["packets"][0]["ends"]) for m in self.events("transcript.row")], [(1, [12])])
        self.e.post("voice_clip", parts=[(two, 0, 12)])      # as was thought: nothing to tell
        self.e.post("voice_clip", parts=[("s999", 0, 3)])    # of a service that is over
        self.drain()
        self.assertEqual(self.events("transcript.row"), [])
        self.assertEqual([r["packets"][0].get("ends") for r in self.rec.get(S)["rows"]], [[12], [12]])

    def test_the_players_queue_paces_it(self):
        self.open(voice={"on": True, "params": {}})
        self.e.post("sensor", client=self.page, name="voice.player", data={"queued_s": 2.5, "held_s": 1})
        self.drain()
        self.stream()
        self.say(src("Una"), xl("One"))
        self.assertEqual(self.voice.said[0]["voice_lag"], 3.5)


class TheVoicesTurn(Base):
    """The player comes to a caption, and the engine says when the voice says it (aron/pace.py)."""
    VOICE = {"on": True, "params": {}, "clauses": True, "delay_s": 12}

    def two(self, **kw):
        """Two sentences for the voice; -> their ids, and when he said the first word of the second (ms)."""
        self.open(voice={**self.VOICE, **kw})
        self.stream()
        self.say(src("Una"), xl("One."))
        self.say(src("Doi"), xl("Two."))
        one, two = (j["cap"] for j in self.voice.said)
        for fn in self.voice.watchers:
            fn(one, {"text": "One."})
            fn(two, {"text": "Two."})
        self.events()
        return one, two, self.t.paces[""]._caps[two][0]

    def ask(self, cap, queued=0, quiet=9, client=None, **kw):
        self.e.post("sensor", client=client or self.page, name="voice.next",
                    data={"cap": cap, "queued_s": queued, "rate": 1, "quiet_s": quiet, **kw})
        self.drain()
        return [{k: v for k, v in m.items() if k not in ("type", "cap")} for m in self.events("voice.turn") if m["cap"] == cap]

    def test_the_player_is_told_when(self):
        one, two, first = self.two()
        self.assertIsNotNone(first)
        self.assertEqual(self.ask(one), [{"lead": .3, "pace": 1}])
        self.assertEqual(self.ask(two, queued=2, quiet=0), [{"lead": .3, "pace": 1}])

    def test_with_steady_delay_it_waits(self):
        one, two, first = self.two(steady=True)
        self.assertEqual(self.ask(one), [{"wait": 1}])

    def test_one_far_too_late_is_left_out_and_the_log_says_so(self):
        one, two, first = self.two()
        late = 60 + .2 - 12 + (self.clock.wall_ms() - first) / 1000
        self.e.post("sensor", client=self.page, name="voice.next", data={"cap": one, "queued_s": 60, "rate": 1, "quiet_s": 0})
        self.drain()
        got = self.events()
        self.assertEqual([m for m in got if m["type"] == "voice.turn"],
                         [{"type": "voice.turn", "cap": one, "drop": True, "behind": round(late, 1)}])
        self.assertEqual([(m["level"], m["msg"]) for m in got if m["type"] == "log"],
                         [("warn", f"voice: left out a sentence, {late:.0f} s behind him")])

    def test_so_does_one_that_mattered_little(self):
        """Left out by the server's own reckoning, before it was made (aron/tts.py _fit)."""
        one, two, _ = self.two()
        for fn in self.voice.watchers:
            fn(one, None, False, "", [{"chars": 17, "behind": 14.2, "imp": .9, "left": True}, {"chars": 90, "behind": 8}])
        self.drain()
        self.assertEqual([m["msg"] for m in self.events("log")], ["voice: left out a sentence that mattered little, 14 s behind him"])

    def test_a_translators_too(self):
        self.open(model="gpt-6-sol", router=False, langs=["en"], voice=self.VOICE)
        self.stream()
        self.say(src("Domnul este păstorul meu."))
        vid = next(iter(self.t.paces[""]._caps))
        self.assertIsNotNone(self.t.paces[""]._caps[vid][0])
        self.assertEqual(self.ask(vid), [{"wait": 1}])       # its words are not known yet: a piece

    def test_the_wrong_questions(self):
        one, two, _ = self.two()
        for bad in ({"queued": "2"}, {"queued": -1}, {"quiet": None}, {"queued": True}, {"rate": 9e9}):
            self.assertEqual(self.ask(one, **bad), [], bad)
        self.assertEqual(self.ask(7), [])
        self.assertEqual(self.ask("v.none"), [{"lead": 0}])  # one it does not know goes straight on
        self.assertEqual(self.ask(one), [{"lead": .3, "pace": 1}])

    def test_a_start_begins_at_1x(self):
        self.two()
        self.t.paces[""].rate, self.t.paces[""].dropping = 1.2, True
        self.open(src=Src(), first=False)                    # the page's next socket: the service goes on
        self.assertEqual((self.t.paces[""].rate, self.t.paces[""].dropping), (1.2, True))
        self.e.post("audio", ev="stop", src=self.t.src, why="stop")
        self.drain()
        self.open(src=Src())
        self.assertEqual(self.t.paces, {})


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
        self._through_sockets({"en": "One day"})

    def test_two_targets_share_one_socket_until_a_guest_needs_two(self):
        # A pair is translated both ways by one stream. A guest in Romanian, which it translates into
        # neither, opens a stream into each, and they hear the guest from the first word.
        self._through_sockets({"en": "Dear brothers, we greet you.", "es": "Queridos hermanos, os saludamos."},
                              said="Dragi frați vă salutăm din biserica noastră")

    def _through_sockets(self, targets, said="Una zi"):
        import requests
        import threading
        from websockets.sync.client import connect
        from websockets.sync.server import serve
        from werkzeug.serving import make_server
        srv = self.load()
        heard, auth = [], []

        def soniox(ws):
            auth.append(ws.request.headers.get("Authorization"))
            config = json.loads(ws.recv())
            heard.append(config)
            ws.recv()                                      # audio
            if config["translation"]["type"] == "two_way":    # a language of neither: written down, not translated
                ws.send(json.dumps({"tokens": [dict(t, translation_status="none") for t in src(said)]}))
            else:
                lang = config["translation"]["target_language"]
                ws.send(json.dumps({"tokens": src(said)}))
                ws.send(json.dumps({"tokens": said_in(targets[lang], lang) + [dict(text="<end>", is_final=True)]}))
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
                ws.send(json.dumps({"type": "cmd", "cid": "targets", "name": "settings.set",
                                    "args": {"changes": {"langs": ",".join(targets)}}}))
                while json.loads(ws.recv(timeout=5)).get("cid") != "targets":
                    pass
                page.send(json.dumps({"client": "A", "sample_rate": 16000, "hints": ["en", "ro"], "source": "en"}))
                self.assertEqual(json.loads(page.recv(timeout=5)), {"engine": True})
                page.send(b"\0" * 3200)
                captions = []
                end = time.time() + 5
                while len(captions) < len(targets) and time.time() < end:
                    m = json.loads(ws.recv(timeout=5))
                    if m.get("type") == "transcript.caption":
                        captions.append(m["data"])
                self.assertCountEqual([(c["text"], c["n"]) for c in captions], [(text, 1) for text in targets.values()])
                feed = requests.get(f"http://{base}/caption-feed?since=0", timeout=5).json()
                self.assertEqual([(s["id"], s["text"]) for s in feed["segs"]], [(c["cap"], c["text"]) for c in captions])
                rec = srv.RECORD.get(srv.RECORD.last)
                self.assertEqual(rec["config_start"]["Source language"], "Auto-detect")
                self.assertEqual(rec["config_start"]["Soniox streams"], 1)
                # The key goes with the connection, never in a message (Soniox refuses that from
                # 2027-01-15): in the handshake's Authorization header, not in the start request.
                self.assertEqual(set(auth), {"Bearer k"})
                for config in heard:
                    self.assertNotIn("api_key", config)
                    self.assertNotIn("k", config.values())
                with self.assertRaises(TimeoutError):
                    page.recv(timeout=0.3)                 # no tokens come down
                pair = [{"type": "two_way", "language_a": "en", "language_b": "es"}] if len(targets) == 2 else []
                self.assertCountEqual([c["translation"] for c in heard],
                                      pair + [{"type": "one_way", "target_language": lang} for lang in targets])
                for config in heard:
                    self.assertTrue(config["enable_language_identification"])
                    if len(targets) == 2:                  # the targets are the hints, the pair's stream's and each's own
                        self.assertEqual(config["language_hints"], ["en", "es"])
                    else:
                        self.assertNotIn("language_hints", config)
                page.send(json.dumps({"type": "page", "engine": hello(model="gpt-6-sol")["engine"]}))
                ws.send(json.dumps({"type": "cmd", "cid": "pace", "name": "settings.set", "args": {"changes": {"pace": 1, "wallLines": 2, "rec": False, "recAuto": True}}}))
                end = time.time() + 5
                while srv.WALL.pace["lines"] != 2 and time.time() < end:
                    time.sleep(0.02)
                self.assertEqual((srv.TRANSCRIPT.pipe.cfg.pace, srv.TRANSCRIPT.pipe.cfg.model), (2, "none-fast"))
                self.assertEqual((srv.SETTINGS.values["pace"], srv.WALL.pace["font"]), (1, 115))
                self.assertEqual((srv.RECORDING.enabled, srv.RECORDING.autosave), (False, True))
                page.send(json.dumps({"type": "stop", "why": "stop"}))
            end = time.time() + 5
            while srv.parts.channel.TRANSCRIPT.listening and time.time() < end:
                time.sleep(0.02)
            self.assertFalse(srv.parts.channel.TRANSCRIPT.listening)
            # Short originals may stay in the live row until the stop flushes it.
            self.assertEqual([r["src"] for r in srv.RECORD.get(srv.RECORD.last)["rows"]], [said])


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


class Streamed(Base):
    """A translator's calls, each made when the test says, answered with the lines it gives."""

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

    def answer(self, *lines):
        self.lines = list(lines)
        self.runs.pop(0)()
        self.drain()


class ATranslator(Streamed):
    """A translator's stream is the engine's too (Phase 9c): its calls answered line by line, its
    batch's voice riding on the call."""

    def unit(self, **voice):
        self.open(model="gpt-6-sol", router=False, langs=["en"], **voice)
        self.stream()
        self.say(src("Domnul este păstorul meu."))

    def test_it_is_the_engines(self):
        self.assertTrue(transcript.decides({"client": "A", "sample_rate": 48000}))
        self.assertFalse(transcript.decides({"hints": ["en"]}))

    def test_what_waits_for_the_translator_is_told(self):
        """The header's "· 1 waiting": a unit queued behind a call still out, until the next
        call takes it."""
        self.unit()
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
        self.assertEqual((told["cap"], told["n"], told["lang"], body["voice_of"]), ("s1", 1, "en", "s1"))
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

    def test_one_given_up_while_it_waited_for_a_thread_is_not_made(self):
        """And its voice, which the page has kept a place for, is ended."""
        self.unit(voice={"on": True, "params": {}})
        vid = self.events("transcript.voice")[-1]["voice"]
        self.clock.advance(4.1)                          # nothing answered: it is sent again
        self.drain()
        self.lines = [{"type": "final", "text": "The Lord is my shepherd."}]
        self.runs.pop(0)()                               # its thread, only now
        self.drain()
        self.assertEqual((self.bodies, self.caps()), ([], []))
        self.assertEqual([m["spoke"] for m in self.events("voice.done") if m["cap"] == vid], [False])

    def late(self, **more):
        """A unit whose translator has not said a word: it was asked again beside it, and one of the two is another's thread."""
        self.open(model="gpt-6-sol", router=False, langs=["en"], voice={"on": True, "params": {"tts_provider": "soniox", "sx_voice": "v"}}, **more)
        self.stream(base=0.0)
        self.ended = []
        self.e.on("voice_done", lambda cap, spoke, err: self.ended.append((cap, spoke, err)))
        self.say(src("Domnul este păstorul meu."))
        self.clock.advance(1.3)
        self.drain()
        return [m["voice"] for m in self.events("transcript.voice")]

    def test_the_one_let_go_has_no_voice(self):
        """A late call is asked again beside it (aron/pipeline/pump.py), each with a voice the page keeps a place for. That of the one
        let go is over at once: it waits for its provider, 25 s maybe, and the next captions would wait for it."""
        one, two = self.late()
        slow = self.runs.pop(0)
        self.assertEqual(self.ended, [])
        self.answer({"type": "delta", "text": "The Lord is "})
        self.assertEqual(self.ended, [(one, False, "")])
        self.assertEqual((self.bodies[0]["voice_cap"], self.bodies[0]["tts"]), (two, True))
        slow()
        self.drain()
        self.assertEqual((len(self.bodies), self.caps()), (1, [("s1", "partial", "The Lord is ")]))

    def test_unless_it_is_being_heard(self):
        """It stopped in the middle, a sentence of it already on its way: that is said to its end."""
        one, two = self.late()
        for fn in self.voice.watchers:
            fn(one, {"i": 0, "text": "The Lord is my shepherd."})
        self.runs.pop(0)
        self.answer({"type": "delta", "text": "The Lord is "})
        self.assertEqual((self.ended, self.bodies[0]["voice_cap"], self.caps()), ([], two, [("s1", "partial", "The Lord is ")]))

    def test_another_model_steps_in_and_says_it(self):
        self.late(backups={"en": "claude-haiku-4-5"})
        self.clock.advance(1.0)
        self.drain()
        haiku = self.events("transcript.voice")[-1]["voice"]
        self.runs[:2] = []
        self.answer({"type": "final", "text": "The Lord is my shepherd."})
        self.assertEqual((self.bodies[0]["model"], self.bodies[0]["voice_cap"], len(self.ended)), ("claude-haiku-4-5", haiku, 2))
        self.assertTrue(self.events("transcript.caption")[-1]["voiced"])
        self.assertEqual(self.voice.said, [])                            # not a second time
        row = self.rec.get(S)["rows"][0]
        self.assertEqual((row["by"], row["packets"][0]["by"], row["late"]), ("claude-haiku-4-5",) * 2 + ({"of": "gpt-6-sol", "again": 1300, "backup": 2300},))

    def test_a_silent_provider_does_not_keep_the_other_waiting(self):
        """A request that was let go has its thread until the provider says a word, or 25 s are over: with five languages 50 of them and
        more (2026-12-28). The next is asked all the same."""
        t = transcript.Transcript(self.e, self.wall, self.rec, self.voice, self.mic, {}, log=lambda *a, **k: None, health=self.health)
        silent, asked = threading.Event(), threading.Event()
        self.addCleanup(silent.set)
        for _ in range(150):
            t._run(silent.wait)
        t._run(asked.set)
        self.assertTrue(asked.wait(5))

    def test_nobody_steps_in(self):
        self.open(model="gpt-6-sol", router=False, langs=["en"])
        self.stream(base=0.0)
        for ro in ("Domnul este păstorul meu.", "El mă paște în pășuni verzi."):
            self.say(src(ro))
            for _ in range(2):
                self.answer({"type": "error", "error": "HTTP 401: no such key"})
                self.clock.advance(.3)
                self.drain()
        light = self.issue("translator.model")
        self.assertEqual((light["level"], light["text"]), ("warn", "gpt-6-sol is failing (HTTP 401: no such key). Captions come late, or are missing"))
        self.assertIn("gpt-6-sol is failing (HTTP 401: no such key), and nobody stands in for it", [x["msg"] for x in self.events("log")])
        self.assertIn("Captions may be missing", self.issue("translator")["hint"])

    def test_a_draft_and_a_failure_name_their_language(self):
        """The page has a cell for each: with two languages it went by the row's, which is not
        known until its caption is (2026-12-15)."""
        self.open(model="gpt-6-sol", router=False, langs=["ro", "en"])
        self.stream()
        self.say(src("Domnul este păstorul meu."))
        self.answer({"type": "delta", "text": "The Lord is "}, {"type": "error", "message": "HTTP 500"})
        got = self.events()
        self.assertEqual([(m["type"][11:], m["n"], m["lang"], "band" in m) for m in got if m["type"] in ("transcript.draft", "transcript.failed")],
                         [("draft", 1, "en", False), ("failed", 1, "en", False)])

    def test_another_windows_service_ends_what_the_last_one_was_saying(self):
        """The caption of a call still out goes nowhere once another service begins: until 2026-12-15
        its voice was made all the same, for the room and the website."""
        self.unit()
        out, _ = next(iter(self.t._calls.values()))
        self.open(src=Src(), client="B", session="session-2026-11-25_11-00-00", model="gpt-6-sol")
        self.assertTrue(out.is_set())
        self.runs.pop(0)()                               # it had waited for a thread: it is not asked
        self.assertEqual(self.bodies, [])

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


class SeveralLanguages(Streamed):
    """Three languages or more: a translator for each, each in its band, the voice on the first alone."""

    def unit(self, **voice):
        self.open(model="gpt-6-sol", router=False, langs=["ro", "en", "hu"], **voice)
        self.stream()
        self.say(src("Domnul este păstorul meu."))

    def test_a_call_for_each_and_the_voice_on_the_first_band(self):
        self.unit(voice={"on": True, "params": {"tts_provider": "soniox", "sx_voice": "v"}, "clauses": True, "delay_s": 12})
        self.assertEqual([(b["target_lang"], b["tts"]) for b in self.bodies], [])     # nothing goes before its run
        self.assertEqual(len(self.runs), 2)
        told = self.events("transcript.voice")
        self.assertEqual([(m["cap"], m["lang"]) for m in told], [("s1", "en")])
        self.answer({"type": "final", "text": "The Lord is my shepherd."})
        self.answer({"type": "delta", "text": "Az Úr "}, {"type": "final", "text": "Az Úr az én pásztorom."})
        self.assertEqual([(b["target_lang"], b["tts"]) for b in self.bodies], [("en", True), ("hu", False)])
        self.assertEqual(self.caps(), [("s1", "final", "The Lord is my shepherd."), ("s2", "partial", "Az Úr "),
                                       ("s2", "final", "Az Úr az én pásztorom.")])
        self.assertEqual([(a.get("lang"), a.get("band")) for a in self.wall.put_], [("en", 0), ("hu", 1), ("hu", 1)])
        got = self.events()
        self.assertEqual([(m["lang"], m["band"]) for m in got if m["type"] == "transcript.draft"], [("hu", 1)])
        caps = [m for m in got if m["type"] == "transcript.caption"]
        self.assertEqual([(m["cap"], m["band"], m["editable"], m["voiced"]) for m in caps], [("s1", 0, True, True), ("s2", 1, True, False)])
        self.assertEqual(self.voice.said, [])
        row = self.rec.get(S)["rows"][0]
        self.assertEqual((row["tgt"], row["lang"], row["more"]["hu"]["tgt"], row["more"]["hu"]["band"]),
                         ("The Lord is my shepherd.", "en", "Az Úr az én pásztorom.", 1))
        snap = self.t.snapshot()
        self.assertEqual((snap["editable"], snap["editable_more"], snap["state"]["bands"]), ({1: "s1"}, {1: {"hu": "s2"}}, ["en", "hu"]))

    def test_the_operator_names_the_language_spoken(self):
        self.unit()
        self.cmd("direction.set", lang="hu")
        s = self.t.state()
        self.assertEqual((s["direction"], s["auto_flip"], s["bands"]), ("hu", False, ["en", "ro"]))
        with self.assertRaises(ValueError):
            self.t._set_source({"lang": 7})

    def test_what_waits_is_the_most_any_language_has(self):
        self.unit()
        self.say(src("Nimic nu-mi va lipsi niciodată."))
        self.assertEqual(self.t.state()["waiting"], 1)
        self.answer({"type": "final", "text": "The Lord is my shepherd."})
        self.assertEqual(self.t.state()["waiting"], 1)    # Hungarian has not answered yet
        self.answer({"type": "final", "text": "Az Úr az én pásztorom."})
        self.assertEqual(self.t.state()["waiting"], 0)

    def test_two_languages_say_nothing_of_bands(self):
        self.open(model="gpt-6-sol", router=False, langs=["ro", "en"])
        self.assertNotIn("bands", self.t.state())


class LaneSrc(Src):
    """A page's source that makes each language's own stream (aron/soniox.py set_lanes)."""

    def __init__(self):
        super().__init__()
        self.lanes = {}

    def set_lanes(self, langs):
        keep = {}
        for lang in langs:
            f = self.lanes.get(lang)
            if f is None:
                f = Src()
                f.lane, f.main = lang, self
            keep[lang] = f
        self.lanes = keep
        self.did.append(("lanes", list(langs)))


def said_in(text, lang):
    return [{"text": " " + w, "is_final": True, "language": lang, "translation_status": "translation"} for w in text.split()]


class OwnStreams(Base):
    """Three languages or more under "none, fast" or the Router: each language Soniox writes has a
    stream of its own (aron/pipeline/sxlane.py), which the page's source makes and the transcript reads."""

    def setUp(self):
        super().setUp()
        self.src = LaneSrc()
        self.t._env = lambda: {"quote_judge": "off", "heard": ["ro", "en", "hu"]}
        self.lconn = {}

    def lane(self, lang, ev, **d):
        if ev == "open":
            self.lconn[lang] = 100 + len(self.lconn)
        self.e.post("heard", src=self.src.lanes[lang], conn=self.lconn[lang], ev=ev, **d)
        self.drain()

    def lane_say(self, lang, *tokens):
        self.lane(lang, "msg", msg={"tokens": [t for ts in tokens for t in ts]}, audio=(1000.0, 20.0))

    def test_two_targets_both_receive_an_unselected_language(self):
        self.open(model="none-fast", langs=["en", "hu"], targets_only=True, shared_target="en")
        self.assertEqual(list(self.src.lanes), ["hu"])
        self.stream()
        words = src("Domnul este păstorul meu.")
        self.say(words, xl("The Lord is my shepherd."))
        self.lane("hu", "open", tap=None)
        self.lane_say("hu", words, said_in("Az Úr az én pásztorom.", "hu"))
        self.assertEqual(self.t.state()["direction"], "ro")
        self.assertEqual([(a["lang"], a["band"]) for a in self.wall.put_], [("en", 0), ("hu", 1)])

    def test_router_shares_one_stream_per_target_as_the_spoken_language_changes(self):
        self.t._env = lambda: dict(heard=["fr", "en", "es"], quote_judge="off")
        self.open(model="gpt-6-sol", router=True, langs=["en", "es"], targets_only=True, shared_target="en")
        self.assertEqual(list(self.src.lanes), ["es"])
        self.stream(base=0)
        self.lane("es", "open", base=0)
        texts = {"fr": "Le Seigneur est mon berger.", "en": "The Lord is my shepherd.", "es": "El Señor es mi pastor."}
        for j, (lang, text) in enumerate(texts.items()):
            for target in ("en", "es"):
                status = "none" if lang == target else "original"
                packet = [dict(w, language=lang, translation_status=status,
                               start_ms=j*2500+i*250, end_ms=j*2500+i*250+180) for i, w in enumerate(src(text))]
                if target != lang:
                    packet += said_in(texts[target], target)
                data = dict(msg={"tokens": packet}, audio=(j*2500+2000, 20))
                if target == "en":
                    self.heard("msg", **data)
                else:
                    self.lane("es", "msg", **data)
            self.say([dict(text="<end>", is_final=True)])
            self.clock.advance(2.5)
            self.drain()
            self.assertEqual(self.t.state()["direction"], lang)
        self.e.post("audio", ev="stop", src=self.src, why="stop")
        self.drain()
        self.assertEqual([r["src"] for r in self.rec.get(S)["rows"]], list(texts.values()))
        self.assertEqual([(a["lang"], a["band"]) for a in self.wall.put_ if a["kind"] == "final"],
                         [("en", 0), ("es", 1), ("es", 0), ("en", 0)])
        self.assertEqual(self.t.state()["router"]["checks"], 4)

    def test_survivor_supplies_the_original_until_the_first_target_catches_up(self):
        self.open(model="none-fast", langs=["en", "hu"], targets_only=True, shared_target="en")
        self.stream(base=0)
        self.lane("hu", "open", base=0)
        self.heard("lost", why="network", tries=1, wait_ms=250)
        words = src("Domnul este păstorul meu.")
        self.lane_say("hu", words, said_in("Az Úr az én pásztorom.", "hu"), [dict(text="<end>", is_final=True)])
        self.assertEqual(self.t.state()["direction"], "ro")
        self.assertEqual(self.src.since, 0)               # English still needs that audio
        self.assertEqual(self.src.lanes["hu"].since, 400)
        self.stream(base=self.src.since)
        self.say(words)
        self.say(xl("The Lord is my shepherd."))
        self.e.post("audio", ev="stop", src=self.src, why="stop")
        self.drain()
        self.assertEqual([r["src"] for r in self.rec.get(S)["rows"]], ["Domnul este păstorul meu."])
        self.assertEqual([a["lang"] for a in self.wall.put_], ["hu", "en"])

    def test_survivor_continues_the_original_mid_sentence(self):
        self.open(model="none-fast", langs=["en", "hu"], targets_only=True, shared_target="en")
        self.stream(base=0)
        self.lane("hu", "open", base=0)
        self.say(src("Domnul este"))
        self.lane_say("hu", src("Domnul este"))
        self.heard("lost", why="network", tries=1, wait_ms=250)
        rest = [dict(t, start_ms=700, end_ms=1100) for t in src("păstorul meu.")]
        self.lane_say("hu", rest, said_in("Az Úr az én pásztorom.", "hu"))
        self.stream(base=self.src.since)
        self.say(src("Domnul este"), rest, xl("The Lord is my shepherd."))
        self.e.post("audio", ev="stop", src=self.src, why="stop")
        self.drain()
        self.assertEqual([r["src"] for r in self.rec.get(S)["rows"]], ["Domnul este păstorul meu."])
        self.assertEqual([a["lang"] for a in self.wall.put_], ["hu", "en"])

    def test_faint_reply_only_the_translating_stream_heard(self):
        # The Romanian stream idles during Romanian speech. Only the English
        # stream picked up the reply, and its translation was mistaken.
        self.open(model="none-fast", langs=["ro", "en"], targets_only=True, shared_target="ro")
        self.stream(base=1000)
        self.lane("en", "open", base=0)
        reply = [dict(t, start_ms=1500+i*300, end_ms=1750+i*300, translation_status="original")
                 for i, t in enumerate(src("Mărire Domnului."))]
        self.lane_say("en", reply, xl("Mary of the Lord."))
        self.clock.advance(1.1)
        self.drain()
        self.assertEqual(self.t.state()["direction"], "ro")
        self.say([dict(t, start_ms=t["start_ms"]-1000, end_ms=t["end_ms"]-1000, translation_status="none")
                  for t in reply])
        self.e.post("audio", ev="stop", src=self.src, why="stop")
        self.drain()
        self.assertEqual([r["src"] for r in self.rec.get(S)["rows"]], ["Mărire Domnului."])
        self.assertEqual([a["text"] for a in self.wall.put_], ["Mary of the Lord."])

    def test_a_sentence_another_stream_finished_first_does_not_pay_for_the_one_sent_early(self):
        """2026-12-25: the original's stream is slower with its final words than the others. The next sentence,
        filled in from another one, was taken for the final words of the sentence before, which had been sent
        while they were tentative: that row got its words, and the next row had none."""
        self.t._env = lambda: {"quote_judge": "off", "heard": ["en", "ro"]}
        self.open(model="none-fast", langs=["ro", "en"], targets_only=True, shared_target="ro")
        self.stream(base=0)
        self.lane("en", "open", base=0)
        at = lambda text, start: [dict(t, start_ms=start + i * 300, end_ms=start + 250 + i * 300, translation_status="none")      # noqa: E731
                                  for i, t in enumerate(src(text))]
        one, two = at("Domnul este păstorul meu și nu voi duce lipsă de nimic.", 0), at("El mă paște în pășuni verzi.", 3600)
        early = lambda *said: self.say(*[[dict(t, is_final=False) for t in s] for s in said])          # noqa: E731
        early(one)
        self.clock.advance(.6)
        self.drain()
        early(one, two[:2])
        self.clock.advance(.6)
        self.drain()
        early(one, two[:3])
        rows = lambda: [r.get("src") for r in self.rec.get(S)["rows"] if r.get("src")]                 # noqa: E731
        self.assertEqual(rows(), ["Domnul este păstorul meu și nu voi duce lipsă de nimic."])          # sent before it was final
        orig = lambda s: [dict(t, translation_status="original") for t in s]                           # noqa: E731
        self.lane_say("en", orig(one), xl("The Lord is my shepherd, I shall not want."))
        stop = dict(orig(one)[-1], text=".")               # that stream's full stop for the sentence before comes with the next one
        self.lane_say("en", [stop], orig(two), xl("He makes me lie down in green pastures."))
        self.clock.advance(1.1)
        self.drain()
        early(one, two)
        self.say(one, two, [dict(text="<end>", is_final=True)])
        self.e.post("audio", ev="stop", src=self.src, why="stop")
        self.drain()
        self.assertEqual(rows(), ["Domnul este păstorul meu și nu voi duce lipsă de nimic.", "El mă paște în pășuni verzi."])
        self.assertFalse(self.events("transcript.revised"))

    def test_reply_after_a_pause_keeps_its_translation_on_its_own_row(self):
        # The first sentence is still open when a different stream translates a short reply.
        self.t._env = lambda: {"quote_judge": "off", "heard": ["fr", "en", "es"]}
        self.open(model="none-fast", langs=["en", "es"], targets_only=True, shared_target="en")
        self.stream(base=0)
        self.lane("es", "open", base=0)
        first = [dict(t, language="fr", translation_status="original") for t in src("Il est bon.")]
        self.say(first, xl("He is good."))
        self.lane_say("es", first, said_in("Él es bueno.", "es"))
        reply = [dict(t, language="en", start_ms=2000, end_ms=2400, translation_status="original")
                 for t in src("Amen.")]
        self.lane_say("es", reply, said_in("Amén.", "es"))
        self.assertEqual(self.wall.put_[-1]["text"], "Amén.")  # no extra wait for the screen
        self.clock.advance(1.1)
        self.drain()
        self.e.post("audio", ev="stop", src=self.src, why="stop")
        self.drain()
        rows = self.rec.get(S)["rows"]
        self.assertEqual([(r.get("src"), r.get("tgt")) for r in rows], [("Il est bon.", "He is good."), ("Amen.", "Amén.")])
        self.assertEqual(rows[0]["more"]["es"]["tgt"], "Él es bueno.")

    def test_missing_reply_precedes_the_next_speaker_even_before_the_timer(self):
        self.open(model="none-fast", langs=["ro", "en"], targets_only=True, shared_target="ro")
        self.stream(base=0)
        self.lane("en", "open", base=0)
        self.lane_say("en", src("Amin."), xl("Amen."))
        self.say([dict(t, translation_status="none", start_ms=1200, end_ms=1600) for t in src("Să ne rugăm.")])
        self.e.post("audio", ev="stop", src=self.src, why="stop")
        self.drain()
        self.assertEqual(" ".join(r["src"] for r in self.rec.get(S)["rows"]), "Amin. Să ne rugăm.")

    def test_first_stream_wins_if_both_heard_the_same_reply(self):
        self.open(model="none-fast", langs=["ro", "en"], targets_only=True, shared_target="ro")
        self.stream(base=0)
        self.lane("en", "open", base=0)
        self.lane_say("en", src("Maria Domnului."), xl("Mary of the Lord."))
        self.say([dict(t, translation_status="none") for t in src("Mărire Domnului.")])
        self.e.post("audio", ev="stop", src=self.src, why="stop")
        self.drain()
        self.assertEqual([r["src"] for r in self.rec.get(S)["rows"]], ["Mărire Domnului."])

    def test_replay_for_a_short_original_does_not_repeat_its_caption(self):
        self.open(model="none-fast", langs=["en", "hu"], targets_only=True, shared_target="en")
        self.stream(base=0)
        self.lane("hu", "open", base=0)
        self.say(src("Amin"), xl("Amen"))                # no full stop: it is no unit yet
        self.lane_say("hu", src("Amin"), said_in("Ámen", "hu"))
        self.heard("lost", why="network", tries=1, wait_ms=250)
        self.assertLess(self.src.since, 400)
        self.stream(base=self.src.since)
        self.say(src("Amin"), xl("Amen"))
        self.e.post("audio", ev="stop", src=self.src, why="stop")
        self.drain()
        self.assertEqual([r["src"] for r in self.rec.get(S)["rows"]], ["Amin"])
        self.assertEqual([a["lang"] for a in self.wall.put_], ["en", "hu"])

    def test_a_stream_for_each_its_captions_and_the_voice_on_the_first_band(self):
        self.open(model="gpt-6-sol", router=True, langs=["ro", "en", "hu"],
                  voice={"on": True, "params": {"tts_provider": "soniox", "sx_voice": "v"}, "clauses": False})
        self.assertEqual(list(self.src.lanes), ["ro", "en", "hu"])
        self.stream()
        self.say(src("Domnul este păstorul meu."))
        for lang in ("en", "hu"):
            self.lane(lang, "open", tap=None)
        self.lane_say("en", src("Domnul este păstorul meu."), xl("The Lord is my shepherd."))
        self.lane_say("hu", src("Domnul este păstorul meu."), said_in("Az Úr az én pásztorom.", "hu"))
        self.assertEqual([b for w, b in self.asked if w == "translate"], [])
        self.assertEqual([(a["cap"], a["text"], a.get("lang"), a.get("band")) for a in self.wall.put_],
                         [("s1", "The Lord is my shepherd.", "en", 0), ("s2", "Az Úr az én pásztorom.", "hu", 1)])
        caps = self.events("transcript.caption")
        self.assertEqual([(m["cap"], m["by"], m.get("editable"), "voice" in m) for m in caps],
                         [("s1", "Soniox", None, True), ("s2", "Soniox", None, False)])
        self.assertEqual([(j["seg"], j["target_lang"]) for j in self.voice.said], [("s1", "en")])
        row = self.rec.get(S)["rows"][0]
        self.assertEqual((row["src"], row["tgt"], row["lang"], row["more"]["hu"]["tgt"], row["more"]["hu"]["band"]),
                         ("Domnul este păstorul meu.", "The Lord is my shepherd.", "en", "Az Úr az én pásztorom.", 1))
        self.assertEqual(self.t.state()["router"]["checks"], 2)

    def test_a_row_with_two_captions_in_a_language_the_page_is_told_the_whole_cell(self):
        """A page opened again has the row's text, and cannot tell the two apart (2026-12-15)."""
        self.open(model="none-fast", router=False, langs=["ro", "en", "hu"])
        self.stream()
        self.say(src("Domnul este păstorul meu, nu voi duce lipsă"))
        self.lane("en", "open", tap=None)
        for ro, en in (("Domnul este păstorul meu.", "The Lord is my shepherd."), ("Nu voi duce lipsă.", "I shall not want."), ("și mă paște.", "and he feeds me.")):
            self.lane_say("en", src(ro), xl(en))
        self.assertEqual([(m["cap"], m["kind"], m["n"], m["text"], m.get("cell")) for m in self.events("transcript.caption")],
                         [("s1", "final", 1, "The Lord is my shepherd.", None),
                          ("s2", "final", 1, "I shall not want.", "The Lord is my shepherd. I shall not want."),
                          ("s2", "fix", 1, "I shall not want", "The Lord is my shepherd. I shall not want"),
                          ("s3", "final", 1, "and he feeds me.", "The Lord is my shepherd. I shall not want and he feeds me.")])

    def test_under_none_fast_nothing_but_soniox_is_asked(self):
        """2026-12-15: three languages without a Model to pay for."""
        self.t._phones = phones = Phones()
        self.open(model="none-fast", router=False, langs=["ro", "en", "hu"], out={"text": ["ro", "en", "hu"], "speech": ["en", "hu"]},
                  voice={"on": True, "params": {"tts_provider": "soniox", "sx_voice": "v"}, "clauses": True, "delay_s": 12})
        self.assertEqual(list(self.src.lanes), ["ro", "en", "hu"])
        self.stream()
        self.say(src("Domnul este păstorul meu."))
        for lang in ("en", "hu"):
            self.lane(lang, "open", tap=None)
        self.lane_say("en", src("Domnul este păstorul meu."), xl("The Lord is my shepherd."))
        self.lane_say("hu", src("Domnul este păstorul meu."), said_in("Az Úr az én pásztorom.", "hu"))
        self.assertEqual((self.asked, self.history), ([], []))
        self.assertEqual([(a["cap"], a["text"], a.get("lang"), a.get("band"), a.get("web")) for a in self.wall.put_],
                         [("s1", "The Lord is my shepherd.", "en", 0, True), ("s2", "Az Úr az én pásztorom.", "hu", 1, True)])
        self.assertEqual([(j["seg"], j["target_lang"]) for j in self.voice.said], [("s1", "en")])      # the room's voice: the first band
        self.assertEqual([p[:3] for p in phones.said], [("s2", "Az Úr az én pásztorom.", "hu")])       # Hungarian, for its phones alone
        self.assertEqual([(m["cap"], "by" in m) for m in self.events("transcript.caption")], [("s1", False), ("s2", False)])   # all Soniox's: not said
        row = self.rec.get(S)["rows"][0]
        self.assertEqual((row["src"], row["tgt"], row["by"], row["more"]["hu"]["tgt"], row["more"]["hu"]["by"], "route" in row),
                         ("Domnul este păstorul meu.", "The Lord is my shepherd.", "Soniox", "Az Úr az én pásztorom.", "Soniox", False))
        self.assertEqual(self.t.state()["router"]["checks"], 0)

    def test_they_follow_the_settings(self):
        self.open(model="gpt-6-sol", router=True, langs=["ro", "en", "hu"])
        self.e.post("audio", ev="page", src=self.src, engine=hello(model="gpt-6-sol", router=False, langs=["ro", "en", "hu"])["engine"])
        self.drain()
        self.assertEqual(self.src.lanes, {})
        self.e.post("audio", ev="page", src=self.src, engine=hello(model="gpt-6-sol", router=True, langs=["ro", "en"])["engine"])
        self.drain()
        self.assertEqual(self.src.lanes, {})               # a pair: the one stream translates both ways
        self.e.post("audio", ev="page", src=self.src, engine=hello(model="none-fast", router=False, langs=["ro", "en", "hu"])["engine"])
        self.drain()
        self.assertEqual(list(self.src.lanes), ["ro", "en", "hu"])     # no Model: the streams, unchecked

    def test_one_lost_says_so_and_what_an_older_one_says_is_not_read(self):
        self.open(model="gpt-6-sol", router=True, langs=["ro", "en", "hu"])
        self.stream()
        self.lane("hu", "open", tap=None)
        self.lane("hu", "lost", why="socket closed", tries=1, wait_ms=1000)
        self.assertIn("No Hungarian captions" if self.t.pipe.cfg.name("hu") == "Hungarian" else "No hu captions", self.issue("stream hu")["text"])
        self.lane_say("hu", src("Domnul este bun."), said_in("Az Úr jó.", "hu"))     # its conn is gone
        self.assertEqual(self.caps(), [])
        self.lane("hu", "open", tap=None)
        self.assertIsNone(self.issue("stream hu"))


    def test_the_light_says_no_more_of_one_that_is_not_wanted(self):
        """It went on saying "No Hungarian captions" of a language no one had ticked (2026-12-15)."""
        def page(**kw):
            self.e.post("audio", ev="page", src=self.src, engine=hello(**{"model": "none-fast", "router": False, "langs": ["ro", "en", "hu"], **kw})["engine"])
        for what, do in (("another Model", lambda: page(model="gpt-6-sol")), ("not ticked", lambda: page(langs=["ro", "en", "de"])),
                         ("muted", lambda: self.mic.move("singing")), ("Stop", lambda: self.e.post("audio", ev="stop", src=self.src, why="stop"))):
            self.setUp()
            self.open(model="none-fast", router=False, langs=["ro", "en", "hu"])
            self.stream()
            self.lane("hu", "open", tap=None)
            self.lane("hu", "lost", why="socket closed", tries=1, wait_ms=1000)
            self.assertIsNotNone(self.issue("stream hu"), what)
            do()
            self.drain()
            self.assertIsNone(self.issue("stream hu"), what)

    def test_each_begins_where_its_captions_stand(self):
        self.open(model="none-fast", router=False, langs=["ro", "en", "hu"])
        self.stream(base=0.0)
        for lang in ("en", "hu"):
            self.lane(lang, "open", tap=None, base=0.0)
        self.say(src("Domnul este păstorul meu."))                                    # each word ends at 400
        self.lane_say("en", src("Domnul este păstorul meu."), xl("The Lord is my shepherd."))
        self.assertEqual((self.src.since, {x: f.since for x, f in self.src.lanes.items()}), (400.0, {"ro": 0.0, "en": 400.0, "hu": 0.0}))


class Tuned(LaneSrc):
    """A page's source that keeps its audio, and can be told other settings for Soniox (aron/soniox.py tune)."""
    since = None

    def __init__(self, key="v5"):
        super().__init__()
        self.tape, self.key = types.SimpleNamespace(end=0.0), key

    def tune(self, key, connect, hears, lane=None):
        self.key, self.lanes = key, {}
        self.did.append(("tune", key))


class ASettingWaits(Streamed):
    """One that opens a stream is taken up in the gap after a sentence (2026-12-15): made in
    mid-sentence, the captions came late for a minute after. Until then everything is as it was."""
    PAIR, THREE = ["ro", "en"], ["ro", "en", "hu"]

    def setUp(self):
        super().setUp()
        self.src = Tuned()
        self.t._env = lambda: {"quote_judge": "off", "heard": ["ro", "en", "hu", "de"]}

    def begin(self, **kw):
        self.open(**{"model": "none-fast", "langs": self.PAIR, **kw})
        self.stream(base=0.0)

    def press(self, soniox=None, **kw):
        """How the page has things now. soniox: what it has Soniox told, where that is another."""
        e = hello(**{"model": "none-fast", "langs": self.PAIR, **kw})["engine"]
        self.e.post("audio", ev="page", src=self.src, engine=e, streams=(soniox or self.src.key, None, None, None))
        self.drain()

    def half(self, at=1000, end=4000):
        """Half a sentence, `end` ms of audio in: its stream would begin more than 2.5 s back."""
        self.src.tape.end = float(end)
        self.said([{"text": " " + w, "is_final": True, "language": "ro", "start_ms": at + 300 * k, "end_ms": at + 300 * k + 250}
                   for k, w in enumerate("Domnul este păstorul".split())], end)

    def rest(self, end=4500):
        self.src.tape.end = float(end)
        self.said(xl("The Lord is my shepherd"), end)

    def said(self, tokens, end):
        self.heard("msg", msg={"tokens": tokens, "total_audio_proc_ms": end - 200}, audio=(float(end), 20.0))

    def pass_(self, s):
        for _ in range(round(s * 10)):
            self.clock.advance(.1)
            self.drain()

    def since(self, n):
        """What the source was asked since it had been asked n things."""
        return [d[0] for d in self.src.did[n:]]

    def test_switch_between_one_and_multiple_targets_and_change_the_first(self):
        self.begin(langs=["en"], targets_only=True, shared_target=None)
        for langs, shared, extras in [(["en", "hu"], "en", ["hu"]), (["hu", "en"], "hu", ["en"]),
                                      (["ro", "de"], "ro", ["de"]), (["hu"], None, [])]:
            self.press(soniox=tuple(langs), langs=langs, targets_only=True, shared_target=shared)
            self.stream(base=0)
            self.assertEqual(self.t.pipe.cfg.shared_target, shared)
            self.assertEqual(list(self.src.lanes), extras)
            if shared:
                self.assertTrue(self.t.pipe.sx[shared].stream)
        self.assertFalse(self.t.pipe.sx)
        self.say(src("Domnul este păstorul meu."), said_in("Az Úr az én pásztorom.", "hu"))
        self.assertEqual([a["lang"] for a in self.wall.put_], ["hu"])

    def test_for_the_gap_after_the_sentence(self):
        self.begin()
        self.half()
        n = len(self.src.did)
        self.press(langs=self.THREE)
        self.assertEqual((self.t.pipe.cfg.langs, self.t.state().get("bands"), self.src.did[n:]), (self.PAIR, None, []))      # a pair has one band
        self.rest()
        self.assertEqual([c[2] for c in self.caps()], ["The Lord is my shepherd"])            # as it would have been
        self.assertEqual((self.t.pipe.cfg.langs, self.t.state()["bands"], list(self.src.lanes)), (self.THREE, ["en", "hu"], self.THREE))
        self.assertEqual(self.e.errors, 0)

    def test_four_seconds_at_most(self):
        self.begin()
        self.half()
        self.press(langs=self.THREE)
        self.pass_(transcript.CHANGE_S - .2)
        self.assertEqual(self.t.pipe.cfg.langs, self.PAIR)
        self.press(langs=["ro", "en", "de"])                # another press: the newest counts, the wait is the first one's
        self.pass_(.3)
        self.assertEqual((self.t.pipe.cfg.langs, list(self.src.lanes)), (["ro", "en", "de"],) * 2)
        self.assertEqual([m["msg"] for m in self.events("log") if "taken up" in m["msg"]],
                         ["settings taken up in the gap after a sentence, 4.0 s after the press"])

    def test_one_taken_back_opens_nothing(self):
        self.begin()
        self.half()
        n = len(self.src.did)
        self.press(langs=self.THREE)
        self.press(langs=self.PAIR)
        self.pass_(5)
        self.rest()
        self.assertEqual((self.t._change, self.since(n), [c[2] for c in self.caps()]), (None, [], ["The Lord is my shepherd"]))

    def test_one_that_opens_no_stream_is_made_at_once(self):
        self.begin(model="gpt-6-sol")
        self.half()
        n = len(self.src.did)
        self.press(model="gpt-6-luna", min_chars=40)
        self.assertEqual((self.t.pipe.cfg.model, self.t.pipe.cfg.min_chars, self.since(n)), ("gpt-6-luna", 40, []))

    def test_another_recognizer(self):
        """Each stream is closed and opened anew, told the new one, and what was half said is heard again."""
        self.begin()
        self.half()
        n = len(self.src.did)
        self.press(soniox="v6")
        self.assertEqual((self.src.key, self.since(n)), ("v5", []))
        self.rest()
        self.assertEqual((self.src.key, self.since(n)), ("v6", ["tune", "reopen"]))
        self.assertIsNone(self.t._conn)                    # what the old one still says is not read

    def test_made_first_where_there_is_nothing_to_wait_for(self):
        """A Mute, a Swap, a language picked by hand, a stream lost: the operator goes by the settings as they are."""
        for what, do in (("Mute", lambda: self.mic.move("singing")), ("lost", lambda: self.heard("lost", why="closed", tries=1, wait_ms=250)),
                         ("Swap", lambda: self.cmd("direction.swap")), ("no stream", self.gone)):
            self.setUp()
            self.begin()
            self.half()
            do() if what == "no stream" else None
            self.press(langs=self.THREE, soniox="v6")
            if what != "no stream":
                self.assertEqual((self.t.pipe.cfg.langs, self.src.key), (self.PAIR, "v5"), what)
                do()
            self.assertEqual((self.t.pipe.cfg.langs, self.src.key, self.t._change, self.e.errors), (self.THREE, "v6", None, 0), what)

    def gone(self):
        self.heard("lost", why="closed", tries=1, wait_ms=250)

    def test_muted_it_opens_nothing_until_the_mic_is_back(self):
        self.begin()
        self.half()
        self.mic.move("singing")
        n = len(self.src.did)
        self.press(soniox="v6", langs=self.THREE)
        self.assertEqual([d for d in self.since(n) if d in ("open", "reopen")], [])
        self.assertEqual((self.src.key, self.t.pipe.cfg.langs), ("v6", self.THREE))

    def test_stop_stops_first_then_takes_them(self):
        self.begin()
        self.half()
        self.press(langs=self.THREE)
        self.e.post("audio", ev="stop", src=self.src, why="stop")
        self.drain()
        self.assertEqual((self.t.listening, self.t.pipe.cfg.langs, self.t._change), (False, self.THREE, None))
        self.pass_(5)
        self.assertEqual(self.e.errors, 0)

    def test_a_new_sockets_hello_says_it_all(self):
        self.begin()
        self.half()
        self.press(langs=self.THREE)
        self.src = Tuned()
        self.src.follow = lambda last: None
        self.open(model="none-fast", langs=["ro", "de"], first=False)
        self.assertEqual((self.t.pipe.cfg.langs, self.t._change), (["ro", "de"], None))
        self.pass_(5)
        self.assertEqual((self.t.pipe.cfg.langs, self.e.errors), (["ro", "de"], 0))

    def test_the_models_caption_first_where_soniox_goes_on(self):
        """It came after Soniox's next one, and the website had the two the other way round."""
        self.begin(model="gpt-6-sol")
        self.src.tape.end = 3000.0
        self.said([{"text": " " + w, "is_final": True, "language": "ro", "start_ms": 1000 + 300 * k, "end_ms": 1250 + 300 * k}
                   for k, w in enumerate("Domnul este păstorul meu, nu voi duce lipsă.".split())] + [{"text": "<end>", "is_final": True}], 3600)
        self.assertEqual(len(self.runs), 1)
        self.press(model="none-fast", soniox="translating")
        self.assertEqual(self.t.pipe.cfg.model, "gpt-6-sol")
        self.answer({"type": "final", "text": "The Lord is my shepherd; I shall not want."})
        self.said([], 5000)                                # and nobody goes on
        self.assertEqual((self.t.pipe.cfg.model, [c[2] for c in self.caps()]), ("none-fast", ["The Lord is my shepherd; I shall not want."]))


class TwoTimers(Streamed):
    def test_the_words_before_a_pause_go_though_the_session_is_checked_then(self):
        """Both were called "transcript idle", and each replaced the other. In steady talk the check for a
        session left running did, at what was said every half minute: if a pause followed, those words
        waited for the next ones, or for Stop."""
        self.open(model="gpt-6-sol", langs=["en"])
        self.stream()
        for i in range(30):                              # two by turns: the same one over and over is held (gate.py)
            for part in ("Domnul este", ("păstorul meu.", "ajutorul meu.")[i % 2]):
                self.say(src(part))
                self.clock.advance(.5)
                self.drain()
            self.answer({"type": "final", "text": "The Lord is my shepherd."})
        self.clock.advance(.5)
        self.say(src("Nu voi duce lipsă"))
        self.assertEqual(self.runs, [])
        for _ in range(50):
            self.clock.advance(.1)
            self.drain()
        self.assertEqual(len(self.runs), 1)
        self.assertEqual(self.e.errors, 0)


class OwnStreamsAndAModel(Streamed):
    """The Router with a language Soniox does not write: that one keeps its translator, and its
    caption is not named for the row's (2026-12-14 trial: Armenian said "Soniox")."""

    def test_the_models_caption_names_no_one(self):
        self.src = LaneSrc()
        self.t._env = lambda: {"quote_judge": "off", "heard": ["ro", "en"]}
        self.open(model="gpt-6-sol", router=True, langs=["ro", "en", "hy"])
        self.assertEqual(list(self.src.lanes), ["ro", "en"])
        self.stream()
        self.say(src("Domnul este păstorul meu."))
        en = self.src.lanes["en"]
        self.e.post("heard", src=en, conn=100, ev="open", tap=None)
        self.e.post("heard", src=en, conn=100, ev="msg", msg={"tokens": src("Domnul este păstorul meu.") + xl("The Lord is my shepherd.")},
                    audio=(1000.0, 20.0))
        self.drain()
        self.assertEqual(len(self.runs), 2)              # Armenian's translator, and the English line's check
        self.runs.pop(1)()                               # the check first: the row is named "Soniox"
        self.drain()
        self.assertEqual(self.t.pipe.lines[0]["by"], "Soniox")
        self.answer({"type": "final", "text": "Տերն է իմ հովիվը։"})
        caps = {m["lang"]: m for m in self.events("transcript.caption")}
        self.assertEqual((caps["en"]["by"], caps["hy"].get("by"), caps["hy"]["band"]), ("Soniox", None, 1))
        row = self.rec.get(S)["rows"][0]
        self.assertEqual((row["tgt"], row["by"], row["more"]["hy"]["tgt"]), ("The Lord is my shepherd.", "Soniox", "Տերն է իմ հովիվը։"))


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
        self.cmd("transcript.clear")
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

    def test_a_translators_session_is_not_laid_beside_the_page(self):
        """The page cut by another rule (aron/pipeline/cut.py, since 2026-12-30)."""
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
        self.cmd("transcript.clear")
        unit("Mă povățuiește pe cărările drepte.")
        self.e.post("audio", ev="stop", src=self.src, why="stop")
        self.drain()
        j.close()
        got = pipeline_replay.engined(os.path.join(tmp, S))
        self.assertEqual([w for w, _ in got], [None], got)
        self.assertIn("another rule", got[0][1])
        self.assertEqual(self.rec.get(S)["rows"][1]["edits"][0]["to"], "I shall not want.")
