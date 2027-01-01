"""The page that decided (validation/v2/index.html) still gives the goldens
(validation/golden/v2): what v3 is measured against has not moved under it. Skipped where
validation/ is not shipped or node is missing."""
import os
import shutil
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "validation", "scripts")


@unittest.skipUnless(os.path.isdir(SCRIPTS) and shutil.which("node"), "needs validation/ and node")
@unittest.skipIf(os.name == "nt", "the replay is the same JavaScript everywhere; Linux runs it")
class Goldens(unittest.TestCase):
    def test_identical(self):
        sys.path.insert(0, SCRIPTS)
        self.addCleanup(sys.path.remove, SCRIPTS)
        import golden
        bad = golden.differences(os.path.join(ROOT, "validation", "v2", "index.html"),
                                 os.path.join(ROOT, "validation", "v2", "cut_models.json"))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
