"""The server's endpoints, with no keys and no provider: the pages load, the
capability and status reports have their shape, a tool's captions reach the wall,
the routes only the old page used are gone, and bad input is refused.

    python -m unittest discover -s tests -v
"""
import json
import os
import re
import threading
import time
import unittest
import urllib.request
from unittest import mock

from support import load_server, need_flask

SESSION = "session-2026-11-02_10-00-00"


@need_flask
class Endpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = load_server()

    def setUp(self):
        self.c = self.server.app.test_client()


class Startup(Endpoints):
    def test_browser_can_request_the_page_as_soon_as_it_is_opened(self):
        s = self.server
        bound, results = [], []
        done = threading.Event()
        make = s.make_server

        def server(*args, **kwargs):
            bound.append(make(*args, **kwargs))
            return bound[0]

        def open_browser(url):
            try:
                with urllib.request.urlopen(url + "/instance", timeout=3) as response:
                    results.append(json.load(response))
            finally:
                done.set()

        with mock.patch.object(s, "PORT", 0), mock.patch.object(s, "make_server", server):
            runner = threading.Thread(target=s.serve, args=(open_browser,), daemon=True)
            runner.start()
            try:
                self.assertTrue(done.wait(5))
                self.assertEqual(results[0]["app"], "aron")
            finally:
                if bound:
                    bound[0].shutdown()
                runner.join(timeout=3)
            self.assertFalse(runner.is_alive())

    def test_windows_batch_launch_respects_ct_open(self):
        s = self.server
        with mock.patch.object(s.sys, "platform", "win32"), mock.patch.object(s.subprocess, "Popen") as run:
            with mock.patch.dict(os.environ, CT_OPEN="0"):
                s._open_windows("http://localhost:5000")
                run.assert_not_called()
            with mock.patch.dict(os.environ, CT_OPEN="1"):
                s._open_windows("http://localhost:5001")
                self.assertEqual(run.call_args.args[0][-1], "http://localhost:5001")

    def test_operator_does_not_wait_for_xai_discovery(self):
        import translate_xai as xai
        status = self.server.parts.status
        with mock.patch.object(status, "HAS_XAI_KEY", True), mock.patch.object(xai, "_catalogue", {"models": [], "at": 0}), \
                mock.patch.object(xai, "_get_session") as network, mock.patch.dict(os.environ, XAI_API_KEY="offline"):
            self.assertIn("grok-saved", [m["id"] for m in status._caps("grok-saved")["xai_models"]])
            self.assertNotIn("grok-reasoning", [m["id"] for m in status._caps("grok-reasoning")["xai_models"]])
            self.assertEqual(self.c.get("/caps?view=operator").status_code, 200)
            network.assert_not_called()
            fetched = [dict(id="grok-new", in_price=1)]
            with mock.patch.object(xai, "list_models", return_value=fetched), mock.patch.object(xai, "check_default_model"):
                report = mock.Mock()
                xai.warm(report)
                report.assert_called_once_with(fetched)


class Pages(Endpoints):
    def test_the_operator_page_loads(self):
        r = self.c.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"<html", r.data)

    def test_the_projector_page_loads(self):
        r = self.c.get("/projector")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"<html", r.data)

    def test_the_help_guide_is_a_pdf(self):
        r = self.c.get("/help")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data.startswith(b"%PDF"))

    def test_an_unknown_path_is_a_json_404(self):
        r = self.c.get("/nope")
        self.assertEqual(r.status_code, 404)
        self.assertIn("error", r.get_json())


