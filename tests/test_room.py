"""Where each language goes: the projectors, the outputs of the voice, and the readers of the one being spoken
(Service.resolve and plan, Transcript._place and _as_said, Wall)."""
import unittest

from aron import engine, hub
from aron.clock import FakeClock
from aron.metrics import Metrics
from aron.outputs.wall import BANDS, Wall
from aron.outputs.web import WebText
from aron.service import turn
from aron.settings import Settings, check, migrate
from test_service import FollowTheSpeaker as Speaker, service, words
import test_transcript as transcript


def settings(e, saved=None, **caps):
    return Settings(e, {"settings": saved or {}}, lambda d: None, service(**caps))


class Chosen(unittest.TestCase):
    """What the settings make of it."""

    def setUp(self):
        self.clock = FakeClock()
        self.e = engine.Engine(self.clock, lambda snap: hub.Hub(self.clock, snap))

    def room(self, s):
        return s.plan["room"]["screens"], s.plan["room"]["speakers"]

    def test_it_starts_with_its_language_on_the_first_projector_and_this_computers_output(self):
        self.assertEqual(self.room(settings(self.e)), ({"0": ["en"]}, {"en": ""}))

    def test_the_second_language_joins_the_first_and_a_third_goes_nowhere_by_itself(self):
        s = settings(self.e)
        s.set({"langs": "en,ro"})
        self.assertEqual(self.room(s), ({"0": ["en", "ro"]}, {"en": "", "ro": ""}))      # they take turns
        s.set({"langs": "en,ro,es"})
        self.assertEqual(self.room(s), ({"0": ["en", "ro"]}, {"en": "", "ro": ""}))
        s.set(check({"projectors": {"0": ["ro", "en"], "1": ["es"]}, "speakers": {"en": "", "es": "Line 3/4 (USB)"}}))
        self.assertEqual(self.room(s), ({"0": ["en", "ro"], "1": ["es"]}, {"en": "", "es": "Line 3/4 (USB)"}))    # in the service's order
        s.set({"langs": "es,ro,en"})
        self.assertEqual(self.room(s)[0], {"0": ["ro", "en"], "1": ["es"]})

    def test_two_languages_at_most_on_a_projector_and_on_an_output(self):
        s = settings(self.e, {"langs": "en,ro,es"})
        for bad in ({"projectors": {"0": ["en", "ro", "es"]}}, {"speakers": {"en": "A", "ro": "A", "es": "A"}}):
            with self.assertRaisesRegex(ValueError, "2 languages at most"):
                s.set(check(bad))
        for bad in ({"projectors": {"9": ["en"]}}, {"projectors": {"0": "en"}}, {"projectors": ["en"]}, {"projectors": {"0": ["EN"]}},
                    {"speakers": {"en": 3}}, {"speakers": {"English": ""}}, {"speakers": ["en"]}, {"wallOff": []}, {"voiceLang": "ro"}, {"saidOff": []}):
            with self.assertRaises(ValueError, msg=bad):
                check(bad)
        s = settings(self.e, {"langs": "en,ro,es", "projectors": {"0": ["en", "ro", "es"]}, "speakers": {"en": "A", "ro": "A", "es": "A"}})
        self.assertEqual(self.room(s), ({"0": ["en", "ro"]}, {"en": "A", "ro": "A"}))    # a file is put right, not refused

    def test_a_language_taken_away_and_put_back_is_as_it_was(self):
        s = settings(self.e, {"langs": "en,ro,es", "projectors": {"0": ["en"], "1": ["ro"]}, "speakers": {"ro": "Hall"}})
        s.set({"langs": "en,es"})
        self.assertEqual(self.room(s), ({"0": ["en"], "1": []}, {}))
        s.set({"langs": "en,es,ro"})
        self.assertEqual(self.room(s), ({"0": ["en"], "1": ["ro"]}, {"ro": "Hall"}))
        s.set(check({"projectors": {"0": ["en"], "1": []}, "speakers": {}}))             # and off, where it was off
        s.set({"langs": "en,es"})
        s.set({"langs": "en,es,ro"})
        self.assertEqual(self.room(s), ({"0": ["en"], "1": []}, {}))

    def test_a_language_a_phone_asked_for_is_the_phones_alone(self):
        s = settings(self.e, {"langs": "en", "webText": ["en"]})
        s.set({"langs": "en,hu", "webAsked": ["hu"], "webText": ["en", "hu"]})           # as aron/asks.py adds it
        self.assertEqual(self.room(s), ({"0": ["en"]}, {"en": ""}))
        s.set({"langs": "en"})                                           # nobody reads it any more, and it goes
        self.assertEqual(s.values["langsUsed"], ["en"])
        s.set({"langs": "en,hu"})                                        # added by hand another day: for the room
        self.assertEqual(self.room(s), ({"0": ["en", "hu"]}, {"en": "", "hu": ""}))

    def test_where_one_is_for_the_phones_alone_so_is_the_next(self):
        s = settings(self.e, {"langs": "en,ro", "projectors": {"0": ["en"]}, "speakers": {"en": ""}})
        s.set({"langs": "en,ro,es"})
        self.assertEqual(self.room(s), ({"0": ["en"]}, {"en": ""}))
        s = settings(self.e, {"langs": "en,ro", "projectors": {"0": ["en"]}, "speakers": {"en": ""}}, publish=False)
        s.set({"langs": "en,ro,es"})                                     # no website: the projector is all there is
        self.assertEqual(self.room(s)[0], {"0": ["en", "es"]})

    def test_propresenter_has_languages_of_its_own_where_there_is_one(self):
        saved = {"langs": "en,ro", "projectors": {"0": ["en", "ro"], "pp": ["en"]}}
        self.assertEqual(self.room(settings(self.e, saved))[0], {"0": ["en", "ro"]})
        self.assertEqual(self.room(settings(self.e, saved, propresenter=True))[0], {"0": ["en", "ro"], "pp": ["en"]})
        self.assertEqual(self.room(settings(self.e, saved, propresenter=True, propresenter_follow_mic=True))[0], {"0": ["en", "ro"]})

    def test_a_file_from_before_the_tables(self):
        def was(keys=None, **kw):
            got = migrate({"langs": "en,ro,es,hu", "targetsOnly": True, **kw}, keys)
            self.assertFalse({"wallOff", "saidOff", "voiceLang", "wallBands", "ppstream"} & set(got))
            return got["projectors"], got["speakers"]
        self.assertEqual(was(), ({"0": ["en", "ro"], "1": ["es", "hu"]}, {"en": "", "ro": ""}))
        self.assertEqual(was(wallOff=["ro", "hu"], saidOff=["en"]), ({"0": ["en", "es"]}, {"en": "", "es": ""}))
        self.assertEqual(was(wallOff=["en", "ro", "es", "hu"]), ({"0": []}, {"en": "", "ro": ""}))      # a church without a screen
        self.assertEqual(was(voiceLang="es")[1], {"es": ""})
        self.assertEqual(was(voiceLang="fr")[1], {"en": "", "ro": ""})   # one that was not in the service
        self.assertEqual(was(wallBands=1)[0], {"0": ["en", "ro"]})       # before each had a switch: so many at once
        self.assertEqual(was({"ct_ppstream": "1"}, wallOff=["es", "hu"])[0], {"0": ["en", "ro"], "pp": ["en", "ro"]})
        self.assertNotIn("projectors", migrate({"tts": True}))
        kept = {"projectors": {"0": [], "1": ["en"]}, "speakers": {}}
        self.assertEqual({k: v for k, v in migrate({"langs": "en,ro", "wallOff": ["ro"], **kept}).items() if k in kept}, kept)


