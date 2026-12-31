"""Áron Lite (CT_LITE): the engine as the full version runs it, with a few settings left to choose
(aron/lite.py) and a page of its own (its scripts: tests/js/lite.test.js)."""
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "scripts"), os.path.dirname(os.path.abspath(__file__))]
from aron import engine, hub                                       # noqa: E402
from aron.clock import FakeClock                                   # noqa: E402
from aron.lite import Lite, OFFERED                                # noqa: E402
from aron.recorder import Recording                                # noqa: E402
from aron.service import SOUNDCHECK                                # noqa: E402
from aron.settings import SCHEMA, Settings                         # noqa: E402
from support import load_server, need_flask                        # noqa: E402
from test_service import service                                   # noqa: E402


class Offered(unittest.TestCase):
    """What the operator may choose, and what is chosen for them."""

    def settings(self, saved=None, **caps):
        clock = FakeClock()
        caps = {**service(router=caps.get("openai", True), soniox_models=["stt-rt-v5", "stt-rt-v6"],
                          propresenter=True).c, **caps}
        self.kept = []
        return Settings(engine.Engine(clock, lambda snap: hub.Hub(clock, snap)), {"settings": saved or {}}, self.kept.append,
                        Lite(caps, lambda params, lang: True))

    def test_what_it_starts_with(self):
        s = self.settings()
        self.assertEqual((s.values["langs"], s.values["model"], s.values["musicGate"]), ("en,es", "gpt-6.1-terra", "tight"))
        self.assertEqual([s.values[k] for k in ("autoMode", "router", "rec", "autoPrayer", "tts", "attendant")],
                         [True, True, True, False, False, False])
        self.assertEqual(s.plan["room"], dict(screens={"0": ["en", "es"]}, speakers={"en": "", "es": ""}))      # one window, one output
        s.set({"langs": "es,ro"})
        self.assertEqual(s.plan["room"], dict(screens={"0": ["es", "ro"]}, speakers={"es": "", "ro": ""}))
        s.set({"langs": "en,es"})
        self.assertEqual((s.values["ears"], s.values["webText"], s.values["wallLines"]), ([], [], 3))
        self.assertTrue(s.plan["router"])
        self.assertEqual((s.plan["two_way"], s.plan["streams"]), (["en", "es"], 1))     # one stream, both ways
        self.assertTrue(s.plan["voice"]["steady"])                                      # each sentence as far behind him as the last

    def test_without_an_openai_key_soniox_translates_alone(self):
        s = self.settings(openai=False, router=False)
        self.assertEqual((s.values["model"], s.plan["router"], s.plan["native"]), ("none-fast", False, True))

    def test_only_what_the_page_shows_can_be_changed(self):
        self.assertLessEqual(set(OFFERED), set(SCHEMA))
        s = self.settings()
        for key, value in dict(model="gpt-6-sol", router=False, musicGate="loose", ears=["openai"], sxModel="stt-rt-v5",
                               projectors={"0": ["en"]}, speakers={}, attendant=True, voiceprintMatch=True).items():
            with self.assertRaisesRegex(ValueError, f"{key}: Áron Lite has no such setting"):
                s.set({key: value})
        self.assertFalse(self.kept)
        s.set(dict(tts=True, sxVoice="Maya", wallLines=2, autoPrayer=True, autoMode=False))
        self.assertEqual([s.values[k] for k in ("tts", "sxVoice", "wallLines", "autoPrayer", "autoMode")], [True, "Maya", 2, True, False])

    def test_a_file_of_the_full_version_changes_nothing_it_does_not_offer(self):
        s = self.settings(dict(langs="ro,en,hu", model="gpt-6-sol-fast", router=False, musicGate="loose", ears=["openai"],
                               exprTags=True, tts=True))
        self.assertEqual((s.values["langs"], s.values["model"], s.values["router"], s.values["musicGate"], s.values["ears"],
                          s.values["exprTags"]), ("ro,en", "gpt-6.1-terra", True, "tight", [], False))
        self.assertTrue(s.values["tts"])

    def test_two_languages_always(self):
        for saved, pair in ((None, "en,es"), ("ro", "ro,en"), ("en", "en,es"), ("hy,ro", "ro,en"), ("xx", "en,es"), ("hu,ro,en", "hu,ro")):
            self.assertEqual(self.settings(saved and {"langs": saved}).values["langs"], pair, saved)
        s = self.settings()
        for wrong in ("en", "en,en", "en,ro,hu", "en,hy", "en,xx", ""):                     # hy: nobody can hear it
            with self.assertRaises(ValueError, msg=wrong):
                s.set({"langs": wrong})
        s.set({"langs": "ro,en"})
        self.assertEqual(s.plan["langs"], ["ro", "en"])

    def test_the_website_is_on_or_off_for_the_pair(self):
        s = self.settings()
        s.set({"webText": ["en"]})
        self.assertEqual((s.values["webText"], s.values["webSpeech"], s.plan["out"]["text"]), (["en", "es"], [], ["en", "es"]))
        s.set({"langs": "ro,hu", "webSpeech": ["ro"]})
        self.assertEqual((s.values["webText"], s.values["webSpeech"]), (["ro", "hu"], ["ro", "hu"]))
        s.set({"webText": []})
        self.assertEqual(s.plan["out"]["text"], [])

    def test_the_menu_has_the_languages_and_no_models(self):
        menu = self.settings().snapshot()["menu"]
        self.assertEqual(menu["languages"], ["en", "ro", "es", "hu", "fr", "it"])           # those that can be heard
        self.assertEqual(menu["models"], [])

    def test_the_record_says_it_was_lite(self):
        s = self.settings()
        d = s.service.describe(s.values, s.plan)
        self.assertEqual((d["Edition"], d["Translator"]), ("Lite", "gpt-6.1-terra"))
        self.assertNotIn("Edition", service().describe(service().defaults, service().plan(service().defaults)))

    def test_the_voice_can_be_heard_in_each_language(self):
        s = self.settings({"langs": "ro,hu"})
        self.assertEqual(s.service.soundcheck(s.plan), ("ro", SOUNDCHECK["ro"]))
        self.assertEqual(s.service.soundcheck(s.plan, "hu"), ("hu", SOUNDCHECK["hu"]))
        self.assertEqual(s.service.soundcheck(s.plan, "fr"), ("ro", SOUNDCHECK["ro"]))      # not one of the two
        s.set({"langs": "it,ro"})
        with mock.patch.dict(SOUNDCHECK, clear=False):
            del SOUNDCHECK["it"]
            self.assertEqual(s.service.soundcheck(s.plan, "it"), ("en", SOUNDCHECK["en"]))  # no sentence in it: the English one


