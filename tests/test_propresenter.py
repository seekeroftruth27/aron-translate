"""ProPresenter: what the server asks of its API (show, clear, a caption's text, the Look),
as its output makes those calls (aron/outputs/propresenter.py), and the /caps flags.

    python -m unittest discover -s tests -v
"""
import itertools
import time
import unittest

from support import FakeProPresenter, load_server, need_flask

MESSAGE = "LIVE Translation"
QUOTED = "LIVE%20Translation"


class Answer:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def get_json(self):
        return self._body


def post(server, **body):
    """One of the calls the server's ProPresenter output makes, through the functions it is
    given (app/server.py): show (only on the chosen Look), clear, or a line of text."""
    if not server.PROJECT_CAPABLE:
        return Answer(503, {"error": "ProPresenter not configured"})
    action = body.get("action") or "seg"
    if action == "clear":
        ok, err = server.parts.propresenter._pp_clear()
    elif action == "show":
        active, look, err = server.parts.propresenter._pp_look_state()
        if err:
            return Answer(502, {"error": err})
        if not active:
            return Answer(200, {"ok": True, "held": "look", "look": look})
        ok, err = server.parts.propresenter._pp_show()
    else:
        text = (body.get("text") or "")[:1000]
        if not text:
            return Answer(400, {"error": "missing text"})
        ok, err = server.parts.propresenter._pp_send_text(text)
    return Answer(200, {"ok": True}) if ok else Answer(502, {"error": err})


def look_state(server):
    active, look, err = server.parts.propresenter._pp_look_state()
    return {"error": err} if err else {"active": active, "look": look}


@need_flask
class NotConfigured(unittest.TestCase):
    def test_project_is_refused(self):
        self.assertEqual(post(load_server(), action="show").status_code, 503)

    def test_caps_say_so(self):
        caps = load_server().app.test_client().get("/caps").get_json()
        self.assertFalse(caps["propresenter"])
        self.assertFalse(caps["propresenter_follow_mic"])

    def test_url_without_a_message_is_not_configured(self):
        s = load_server(CT_PROPRESENTER_URL="http://127.0.0.1:1")
        self.assertEqual(post(s, action="show").status_code, 503)


@need_flask
class FollowTheMic(unittest.TestCase):
    """CT_PROPRESENTER_FOLLOW_MIC=1: the Message is only shown and cleared."""

    def setUp(self):
        self.pp = FakeProPresenter().__enter__()
        self.addCleanup(self.pp.__exit__)
        self.s = load_server(CT_PROPRESENTER_URL=self.pp.url, CT_PROPRESENTER_MESSAGE=MESSAGE,
                             CT_PROPRESENTER_FOLLOW_MIC=1)

    def test_show_triggers_the_message_with_no_token_values(self):
        r = post(self.s, action="show")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.pp.requests, [("POST", f"/v1/message/{QUOTED}/trigger", [])])

    def test_clear_clears_the_message(self):
        r = post(self.s, action="clear")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.pp.requests, [("GET", f"/v1/message/{QUOTED}/clear", None)])

    def test_the_message_may_be_named_by_uuid(self):
        uid = "3f370d4d-a5da-4ca2-afd8-a72632731508"
        s = load_server(CT_PROPRESENTER_URL=self.pp.url, CT_PROPRESENTER_MESSAGE=uid,
                        CT_PROPRESENTER_FOLLOW_MIC=1)
        post(s, action="show")
        self.assertEqual(self.pp.requests[-1][1], f"/v1/message/{uid}/trigger")

    def test_caps_advertise_it(self):
        caps = self.s.app.test_client().get("/caps").get_json()
        self.assertTrue(caps["propresenter"])
        self.assertTrue(caps["propresenter_follow_mic"])

    def test_a_trailing_slash_and_a_bare_host_are_tolerated(self):
        host = self.pp.url.replace("http://", "")
        for url in (self.pp.url + "/", host):
            self.pp.requests.clear()
            s = load_server(CT_PROPRESENTER_URL=url, CT_PROPRESENTER_MESSAGE=MESSAGE,
                            CT_PROPRESENTER_FOLLOW_MIC=1)
            self.assertEqual(post(s, action="show").status_code, 200, url)
            self.assertEqual(len(self.pp.requests), 1, url)


