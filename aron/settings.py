"""The operator's settings: one schema, one copy (V3-DESIGN.md §11). Pure: the server
loads and saves; this says what is valid and holds what is current.

The live service resolves defaults from the installation before the first tab opens.
"""
import re
import unicodedata

from .pipeline.model import MAX_LANGS

LANG = re.compile(r"[a-z]{2,3}(-[A-Za-z0-9]{2,8})?")
LANGS = re.compile(rf"{LANG.pattern}(,{LANG.pattern}){{0,{MAX_LANGS - 1}}}")
REMEMBER = 12                      # languages remembered once they have left the service
WINDOWS = 5                        # projector windows, each at a port of its own (aron/ports.py)
AT_ONCE = 2                        # languages a projector, or an output of the voice, takes turns with
ABOUT_MAX = 500                    # characters about this service (scripts/about_note.py)
FLAGS = {"router": "ct_router", "webstream": "ct_webstream"}   # in the file's `keys`


def _bool(v):
    if isinstance(v, bool):
        return v
    raise ValueError("on or off")


def _num(lo, hi, choices=None):
    def check(v):
        if isinstance(v, bool) or not isinstance(v, (int, float, str)):
            raise ValueError("a number")
        try:
            n = float(v)
        except ValueError:
            raise ValueError("a number") from None
        if not lo <= n <= hi or (choices and n not in choices):      # NaN fails too
            raise ValueError(f"one of {sorted(choices)}" if choices else f"{lo} to {hi}")
        return int(n) if n == int(n) else n
    return check


def _text(limit=200, pattern=None, choices=None):
    def check(v):
        if not isinstance(v, str) or len(v) > limit or (v and not v.isprintable()):
            raise ValueError("text")
        if (choices and v not in choices) or (pattern and not pattern.fullmatch(v)):
            raise ValueError("not one of the choices")
        return v
    return check


def _note(limit):
    """What somebody wrote, on several lines maybe. What a paste brings along that is no text (tabs, control
    characters, marks that set the direction) is taken out, and nothing refused for it: the words would be lost."""
    def check(v):
        if not isinstance(v, str) or len(v) > 20 * limit:
            raise ValueError("text")
        v = "".join(" " if c in "\t\u2028\u2029" else c for c in v.replace("\r\n", "\n").replace("\r", "\n")
                    if c in "\n\t\u2028\u2029\u200c\u200d" or unicodedata.category(c)[0] != "C")      # the last two: Persian, Hindi
        return re.sub(r"\n{3,}", "\n\n", "\n".join(x.rstrip() for x in v.split("\n"))).strip()[:limit].rstrip()
    return check


def _names(v):
    if not isinstance(v, list) or len(v) > 8:
        raise ValueError("a list")
    return [_text(32)(x) for x in v]


def _codes(most=MAX_LANGS):
    """Languages, each at most once: those that something is on, or off, for."""
    def check(v):
        if not isinstance(v, list) or len(v) > most:
            raise ValueError(f"up to {most} languages")
        out = []
        for x in v:
            if not isinstance(x, str) or not LANG.fullmatch(x):
                raise ValueError("a language code")
            if x not in out:
                out.append(x)
        return out
    return check


def _projectors(v):
    """{window: its languages}. "0" is the window at Áron's own port, "1" the one at the next port, and so on;
    "pp" is ProPresenter's Message. A language that has left the service may still be named."""
    if not isinstance(v, dict):
        raise ValueError("a table")
    for k in v:
        if k != "pp" and k not in {str(n) for n in range(WINDOWS)}:
            raise ValueError(f"no projector {str(k)[:8]!r}: {WINDOWS} at most")
    return {k: _codes(REMEMBER)(v[k]) for k in sorted(v)}


def _speakers(v):
    """{language: the output its voice plays on, by the name the computer gives it; "" for the computer's own choice}."""
    if not isinstance(v, dict) or len(v) > REMEMBER:
        raise ValueError(f"a table of up to {REMEMBER} languages")
    for lang in v:
        if not isinstance(lang, str) or not LANG.fullmatch(lang):
            raise ValueError("a language code")
    return {lang: _text()(name) for lang, name in v.items()}