class OneServiceOneRecording(unittest.TestCase):
    """Its page has no Save and Clear: each service's audio is kept by itself."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        with mock.patch.dict(os.environ, CT_RECORD="1", CT_RECORD_AUTOSAVE="1", CT_RECORD_DIR=self.tmp.name):
            self.r = Recording()
        self.r.extras = lambda sid=None: {"session.json": json.dumps({"id": sid or "newest"}).encode()}

    def say(self, text, at):
        self.r.add(bytes.fromhex("fff3a4c4") + bytes(380), text=text, lang="en", spoke_at=at)

    def settle(self):
        for t in threading.enumerate():
            if t.name == "recording":
                t.join(10)

    def folders(self):
        return sorted(p.name for p in Path(self.tmp.name).iterdir())

    def test_the_next_service_begins_with_an_empty_buffer(self):
        self.r.service("one")
        self.say("morning", 1_800_000_000)
        self.r.service("one")                                       # told again with every row: the same service
        self.assertEqual(self.r.status()["clips"], 1)
        self.r.service("two")
        self.assertEqual((self.r.status()["clips"], self.r.status()["bytes"]), (0, 0))
        self.settle()
        self.assertEqual(len(self.folders()), 1)
        kept = Path(self.tmp.name) / self.folders()[0]
        self.assertIn("morning", (kept / "captions.srt").read_text(encoding="utf-8"))
        self.assertEqual(json.loads((kept / "session.json").read_text())["id"], "one")     # its own record, not the newest's
        self.say("evening", 1_800_030_000)
        self.assertNotIn("morning", self.r.srt())
        self.r.save("exit")
        self.assertEqual(len(self.folders()), 2)

    def test_one_saved_already_is_not_written_again(self):
        self.r.service("one")
        self.say("morning", 1_800_000_000)
        saved = Path(self.r.save("page gone"))
        (saved / "audio.mp3").write_bytes(b"as it was")
        self.r.service("two")
        self.settle()
        self.assertEqual((saved / "audio.mp3").read_bytes(), b"as it was")
        self.assertEqual(json.loads((saved / "session.json").read_text())["id"], "one")

    def test_saved_as_it_goes_on_only_the_new_audio_is_written(self):
        self.r.service("one")
        self.say("one", 1_800_000_000)
        at = Path(self.r.save("so far"))
        with mock.patch.object(self.r, "_write", wraps=self.r._write) as wrote:
            self.say("two", 1_800_000_060)
            self.assertEqual(Path(self.r.save("so far")), at)
            self.assertNotIn("audio.mp3", wrote.call_args.args[1])
        self.assertEqual((at / "audio.mp3").read_bytes(), self.r.mp3())
        self.assertIn("two", (at / "captions.srt").read_text(encoding="utf-8"))
        self.say("three", 1_800_000_120)
        whole = self.r.mp3()
        self.r.service("two")                                       # what the last save had not
        self.settle()
        self.assertEqual(((at / "audio.mp3").read_bytes(), self.folders()), (whole, [at.name]))

    def test_an_audio_file_that_is_not_what_it_was_is_written_whole(self):
        self.say("one", 1_800_000_000)
        audio = Path(self.r.save()) / "audio.mp3"
        for spoil in (lambda: audio.write_bytes(b"cut off"), audio.unlink):
            spoil()
            self.say("another", 1_800_000_060)
            self.r.save()
            self.assertEqual(audio.read_bytes(), self.r.mp3())

    def test_emptied_while_it_is_written_the_next_service_is_not_taken_for_saved(self):
        self.r.service("one")
        self.say("morning", 1_800_000_000)
        real = self.r._write

        def write(out, parts):
            self.r.service("two")                                   # Start, in the middle of it
            self.say("evening", 1_800_030_000)
            real(out, parts)
        with mock.patch.object(self.r, "_write", write):
            self.r.save("so far")
        self.settle()
        self.assertFalse(self.r.status()["saved_current"])
        self.r.save("exit")
        self.assertEqual(len(self.folders()), 2)

    def test_with_autosave_off_nothing_is_lost(self):
        self.r.autosave = False
        self.r.service("one")
        self.say("morning", 1_800_000_000)
        self.r.service("two")
        self.assertEqual((self.r.status()["clips"], self.folders()), (1, []))

    def test_but_a_full_one_begins_again(self):
        self.r.autosave, self.r.max_bytes = False, 384
        self.r.service("one")
        for _ in range(2):
            self.say("morning", 1_800_000_000)
        self.assertTrue(self.r.status()["full"])
        self.r.service("two")
        self.say("evening", 1_800_030_000)
        self.assertEqual((self.r.status()["full"], self.r.status()["clips"], self.folders()), (False, 1, []))
        self.assertIn("evening", self.r.srt())


@need_flask
class Served(unittest.TestCase):
    """app/server.py as Áron Lite."""

    def server(self, files=None, **env):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name, langs in (files or {}).items():
            Path(tmp.name, name).write_text(json.dumps({"at": 1, "settings": langs}), encoding="utf-8")
        warm = mock.patch("translate_openai.warm")                   # with a key, it would call on OpenAI as it starts
        warm.start()
        self.addCleanup(warm.stop)
        s = load_server(CT_LITE="1", SONIOX_API_KEY="k", CT_RECORD_DIR=tmp.name, **env)
        s.dir = Path(tmp.name)
        return s

    def test_it_opens_only_where_env_asks_for_it(self):
        """A church that upgrades finds what it had."""
        for said, page in (("", b"/static/operator/main.js"), ("0", b"/static/operator/main.js"), ("1", b"/static/lite/main.js")):
            self.assertIn(page, load_server(CT_LITE=said).app.test_client().get("/").data, said)

    def test_its_page_its_caps_and_what_it_leaves_out(self):
        s = self.server(OPENAI_API_KEY="k", CT_PROPRESENTER_URL="10.0.0.9:1025", CT_PROPRESENTER_MESSAGE="M",
                        CT_YOUTUBE_CAPTION_URL="https://upload.youtube.example/x")
        c = s.app.test_client()
        self.assertIn(b"/static/lite/main.js", c.get("/").data)
        caps = c.get("/caps?view=operator").get_json()
        self.assertEqual((caps["lite"], caps["version"], caps["lan_url"], caps["propresenter"]), (True, s.APP_VERSION, "", False))
        self.assertEqual(caps["initial_settings"]["values"]["model"], "gpt-6.1-terra")
        self.assertGreater(len(caps["initial_settings"]["menu"]["languages"]), 50)
        self.assertFalse(s.parts.propresenter.PROJECT_CAPABLE or s.parts.youtube.YOUTUBE_CAPABLE)
        self.assertEqual(s.parts.hearing.SONIOX_RT_MODEL, "stt-rt-v6")
        self.assertEqual(self.server(CT_SONIOX_MODEL="stt-rt-v7").parts.hearing.SONIOX_RT_MODEL, "stt-rt-v7")
        self.assertEqual([x.SETTINGS.plan["voice"]["delay_s"] for x in (s, self.server(CT_VOICE_DELAY_S="7"), load_server())], [10, 7, 12])

    def test_the_full_version_is_as_it_was(self):
        s = load_server(SONIOX_API_KEY="k")
        c = s.app.test_client()
        self.assertIn(b"/static/operator/main.js", c.get("/").data)
        self.assertFalse(c.get("/caps?view=operator").get_json()["lite"])
        self.assertEqual(s.parts.hearing.SONIOX_RT_MODEL, "stt-rt-v6")

    def test_another_computer_shows_the_screen_and_no_more(self):
        c = self.server(CT_LAN="1", CT_PORT="5123").app.test_client()
        url = c.get("/caps?view=operator").get_json()["lan_url"]
        self.assertRegex(url or "http://1.1.1.1:5123", r"^http://[\d.]+:5123$")                          # "": no network here
        far = dict(base_url="http://192.168.1.50:5123", environ_overrides={"REMOTE_ADDR": "192.168.1.20"})
        self.assertTrue(c.get("/caps", **far).get_json()["projector_window"])       # a double click fills it there too
        self.assertEqual((c.get("/", **far).data, c.get("/static/lite/main.js", **far).status_code), (c.get("/projector", **far).data, 403))
        self.assertIn(b"static/projector/main.js", c.get("/", **far).data)          # that address is the projector for it
        self.assertIn(b"static/lite/main.js", c.get("/", base_url="http://localhost:5123").data)

    def test_settings_of_its_own(self):
        full = {"operator-settings.json": {"langs": "hu,ro", "model": "gpt-6-sol", "tts": True}}
        s = self.server(full)
        self.assertEqual((s.SETTINGS.values["langs"], s.SETTINGS.values["tts"]), ("hu,ro", False))       # the languages alone
        s.parts.session._settings_q.put({"at": 1, "settings": {"langs": "fr,en"}, "keys": {}})
        s.parts.session._settings_q.join()
        self.assertEqual(json.loads((s.dir / "lite-settings.json").read_text())["settings"]["langs"], "fr,en")
        self.assertEqual(json.loads((s.dir / "operator-settings.json").read_text())["settings"], full["operator-settings.json"])
        both = self.server({**full, "lite-settings.json": {"langs": "en,pt"}})
        self.assertEqual(both.SETTINGS.values["langs"], "en,pt")

    def test_the_voice_is_kept_as_the_service_goes_on(self):
        s = self.server()
        self.addCleanup(s.RECORDING.clear)                           # or the tests' end would write it, too
        ch, kept = s.parts.channel, []
        keep, save = ch._keep_voice, ch._autosave

        def at(t, src, clips=0):
            for _ in range(clips):
                s.RECORDING.add(bytes.fromhex("fff3a4c4") + bytes(380), text="Amen.", lang="en")
            ch.TRANSCRIPT.src = src
            keep(1000.0 + t)
            return len(kept)
        with mock.patch.object(ch, "_keep_voice", lambda now: None), mock.patch.object(ch, "_kept", (0, 0.0)), \
                mock.patch.object(ch, "_autosave", lambda why: (kept.append(why), save(why))):       # the server's own is still
            page = object()
            self.assertEqual(at(0, page), 0)                         # nothing said yet
            self.assertEqual([at(1, page, 1), at(2, page, 1), at(60, page, 1), at(61, page), at(130, page)], [1, 1, 1, 2, 2])
            self.assertEqual([at(131, page, 1), at(132, page, 1)], [3, 3])
            self.assertEqual([at(133, None), at(134, None), at(135, None)], [3, 4, 4])       # Stop, or the page closed
            self.assertEqual([at(136, None, 1), at(137, None), at(138, None)], [4, 5, 5])    # what it was still saying
            with mock.patch.object(s.RECORDING, "save", side_effect=OSError(28, "No space left on device")), \
                    mock.patch("builtins.print"):
                self.assertEqual([at(200, None, 1), at(204, None), at(259, None), at(260, None)], [6, 6, 6, 7])
        folder, = s.dir.glob("service-*")
        self.assertEqual(len((folder / "audio.mp3").read_bytes()), 6 * 384)

    def light(self, s, key):
        """What the light says of `key`, once the engine has done all it was given."""
        done = threading.Event()
        s.ENGINE.on("test", done.set)
        s.ENGINE.post("test")
        self.assertTrue(done.wait(10))
        return s.parts.channel.HEALTH.get(key)

    def test_checks_nobody_answers_are_on_the_light(self):
        """A key OpenAI refuses, or an account with no credit: every line stays as Soniox has it, and nothing
        else on the page shows that."""
        s = self.server(OPENAI_API_KEY="k")
        gate, ask = s.parts.translate.router_gate, s.parts.channel._engine_providers()
        line, on = {"ro": "Una", "en": "One", "ctx": []}, threading.Event()

        def check(**out):
            with mock.patch.object(gate, "decide", lambda *a, **k: {"route": False, "why": "", "ms": 90, "bad": None, "sl": None, **out}), \
                    mock.patch("builtins.print"):
                ask["route"](line, on)
            return (self.light(s, "router") or {}).get("text", "")
        self.assertEqual([check(err=gate.REFUSED), check(err=gate.REFUSED)], ["", ""])         # once is nothing
        self.assertEqual(check(err=gate.REFUSED), "The lines are not being checked: OpenAI does not accept the key")
        self.assertIn(".env", self.light(s, "router")["hint"])
        self.assertIn("no credit", check(err=gate.SPENT))
        self.assertEqual(check(bad=.1, sl=None, err="no answer from OpenAI"), "")                  # half an answer is one
        self.assertEqual([check(err="x"), check(err="x"), check(bad=.1, sl=.1), check(err="x"), check(err="x")], [""] * 5)

    def test_a_line_is_translated_and_not_kept_by_the_translator(self):
        """Several may be asked for one line: the pipeline says which was shown, and is the context of the next."""
        ch, on, asked = self.server(OPENAI_API_KEY="k").parts.channel, threading.Event(), []

        def redo(**line):
            with mock.patch.object(ch, "translate_lines", lambda body, *a: (asked.append(body), (x for x in [json.dumps(line)]))[1]):
                return ch._engine_providers()["translate"]({"text": "Una."}, on)
        self.assertEqual(redo(type="error", error="OpenAI API: HTTP 404: no such model"), {"error": "OpenAI API: HTTP 404: no such model"})
        self.assertEqual(redo(type="final", text="One.", seconds=.5, mark=".", runaway=True), {"text": "One.", "mark": ".", "runaway": True})
        self.assertEqual(asked, [{"text": "Una.", "keep": False}] * 2)

    def test_a_refused_key_is_on_the_light_from_the_start(self):
        from aron import first_run
        s = self.server(OPENAI_API_KEY="k")
        with mock.patch.object(first_run, "trouble", lambda name, key: None):                       # not reached: nothing to say
            s.parts.channel._check_keys()
        self.assertEqual((self.light(s, "stream"), self.light(s, "router")), (None, None))
        with mock.patch.object(first_run, "trouble", lambda name, key: "no"), \
                mock.patch.dict(os.environ, SONIOX_API_KEY="k", OPENAI_API_KEY="k"):
            s.parts.channel._check_keys()
        self.assertEqual((self.light(s, "stream")["level"], self.light(s, "router")["level"]), ("error", "warn"))

    def test_the_connection_test_asks_only_whom_it_uses(self):
        def asked(s):
            with mock.patch("socket.getaddrinfo", side_effect=OSError("no network here")):
                return [h["label"] for h in s.app.test_client().get("/netdiag").get_json()["hosts"]]
        keys = dict(OPENAI_API_KEY="k", XAI_API_KEY="k", GEMINI_API_KEY="k")
        self.assertEqual(asked(self.server(**keys)), ["Soniox STT", "Soniox TTS", "OpenAI"])
        with mock.patch.dict(os.environ, ANTHROPIC_API_KEY="k"):                                    # it says a line shorter
            self.assertEqual(asked(self.server()), ["Soniox STT", "Soniox TTS", "Anthropic"])

    def test_the_sound_check_in_either_language(self):
        s = self.server({"lite-settings.json": {"langs": "en,ro"}})
        said = []
        with mock.patch.object(s, "synthesize_bytes", side_effect=lambda text, **o: said.append((o["language"], text)) or b"clip"), \
                mock.patch.object(s.costs, "tts"):
            voice = s._tts_opts(s.SETTINGS.plan["voice"]["params"], "en")["sx_voice"]
            for lang in ("en", "ro"):
                got = s.app.test_client().post("/speak", json=dict(soundcheck=voice, target_lang=lang)).get_json()
                self.assertEqual(got["language"], lang)
        self.assertEqual(said, [("en", SOUNDCHECK["en"]), ("ro", SOUNDCHECK["ro"])])


if __name__ == "__main__":
    unittest.main()
