"""Áron's model and engine, and the server's parts by area (V3-DESIGN.md §14). Pure Python, no
Flask.

The providers they call (scripts/: the translators, the voices, the ears) are modules of their
own, not a package: this puts their folder on the path, as app/server.py does."""
import os as _os
import sys as _sys

_SCRIPTS = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "scripts")
if _SCRIPTS not in _sys.path:
    _sys.path.insert(0, _SCRIPTS)