SCHEMA = {
    "gain": _num(-6, 30), "pace": _num(0, 3, {0, 1, 2, 3}),      # 0: Soniox's own pieces (Service.plan)
    "wallWps": _num(0, 1000), "wallHighlight": _num(1, 12), "wallLines": _num(1, 12), "wallOwnLine": _bool,
    "device": _text(), "ttsOut": _text(), "sxModel": _text(64), "model": _text(64),
    "langs": _text(64, LANGS), "autoMode": _bool, "musicGate": _text(8, choices={"tight", "loose"}),
    "autoPrayer": _bool,
    "keys": _bool,                 # the page's keyboard shortcuts, opt-in: other software's keys reach the page
    "attendant": _bool, "tts": _bool, "ttsProv": _text(64), "elVoice": _text(), "sxVoice": _text(),
    "speed": _num(70, 120), "voiceDelay": _num(6, 12), "exprTags": _bool, "voiceSteady": _bool, "ears": _names,
    "voiceFit": _text(16, choices={"condense", "luna", "late"}), "voiceprintMatch": _bool,
    "cloneAccent": _bool, "cloneStrength": _text(16, choices={"light", "medium", "strong"}),
    "rec": _bool, "recAuto": _bool, "router": _bool, "webstream": _bool,
    # Where each language goes: the projectors, the website (its captions, and its speech for phones) and the
    # outputs of this computer. One that has left the service may still be named: it was there when it left
    # (Service.resolve).
    "projectors": _projectors, "speakers": _speakers, "webText": _codes(), "webSpeech": _codes(),
    # The languages used here, the newest first. The server's own (Service.resolve).
    "langsUsed": _codes(REMEMBER),
    # Languages on request (aron/asks.py): a phone on the website may ask for one; one asked for
    # joins without the operator; the languages that are here because a phone asked.
    "webAsk": _bool, "webAskAuto": _bool, "webAsked": _codes(),
    # What the church says of this service, and the names that will be said: the box at the top right. It stays until
    # it is changed. Who is told of it, and how: scripts/about_note.py.
    "about": _note(ABOUT_MAX),
}
NULLABLE = {"voiceDelay"}          # null: back to the server's own


def check(changes):
    """{key: value} as it will be kept, or ValueError naming what is wrong. All or none."""
    if not isinstance(changes, dict) or not changes:
        raise ValueError("no changes")
    out = {}
    for k, v in changes.items():
        if k not in SCHEMA:
            raise ValueError(f"{str(k)[:32]}: no such setting")
        if v is None and k in NULLABLE:
            out[k] = None
            continue
        try:
            out[k] = SCHEMA[k](v)
        except ValueError as exc:
            raise ValueError(f"{k}: {exc}") from None
    return out


def migrate(settings, keys=None):
    """What an older page saved -> settings of this schema. What it cannot use is left out."""
    s = dict(settings) if isinstance(settings, dict) else {}
    if s.get("pace") is not None and s.get("paceV") != 2:      # the Soniox stop went in at 0
        try:
            s["pace"] = float(s["pace"]) + 1
        except (TypeError, ValueError):
            s.pop("pace")
    elif s.get("pace") is None and s.get("sent") is not None:  # the Sentence pause slider, in ms
        try:
            ms = float(s["sent"])
            s["pace"] = 3 if ms >= 1800 else 1 if ms <= 900 else 2
        except (TypeError, ValueError):
            pass
    _places(s, isinstance(keys, dict) and str(keys.get("ct_ppstream")) == "1")
    model = s.get("model")
    if isinstance(model, str) and model.endswith("+hears"):
        model = model[:-6]
    s["model"] = {"none": "none-fast", "claude-sonnet-5": "claude-sonnet-5-5", "gpt-5.2": "gpt-6-luna"}.get(model, model)
    if s.get("ear2"):
        s["ears"] = ["elevenlabs"]
    if s.get("ttsProv") == "elevenlabs":
        s["ttsProv"] = "eleven_v4" if s.get("elModel") == "eleven_v4" else "eleven_v4_turbo"
    for k, old in FLAGS.items():
        if isinstance(keys, dict) and keys.get(old) is not None:
            s[k] = str(keys[old]) == "1"
    # Before each language had its own (2026-12-14), one Web switch sent every language's captions,
    # and the voice's speech with them while it spoke.
    if "webText" not in s and s.get("webstream") is True and isinstance(s.get("langs"), str):
        s["webText"] = s["langs"].split(",")
        if "webSpeech" not in s and s.get("tts") is True:
            s["webSpeech"] = s["langs"].split(",")
    out = {}
    for k, v in s.items():
        try:
            out.update(check({k: v}))
        except ValueError:
            pass
    return out


