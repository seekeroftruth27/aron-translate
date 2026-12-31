"""The settings on the server: aron/settings.py, and /settings beside it."""
import itertools
import json
import os
import sys
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aron import engine as eng, hub, settings                        # noqa: E402
from aron.clock import FakeClock                                     # noqa: E402
from support import load_server, need_flask                          # noqa: E402

# What a v2.22 page saved (a real file's shape, its device ids made up).
CID = itertools.count()
V2 = {"gain": "2", "pace": "1", "paceV": 2, "wallWps": "8", "wallDwell": "0", "wallHighlight": "3",
      "wallLines": "2", "device": "a9", "sxModel": "stt-rt-v6", "tts": True, "langs": "en,ro", "autoFlip": True,
      "autoMode": True, "autoPrayer": True, "attendant": False, "model": "gpt-6.1-terra", "speed": "110",
      "voiceDelay": None, "elVoice": "", "ttsOut": "d4", "ears": [], "ttsProv": "soniox", "sxVoice": "Evan",
      "exprTags": False, "cloneAccent": True, "cloneStrength": "medium", "rec": True, "recAuto": True}
KEYS = {"ct_router": "1", "ct_webstream": "1", "ct_ppstream": "0"}


class Schema(unittest.TestCase):
    def test_a_v2_file_migrates_whole(self):
        got = settings.migrate(V2, KEYS)
        self.assertEqual(set(got), set(V2) - {"paceV", "autoFlip", "wallDwell"} | {"router", "webstream", "webText", "webSpeech", "projectors", "speakers"})
        self.assertEqual((got["gain"], got["pace"], got["wallWps"], got["langs"], got["router"]), (2, 1, 8, "en,ro", True))
        self.assertEqual((got["projectors"], got["speakers"]), ({"0": ["en", "ro"]}, {"en": "", "ro": ""}))
        self.assertEqual((got["webText"], got["webSpeech"]), (["en", "ro"], ["en", "ro"]))   # the one Web switch, for each

    def test_round_trip(self):
        got = settings.migrate(V2, KEYS)
        f = settings.to_file(got, 5)
        self.assertEqual(settings.migrate(f["settings"], f["keys"]), got)
        self.assertEqual(json.loads(json.dumps(f)), f)
        self.assertEqual(f["settings"]["paceV"], 2)          # an older version reads the pace right

    def test_older_settings(self):
        m = settings.migrate
        self.assertEqual(m({"pace": "0"})["pace"], 1)         # before the Soniox stop: Pronto
        self.assertEqual(m({"pace": "2"})["pace"], 3)
        self.assertEqual(m({"pace": "0", "paceV": 2})["pace"], 0)      # Soniox's own pieces, as that stop had it and this one has
        self.assertEqual([m({"sent": x})["pace"] for x in ("600", "1300", "2500")], [1, 2, 3])
        self.assertEqual(m({"model": "none"})["model"], "none-fast")
        self.assertEqual(m({"model": "gemini-3.6-flash+hears"})["model"], "gemini-3.6-flash")
        self.assertEqual(m({"ttsProv": "elevenlabs", "elModel": "eleven_v3"})["ttsProv"], "eleven_v4_turbo")
        self.assertEqual(m({"ear2": True})["ears"], ["elevenlabs"])

    def test_what_it_cannot_use_is_left_out_and_never_raises(self):
        for s in (None, [], "x", {"pace": "x"}, {"pace": [], "gain": {}}, {"gain": "nan"}, {"langs": "<b>"},
                  {"sent": {}}, {"model": 3}, {"nope": 1}):
            self.assertNotIn("nope", settings.migrate(s, "x"))
        self.assertEqual(settings.migrate({"gain": "nan", "tts": True}), {"tts": True})

    def test_refused(self):
        for ch in ({"gain": 31}, {"gain": "x"}, {"gain": True}, {"gain": float("nan")}, {"pace": 2.5}, {"pace": 4},
                   {"tts": "yes"}, {"tts": 1}, {"langs": ""}, {"langs": "en,ro,es,de,fr,it"}, {"langs": "EN"}, {"device": "x" * 300},
                   {"model": "a\nb"}, {"ears": "x"}, {"ears": ["x"] * 9}, {"ears": [1]}, {"cloneStrength": "huge"},
                   {"voiceDelay": 5}, {"voiceFit": "fast"}, {"voiceFit": 2}, {"nope": 1}, {}, [], None,
                   {"gain": None}, {3: 1}):
            with self.assertRaises(ValueError, msg=ch):
                settings.check(ch)

    def test_the_languages_remembered_may_be_more_than_those_of_the_service(self):
        many = ["en", "ro", "hu", "de", "zh-Hant", "es", "fr", "it", "pl", "uk", "ru", "bg"]
        self.assertEqual(settings.check({"langsUsed": many}), {"langsUsed": many})
        for v in (many + ["sr"], ["EN"], "en", None):
            with self.assertRaises(ValueError, msg=v):
                settings.check({"langsUsed": v})

    def test_up_to_five_targets(self):
        for v in ("en", "en,ro", "en,ro,hu", "en,ro,hu,de,zh-Hant"):
            self.assertEqual(settings.check({"langs": v}), {"langs": v})
        for ch in ({"wallBands": 2}, {"langs": "en,,ro"}, {"langs": "en,ro,"}):      # Bands left the settings 2026-12-24
            with self.assertRaises(ValueError, msg=ch):
                settings.check(ch)

    def test_each_languages_website(self):
        for v in ([], ["en"], ["en", "ro", "hu", "de", "zh-Hant"]):
            self.assertEqual(settings.check({"webText": v, "webSpeech": v}), {"webText": v, "webSpeech": v})
        self.assertEqual(settings.check({"webText": ["en", "en"]}), {"webText": ["en"]})
        for ch in ({"webText": "en"}, {"webText": ["EN"]}, {"webText": ["en,ro"]}, {"webText": [1]}, {"webSpeech": None},
                   {"webSpeech": ["en", "ro", "hu", "de", "fr", "es"]}):
            with self.assertRaises(ValueError, msg=ch):
                settings.check(ch)

    def test_the_one_web_switch_becomes_each_languages(self):
        m = settings.migrate
        self.assertEqual({k: v for k, v in m({"langs": "ro,en,es", "tts": False}, {"ct_webstream": "1"}).items()
                          if k.startswith("web")}, {"webstream": True, "webText": ["ro", "en", "es"]})
        self.assertNotIn("webText", m({"langs": "ro,en"}, {"ct_webstream": "0"}))
        self.assertEqual(m({"langs": "ro,en", "tts": True, "webText": ["en"], "webSpeech": []}, {"ct_webstream": "1"})
                         ["webText"], ["en"])                    # chosen since: kept

    def test_when_behind_takes_its_three(self):
        for v in ("condense", "luna", "late"):
            self.assertEqual(settings.check({"voiceFit": v}), {"voiceFit": v})

    def test_all_or_none(self):
        with self.assertRaises(ValueError):
            settings.check({"gain": 3, "speed": 500})

    def test_every_setting_the_page_saves_is_in_the_schema(self):
        with open(os.path.join(ROOT, "app", "static", "operator", "settings.js"), encoding="utf-8") as f:
            html = f.read()
        a = html.index("function readSettings(){")
        src = "\n".join(x.split("//")[0] for x in html[a:html.index("};", a)].splitlines())
        import re
        keys = set(re.findall(r"[{,]\s*(\w+)(?=\s*[:,}])", src.split("return", 1)[1])) - {"paceV"}
        # the server's to keep, and the page shows them: webAsked, the languages that came on request (aron/asks.py);
        # langsUsed, those used here before
        self.assertEqual(keys, set(settings.SCHEMA) - set(settings.FLAGS) - {"device", "ttsOut", "gain", "webAsked", "langsUsed"})
        a = html.index("const APPLY={")
        self.assertEqual(set(re.findall(r"(?:^|[ ,])(\w+):v=>", html[a:html.index("  };", a)])), set(settings.SCHEMA) - {"device", "ttsOut", "gain"})