class Reports(Endpoints):
    def test_caps_shape(self):
        caps = self.c.get("/caps").get_json()
        for key in ("languages", "target_languages", "tts", "stt", "publish",
                    "propresenter", "propresenter_follow_mic", "propresenter_quiet_s"):
            self.assertIn(key, caps)
        self.assertIn("auto", caps["languages"])
        self.assertNotIn("auto", caps["target_languages"])
        self.assertIn("ro", caps["target_languages"])

    def test_operator_receives_decisions_without_the_raw_provider_tables(self):
        full = self.c.get("/caps").get_json()
        controls = self.c.get("/caps?view=operator").get_json()
        self.assertEqual(controls["initial_settings"], full["initial_settings"])
        self.assertIn("menu", controls["initial_settings"])
        self.assertNotIn("params", controls["initial_settings"]["plan"]["voice"])
        for key in ("model_languages", "voice_languages", "xai_models", "available_models"):
            self.assertIn(key, full)
            self.assertNotIn(key, controls)

    def test_the_operators_pages_are_given_every_setting_they_read(self):
        full, controls = (self.c.get("/caps" + view).get_json() for view in ("", "?view=operator"))
        read = set()
        for folder in (os.path.join(self.server.HERE, "static", x) for x in ("operator", "lite", "shared")):
            for name in os.listdir(folder):
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    read.update(re.findall(r"\bcaps(?:\(\))?\.(\w+)", f.read()))
        self.assertLessEqual({"router_model", "voice_delay_s"}, read)
        self.assertEqual({k for k in read if k in full and k not in controls}, set())

    def test_without_keys_nothing_is_offered(self):
        caps = self.c.get("/caps").get_json()
        self.assertFalse(caps["stt"])
        self.assertFalse(caps["tts"])
        self.assertFalse(caps["publish"])
        self.assertFalse(caps["propresenter"])

    def test_status_names_the_three_keys(self):
        st = self.c.get("/status").get_json()
        self.assertEqual(set(st["keys"]), {"anthropic", "soniox", "elevenlabs"})
        self.assertFalse(st["keys"]["soniox"]["present"])

    def test_usage_starts_at_zero(self):
        usage = self.c.get("/usage").get_json()
        self.assertEqual(usage["session"]["claude_calls"], 0)
        self.assertEqual(usage["cost"]["total"], 0)

    def test_the_outputs_shape(self):
        self.assertLessEqual({"projectors", "web", "watch"}, set(self.server.parts.channel._pipe_status()))


class Refusals(Endpoints):
    def test_the_old_pages_routes_are_gone(self):
        """The page decides nothing now: what it asked, polled and posted for is the server's."""
        for path in ("/translate", "/route", "/quote-check", "/history", "/speak-stream", "/publish",
                     "/publish-audio", "/project", "/settings", "/session", "/sat"):
            self.assertEqual(self.c.post(path, json={}).status_code, 404, path)
        for path in ("/pipe-status", "/verse-feed", "/project/look", "/settings", "/cut-models"):
            self.assertEqual(self.c.get(path).status_code, 404, path)

    def test_there_is_no_per_segment_transcription(self):
        self.assertEqual(self.c.post("/stt", data=b"x").status_code, 404)

    def test_voices_say_why_there_are_none(self):
        self.assertEqual(self.c.get("/voices").get_json()["voices"], [])

    def test_unknown_record_action(self):
        self.assertEqual(self.c.post("/record", json={"action": "boom"}).status_code, 400)


class VoiceMenus(Endpoints):
    """The voices the page offers, and a captured one deleted, from the providers' own answers
    (aron/voices.py)."""

    def setUp(self):
        self.server = load_server()
        self.c = self.server.app.test_client()
        self.http = mock.Mock()
        for p in (mock.patch.object(self.server.parts.voices, "_get_http_session", lambda: self.http),
                  mock.patch.dict("os.environ", ELEVENLABS_API_KEY="k", SONIOX_API_KEY="k")):    # read as each call goes
            p.start()
            self.addCleanup(p.stop)

    def answer(self, status=200, body=None):
        r = mock.Mock(status_code=status)
        r.json.return_value = body or {}
        return r

    def test_captured_voices_come_first_then_the_pinned_ones(self):
        self.http.get.return_value = self.answer(body={"voices": [
            {"name": "Zed", "voice_id": "z1"}, {"name": "Adam Stone", "voice_id": "auq43ws1oslv0tO4BDa7"},
            {"name": "Mine", "voice_id": "m1", "category": "cloned"}, {"name": "ana", "voice_id": "a1"}]})
        got = self.c.get("/voices").get_json()
        self.assertEqual([v["voice_id"] for v in got["voices"]], ["m1", "auq43ws1oslv0tO4BDa7", "a1", "z1"])
        self.assertEqual(got["voices"][0]["description"], "Captured voice")
        self.assertNotIn("error", got)
        self.c.get("/voices")
        self.assertEqual(self.http.get.call_count, 1)              # kept for five minutes

    def test_a_refused_list_says_why(self):
        self.http.get.return_value = self.answer(401)
        self.assertEqual(self.c.get("/voices").get_json(), {"voices": [], "error": "HTTP 401"})

    def test_a_soniox_voice_already_gone_is_deleted(self):
        self.http.delete.return_value = self.answer(404)
        self.assertEqual(self.c.delete("/voice-clone/v1").get_json(), {"ok": True})
        self.http.delete.return_value = self.answer(500)
        r = self.c.delete("/voice-clone/v1")
        self.assertEqual((r.status_code, r.get_json()), (502, {"error": "HTTP 500"}))
        self.assertTrue(self.http.delete.call_args[0][0].endswith("/v1"))


