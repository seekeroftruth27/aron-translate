"""The .env reader: how a church's settings file is turned into environment
variables (server._load_dotenv).

    python -m unittest discover -s tests -v
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from support import load_server, need_flask, ROOT


@need_flask
class DotEnv(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = load_server()

    def load(self, text, existing=None):
        """Run the reader on a .env holding `text`; return the variables it set."""
        with tempfile.TemporaryDirectory() as root:
            os.mkdir(os.path.join(root, "app"))
            with open(os.path.join(root, ".env"), "wb") as f:
                f.write(text if isinstance(text, bytes) else text.encode("utf-8"))
            with mock.patch.dict(os.environ, existing or {}), \
                 mock.patch.object(self.server, "HERE", os.path.join(root, "app")):
                before = dict(os.environ)
                self.server._load_dotenv()
                return {k: v for k, v in os.environ.items() if before.get(k) != v}

    def test_plain_lines(self):
        self.assertEqual(self.load("T_A=1\nT_B = two words \n"), {"T_A": "1", "T_B": "two words"})

    def test_comments_and_blank_lines_are_skipped(self):
        self.assertEqual(self.load("# note\n\n   \nT_A=1\nnot a setting\n"), {"T_A": "1"})

    def test_an_inline_comment_is_not_part_of_the_value(self):
        got = self.load("T_URL=http://10.0.0.5:1025/   # the ProPresenter machine\n")
        self.assertEqual(got, {"T_URL": "http://10.0.0.5:1025/"})

    def test_a_hash_inside_a_value_is_kept(self):
        self.assertEqual(self.load("T_A=ab#cd\n"), {"T_A": "ab#cd"})

    def test_a_blank_value_with_a_comment_stays_blank(self):
        got = self.load("T_A=   # http://example.com\n", existing={"T_A": "unset"})
        self.assertNotIn("T_A", got)                       # nothing overrides the real variable

    def test_a_blank_value_is_empty_not_the_comment(self):
        with mock.patch.dict(os.environ, clear=False):
            os.environ.pop("T_BLANK", None)
            got = self.load("T_BLANK=   # http://example.com\n")
            self.assertEqual(got.get("T_BLANK", ""), "")

    def test_quoted_values_are_taken_verbatim(self):
        got = self.load('T_A="x # y"\nT_B=\'p q\'\n')
        self.assertEqual(got, {"T_A": "x # y", "T_B": "p q"})

    def test_a_real_variable_wins(self):
        got = self.load("T_A=file\n", existing={"T_A": "shell"})
        self.assertNotIn("T_A", got)

    def test_a_byte_order_mark_does_not_hide_the_first_key(self):
        self.assertEqual(self.load(b"\xef\xbb\xbfT_FIRST=1\nT_B=2\n"), {"T_FIRST": "1", "T_B": "2"})

    def test_windows_line_endings(self):
        self.assertEqual(self.load("T_A=1\r\nT_B=2\r\n"), {"T_A": "1", "T_B": "2"})

    def test_a_missing_file_is_fine(self):
        with tempfile.TemporaryDirectory() as root, \
             mock.patch.object(self.server, "HERE", os.path.join(root, "app")):
            self.server._load_dotenv()


class BlankVoiceSettings(unittest.TestCase):
    """.env.example, copied as it is, sets CT_SX_TTS_MODEL and CT_SX_VOICE to nothing. That is
    the default, not an empty name: Soniox answered 400, "Missing required field: model" (2026-12-23)."""

    def test_a_blank_line_leaves_the_voices_default(self):
        code = "import synthesize as s; print(s.SX_TTS_MODEL, s.SX_VOICE, s.EL_TTS_MODEL)"
        env = {**os.environ, "CT_SX_TTS_MODEL": "", "CT_SX_VOICE": " ", "CT_EL_TTS_MODEL": "",
               "PYTHONPATH": os.pathsep.join((ROOT, os.path.join(ROOT, "scripts")))}
        out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True).stdout
        self.assertEqual(out.split(), ["tts-rt-v2", "Adrian", "eleven_v4_turbo"])


# What the server is made with, module by module: run with the settings to try in its environment.
MADE = """
import json, os, sys
sys.path[:0] = [%r, %r]
from support import load_server
load_server(**{k: v for k, v in os.environ.items() if k.startswith("CT_") or k.endswith("_API_KEY")})
here = tuple(os.path.join(%r, d, "") for d in ("aron", "scripts"))
print("@@" + json.dumps({f"{name}.{k}": repr(v) for name, m in list(sys.modules.items())
                         if (getattr(m, "__file__", None) or "").startswith(here)
                         for k, v in vars(m).items() if k.isupper() and k[0] != "_"
                         and isinstance(v, (str, int, float, bool, tuple))}))
""" % (os.path.join(ROOT, "tests"), ROOT, ROOT)


@need_flask
class BlankLines(unittest.TestCase):
    """A line .env.example leaves empty means the default, as if it were not there: a church copies the file
    and fills in its keys."""

    def made(self, **env):
        own = {k: v for k, v in os.environ.items() if not k.startswith("CT_") and not k.endswith("_API_KEY")}
        keys = {k: "k" for k in ("SONIOX_API_KEY", "ELEVENLABS_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY")}
        out = subprocess.run([sys.executable, "-W", "ignore", "-c", MADE], env={**own, **keys, **env}, capture_output=True, text=True,
                             encoding="utf-8")
        self.assertEqual(out.returncode, 0, out.stderr[-2000:])
        out = out.stdout
        return json.loads(next(x for x in out.splitlines() if x.startswith("@@"))[2:])

    def test_an_empty_line_of_the_example_is_the_default(self):
        for name, face in ((".env.example", {}),):
            with self.subTest(name), open(os.path.join(ROOT, name), encoding="utf-8") as f:
                blank = {m[1]: "" for m in map(re.compile(r"(CT_\w+)=\s*(#.*)?$").match, f) if m}
                self.assertGreater(len(blank), 5)
                face = {**face, "CT_SESSION_SAVE": "1"}      # support.py turns it off where nothing names it
                was, now = self.made(**face), self.made(**{**face, **blank})
                self.assertEqual({k: (was.get(k), now.get(k)) for k in {*was, *now} if was.get(k) != now.get(k)}, {})


if __name__ == "__main__":
    unittest.main()
