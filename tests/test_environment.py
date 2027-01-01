"""In CI the tests must really run: a missing Flask or JavaScript engine would
otherwise skip most of the suite and still show green.

    python -m unittest discover -s tests -v
"""
import glob
import os
import re
import unittest

from support import HAVE_FLASK

try:
    import py_mini_racer  # noqa: F401
    HAVE_JS = True
except ImportError:
    HAVE_JS = False


@unittest.skipUnless(os.environ.get("CI"), "only enforced in CI (GitHub sets CI=true)")
class SuiteCanRun(unittest.TestCase):
    def test_flask_is_installed(self):
        self.assertTrue(HAVE_FLASK, "pip install -r requirements-dev.txt")

    def test_the_javascript_engine_is_installed(self):
        self.assertTrue(HAVE_JS, "pip install -r requirements-dev.txt")


# time.sleep is every thread's. Each server a test loads leaves the voice's ticker behind (a thread
# that sleeps a quarter second, then looks); by the late tests there are hundreds. A test that
# replaced time.sleep set them all spinning, and filled the memory until the computer froze
# (2026-12-13, twice). Replace the module's own wait instead (synthesize.busy_wait).
SLEEP_PATCH = re.compile(r"""patch(?:\.object)?\(\s*(?:["']time\.sleep["']|[\w.]*\btime\s*,\s*["']sleep["'])""")


class NoTestStopsEveryThreadsSleep(unittest.TestCase):
    def test_no_test_replaces_time_sleep(self):
        here = os.path.dirname(os.path.abspath(__file__))
        mine = os.path.abspath(__file__)                 # its own examples below
        found = [f"{os.path.basename(p)}:{n}" for p in sorted(glob.glob(os.path.join(here, "*.py"))) if p != mine
                 for n, line in enumerate(open(p, encoding="utf-8"), 1) if SLEEP_PATCH.search(line)]
        self.assertEqual(found, [])

    def test_the_check_sees_one(self):
        for line in ('mock.patch.object(synthesize.time, "sleep", waits.append)', "mock.patch('time.sleep')",
                     'patch.object(time, "sleep", lambda s: None)'):
            self.assertTrue(SLEEP_PATCH.search(line), line)
        self.assertFalse(SLEEP_PATCH.search('mock.patch.object(synthesize, "busy_wait", waits.append)'))


if __name__ == "__main__":
    unittest.main()