class SpeechRequests(Endpoints):
    def test_speaker_changes_are_recorded_once_even_when_scores_change(self):
        s = self.server
        s.RECORD.replace(dict(id=SESSION))
        tell = s.parts.channel.SPEAKER._tell
        with mock.patch.object(s.TRANSCRIPT, "listening", True), mock.patch.object(s.TRANSCRIPT, "sid", SESSION):
            tell(dict(id="a", who="Amos", score=.85))
            tell(dict(id="a", who="Amos", score=.88))
            tell(dict(id=None, who=None, score=None))
        events = [e for e in s.RECORD.get(SESSION)["events"] if e["kind"] == "hearing"]
        self.assertEqual([(e["who"], e["match"]) for e in events], [("Amos", False), (None, False)])

    def test_replay_and_soundcheck_use_engine_selection(self):
        s = self.server
        params = dict(tts_provider="soniox", sx_voice="selected", sx={"speed": 1.1})
        plan = dict(langs=["ro"], voice=dict(params=params))
        def options(data, language):
            return dict(provider=data["tts_provider"], sx_voice=data["sx_voice"], language=language)

        with mock.patch.object(s.SETTINGS, "plan", plan), mock.patch.object(s, "TTS_CAPABLE", True), \
                mock.patch.object(s, "_tts_opts", side_effect=options) as opts, \
                mock.patch.object(s, "synthesize_bytes", return_value=b"clip") as synth, \
                mock.patch.object(s.costs, "tts"), mock.patch.object(s, "_bump_usage"):
            response = self.c.post("/speak", json=dict(text="Hello", target_lang="en", tts_provider="other", sx_voice="old"))
            self.assertEqual(response.status_code, 200)
            opts.assert_called_once_with(params, "en")
            synth.assert_called_once_with("Hello", provider="soniox", sx_voice="selected", language="en")
            stale = self.c.post("/speak", json=dict(soundcheck="old"))
            self.assertEqual(stale.status_code, 409)
            self.assertEqual(synth.call_count, 1)
            check = self.c.post("/speak", json=dict(soundcheck="selected"))
            self.assertEqual(check.get_json()["language"], "ro")
            self.assertTrue(synth.call_args.args[0].startswith("Har și pace"))
            self.assertEqual(synth.call_args.kwargs["language"], "ro")


class Recording(Endpoints):
    def test_status_and_clear(self):
        self.assertEqual(self.server.RECORDING.status()["clips"], 0)       # the channel's status.record
        self.assertEqual(self.c.post("/record", json={"action": "clear"}).get_json()["clips"], 0)

    def test_on_and_off(self):
        self.assertFalse(self.c.post("/record", json={"action": "off"}).get_json()["enabled"])
        self.assertTrue(self.c.post("/record", json={"action": "on"}).get_json()["enabled"])

    def test_saving_an_empty_recording_is_refused(self):
        self.c.post("/record", json={"action": "clear"})
        self.assertEqual(self.c.post("/record", json={"action": "save"}).status_code, 409)


