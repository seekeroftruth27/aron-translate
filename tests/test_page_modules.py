"""The operator page's modules (app/static/operator, app/static/shared) under node's own test
runner: each file in tests/js in a process of its own, over tests/js/browser.js, a stand-in for
the browser made from the page's own markup.

    node --test tests/js/*.test.js

Skipped where Node 20.19 or later is not installed; with ARON_NEED_NODE=1 (as in CI) that fails
instead.
"""
import glob
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(ROOT, "tests", "js")
NODE = shutil.which("node")


def node_ok():
    """Node new enough to tell an ES module by its syntax (20.19, 22.12 and later)."""
    if not NODE:
        return False
    v = re.match(r"v(\d+)\.(\d+)", subprocess.run([NODE, "--version"], capture_output=True, text=True).stdout)
    return bool(v) and (int(v[1]), int(v[2])) >= (20, 19)


def need_node(test):
    def run(self):
        if not node_ok():
            if os.environ.get("ARON_NEED_NODE") == "1":
                self.fail("ARON_NEED_NODE=1, and Node 20.19 or later is not installed")
            self.skipTest("needs Node 20.19 or later")
        return test(self)
    run.__name__, run.__doc__ = test.__name__, test.__doc__
    return run


class PageModules(unittest.TestCase):
    @need_node
    def test_under_node(self):
        files = sorted(glob.glob(os.path.join(JS, "*.test.js")))
        self.assertTrue(files)
        for f in files:
            with self.subTest(os.path.basename(f)):
                r = subprocess.run([NODE, "--test", f], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=300)
                if r.returncode:
                    self.fail(r.stdout[-6000:] + r.stderr[-2000:])

    @need_node
    def test_the_same_silence_as_the_recorder(self):
        """The silence the page puts after a clip is the recorder's, byte for byte, for Soniox's
        frames and ElevenLabs' (player.js mp3Silence, aron/recorder.py silence)."""
        spec = importlib.util.spec_from_file_location("recorder_pad", os.path.join(ROOT, "aron", "recorder.py"))
        rec = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rec)
        url = lambda *p: pathlib.Path(ROOT, *p).as_uri()
        code = (f"await import({json.dumps(url('tests', 'js', 'browser.js'))});"
                f"const H=await import({json.dumps(url('tests', 'js', 'helpers.js'))});"
                f"const P=await import({json.dumps(url('app', 'static', 'operator', 'player.js'))});"
                "const out={};"
                "for(const [k,h,s] of [['soniox',H.SONIOX,576/24000],['eleven',H.ELEVEN,1152/44100]]){"
                "  const clip=H.mp3(h); out[k]=[clip,[...P.mp3Silence(P.mp3Frame(Uint8Array.from(clip)),s)],s]; }"
                "console.log(JSON.stringify(out));")
        r = subprocess.run([NODE, "--input-type=module", "-e", code], cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        for name, (clip, mine, frame_s) in json.loads(r.stdout.strip().splitlines()[-1]).items():
            theirs, _ = rec.silence(rec._first_frame(bytes(clip)), frame_s)
            self.assertEqual(bytes(mine), theirs, name)              # one silent frame, byte for byte


if __name__ == "__main__":
    unittest.main()
