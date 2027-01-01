"""Languages on request: a phone on the website asks for one, the operator (or the service by
itself) answers. aron/asks.py against the real settings; the poller against a stand-in website."""
import unittest
from unittest import mock

from aron import engine, hub
from aron.asks import Asks
from aron.clock import FakeClock
from aron.outputs import web
from aron.outputs.web import WebAsks
from aron.settings import Settings
from test_service import service

NAMES = {"en": "English", "ro": "Romanian", "es": "Spanish", "hu": "Hungarian", "fr": "French", "it": "Italian",
         "hy": "Armenian", "cy": "Welsh"}


class Requests(unittest.TestCase):
    def setUp(self):
        self.clock, self.told, self.said = FakeClock(), [], []
        self.e = engine.Engine(self.clock, lambda snap: hub.Hub(self.clock, snap))
        self.s = Settings(self.e, {"settings": {"langs": "en,ro", "webText": ["en"], "webAsk": True}},
                          lambda saved: None, service())
        self.a = Asks(self.e, self.s, self.told.append, NAMES, lambda level, text: self.said.append(text))

    def page(self):
        return self.told[-1]

    def test_off_nothing_is_offered_and_nothing_shown(self):
        self.s.set({"webAsk": False})
        self.assertIsNone(self.a.menu)
        self.a.heard({"es": 3})
        self.assertEqual(self.page(), {"on": False, "old": False, "asks": [], "reading": {}})
        with self.assertRaises(ValueError):
            self.a._accept("es")
        self.assertEqual(self.s.values["langs"], "en,ro")

    def test_no_website_no_requests(self):
        s = Settings(self.e, {"settings": {"langs": "en", "webAsk": True}}, lambda saved: None, service(publish=False))
        self.assertIsNone(Asks(self.e, s, self.told.append).menu)

    def test_the_offer_is_what_the_model_writes_and_the_website_lacks(self):
        m = self.a.menu
        self.assertEqual((m["on"], m["speech"]), (["en"], []))
        self.assertEqual(m["offer"][0], "ro")                           # in the service, not on the website
        self.assertEqual(set(m["offer"]), {"ro", "es", "hu", "fr", "it", "hy", "cy"})
        self.assertEqual(m["names"]["hy"], "Armenian")
        self.s.set({"model": "none-fast"})                              # Soniox alone writes fewer
        self.assertEqual(set(self.a.menu["offer"]), {"ro", "es", "hu", "fr", "it"})
        self.s.set({"langs": "en,ro,es,hu,fr", "webText": ["en"]})      # five: no room for another
        self.assertEqual(self.a.menu["offer"], ["ro", "es", "hu", "fr"])

    def test_a_request_shows_and_a_click_adds_it_with_its_captions(self):
        self.a.heard({"en": 4, "es": 2, "fr": 1, "xx": 9})              # xx: not on offer, not shown
        self.assertEqual(self.page(), {"on": True, "old": False, "reading": {"en": 4},
                                       "asks": [{"lang": "es", "n": 2}, {"lang": "fr", "n": 1}]})
        self.assertEqual(self.said, ["website: 2 phones ask for Spanish", "website: 1 phone asks for French"])
        self.a.heard({"en": 4, "es": 3, "fr": 1})
        self.assertEqual(len(self.said), 2)                             # named once
        self.e._commands["asks.accept"][0]({"lang": "es"})
        v = self.s.values
        self.assertEqual((v["langs"], v["webText"], v["webSpeech"], v["webAsked"]), ("en,ro,es", ["en", "es"], [], ["es"]))
        self.assertNotIn("es", self.a.menu["offer"])
        self.assertEqual(self.a.menu["on"], ["en", "es"])
        self.assertEqual(self.page()["asks"], [{"lang": "fr", "n": 1}])
        self.assertEqual(self.page()["reading"], {"en": 4, "es": 3})    # those who asked now read it
        with self.assertRaises(ValueError):
            self.e._commands["asks.accept"][0]({"lang": "es"})          # a second window's click
        with self.assertRaises(ValueError):
            self.e._commands["asks.accept"][0]({})

    def test_a_language_of_the_service_asked_for_gets_its_website_only(self):
        self.a.heard({"ro": 1})
        self.a._accept("ro")
        v = self.s.values
        self.assertEqual((v["langs"], v["webText"], v["webAsked"]), ("en,ro", ["en", "ro"], []))

    def test_speech_as_the_others_have_theirs(self):
        self.s.set({"webSpeech": ["en"]})
        self.assertEqual(self.a.menu["speech"], ["en"])
        self.a._accept("es")
        self.assertEqual(self.s.values["webSpeech"], ["en", "es"])
        self.a._accept("hy")                                            # the voice cannot say it: captions only
        self.assertEqual((self.s.plan["out"]["text"], self.s.plan["out"]["speech"]), (["en", "es", "hy"], ["en", "es"]))

    def test_turned_down_it_is_not_offered_until_clear(self):
        self.a.heard({"es": 2})
        self.e._commands["asks.dismiss"][0]({"lang": "es"})
        self.assertNotIn("es", self.a.menu["offer"])
        self.assertEqual(self.page()["asks"], [])
        self.a.heard({"es": 2})                                         # the phone has not heard yet
        self.assertEqual(self.page()["asks"], [])
        self.a._cleared({"wall": True})                                 # the wall alone: still the same service
        self.assertNotIn("es", self.a.menu["offer"])
        self.a._cleared({})
        self.assertIn("es", self.a.menu["offer"])

    def test_removed_by_the_operator_it_is_no_longer_one_that_came_on_request(self):
        self.a._accept("es")
        self.s.set({"langs": "en,ro"})
        self.assertEqual((self.s.values["webAsked"], self.s.plan["out"]["text"]), ([], ["en"]))
        self.assertIn("es", self.a.menu["offer"])

    def test_without_asking_they_join_and_leave_when_nobody_reads(self):
        self.s.set({"webAskAuto": True, "langs": "en,ro,hu", "webText": ["en"]})
        self.a.heard({"es": 1, "fr": 5, "it": 2})                       # room for two: the most asked for
        self.assertEqual(self.s.values["langs"], "en,ro,hu,fr,it")
        self.assertEqual(self.s.values["webAsked"], ["fr", "it"])
        self.assertEqual(self.page()["asks"], [])                       # es: no room, so not offered
        for _ in range(100):                                            # 500 s of nobody reading Italian
            self.clock.advance(5)
            self.a.heard({"fr": 5})
        self.assertEqual(self.s.values["langs"], "en,ro,hu,fr,it")
        self.clock.advance(3600)                                        # the website away for an hour: 15 s counted
        self.a.heard({"fr": 5, "it": 1})                                # and someone reads it again
        for _ in range(119):
            self.clock.advance(5)
            self.a.heard({"fr": 5})
        self.assertEqual(self.s.values["langs"], "en,ro,hu,fr,it")
        self.clock.advance(5)
        self.a.heard({"fr": 5})
        self.assertEqual((self.s.values["langs"], self.s.values["webAsked"], self.s.plan["out"]["text"]),
                         ("en,ro,hu,fr", ["fr"], ["en", "fr"]))
        self.assertIn("website: Italian left the service: no phone has read it for 10 minutes", self.said)
        self.s.set({"webAskAuto": False})                               # by hand again: nothing leaves by itself
        for _ in range(200):
            self.clock.advance(5)
            self.a.heard({})
        self.assertEqual(self.s.values["langs"], "en,ro,hu,fr")

    def test_the_first_language_never_leaves_by_itself(self):
        self.s.set({"webAskAuto": True})
        self.a.heard({"es": 1})
        self.s.set({"langs": "es,en"})                                  # the operator made it the room's
        for _ in range(200):
            self.clock.advance(5)
            self.a.heard({})
        self.assertEqual(self.s.values["langs"], "es,en")

    def test_an_old_website_is_said_so(self):
        self.a.heard(None)
        self.assertEqual(self.page(), {"on": True, "old": True, "asks": [], "reading": {}})
        self.a.heard({})
        self.assertFalse(self.page()["old"])