class PushWatchdog(Endpoints):
    """The server sees both ends of the push -- the words Soniox finalizes and the captions
    /caption stores -- and reports speech that waits too long for a stored caption."""

    def setUp(self):
        self.server = load_server()
        self.c = self.server.app.test_client()
        s = self.server
        s.parts.channel.CT_PUSH_WATCH_S, s.parts.channel.CT_PUSH_WATCH_WORDS = 12, 6
        s.parts.channel._WD.update(since=None, words=0, open=None, episodes=[], seq=0, thread=True)  # no timer thread

    def words(self, n, **kw):
        return [dict({"text": " w%d" % i, "is_final": True}, **kw) for i in range(n)]

    def test_transitions_are_recorded_without_a_polling_browser(self):
        s = self.server
        s.RECORD.replace(dict(id=SESSION))
        ch = s.parts.channel
        ch._wd_speech(self.words(8), now=100)
        ch._wd_check(now=113)
        ch._wd_check(now=114)
        ch._wd_caption(now=130)
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            events = [e for e in s.RECORD.get(SESSION)["events"] if e["kind"] == "push_gap"]
            if len(events) >= 2:
                break
            time.sleep(.01)
        self.assertEqual([(e["recovered"], e["secs"]) for e in events], [(None, 13), (True, 30)])
        self.assertEqual(events[0]["from"], events[1]["from"])

    def test_no_episode_under_the_wait_or_the_word_count(self):
        s = self.server
        s.parts.channel._wd_speech(self.words(8), now=100)
        s.parts.channel._wd_check(now=105)                       # 5 s: normal
        self.assertIsNone(s.parts.channel._wd_report(now=105)["gap_s"])
        s.parts.channel._wd_stream_closed(now=106)
        s.parts.channel._wd_speech(self.words(3), now=200)       # too few words
        s.parts.channel._wd_check(now=300)
        self.assertEqual(s.parts.channel._wd_report(now=300)["episodes"], [])

    def test_speech_with_no_stored_caption_opens_an_episode(self):
        s = self.server
        s.parts.channel._wd_speech(self.words(4), now=100)
        s.parts.channel._wd_speech(self.words(4), now=104)
        s.parts.channel._wd_check(now=113)
        r = s.parts.channel._wd_report(now=113)
        self.assertEqual(r["gap_s"], 13.0)
        self.assertEqual(len(r["episodes"]), 1)
        self.assertEqual(r["episodes"][0]["words"], 8)
        self.assertIsNone(r["episodes"][0]["recovered"])
        s.parts.channel._wd_check(now=120)                       # still the same episode
        self.assertEqual(len(s.parts.channel._wd_report(now=120)["episodes"]), 1)

    def test_a_stored_caption_closes_it_with_its_length(self):
        s = self.server
        s.parts.channel._wd_speech(self.words(8), now=100)
        s.parts.channel._wd_check(now=115)
        s.parts.channel._wd_caption(now=131)
        r = s.parts.channel._wd_report(now=140)
        self.assertIsNone(r["gap_s"])
        self.assertTrue(r["episodes"][0]["recovered"])
        self.assertEqual(r["episodes"][0]["secs"], 31.0)
        s.parts.channel._wd_check(now=200)                       # nothing owed any more
        self.assertEqual(len(s.parts.channel._wd_report(now=200)["episodes"]), 1)

    def test_a_closed_stream_ends_the_watch(self):
        s = self.server
        s.parts.channel._wd_speech(self.words(8), now=100)
        s.parts.channel._wd_stream_closed(now=105)               # muted, held for music, stopped
        s.parts.channel._wd_check(now=200)
        self.assertEqual(s.parts.channel._wd_report(now=200)["episodes"], [])
        s.parts.channel._wd_speech(self.words(8), now=300)
        s.parts.channel._wd_check(now=315)
        s.parts.channel._wd_stream_closed(now=330)
        e = s.parts.channel._wd_report(now=330)["episodes"][0]
        self.assertIs(e["recovered"], False)
        self.assertEqual(e["ended"], "the speech stream closed")

    def test_only_finalized_original_words_count(self):
        s = self.server
        toks = (self.words(10, translation_status="translation")        # Soniox's own translation
                + [{"text": "<end>", "is_final": True}, {"text": "<fin>", "is_final": True},
                   {"text": " ,", "is_final": True}]                    # no letters
                + [{"text": " draft", "is_final": False}] * 10)         # not final yet
        s.parts.channel._wd_speech(toks, now=100)
        s.parts.channel._wd_check(now=200)
        self.assertEqual(s.parts.channel._wd_report(now=200)["episodes"], [])

    def test_off_when_the_wait_is_zero(self):
        s = self.server
        s.parts.channel.CT_PUSH_WATCH_S = 0
        s.parts.channel._wd_speech(self.words(20), now=100)
        s.parts.channel._wd_check(now=500)
        self.assertEqual(s.parts.channel._wd_report(now=500)["episodes"], [])

    def test_the_wall_and_the_outputs_status_are_wired(self):
        s = self.server
        s.parts.channel._wd_speech(self.words(8), now=s.time.monotonic() - 30)
        s.parts.channel._wd_check()
        self.assertIsNotNone(s.parts.channel._pipe_status()["watch"]["gap_s"])
        self.c.post("/caption", json={"id": "z", "text": "Hello", "done": True})
        self.assertTrue(settled(s, lambda: s.parts.channel._pipe_status()["watch"]["gap_s"] is None))
        self.assertTrue(s.parts.channel._pipe_status()["watch"]["episodes"][0]["recovered"])
        # an empty text, or a clear, is not a caption
        s.parts.channel._wd_speech(self.words(8), now=s.time.monotonic() - 30)
        s.parts.channel._wd_check()
        self.c.post("/caption", json={"id": "z2", "text": "", "done": False})
        self.c.post("/caption", json={"action": "clear"})
        settled(s, lambda: False, 0.3)
        self.assertIsNotNone(s.parts.channel._pipe_status()["watch"]["gap_s"])


