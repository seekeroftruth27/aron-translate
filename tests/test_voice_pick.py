"""Which voice a caption is spoken in (aron/voice_pick.py): Default is the voice used last, else
.env's, else the account's first; a voice that is not there is left out and the caption is said
in the next one. 2026-12-06: CT_EL_VOICE had a 1 for an l, and the room had no voice for 43 min."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aron.voice_pick import not_found, VoicePick                       # noqa: E402
from support import load_server, need_flask                            # noqa: E402

TYPO, ADAM, ALIN = "auq43ws1os1v0tO4BDa7", "auq43ws1oslv0tO4BDa7", "RTdt951E9UjXCTZ81q8w"
ACCOUNT = [{"voice_id": ALIN, "name": "Pastor Alin Bob", "cloned": True}, {"voice_id": ADAM, "name": "Adam Stone"}]


class Pick(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "voices-used.json")
        self.listed = 0

        def account():
            self.listed += 1
            return list(ACCOUNT), None
        self.account = account
        self.said = []

    def tearDown(self):
        self.dir.cleanup()

    def pick(self, env=TYPO, path=None):
        return VoicePick({"elevenlabs": self.account, "soniox": lambda: ([], "none")}, path or self.path,
                         {"elevenlabs": env}, log=lambda *a, **k: self.said.append(a[0]))

    def test_a_picked_voice_is_used_without_asking_the_account(self):
        self.assertEqual(self.pick().pick("elevenlabs", ALIN), (ALIN, "asked"))
        self.assertEqual(self.listed, 0)

    def test_default_is_the_voice_used_last_and_that_outlives_a_restart(self):
        p = self.pick()
        p.used("elevenlabs", ALIN)
        self.assertEqual(p.pick("elevenlabs"), (ALIN, "last"))
        self.assertEqual(self.pick().pick("elevenlabs"), (ALIN, "last"))           # read back from the file
        self.assertEqual(json.load(open(self.path)), {"elevenlabs": ALIN})

    def test_a_dotenv_voice_the_account_does_not_have_is_left_out(self):
        p = self.pick()
        self.assertEqual(p.pick("elevenlabs"), (TYPO, "env"))                  # nothing checked yet
        self.assertEqual(p.env_missing("elevenlabs"), TYPO)
        self.assertEqual(p.default("elevenlabs"), {"voice_id": ALIN, "name": "Pastor Alin Bob",
                                                   "why": "the first on the account"})
        self.assertEqual(p.pick("elevenlabs"), (ALIN, "first"))

    def test_a_list_that_failed_in_part_leaves_the_dotenv_voice_alone(self):
        """2026-12-08, Jo's laptop: Soniox's built-in voices did not list, its captures did, and
        Default left Adrian for the capture for the rest of the run."""
        state = {"err": "Read timed out"}
        sx = lambda: ([{"voice_id": "sx-clone", "name": "yours truly", "cloned": True}]
                      + ([] if state["err"] else [{"voice_id": "Adrian", "name": "Adrian"}]), state["err"])
        p = VoicePick({"elevenlabs": self.account, "soniox": sx}, self.path, {"soniox": "Adrian"})
        self.assertIsNone(p.env_missing("soniox"))
        self.assertEqual(p.default("soniox")["voice_id"], "Adrian")
        self.assertEqual(p.pick("soniox"), ("Adrian", "env"))
        state["err"] = None                                                   # listed in full: still there
        self.assertEqual(p.default("soniox")["voice_id"], "Adrian")
        p2 = VoicePick({"elevenlabs": self.account, "soniox": sx}, self.path, {"soniox": "Adriann"})
        self.assertEqual(p2.env_missing("soniox"), "Adriann")                 # a whole list can say it is gone
        self.assertEqual(p2.default("soniox")["voice_id"], "sx-clone")

    def test_a_good_dotenv_voice_is_default_until_one_is_used(self):
        p = self.pick(env=ADAM)
        self.assertIsNone(p.env_missing("elevenlabs"))
        self.assertEqual(p.default("elevenlabs")["voice_id"], ADAM)
        p.used("elevenlabs", ALIN)
        self.assertEqual(p.default("elevenlabs"), {"voice_id": ALIN, "name": "Pastor Alin Bob", "why": "used last"})

    def test_a_voice_that_is_gone_is_not_asked_for_again(self):
        p = self.pick(env=ADAM)
        p.used("elevenlabs", ALIN)
        p.gone("elevenlabs", ALIN)
        self.assertEqual(p.pick("elevenlabs", ALIN), (ADAM, "env"))            # picked, gone: Default
        self.assertEqual(json.load(open(self.path)), {})                       # and not Default any more
        self.assertIn(ALIN, self.said[0])
        p.gone("elevenlabs", ADAM)
        self.assertEqual(p.pick("elevenlabs"), (None, "no voice"))

    def test_no_list_no_file(self):
        p = VoicePick({"elevenlabs": lambda: (_ for _ in ()).throw(OSError("down"))}, None, {})
        self.assertEqual(p.pick("elevenlabs"), (None, "no voice"))
        p.used("elevenlabs", ADAM)
        self.assertEqual(p.pick("elevenlabs"), (ADAM, "last"))

    def test_what_each_provider_says_when_a_voice_is_not_there(self):
        self.assertTrue(not_found('ElevenLabs TTS 404: {"detail":{"type":"not_found","code":"voice_not_found",'
                                  '"message":"A voice with voice_id \'auq43ws1os1v0tO4BDa7\' was not found."}}'))
        self.assertTrue(not_found("Soniox TTS 400: Invalid voice 'Gone' for model 'tts-rt-v2'."))
        self.assertFalse(not_found("ElevenLabs TTS 401: invalid api key"))
        self.assertFalse(not_found("Soniox TTS 400: Soniox TTS needs a target language code"))
        self.assertFalse(not_found(None))


@need_flask
class Swap(unittest.TestCase):
    """The server's voice: a caption whose voice is not there is said in the next one."""

    def setUp(self):
        self.s = load_server(ELEVENLABS_API_KEY="k", CT_EL_VOICE=TYPO)
        self.tts = self.s.parts.tts
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.tts.VOICE_PICK._path = os.path.join(self.dir.name, "voices-used.json")   # each test its own
        self.tts.VOICE_PICK._last = {}
        self.tts.VOICE_PICK._env["elevenlabs"] = TYPO     # synthesize.py read CT_EL_VOICE once, maybe in another test
        self.tts.VOICE_PICK._lists["elevenlabs"] = lambda: (list(ACCOUNT), None)
        self.asked, self.swaps = [], []
        self.tts.on_swap = lambda *a: self.swaps.append(a)

    def say(self, text, voice=None):
        def fake(text, stats=None, **opts):
            self.asked.append(opts.get("el_voice"))
            if opts.get("el_voice") == TYPO:
                raise RuntimeError('ElevenLabs TTS 404: {"detail":{"code":"voice_not_found"}}')
            yield b"audio"
        opts = self.tts._tts_opts({"tts_provider": "elevenlabs", "el_voice": voice or ""}, "en")
        with mock.patch.object(self.tts, "synthesize_stream", fake):
            return [json.loads(x) for x in self.tts._safe_tts_chunk(text, opts, {})]

    def test_default_with_a_typo_in_dotenv_is_spoken_in_the_next_voice(self):
        out = self.say("Hello.")
        self.assertEqual([x["type"] for x in out], ["audio_chunk"])
        self.assertEqual(self.asked, [TYPO, ALIN])
        self.assertEqual(self.swaps, [("elevenlabs", TYPO, ALIN)])
        self.say("Again.")
        self.assertEqual(self.asked[2:], [ALIN])                               # the typo is not asked for again
        self.assertEqual(len(self.swaps), 1)

    def test_the_voice_that_spoke_is_default_next_time(self):
        self.say("Hello.", voice=ADAM)
        self.assertEqual(self.tts.VOICE_PICK.pick("elevenlabs"), (ADAM, "last"))

    def test_another_failure_is_not_a_swap(self):
        def fake(text, stats=None, **opts):
            raise RuntimeError("ElevenLabs TTS 401: invalid api key")
            yield b""
        opts = self.tts._tts_opts({"tts_provider": "elevenlabs", "el_voice": ADAM}, "en")
        with mock.patch.object(self.tts, "synthesize_stream", fake):
            out = [json.loads(x) for x in self.tts._safe_tts_chunk("Hello.", opts, {})]
        self.assertEqual(out[-1]["type"], "error")
        self.assertEqual(self.swaps, [])

    def test_the_picker_hears_what_default_is(self):
        c = self.s.app.test_client()
        with mock.patch.object(self.s, "_elevenlabs_voices", lambda: (list(ACCOUNT), None)):
            d = c.get("/voices").get_json()
        self.assertEqual(d["env_missing"], TYPO)
        self.assertEqual(d["default"]["voice_id"], ALIN)


if __name__ == "__main__":
    unittest.main()