@need_flask
class CaptionText(unittest.TestCase):
    """Without follow-the-Mic the Message carries each caption in its text token."""

    def setUp(self):
        self.pp = FakeProPresenter().__enter__()
        self.addCleanup(self.pp.__exit__)
        self.s = load_server(CT_PROPRESENTER_URL=self.pp.url, CT_PROPRESENTER_MESSAGE=MESSAGE,
                             CT_PROPRESENTER_TOKEN="Message", CT_PROPRESENTER_TYPE="off")

    def test_text_goes_into_the_named_token(self):
        r = post(self.s, text="Bună ziua")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.pp.requests,
                         [("POST", f"/v1/message/{QUOTED}/trigger",
                           [{"name": "Message", "text": {"text": "Bună ziua"}}])])

    def test_empty_text_is_rejected_and_sends_nothing(self):
        self.assertEqual(post(self.s, text="").status_code, 400)
        self.assertEqual(self.pp.requests, [])

    def test_text_is_cut_at_a_thousand_characters(self):
        post(self.s, text="x" * 1500)
        self.assertEqual(len(self.pp.requests[0][2][0]["text"]["text"]), 1000)

    def test_follow_mic_is_off_by_default(self):
        caps = self.s.app.test_client().get("/caps").get_json()
        self.assertFalse(caps["propresenter_follow_mic"])