class VoiceTiming(Endpoints):
    """A clip's first audio line says how long its request has been on the server, so the
    page can tell time queued in the browser from time spent waiting here."""

    def setUp(self):
        self.server = load_server()

    def lines(self, meta):
        def fake(text, stats=None, **opts):
            stats["ttfb_ms"] = 40
            yield b"one"
            yield b"two"
        with mock.patch.object(self.server.parts.tts, "synthesize_stream", fake):
            return [json.loads(x) for x in self.server.parts.tts._tts_chunk_lines("Amin.", {"provider": "soniox"}, meta)]

    def test_the_first_line_counts_from_the_request(self):
        out = self.lines({"t_in": time.monotonic() - 0.5})
        self.assertGreaterEqual(out[0]["in_ms"], 500)
        self.assertLess(out[0]["in_ms"], 5000)
        self.assertEqual(out[0]["ttfb_ms"], 40)
        self.assertNotIn("in_ms", out[1])

    def test_a_one_chunk_clip_carries_it_too(self):
        def fake(text, stats=None, **opts):
            yield b"only"
        with mock.patch.object(self.server.parts.tts, "synthesize_stream", fake):
            out = [json.loads(x) for x in self.server.parts.tts._tts_chunk_lines(
                "Amin.", {"provider": "soniox"}, {"t_in": time.monotonic()})]
        self.assertTrue(out[0]["last"])
        self.assertIn("in_ms", out[0])

    def test_no_stamp_no_number(self):
        self.assertNotIn("in_ms", self.lines({"src": "x"})[0])
        self.assertNotIn("in_ms", self.lines(None)[0])


class CaptionStore(Endpoints):
    """POST /caption: a tool's captions, onto the wall the projectors read (aron/outputs/wall.py)."""

    def setUp(self):
        self.server = load_server()
        self.c = self.server.app.test_client()

    def feed(self):
        settled(self.server, lambda: False, 0.05)
        return self.c.get("/caption-feed?since=-1&pid=t").get_json()

    def put(self, sid, text, done=False):
        return self.c.post("/caption", json={"id": sid, "text": text, "done": done}).get_json()

    def test_a_caption_appears_and_updates_in_place(self):
        self.put("a", "Hel")
        self.put("a", "Hello", done=True)
        self.assertEqual(self.feed()["segs"], [{"id": "a", "text": "Hello", "done": True, "on": ["0"]}])

    def test_a_text_plain_post_is_read_as_the_same_json(self):
        r = self.c.post("/caption", data=json.dumps({"id": "p", "text": "Plain", "done": True}),
                        headers={"Content-Type": "text/plain;charset=UTF-8"})
        self.assertTrue(r.get_json()["ok"])
        self.assertEqual(self.feed()["segs"], [{"id": "p", "text": "Plain", "done": True, "on": ["0"]}])

    def test_a_body_that_is_not_json_is_ignored(self):
        before = self.feed()["rev"]
        for body in ("not json", "[1,2]", ""):
            r = self.c.post("/caption", data=body, headers={"Content-Type": "text/plain"})
            self.assertTrue(r.get_json()["ok"])
        self.assertEqual(self.feed()["rev"], before)

    def test_clear_empties_the_wall_and_bumps_the_epoch(self):
        self.put("a", "x")
        before = self.feed()
        self.c.post("/caption", json={"action": "clear"})
        after = self.feed()
        self.assertEqual(after["segs"], [])
        self.assertGreater(after["epoch"], before["epoch"])

    def test_nothing_changed_is_reported_cheaply(self):
        self.put("a", "x")
        rev = self.feed()["rev"]
        r = self.c.get(f"/caption-feed?since={rev}&pid=t").get_json()
        self.assertFalse(r["changed"])
        self.assertNotIn("segs", r)

    def test_a_late_partial_never_replaces_its_final(self):
        self.put("a", "Hello there.", done=True)
        self.put("a", "Hello th", done=False)
        self.assertEqual(self.feed()["segs"][0]["text"], "Hello there.")

    def test_pace_is_clamped(self):
        self.c.post("/caption", json={"type": "pace", "wps": 5000, "dwell": 1000,          # dwell: Hold, until 2026-12-26
                                      "highlight": 99, "lines": 99, "font": 1})
        self.assertEqual(self.feed()["pace"], {"wps": 1000, "highlight": 12, "lines": 12, "font": 30})

    def test_a_feed_poll_counts_as_a_projector(self):
        self.c.get("/caption-feed?since=-1&pid=one")
        self.c.get("/caption-feed?since=-1&pid=two")
        self.assertGreaterEqual(self.server.parts.channel._pipe_status()["projectors"], 2)


