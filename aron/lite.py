"""Áron Lite (CT_LITE): the same engine, with most of its choices made here.

Two languages. Soniox's translation goes on the wall; the Router checks every packet, GPT-6.1 Terra
translates the doubtful ones and GPT-6.2 Sol sets the joins between captions right (.env's
CT_JOIN_JUDGE and CT_JOIN_JUDGE_MODEL, as ever). Gate music is on Tight, or off. The voice keeps one
distance from the speaker (.env's CT_VOICE_DELAY_S, 10 s unless it says). What is left to the
operator is OFFERED: app/lite.html shows it, and nothing else can be changed.
"""
from .service import Service

TRANSLATOR = "gpt-6.1-terra"             # the standard tier
OFFERED = ("langs", "autoMode", "autoPrayer", "tts", "ttsProv", "sxVoice", "elVoice", "wallLines", "webText",
           "webSpeech")
PAIR = ["en", "es"]                      # until the operator picks theirs


class Lite(Service):
    def __init__(self, caps, can_say, attendant=False):
        super().__init__(caps, can_say)
        self.defaults.update(langs=",".join(PAIR), autoMode=True, musicGate="tight", router=True, voiceSteady=True,
                             # Without an OpenAI key there is no Router and no translator: Soniox's
                             # translation as it comes.
                             model=TRANSLATOR if TRANSLATOR in self.models else "none-fast")

    def _menu(self):
        allowed = self._allowed(TRANSLATOR if self.c["openai"] else "none-fast")
        return {**super()._menu(), "models": [], "alternatives": {},
                "languages": [x for x in self.c["heard_languages"] if x in allowed]}

    def _pair(self, langs):
        """Two different languages both sides of which can be heard and written, or []."""
        got = langs.split(",")
        return got if len(got) == len(set(got)) == 2 and set(got) <= set(self.menu["languages"]) else []

    def resolve(self, values, changes=None, was=""):
        for key in changes or ():
            if key not in OFFERED:
                raise ValueError(f"{key}: Áron Lite has no such setting")
        if changes and "langs" in changes and not self._pair(changes["langs"]):
            raise ValueError("langs: two different languages")
        v = {**self.defaults, **{k: x for k, x in values.items() if k in OFFERED}}
        if not self._pair(v["langs"]):                   # a file of the full version's, or one edited by hand
            some = [x for x in v["langs"].split(",") if x in self.menu["languages"]]
            v["langs"] = ",".join(list(dict.fromkeys(some + PAIR))[:2])
        # One window, one output and the website, each for the pair, whichever two it is.
        pair = v["langs"].split(",")
        web = {k: pair if v[k] else [] for k in ("webText", "webSpeech")}
        return super().resolve({**v, **web, "projectors": {"0": pair}, "speakers": {x: "" for x in pair}}, changes, was)

    def describe(self, v, plan):
        return {"Edition": "Lite", **super().describe(v, plan)}