class TheRoom(transcript.Streamed):
    """A translator's captions, to the projectors and the voice."""

    def listen(self, langs, screens, speakers=None, on=True):
        self.open(model="gpt-6-sol", langs=langs, targets_only=True, voice={"on": on, "params": {}, "clauses": False},
                  room={"screens": screens, "speakers": {} if speakers is None else speakers})
        self.stream()

    def one(self, n, text="Domnul este păstorul meu și nu voi duce lipsă de nimic."):
        """A sentence in Romanian: ({language: the projectors it is on}, {the language spoken: its output})."""
        k, b = len(self.wall.put_), len(self.bodies)
        self.say(transcript.src(text))
        for _ in range(n):
            self.answer({"type": "final", "text": "Translated."})
        return {a["lang"]: a["on"] for a in self.wall.put_[k:]}, {x["target_lang"]: x["voice_out"] for x in self.bodies[b:] if x["tts"]}

    def test_whose_turn_it_is(self):
        self.assertEqual([turn(*x) for x in ((["ro", "en"], "ro"), (["ro", "en"], "en"), (["ro", "en"], "uk"), (["es"], "ro"), (["es"], "es"), ([], "ro"))],
                         ["en", "ro", "ro", "es", "", ""])

    def test_two_languages_take_turns_and_each_projector_has_its_own(self):
        self.listen(["ro", "en", "es"], {"0": ["ro", "en"], "1": ["es"]}, {"ro": "", "en": "", "es": "USB 3/4"})
        self.assertEqual(self.one(2), ({"en": ["0"], "es": ["1"]}, {"en": "", "es": "USB 3/4"}))

    def test_a_third_language_spoken_the_first_of_the_two_is_shown_and_said(self):
        """Never two at once: the room reads one line, and an output says one sentence."""
        self.listen(["en", "fr"], {"0": ["en", "fr"]}, {"en": "", "fr": ""})
        self.assertEqual(self.one(2), ({"en": ["0"], "fr": []}, {"en": ""}))

    def test_a_projector_of_one_language_and_one_on_both(self):
        self.listen(["en", "es"], {"0": ["en"], "1": ["en", "es"], "2": []})
        self.assertEqual(self.one(2), ({"en": ["0", "1"], "es": []}, {}))

    def test_said_on_an_output_and_not_shown(self):
        self.listen(["en", "es"], {"0": ["en"]}, {"es": "USB"})
        self.assertEqual(self.one(2), ({"en": ["0"], "es": []}, {"es": "USB"}))

    def test_nothing_is_said_with_the_voice_off_or_in_a_language_being_spoken(self):
        self.listen(["en"], {"0": ["en"]}, {"en": ""}, on=False)
        self.assertEqual(self.one(1), ({"en": ["0"]}, {}))
        self.setUp()
        self.listen(["ro", "en"], {"0": ["en"]}, {"ro": ""})
        self.assertEqual(self.one(1), ({"en": ["0"]}, {}))

    def test_a_translation_as_it_comes_goes_where_its_caption_will(self):
        for langs, on in ((["en"], ["1"]), (["en", "es"], ["1"])):
            with self.subTest(langs):
                self.setUp()
                self.listen(langs, {"0": [], "1": ["en"]})
                self.say(transcript.src("Domnul este păstorul meu și nu voi duce lipsă de nimic."))
                self.answer({"type": "delta", "text": "The Lord is my "}, {"type": "final", "text": "The Lord is my shepherd."})
                self.assertEqual([(a["kind"], a["on"]) for a in self.wall.put_ if a["text"].startswith("The")], [("partial", on), ("final", on)])


