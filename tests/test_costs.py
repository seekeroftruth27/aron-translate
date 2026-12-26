"""Whose keys were called lately, and for what (scripts/costs.py used): the chips at the top of the page."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import costs   # noqa: E402


class Used(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        for p in (mock.patch.dict(costs._used, clear=True), mock.patch.dict(costs._usd, clear=True),
                  mock.patch.object(costs, "_unpriced", set()), mock.patch.object(costs.time, "monotonic", lambda: self.now)):
            p.start()
            self.addCleanup(p.stop)

    def test_everything_that_is_paid_for_names_its_key(self):
        self.assertEqual(costs.used(), {})
        costs.stt_seconds(1)
        costs.soniox_text_tokens(3)
        costs.tts("elevenlabs", 90, "eleven_v4_turbo")
        for ear in ("elevenlabs", "openai-live", "gemini-live"):
            costs.ear_seconds(ear, 1)
        costs.llm("gpt-6-luna", prompt=100, line="Router")
        costs.llm("gpt-6.1-terra-fast", prompt=100, output=9)
        costs.llm("claude-haiku-5-5", prompt=100, line="Voice shortener")
        costs.llm("gemini-3.8-flash", prompt=100)
        costs.llm("grok-of-tomorrow", prompt=100)                    # no price for it: used all the same
        self.assertEqual(costs.used(), {"soniox": ["Soniox"], "elevenlabs": ["Extra ears", "Voice"], "gemini": ["Extra ears", "Translator"],
                                        "openai": ["Extra ears", "Router", "Translator"], "anthropic": ["Voice shortener"],
                                        "xai": ["Translator"]})
        self.assertEqual(costs.snapshot()["unpriced"], ["grok-of-tomorrow"])

    def test_not_what_was_called_a_while_ago(self):
        costs.llm("claude-haiku-5-5", line="Voice shortener")
        self.now += 200
        costs.stt_seconds(1)
        self.now += 150
        self.assertEqual(costs.used(), {"soniox": ["Soniox"]})
        self.assertEqual(costs.used(10_000), {"anthropic": ["Voice shortener"], "soniox": ["Soniox"]})

    def test_a_voice_or_model_nobody_knows_is_nobodys_key(self):
        costs.tts(None, 10)
        costs.llm("mystery-1", prompt=5)
        self.assertEqual(costs.used(), {})


if __name__ == "__main__":
    unittest.main()
