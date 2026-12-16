"""Services with the buttons pressed at random, on stand-ins (validation/flips/run.py): no word lost, said
twice, or in another language's place, and nothing left stuck. In a process of its own: it puts the
server's modules on a time of its own. Skipped where validation/ is not shipped."""
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "validation", "flips", "run.py")


@unittest.skipUnless(os.path.isfile(RUN), "needs validation/")
@unittest.skipIf(os.name == "nt", "the stand-ins are the same everywhere; Linux runs them")
class Flips(unittest.TestCase):
    def services(self, *args):
        got = subprocess.run([sys.executable, "-W", "ignore", RUN, *args], capture_output=True, text=True, encoding="utf-8",
                             env={**os.environ, "PYTHONHASHSEED": "0", "PYTHONIOENCODING": "utf-8"}, timeout=300)
        self.assertEqual(got.returncode, 0, "\n" + got.stdout[-4000:] + got.stderr[-2000:])

    def test_pressed_now_and_then(self):
        self.services("--seeds", "0-11")

    def test_pressed_in_haste_while_streams_and_translators_fail(self):
        self.services("--seeds", "0-11", "--gap", "4", "--faults", "--sxdie", "0.3")


if __name__ == "__main__":
    unittest.main()