@need_flask
class LookGate(unittest.TestCase):
    """CT_PROPRESENTER_LOOK: the box follows the Mic only while that Look is live."""

    UUID = "9b1c5f0e-2d43-4b7a-8e61-0a7c3d2f4e15"

    def server(self, look, wanted="Translation"):
        pp = FakeProPresenter(look=look).__enter__()
        self.addCleanup(pp.__exit__)
        s = load_server(CT_PROPRESENTER_URL=pp.url, CT_PROPRESENTER_MESSAGE=MESSAGE,
                        CT_PROPRESENTER_FOLLOW_MIC=1, CT_PROPRESENTER_LOOK=wanted)
        return s, pp

    @staticmethod
    def look(name, uuid="0f0e0d0c-0000-4000-8000-000000000000"):
        # The shape of the published example: name/uuid under "id".
        return {"id": {"uuid": uuid, "name": name, "index": 0}, "screens": []}

    def test_show_on_the_chosen_look_triggers_the_message(self):
        s, pp = self.server(self.look("Translation"))
        r = post(s, action="show")
        self.assertEqual(r.get_json(), {"ok": True})
        self.assertEqual(pp.requests[-1], ("POST", f"/v1/message/{QUOTED}/trigger", []))

    def test_show_on_another_look_is_held_and_sends_nothing(self):
        s, pp = self.server(self.look("Worship"))
        r = post(s, action="show")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), {"ok": True, "held": "look", "look": "Worship"})
        self.assertEqual([q[1] for q in pp.requests], ["/v1/look/current"])

    def test_names_ignore_case_and_may_be_a_list_or_a_uuid(self):
        for wanted in ("translation", "Worship; TRANSLATION", " Worship ;Translation; ",
                       "Worship, TRANSLATION", self.UUID, "Worship; " + self.UUID):
            s, _ = self.server(self.look("Translation", self.UUID), wanted)
            self.assertEqual(post(s, action="show").get_json(), {"ok": True}, wanted)

    def test_a_look_not_in_the_list_is_held(self):
        s, _ = self.server(self.look("Worship"), "Speaking; Announcements")
        self.assertEqual(post(s, action="show").get_json()["held"], "look")

    def test_names_with_spaces(self):
        s, _ = self.server(self.look("Sunday Speaking"), "Announcements Wide; Sunday Speaking")
        self.assertEqual(post(s, action="show").get_json(), {"ok": True})
        s, _ = self.server(self.look("Sunday Speaking"), "sunday   speaking")   # spacing and case aside
        self.assertEqual(post(s, action="show").get_json(), {"ok": True})
        s, _ = self.server(self.look("Sunday"), "Sunday Speaking")              # a part is not the name
        self.assertEqual(post(s, action="show").get_json()["held"], "look")

    def test_with_semicolons_a_name_may_hold_a_comma(self):
        s, _ = self.server(self.look("Prayer, kneeling"), "Speaking; Prayer, kneeling")
        self.assertEqual(post(s, action="show").get_json(), {"ok": True})
        s, _ = self.server(self.look("Prayer"), "Speaking; Prayer, kneeling")
        self.assertEqual(post(s, action="show").get_json()["held"], "look")

    def test_a_flat_look_reply_is_read_too(self):
        s, _ = self.server({"uuid": self.UUID, "name": "Translation", "index": 0, "screens": []})
        self.assertEqual(post(s, action="show").get_json(), {"ok": True})

    def test_look_endpoint_reports_the_live_look(self):
        s, _ = self.server(self.look("Worship"))
        self.assertEqual(look_state(s), {"active": False, "look": "Worship"})

    def test_clear_never_asks_for_the_look(self):
        s, pp = self.server(self.look("Worship"))
        post(s, action="clear")
        self.assertEqual(pp.requests, [("GET", f"/v1/message/{QUOTED}/clear", None)])

    def test_caps_advertise_it_only_with_follow_mic(self):
        s, _ = self.server(self.look("Translation"))
        self.assertTrue(s.app.test_client().get("/caps").get_json()["propresenter_look"])
        with FakeProPresenter() as pp:
            t = load_server(CT_PROPRESENTER_URL=pp.url, CT_PROPRESENTER_MESSAGE=MESSAGE,
                            CT_PROPRESENTER_LOOK="Translation")
            self.assertFalse(t.app.test_client().get("/caps").get_json()["propresenter_look"])

    def test_without_a_look_show_does_not_ask(self):
        with FakeProPresenter() as pp:
            s = load_server(CT_PROPRESENTER_URL=pp.url, CT_PROPRESENTER_MESSAGE=MESSAGE,
                            CT_PROPRESENTER_FOLLOW_MIC=1)
            post(s, action="show")
            self.assertEqual([q[1] for q in pp.requests], [f"/v1/message/{QUOTED}/trigger"])
            self.assertEqual(look_state(s), {"active": True, "look": ""})

    def test_an_unreachable_look_query_is_a_502_and_shows_nothing(self):
        with FakeProPresenter(status=404) as pp:   # an older ProPresenter: no /v1/look/current
            s = load_server(CT_PROPRESENTER_URL=pp.url, CT_PROPRESENTER_MESSAGE=MESSAGE,
                            CT_PROPRESENTER_FOLLOW_MIC=1, CT_PROPRESENTER_LOOK="Translation")
            r = post(s, action="show")
            self.assertEqual(r.status_code, 502)
            self.assertIn("404", r.get_json()["error"])
            self.assertEqual([q[1] for q in pp.requests], ["/v1/look/current"])


@need_flask
class ProPresenterMisbehaves(unittest.TestCase):
    """A ProPresenter hiccup is reported to the page, never raised."""

    def test_an_error_status_becomes_502(self):
        with FakeProPresenter(status=500) as pp:
            s = load_server(CT_PROPRESENTER_URL=pp.url, CT_PROPRESENTER_MESSAGE=MESSAGE,
                            CT_PROPRESENTER_FOLLOW_MIC=1)
            for action in ("show", "clear"):
                r = post(s, action=action)
                self.assertEqual(r.status_code, 502, action)
                self.assertIn("500", r.get_json()["error"])

    def test_nothing_listening_becomes_502(self):
        with FakeProPresenter() as pp:
            url = pp.url
        s = load_server(CT_PROPRESENTER_URL=url, CT_PROPRESENTER_MESSAGE=MESSAGE,
                        CT_PROPRESENTER_FOLLOW_MIC=1)
        self.assertEqual(post(s, action="show").status_code, 502)