class Spoken(Speaker):
    """Soniox's own captions, with the settings as a service has them."""

    def listen(self, langs, **more):
        self.t.settings = Settings(self.e, {"settings": {"langs": langs, "model": "none-fast", **more}}, lambda d: None, service())
        self.t.settings.watchers.append(self.t.configure)
        self.e.post("audio", ev="open", src=self.src, hello={"client": "A", "sample_rate": 16000})
        self.drain()
        self.stream(base=0)

    def sentence(self, said, lang, at, into, text):
        self.say(words(said, lang, at), transcript.said_in(text, into), [dict(text="<end>", is_final=True)])

    def test_who_reads_the_language_being_spoken_reads_it_as_it_was_said(self):
        self.listen("en,ro", webText=["en"])
        self.sentence("We are glad to see you all here tonight.", "en", 0, "ro", "Ne bucurăm să vă vedem.")
        self.sentence("Mulțumim fraților pentru invitația voastră.", "ro", 4000, "en", "Thank you for the invitation.")
        self.assertEqual([(a["lang"], a["on"]) for a in self.wall.put_], [("ro", ["0"]), ("en", ["0"])])      # the projector, as ever
        self.assertEqual([x[1:] for x in self.wall.own],
                         [("en", "We are glad to see you all here tonight.", True, True),
                          ("ro", "Mulțumim fraților pentru invitația voastră.", False, True)])         # not on the website
        self.assertFalse(self.wall.beside)
        self.t.settings.set({"webText": ["en", "ro"]})
        self.sentence("You are welcome at this table.", "en", 8000, "ro", "Sunteți bineveniți la masă.")
        self.assertTrue(self.wall.beside)
        self.assertEqual(self.voice.said, [])

    def test_with_one_language_too_and_the_website_is_told_of_no_choice(self):
        self.listen("en", webText=["en"])
        self.say(words("We are so very glad to see all of you here again tonight.", "en", 0, status="none"), [dict(text="<end>", is_final=True)])
        self.clock.advance(5)
        self.drain()
        self.assertEqual([x[1:] for x in self.wall.own],
                         [("en", "We are so very glad to see all of you here again tonight.", True, False)])
        self.assertEqual(self.wall.put_, [])                             # the room's screen has nothing, as ever

    def test_a_guests_language_is_nobodys(self):
        self.listen("en,es")
        self.say(words("Dragi frați vă salutăm din biserica noastră.", "ro", 0, status="none"), [dict(text="<end>", is_final=True)])
        self.clock.advance(5)
        self.drain()
        self.assertEqual(self.wall.own, [])

    def test_what_is_not_clear_is_not_shown(self):
        self.listen("en,ro", webText=["en"])
        toks = [dict(t, confidence=.02) for t in words("Muttering of somebody far from the microphone tonight.", "en", 0)]
        self.say(toks, transcript.said_in("Un murmur.", "ro"), [dict(text="<end>", is_final=True)])
        self.assertEqual((self.wall.own, self.wall.put_), ([], []))

    def test_a_full_stop_that_came_late_goes_where_it_belongs(self):
        self.listen("en,ro")
        self.sentence("Let me say a word to our guests", "en", 0, "ro", "Un cuvânt oaspeților noștri")
        self.sentence(". You are welcome at this table", "en", 4000, "ro", ". Sunteți bineveniți la masă")
        first, second = self.wall.own[0][0], self.wall.own[-1][0]
        self.assertEqual([x[::2] for x in self.wall.own], [(first, "Let me say a word to our guests", True), (first, "Let me say a word to our guests.", True),
                                                          (second, "You are welcome at this table", True)])
        self.cmd("transcript.clear", wall=True)
        n = len(self.wall.own)
        self.sentence(". And you are among family here", "en", 8000, "ro", ". Sunteți în familie")
        self.assertEqual([x[2] for x in self.wall.own[n:]], ["And you are among family here"])      # what was wiped stays wiped

    def test_the_tables_count_at_once_and_open_no_stream(self):
        self.listen("en,ro", tts=True)
        n = len(self.src.did)
        self.sentence("Mulțumim fraților pentru invitația voastră.", "ro", 0, "en", "Thank you for the invitation.")
        self.assertEqual((self.t.state()["voices"], [v["target_lang"] for v in self.voice.said]), (["en"], ["en"]))
        self.assertNotIn("bands", self.t.state()["wall"])
        self.t.settings.set(check({"projectors": {"0": ["ro"], "1": ["en"]}, "speakers": {"ro": "Hall"}}))
        self.assertEqual((self.t.state()["pending"], self.t.state()["voices"], len(self.src.did)), (False, [], n))
        self.sentence("Domnul este păstorul meu.", "ro", 4000, "en", "The Lord is my shepherd.")
        self.assertEqual((self.wall.put_[-1]["on"], len(self.voice.said)), (["1"], 1))
        self.sentence("We are glad to see you all here tonight.", "en", 8000, "ro", "Ne bucurăm să vă vedem.")
        self.assertEqual((self.wall.put_[-1]["on"], [(v["target_lang"], v["voice_out"]) for v in self.voice.said], self.t.state()["voices"]),
                         (["0"], [("en", ""), ("ro", "Hall")], ["ro"]))

    def test_the_delay_is_measured_on_the_first_projector(self):
        for screens, first in (({"0": ["en"]}, "en"), ({"0": ["hu"], "1": ["en"]}, "hu"), ({"0": [], "1": ["hu"]}, "hu"), ({"0": []}, "en")):
            self.setUp()
            seen = []
            self.t.metrics = Metrics(self.clock)
            self.t.metrics.caption = lambda c: seen.append((c["lang"], not c["band"]))
            self.listen("en,hu,es", projectors=screens)
            said = words("Domnul este păstorul meu.", "ro", 0)
            self.say(said, transcript.said_in("The Lord is my shepherd.", "en"), [dict(text="<end>", is_final=True)])
            self.lane("hu", "open", base=0)
            self.lane("hu", "msg", msg={"tokens": said + transcript.said_in("Az Úr az én pásztorom.", "hu")}, audio=(1000.0, 20.0))
            told = [(m["lang"], m.get("first", not m.get("band"))) for m in self.events("transcript.caption") if m["kind"] == "final"]
            with self.subTest(screens):
                self.assertEqual(told, [("en", first == "en"), ("hu", first == "hu")])
                self.assertEqual(seen, told)

    def test_two_outputs_speak_at_once_each_with_a_queue_and_a_pace_of_its_own(self):
        self.listen("en,es,hu", tts=True, speakers={"en": "", "hu": "Hall"})
        self.say(words("Domnul este păstorul meu.", "ro", 0), transcript.said_in("The Lord is my shepherd.", "en"), [dict(text="<end>", is_final=True)])
        self.lane("hu", "open", base=0)
        self.lane("hu", "msg", msg={"tokens": words("Domnul este păstorul meu.", "ro", 0) + transcript.said_in("Az Úr az én pásztorom.", "hu")},
                  audio=(1000.0, 20.0))
        told = {m["lang"]: m for m in self.events("transcript.caption") if m.get("voice")}
        self.assertEqual({k: m["out"] for k, m in told.items()}, {"en": "", "hu": "Hall"})
        self.assertEqual([(v["target_lang"], v["cap"], v["voice_out"]) for v in self.voice.said],      # the page was told its voice first
                         [("en", told["en"]["voice"], ""), ("hu", told["hu"]["voice"], "Hall")])
        self.assertEqual({k: list(p._caps) for k, p in self.t.paces.items()}, {"": [told["en"]["voice"]], "Hall": [told["hu"]["voice"]]})
        self.e.by = self.t.client
        for out, queued in (("Hall", 7), ("", 1)):
            self.t._player({"out": out, "queued_s": queued, "held_s": 1})
        self.assertEqual(self.t._lag, {"": 2, "Hall": 8})


