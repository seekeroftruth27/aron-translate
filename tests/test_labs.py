"""The labs' replay on the engine (validation/scripts/engine_replay.py) gives what the page that
decided gives through wet_ink_harness.js, the same units at the same milliseconds, under the
lab's settings: so a lab's numbers mean the same on either. The goldens hold the cutting itself
(test_goldens.py); this holds the replay's settings to the harness's.

If a fix to the engine's cutting changes these units, the goldens list it by issue; say so here
too, and compare what the fix leaves alone."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAB = os.path.join(ROOT, "validation", "scripts")
CAPS = os.path.join(ROOT, "validation", "captures")
need_node = unittest.skipUnless(shutil.which("node") or os.environ.get("ARON_NEED_NODE"), "needs node")


@need_node
class SameAsThePage(unittest.TestCase):
    def both(self, args, env=None):
        tmp = tempfile.mkdtemp(prefix="labs_")
        self.addCleanup(shutil.rmtree, tmp, True)
        env = {**os.environ, **(env or {})}
        out = []
        for side, cmd in (("page", ["node", os.path.join(LAB, "wet_ink_harness.js")]),
                          ("engine", [sys.executable, os.path.join(LAB, "engine_replay.py")])):
            got = subprocess.run(cmd + [a.replace("OUT", os.path.join(tmp, side + ".json")) for a in args], env=env,
                                 capture_output=True, text=True, timeout=120)
            self.assertEqual(got.returncode, 0, got.stderr[-500:])
            out.append(got.stdout)
        return tmp, out

    def test_the_units_of_a_replay(self):
        cap = os.path.join(CAPS, "psalm50-hurry3.jsonl")
        for pace, env in (("", {}), ("20,20,1300,0,24", {"CUT_PAUSE": "300", "VETO": "1", "WET_HOLD": "0", "CUT_ALGO": "clf0",
                                                         "PACE_WORDS": '{"min":3,"from":6,"decay":0,"cap":18}'})):
            tmp, _ = self.both(["replay", cap, "OUT"] + ([pace] if pace else []), env)
            for name in ("{}.json", "{}.reasons.json"):
                page, engine = (json.load(open(os.path.join(tmp, name.format(side)))) for side in ("page", "engine"))
                self.assertEqual(engine, page, (pace, name))
            self.assertGreater(len(page), 3)

    def test_the_direction_replay(self):
        cap = os.path.join(CAPS, "svc-2026-10-18", "flip-1031-en-ro.jsonl")
        got = subprocess.run(["node", os.path.join(LAB, "flip_replay.js"), cap], capture_output=True, text=True, timeout=120)
        mine = subprocess.run([sys.executable, os.path.join(LAB, "engine_replay.py"), "flip", cap], capture_output=True, text=True, timeout=120)
        for run in (got, mine):
            self.assertEqual(run.returncode, 0, run.stderr[-500:])
        self.assertEqual(json.loads(mine.stdout.splitlines()[-1]), json.loads(got.stdout.splitlines()[-1]))

    def test_an_experiment_of_the_page_is_refused(self):
        got = subprocess.run([sys.executable, os.path.join(LAB, "engine_replay.py"), "replay", os.path.join(CAPS, "psalm50-hurry3.jsonl"),
                              os.devnull], env={**os.environ, "CONNECT": "1"}, capture_output=True, text=True, timeout=120)
        self.assertNotEqual(got.returncode, 0)
        self.assertIn("wet_ink_harness.js", got.stderr)


if __name__ == "__main__":
    unittest.main()