@need_flask
class QuietSetting(unittest.TestCase):
    """CT_PROPRESENTER_QUIET_S: seconds of silence that clear the box. 0 = never."""

    def quiet(self, **env):
        s = load_server(CT_PROPRESENTER_URL="http://127.0.0.1:1",
                        CT_PROPRESENTER_MESSAGE=MESSAGE, **env)
        return s.app.test_client().get("/caps").get_json()["propresenter_quiet_s"]

    def test_default_is_ten_seconds(self):
        self.assertEqual(self.quiet(), 10)

    def test_zero_means_never(self):
        self.assertEqual(self.quiet(CT_PROPRESENTER_QUIET_S=0), 0)

    def test_a_value_is_used(self):
        self.assertEqual(self.quiet(CT_PROPRESENTER_QUIET_S=25), 25)

    def test_junk_falls_back_to_the_default(self):
        self.assertEqual(self.quiet(CT_PROPRESENTER_QUIET_S="soon"), 10)

    def test_it_is_clamped(self):
        self.assertEqual(self.quiet(CT_PROPRESENTER_QUIET_S=-5), 0)
        self.assertEqual(self.quiet(CT_PROPRESENTER_QUIET_S=999999), 3600)


@need_flask
class TheServerFollows(unittest.TestCase):
    """The server shows and clears the box itself, with the Mic it decides."""

    SHOW = ("POST", f"/v1/message/{QUOTED}/trigger", [])
    CLEAR = ("GET", f"/v1/message/{QUOTED}/clear", None)

    def server(self, look=None, status=204, **env):
        self.pp = FakeProPresenter(status=status, look=look).__enter__()
        self.addCleanup(self.pp.__exit__)
        self.s = load_server(CT_PROPRESENTER_URL=self.pp.url, CT_PROPRESENTER_MESSAGE=MESSAGE,
                             CT_PROPRESENTER_FOLLOW_MIC=1, **env)
        from aron import hub
        self.page, self.cids = hub.Client("operator"), itertools.count()
        self.s.ENGINE.post("hello", client=self.page, hello={"protocol": 1, "client": "p", "topics": ["log", "mic"], "since": None})

    def cmd(self, name, **args):
        self.s.ENGINE.post("cmd", client=self.page, cid=str(next(self.cids)), name=name, args=args)

    def until(self, cond, timeout=4):
        end = time.time() + timeout
        while time.time() < end:
            if cond():
                return True
            time.sleep(0.01)
        return False

    def asked(self):
        return [r for r in self.pp.requests if "/message/" in r[1]]

    def said(self):
        import json
        out = []
        while (text := self.page.take(0)) is not None:
            out.append(json.loads(text))
        return [m["data"]["msg"] for m in out if m["type"] == "log"]

    def test_start_mute_unmute_stop(self):
        self.server()
        for (name, args), want in ((("listen.start", {}), self.SHOW), (("mic.set", {"mode": "singing"}), self.CLEAR),
                                   (("mic.set", {"mode": "speaking"}), self.SHOW), (("listen.stop", {}), self.CLEAR)):
            n = len(self.asked())
            self.cmd(name, **args)
            self.assertTrue(self.until(lambda: len(self.asked()) == n + 1), name)
            self.assertEqual(self.asked()[-1], want)
        self.assertTrue(self.until(lambda: self.s.parts.channel.MIC.moves[-1]["kind"] == "box"))
        self.assertEqual([(m["on"], m["why"]) for m in self.s.parts.channel.MIC.moves if m["kind"] == "box"],
                         [(True, "mic on"), (False, "mic off"), (True, "mic on"), (False, "mic off")])
        self.assertIn("ProPresenter box on (mic on)", said := self.said())
        self.assertIn("ProPresenter box off (mic off)", said)

    def test_silence_by_sonioxs_words(self):
        self.server(CT_PROPRESENTER_QUIET_S=1)
        self.s.parts.channel.FOLLOW.TICK_S = 0.05
        self.cmd("listen.start")
        for _ in range(30):                              # 1.5 s of words: it stays
            self.s.ENGINE.post("speech")
            time.sleep(0.05)
        self.assertEqual(self.asked(), [self.SHOW])
        self.assertTrue(self.until(lambda: len(self.asked()) == 2))
        self.assertEqual(self.asked()[-1], self.CLEAR)
        self.s.ENGINE.post("speech")
        self.assertTrue(self.until(lambda: len(self.asked()) == 3))
        self.assertEqual(self.asked()[-1], self.SHOW)

    def test_the_look_is_asked_for_and_followed(self):
        self.server(look=LookGate.look("Worship"), CT_PROPRESENTER_LOOK="Translation")
        self.s.parts.channel.FOLLOW.LOOK_S = 0.05
        self.cmd("listen.start")
        self.assertTrue(self.until(lambda: "ProPresenter box held: look \"Worship\" is not the translation look" in self.said()))
        self.assertEqual(self.asked(), [])
        self.pp.look = LookGate.look("Translation")
        self.assertTrue(self.until(lambda: self.asked() == [self.SHOW]))
        self.pp.look = LookGate.look("Worship")
        self.assertTrue(self.until(lambda: self.asked() == [self.SHOW, self.CLEAR]))
        self.cmd("listen.stop")
        self.until(lambda: self.s.parts.channel.MIC.page is None)
        time.sleep(0.2)
        n = len(self.pp.requests)
        time.sleep(0.3)
        self.assertEqual(len(self.pp.requests), n)       # stopped: the Look is asked for no more

    def test_one_that_does_not_answer_is_asked_again(self):
        self.server(status=500)
        self.s.parts.channel.FOLLOW._out._wait_s = 0.05
        self.cmd("listen.start")
        self.assertTrue(self.until(lambda: len(self.asked()) >= 3))
        self.pp.status = 204
        self.assertTrue(self.until(lambda: self.s.parts.channel.FOLLOW._out.state()["sent"] == 1))
        n = len(self.asked())
        time.sleep(0.4)
        self.assertEqual(len(self.asked()), n)           # and once it has, no more
        said = self.said()
        self.assertEqual([x for x in said if "500" in x], ["ProPresenter: ProPresenter HTTP 500"])      # said once
        self.assertIn("ProPresenter box on (mic on)", said)

    def test_a_mute_overtakes_a_show_still_being_tried(self):
        self.server(status=500)
        self.s.parts.channel.FOLLOW._out._wait_s = 0.2
        self.cmd("listen.start")
        self.assertTrue(self.until(lambda: self.asked()))
        self.cmd("mic.set", mode="singing")
        self.assertTrue(self.until(lambda: self.asked()[-1] == self.CLEAR, 1))
        self.pp.status = 204
        self.assertTrue(self.until(lambda: self.s.parts.channel.FOLLOW._out.state()["sent"] == 1))
        self.assertEqual(self.asked()[-1], self.CLEAR)

    def test_a_page_that_is_gone_leaves_the_box_as_it_is(self):
        self.server()
        self.cmd("listen.start")
        self.assertTrue(self.until(lambda: self.asked() == [self.SHOW]))
        self.s.ENGINE.post("bye", client=self.page)
        self.s.ENGINE.post("bye", client=self.page)
        self.assertTrue(self.until(lambda: "mic page" in self.s.ENGINE._live))
        self.s.ENGINE.on("now", self.s.parts.channel.MIC._away)
        self.s.ENGINE.post("now")
        self.assertTrue(self.until(lambda: self.s.parts.channel.MIC.page is None))
        time.sleep(0.2)
        self.assertEqual(self.asked(), [self.SHOW])

    def test_the_record_holds_what_it_did(self):
        self.server()
        self.cmd("listen.start", gates={"music": True, "prayer": False})
        self.cmd("gates.set", music=True, prayer=False)
        self.cmd("mic.set", mode="singing")
        self.assertTrue(self.until(lambda: any(m["kind"] == "mode" for m in self.s.parts.channel.MIC.moves)))
        info = self.s.parts.channel._session_server_info()
        self.assertEqual([m["kind"] for m in info["mic_moves"] if m["kind"] != "box"], ["manual", "mode"])
        self.assertEqual(self.s.parts.channel._session_server_info(time.time() * 1000 + 5)["mic_moves"], [])


if __name__ == "__main__":
    unittest.main()