class OnTheWall(unittest.TestCase):
    def test_no_projector_has_it_and_only_the_website_is_told(self):
        clock, posted, told = FakeClock(), [], []
        e = engine.Engine(clock, lambda snap: hub.Hub(clock, snap))
        web = WebText(lambda p: posted.append(p) or True)
        other = type("Out", (), {"caption": lambda self, c, a: told.append(a), "clear": lambda self: None})()
        stored = []
        w = Wall(e, outputs=(web, other), on_store=lambda: stored.append(1))
        w.as_said("r5-1", "en", "Good morning.", 1000, web=True)
        w.as_said("r5-2", "ro", "Bună dimineața.", 2000)
        self.assertEqual([(s["id"], s["on"], s["lang"], s["done"]) for s in w.snapshot()["segs"]],
                         [("r5-1", [], "en", True), ("r5-2", [], "ro", True)])
        self.assertEqual((told, stored), ([{"web": True}, {"web": False}], []))       # no ProPresenter; the watch for captions minds it not
        web.out.stop() if hasattr(web.out, "stop") else None
        clock.advance(1)
        for _ in range(200):
            if posted:
                break
            __import__("time").sleep(.01)
        self.assertEqual(posted, [{"id": "r5-1", "text": "Good morning.", "done": True, "lang": "en", "t": 1000, "band": BANDS}])


if __name__ == "__main__":
    unittest.main()