class Poller(unittest.TestCase):
    def setUp(self):
        self.menu, self.posts, self.answer, self.heard, self.logged = None, [], {"ok": True, "want": {}}, [], []
        def post(payload):
            self.posts.append(payload)
            return self.answer
        self.w = WebAsks(post, lambda: self.menu, self.heard.append, lambda *a, **k: self.logged.append(a[0]))

    def test_while_requests_are_off_it_is_asked_only_what_its_files_can_do(self):
        off = {"action": "menu", "off": True}
        self.answer = None                                              # away: asked again
        self.assertEqual((self.w.once(), self.w.apart), (5.0, None))
        self.answer = False                                             # from before v3.2: now and then, said once
        self.assertEqual([self.w.once(), self.w.once(), self.w.apart], [60.0, 60.0, False])
        self.answer = {"ok": True, "want": {}}                          # uploaded
        self.assertEqual([self.w.once(), self.w.once(), self.w.apart], [5.0, 5.0, True])
        self.assertEqual((self.posts, self.heard, len(self.logged)), ([off] * 4, [], 1))

    def test_an_answer_that_says_nothing_of_its_files(self):
        for status, body, got in ((403, {"error": "bad token"}, None), (404, None, None), (503, None, None), (400, {"error": "missing id"}, False),
                                  (200, {"ok": True}, False), (200, {"ok": True, "want": {}}, {"ok": True, "want": {}})):
            answer = mock.Mock(status_code=status, json=mock.Mock(return_value=body))
            with self.subTest(status), mock.patch.object(web, "_get_http_session", lambda: mock.Mock(post=lambda *a, **k: answer)):
                self.assertEqual(web._relay_ask({"action": "menu"}), got)

    def test_the_menu_goes_and_the_counts_come(self):
        self.menu = {"on": ["en"], "speech": [], "offer": ["es"], "names": {"es": "Spanish"}}
        self.answer = {"ok": True, "want": {"es": 2}}
        self.assertEqual(self.w.once(), 5.0)
        self.assertEqual(self.posts, [{"action": "menu", **self.menu}])
        self.assertEqual(self.heard, [{"es": 2}])
        self.answer = None                                              # the website away: nothing told
        self.w.once()
        self.assertEqual(self.heard, [{"es": 2}])
        self.menu, self.answer = None, {"ok": True, "want": {}}         # switched off: the website hears it once
        self.w.once()
        self.w.once()
        self.assertEqual(self.posts[2:], [{"action": "menu", "off": True}])
        self.assertTrue(self.w.apart)

    def test_a_website_from_before_requests_is_asked_rarely_and_said_once(self):
        self.menu, self.answer = {"on": [], "speech": [], "offer": ["es"], "names": {}}, False
        self.assertEqual(self.w.once(), 60.0)
        self.assertEqual(self.w.once(), 60.0)
        self.assertEqual((self.heard, len(self.logged)), ([None, None], 1))
        self.answer = {"ok": True, "want": {}}                          # uploaded: back to every five seconds
        self.assertEqual(self.w.once(), 5.0)
        self.assertEqual(self.heard[-1], {})


if __name__ == "__main__":
    unittest.main()
