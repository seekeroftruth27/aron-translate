"""The pages' scripts, and the page that decided's Mic (validation/v2/index.html): the box
follows the Mic as the guide says, and the gates hold and let go as they did.

The operator page and the projector are ES modules now, tested under node (tests/js,
test_page_modules.py); what is here runs in an embedded engine (the `mini-racer` package, in
requirements-dev.txt), skipped where it is not installed.

    pip install -r requirements-dev.txt
    python -m unittest discover -s tests -v
"""
import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mic_cases import BoxCases, HeldBackCases, PrayerCases           # noqa: E402
from mic_page import PageBox, PageMic, page_source                   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:
    from py_mini_racer import MiniRacer
except ImportError:                                         # pragma: no cover
    MiniRacer = None
need_js = unittest.skipUnless(MiniRacer, "needs mini-racer (pip install -r requirements-dev.txt)")


def read(name):
    with open(os.path.join(ROOT, "app", name), encoding="utf-8") as f:
        return f.read()


def scripts(html):
    """The inline <script> bodies of a page."""
    return [m.group(1) for m in re.finditer(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, re.S)]


class PagesParse(unittest.TestCase):
    def test_the_operator_page_and_the_projector_have_no_script_of_their_own(self):
        """Their script is files the server serves (R12): no inline script for a page's
        content security policy to allow."""
        for name in ("index.html", "projector.html"):
            self.assertEqual(scripts(read(name)), [], name)

    def test_a_full_transcript_keeps_its_rows_as_high_as_their_text(self):
        """The panel has the window's height: rows left at `auto` shrink to .line's min-height
        once they overflow it, and lie on one another (2026-12-24)."""
        rule = re.search(r"#transcript \{(.*?)\}", read("index.html"), re.S).group(1)
        self.assertIn("grid-auto-rows:max-content", rule)

    @need_js
    def test_session_page(self):
        """The record's own page carries its script: it is opened from a saved file."""
        found = scripts(read("session.html"))
        self.assertTrue(found)
        for i, src in enumerate(found):
            try:
                MiniRacer().eval("new Function(%s)" % json.dumps(src))   # compiles, never runs
            except Exception as exc:
                self.fail(f"session.html script {i}: {exc}")


@need_js
class FollowTheMic(BoxCases, unittest.TestCase):
    make = PageBox

    def test_nothing_is_sent_without_the_server_flag(self):
        self.b.caps(10, follow=False)
        self.listen()
        self.mute()
        self.assertEqual(self.calls(), [])

    def test_the_propresenter_switch_plays_no_part(self):
        """The box is driven by the server's flag alone: the page's own switch
        for sending caption text is not consulted."""
        html = page_source()
        self.assertNotIn("ppStream", html[html.index("let ppMicState=null;"):html.index("// The Mic button in the ribbon")])

    def test_with_the_server_driving_it_the_page_sends_nothing(self):
        self.b.js.eval("caps.v3_mic='on';var chan={live:true};undefined")
        self.listen()
        self.mute()
        self.seconds(60)
        self.assertEqual(self.calls(), [])
        self.b.js.eval("chan.live=false;undefined")           # the link is down: the page's again
        self.mute()
        self.unmute()
        self.assertEqual(self.calls(), ["clear", "show"])


@need_js
class PrayerGate(PrayerCases, unittest.TestCase):
    make = PageMic

    def test_the_floor_follows_the_feed(self):
        noise = """var seed=1; function noise(){ seed=(seed*1103515245+12345)%2147483648; return seed/1073741824-1; }
        function feed(seconds,amp){ for(let s=0;s<seconds*10;s++){ const f=new Float32Array(1600); for(let i=0;i<1600;i++) f[i]=noise()*amp;
          NOW+=100; pgFeed(f,16000); } return pg.feat!==null; }"""
        for amp in (0.3, 0.003):
            m = PageMic()
            self.addCleanup(m.close)
            m.js.eval(noise + ";undefined")
            self.assertTrue(m.js.eval("feed(12, %f)" % amp), amp)
            self.assertFalse(m.js.eval("feed(4, %f)" % (amp / 100)), amp)


@need_js
class TheAutoChip(unittest.TestCase):
    def test_a_new_session_shows_the_gates_in_charge(self):
        """Issue 166: after Stop and Start it went on saying Manual."""
        m = PageMic()
        self.addCleanup(m.close)
        m.gates(1000, True, False)
        m.start(1000)
        m.manual(2000)
        self.assertFalse(m.js.eval("micAutoBtn.classList.contains('on')"))
        m.stop(3000)
        m.start(4000)
        self.assertFalse(m.state()["manual"])
        self.assertTrue(m.js.eval("micAutoBtn.classList.contains('on')"))


@need_js
class SpeakerHeldBack(HeldBackCases, unittest.TestCase):
    make = PageMic


if __name__ == "__main__":
    unittest.main()
