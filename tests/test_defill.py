"""defill (app/index.html): hesitations come out of a caption from Soniox's own
translation, and what is left keeps the case it began with (#171). The code is cut
out of the page."""
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
try:
    from py_mini_racer import MiniRacer
except ImportError:                                         # pragma: no cover
    MiniRacer = None


def source():
    with open(os.path.join(ROOT, "app", "index.html"), encoding="utf-8") as f:
        html = f.read()
    a = html.index("function defill(t){")
    return html[a:html.index("function dropCommittedPrefix(", a)]


@unittest.skipUnless(MiniRacer, "needs mini-racer (pip install -r requirements-dev.txt)")
class Defill(unittest.TestCase):
    def setUp(self):
        self.js = MiniRacer()
        self.addCleanup(self.js.close)
        self.js.eval(source())

    def defill(self, t):
        return self.js.eval("defill(%s)" % json.dumps(t))

    def test_a_caption_going_on_mid_sentence_keeps_its_small_letter(self):
        self.assertEqual(self.defill("uh, to repent,"), "to repent,")

    def test_a_word_that_only_starts_like_a_hesitation_is_left_alone(self):
        self.assertEqual(self.defill("umblă în lumină"), "umblă în lumină")

    def test_a_sentence_start_keeps_its_capital(self):
        self.assertEqual(self.defill("Uh, we pray."), "We pray.")

    def test_only_a_hesitation_shows_nothing(self):
        self.assertEqual(self.defill("Uh."), "")


if __name__ == "__main__":
    unittest.main()