@need_flask
class Recognizer(unittest.TestCase):
    """Soniox's realtime model (aron/hearing.py): stt-rt-v6 alone, v5 being on its way out, and a
    CT_SONIOX_MODEL naming no model Soniox runs is set aside, with the health light saying so."""

    def caps_and_issue(self, model):
        server = load_server(CT_SONIOX_MODEL=model)
        caps = server.app.test_client().get("/caps").get_json()
        health = server.parts.channel.HEALTH
        settled(server, lambda: health.get("soniox.model") is not None, 1.0)
        return server, caps, health.get("soniox.model")

    def test_v6_alone_by_default(self):
        _, caps, issue = self.caps_and_issue("")
        self.assertEqual(caps["soniox_model"], "stt-rt-v6")
        self.assertEqual(caps["soniox_models"], ["stt-rt-v6"])     # one choice: the page shows no menu
        self.assertIsNone(issue)

    def test_a_misspelled_model_is_set_aside(self):
        server, caps, issue = self.caps_and_issue("stt-vt-6")      # the 2026-11-29 .env
        self.assertEqual(caps["soniox_model"], "stt-rt-v6")
        self.assertEqual(caps["soniox_models"], ["stt-rt-v6"])
        self.assertEqual(issue["level"], "warn")
        self.assertIn("stt-vt-6", issue["text"])
        self.assertIn("stt-rt-v6", issue["text"])
        self.assertIn("CT_SONIOX_MODEL", issue["hint"])
        with mock.patch.dict("os.environ", {"SONIOX_API_KEY": "k"}):
            config = server.parts.hearing._soniox_config({"sx_model": "stt-vt-6"})[0]
        self.assertEqual(config["model"], "stt-rt-v6")

    def test_v5_opens_as_v6_from_env_and_from_a_saved_pick(self):
        server, caps, issue = self.caps_and_issue("stt-rt-v5")
        self.assertEqual(caps["soniox_models"], ["stt-rt-v6"])
        self.assertIn("February 2027", issue["text"])
        with mock.patch.dict("os.environ", {"SONIOX_API_KEY": "k"}):
            config = server.parts.hearing._soniox_config({"sx_model": "stt-rt-v5"})[0]
        self.assertEqual(config["model"], "stt-rt-v6")

    def test_another_realtime_model_can_be_tried(self):
        server, caps, issue = self.caps_and_issue("stt-rt-v7")
        self.assertEqual(caps["soniox_model"], "stt-rt-v7")
        self.assertEqual(caps["soniox_models"], ["stt-rt-v6", "stt-rt-v7"])
        self.assertIsNone(issue)
        with mock.patch.dict("os.environ", {"SONIOX_API_KEY": "k"}):
            self.assertEqual(server.parts.hearing._soniox_config({"sx_model": "stt-rt-v6"})[0]["model"], "stt-rt-v6")
            self.assertEqual(server.parts.hearing._soniox_config({})[0]["model"], "stt-rt-v7")


def settled(server, cond, timeout=3.0):
    """The engine has taken what was posted to it (and cond holds), within timeout."""
    end = time.time() + timeout
    while time.time() < end:
        if server.ENGINE.depth() == 0 and cond():
            return True
        time.sleep(0.01)
    return False


if __name__ == "__main__":
    unittest.main()
