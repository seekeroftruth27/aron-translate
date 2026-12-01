"""The music gate's decisions, on the page that decided (validation/v2/index.html, mdDecide and
the operator's Auto / Manual) and on the server (aron/mic.py): the same tests, tests/mic_cases.py.

    pip install -r requirements-dev.txt
    python -m unittest discover -s tests -v
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mic_cases import GateCases                                      # noqa: E402
from mic_page import MiniRacer, PageMic, ServerMic                   # noqa: E402

need_js = unittest.skipUnless(MiniRacer, "needs mini-racer (pip install -r requirements-dev.txt)")


@need_js
class MusicGate(GateCases, unittest.TestCase):
    make = PageMic


class MusicGateOnTheServer(GateCases, unittest.TestCase):
    make = ServerMic


if __name__ == "__main__":
    unittest.main()