def _places(s, propresenter):
    """Until 2026-12-25 there was one room's screen, with a band for each language on it, and one voice for the
    room. The first two languages on that screen go on the first projector and the next two on a second; the
    voice speaks through this computer's own output, the language it kept to or the two on the screen."""
    bands, off, voice = s.pop("wallBands", None), s.pop("wallOff", None), s.pop("voiceLang", None)
    pp = s.pop("ppstream", None)
    s.pop("saidOff", None)
    if not isinstance(s.get("langs"), str):
        return
    langs = s["langs"].split(",")
    if not isinstance(off, list):                              # before each had a switch, Bands said how many: the first
        few = str(bands) in ("1", "2", "3", "4") and (str(bands) != "4" or s.get("targetsOnly"))
        off = langs[int(bands) + 1:] if few else []
    on = [x for x in langs if x not in off]
    if "projectors" not in s:
        s["projectors"] = {"0": on[:AT_ONCE], **({"1": on[AT_ONCE:2 * AT_ONCE]} if on[AT_ONCE:] else {}),
                           **({"pp": on[:AT_ONCE]} if propresenter or pp is True else {})}
    if "speakers" not in s:
        s["speakers"] = {x: "" for x in ([voice] if voice in langs else (on or langs)[:AT_ONCE])}


def to_file(values, at):
    """The file's shape, which an older version reads too."""
    s = {k: v for k, v in values.items() if k not in FLAGS}
    return {"at": at, "settings": {**s, "paceV": 2, "targetsOnly": True},
            "keys": {old: "1" if values[k] else "0" for k, old in FLAGS.items() if k in values}}


class Settings:
    """The copy that counts. set() is the engine thread's alone; `values` is replaced,
    never changed, so any thread may read it."""

    def __init__(self, engine, saved, save, service=None):
        self._engine, self._save, self.watchers = engine, save, []
        saved = saved if isinstance(saved, dict) else {}
        self.values = migrate(saved.get("settings"), saved.get("keys"))
        self.service = service
        if service:
            self.values = service.resolve(self.values)
        self._snapshot = self._state(self.values)
        self.at = saved.get("at") or 0
        engine.command("settings.set", lambda args: self.set(check(args.get("changes"))))
        engine.snapshot("settings", self.snapshot)

    def _state(self, values):
        if not self.service:
            return {"values": values}
        self.plan = self.service.plan(values)
        return {"values": values, "menu": self.service.menu, "plan": self.service.operator(self.plan)}

    def snapshot(self):
        return self._snapshot

    def refresh_xai(self, models):
        """Refresh the choices on the engine thread without changing or saving a live service."""
        if not self.service.refresh_xai(models, self.values["model"]):
            return
        self._snapshot = self._state(self.values)
        self._engine.hub.publish("settings", "settings.changed", {
            "changes": {}, "menu": self.service.menu, "plan": self._snapshot["plan"]})

    def set(self, changes):
        if self.service:
            changes = self.service.resolve({**self.values, **changes}, changes, self.values["langs"])
        new = {k: v for k, v in changes.items() if k not in self.values or self.values[k] != v}
        if not new:
            return
        self.values, self.at = {**self.values, **new}, self._engine.clock.wall_ms()
        self._snapshot = self._state(self.values)
        self._engine.hub.publish("settings", "settings.changed", {"changes": new, "by": self._engine.by,
                                 **({"plan": self._snapshot["plan"]} if self.service else {})})
        self._save(to_file(self.values, self.at))
        for fn in self.watchers:
            fn(self.values)
