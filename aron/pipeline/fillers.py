"""Soniox's own translation keeps a speaker's hesitations, where a translator drops them:
"Uh, he comes to see me", "from Oxville, uh." They are taken out before the Router judges the
text or the wall shows it."""
import re

from .. import js

_F = "(?:uh|um|erm|ăă|îî|mmm?)"
_PAUSE = re.compile(f",{js.S}*{_F},(?={js.S})", re.I)                     # ", uh," was only ever the pause
_WORD = re.compile(f"(^|[{js.SPACES},;]){_F}(?=[{js.SPACES},.;!?]|\\Z),?", re.I)
_TIDY = ((re.compile(js.S + "+([,.;!?])"), r"\1"), (re.compile(f",{js.S}*([.!?])"), r"\1"),
         (re.compile(f"([,;]){js.S}*,"), r"\1"))
_COMMA = re.compile(f"^,{js.S}*")


def _first(text):
    """Its first letter, or nothing."""
    return next((c for c in text if c.isalpha()), "")


def drop(text):
    out = _PAUSE.sub("", text)
    out = _WORD.sub(lambda m: m[1] if js.trim(m[1]) else " ", out)
    for pattern, to in _TIDY:
        out = pattern.sub(to, out)
    out = _COMMA.sub("", js.one_space(out))
    if js.upper_letter(_first(text)):                    # it keeps the case it began with
        out = out.replace(_first(out), _first(out).upper(), 1)
    return out if js.has_letnum(out) else ""             # a caption that was only "Uh." shows nothing