class Kept(unittest.TestCase):
    def setUp(self):
        self.clock, self.saved = FakeClock(), []
        self.e = eng.Engine(self.clock, lambda snap: hub.Hub(self.clock, snap), log=lambda *a, **k: None)
        self.s = settings.Settings(self.e, {"at": 1, "settings": V2, "keys": KEYS}, self.saved.append)

    def drain(self):
        while self.e.step():
            pass

    def page(self, name):
        c = hub.Client("operator")
        self.e.post("hello", client=c, hello={"protocol": 1, "client": name, "topics": ["settings"], "since": None})
        self.drain()
        return c

    def got(self, c, type_):
        out = []
        while True:
            t = c.take(0)
            if t is None:
                return [m for m in out if m["type"] == type_]
            out.append(json.loads(t))

    def set(self, c, **changes):
        self.e.post("cmd", client=c, cid=str(next(CID)), name="settings.set", args={"changes": changes})
        self.drain()

    def test_every_page_hears_of_a_change_and_whose_it_was(self):
        a, b = self.page("a"), self.page("b")
        self.set(a, gain=5)
        for c in (a, b):
            self.assertEqual([m["data"] for m in self.got(c, "settings.changed")], [{"changes": {"gain": 5}, "by": "a"}])
        self.assertEqual(self.saved[-1]["settings"]["gain"], 5)
        self.assertIsNone(self.e.by)

    def test_no_change_no_event_no_write(self):
        a = self.page("a")
        self.set(a, gain="2")
        self.assertEqual((self.got(a, "settings.changed"), self.saved), ([], []))

    def test_a_refusal_changes_nothing(self):
        a = self.page("a")
        self.set(a, gain=5, speed=999)
        ack = self.got(a, "ack")[0]
        self.assertFalse(ack["ok"])
        self.assertIn("speed", ack["error"])
        self.assertEqual((self.s.values["gain"], self.saved), (2, []))

    def test_the_snapshot(self):
        self.assertEqual(self.got(self.page("a"), "snapshot")[0]["data"]["values"]["model"], "gpt-6.1-terra")


@need_flask
class Served(unittest.TestCase):
    def test_saved_beside_the_recordings(self):
        """What the engine's settings keep is written to operator-settings.json, off its thread."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            srv = load_server()
            srv.RECORDING.save_dir = lambda: tmp
            srv.parts.session._settings_q.put({"at": 10 ** 13, "settings": V2, "keys": KEYS})
            srv.parts.session._settings_q.join()
            with open(os.path.join(tmp, "operator-settings.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["keys"], KEYS)


if __name__ == "__main__":
    unittest.main()
