"""Who is speaking, by voiceprint, and whether the voice speaks as him (Settings › Voice ›
Voiceprint match).

The page runs the voiceprint model (app/models/voiceprint-campp.onnx: CAM++, 512 numbers a print) over
every 4 s of the room that is speech and sends the print as a reading (app/static/operator/
speaker.js). Here each reading is held against a table of speakers: whose voice is speaking. The
page shows who it is either way. With Voiceprint match on, what he says is spoken in the voice the
operator chose for him, and anybody else's in the voice picked.

The table is the operator's: each speaker has a name the operator gave him, his CAM++ print (made
when his voice was captured, or with Learn while he spoke), and, chosen by hand, the ElevenLabs voice
and the Soniox voice that speak for him (either may be none: then he is named, and the voice picked
speaks). It is kept in voiceprints.json beside voices-used.json, so it is there for the next service.
A print is what a voice is matched against, so it stays on this computer. Deleting a captured voice
takes it out of the table's voice columns, and the speaker stays until the operator forgets him.

The rule is the one replayed over six services (validation/results/2026-12-08-voiceprint-match): a
speaker takes over when the last 12 s of speech (N readings) score at least ON against his print,
ahead of every other person's by MARGIN, K readings in a row. He hands back when the last two
readings average under OFF, or after GAP_S without speech (a song, a silence: the next speaker is
recognised afresh), and a line is spoken in his voice only while the newest reading still scores
GATE (a new speaker's first words go in the voice picked). Replayed: the captured speaker in his own
voice for 97% of his speech, nobody else ever in it, about 8 changes an hour.

The engine's thread changes what is heard; the voice asks voice(provider) from its own threads.
"""
import base64
import json
import math
import os
import re
import secrets
import threading
import time

import numpy as np

MODEL = "campp-en-voxceleb-16k"       # app/models/voiceprint-campp.onnx: prints of another model don't compare
# The page loads it from /models/, which the browser keeps a year: a new model gets a new name.
MODEL_FILE = "voiceprint-campp.onnx"
_MODEL_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "models", MODEL_FILE)


def model_file():
    """The model's name under /models/, or None when it is not there (no Voiceprint match)."""
    return MODEL_FILE if os.path.isfile(_MODEL_PATH) else None
DIM = 512
SCALE = 256                           # a reading's print travels as int8, round(x * SCALE): 0.0003 of a cosine
N, ON, OFF, K, MARGIN, GATE, GAP_S = 3, 0.65, 0.45, 2, 0.10, 0.45, 30.0
# Two prints this alike are one person, whose captures share a voice: one man's three captures
# were 0.73-0.86 alike, two men never more than 0.46.
SAME = 0.60
# A reading counts when YAMNet calls its 4 s speech and not music, and it is not near silence.
SPEECH, MUSIC, QUIET_DB = 0.5, 0.5, -50.0
PROVIDERS = ("elevenlabs", "soniox")
LEARN_MIN_S = 12.0                    # a print wants at least this much speech (three windows)


def decode(p):
    """A reading's print (base64 of DIM int8) -> unit float32 vector, or None."""
    if not isinstance(p, str) or len(p) > 4 * DIM:
        return None
    try:
        raw = base64.b64decode(p, validate=True)
    except (ValueError, TypeError):
        return None
    if len(raw) != DIM:
        return None
    return _unit(np.frombuffer(raw, dtype=np.int8).astype(np.float32))


def encode(vec):
    """A unit vector as a reading carries it (the page's speaker.js does the same)."""
    q = np.clip(np.round(np.asarray(vec, dtype=np.float32) * SCALE), -127, 127).astype(np.int8)
    return base64.b64encode(q.tobytes()).decode("ascii")


def _unit(v):
    v = np.asarray(v, dtype=np.float32)
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-6 and math.isfinite(n) else None


def vector(x):
    """A print as the table or a request carries it (DIM numbers) -> unit vector, or None."""
    if not isinstance(x, (list, tuple)) or len(x) != DIM or \
            not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in x):
        return None
    return _unit(x)




def speechy(data):
    def num(k, d):
        v = data.get(k)
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else d
    return num("speech", 0.0) >= SPEECH and num("music", 1.0) < MUSIC and num("db", -120.0) > QUIET_DB


class Prints:
    """The table: [{id, name, print, added, from, speech_s, voices: {provider: voice_id or None}}], kept
    in `path`. Any thread. `changed` hears of every change.

    A speaker is named by when he was made ("2026-12-08 18:42") until the operator renames him: never
    after a voice, which would read as Áron having recognised whose voice that is. A table of the first
    kind (one print for each voice: provider, voice_id, name) is read as one speaker for each print,
    named by its date, in that voice, and written back in this kind."""

    def __init__(self, path, log=print):
        self._path, self._log = path, log
        self._lock = threading.Lock()
        self.changed = []
        self._rows, old = self._load()
        if old:
            self._save(self._rows)
            self._log(f"[speaker] {old} voiceprint(s) in {self._path} are now speakers, named by their dates",
                      flush=True)

    def _load(self):
        try:
            with open(self._path, encoding="utf-8") as f:
                d = json.load(f)
        except FileNotFoundError:
            return [], 0
        except (OSError, ValueError) as exc:
            self._log(f"[speaker] {self._path} is not readable, no voiceprints: {exc}", flush=True)
            return [], 0
        if not isinstance(d, dict) or d.get("model") != MODEL:
            self._log(f"[speaker] {self._path} holds prints of another model ({d.get('model') if isinstance(d, dict) else '?'}),"
                      f" not {MODEL}: none used", flush=True)
            return [], 0
        rows, bad, old = [], 0, 0
        first_kind = "speakers" not in d
        for r in (d.get("voices") if first_kind else d.get("speakers")) or ():
            v = vector(r.get("print")) if isinstance(r, dict) else None
            if v is None:
                bad += 1
                continue
            if first_kind:
                if r.get("provider") not in PROVIDERS or not isinstance(r.get("voice_id"), str) or not r["voice_id"]:
                    bad += 1
                    continue
                voices, name, sid = {r["provider"]: r["voice_id"]}, _date_name(r.get("added")), None
                old += 1
            else:
                voices, name, sid = r.get("voices"), r.get("name"), r.get("id")
            rows.append({"id": sid if isinstance(sid, str) and re.fullmatch(r"[a-z0-9]{1,32}", sid) else _new_id(),
                         "name": _name(name) or _date_name(r.get("added")), "print": v, "added": str(r.get("added") or ""),
                         "from": str(r.get("from") or "")[:16], "voices": _voices(voices),
                         "speech_s": r.get("speech_s") if isinstance(r.get("speech_s"), (int, float))
                                     and not isinstance(r.get("speech_s"), bool) else None})
        if bad:
            self._log(f"[speaker] {bad} voiceprint(s) in {self._path} left out: not {DIM} numbers and a voice", flush=True)
        return rows, old

    def rows(self):
        with self._lock:
            return list(self._rows)

    def listing(self):
        """What the page is told: every speaker but his print."""
        return [{k: (dict(r[k]) if k == "voices" else r[k]) for k in ("id", "name", "voices", "added", "from", "speech_s")}
                for r in self.rows()]

    def add(self, name, vec, source="learn", speech_s=None, voices=None, added=None):
        """A new speaker: his print, the voices that speak for him, and a name: the operator's, or
        (None) when he was made, until the operator renames him."""
        if name is not None and not _name(name):
            raise ValueError("a speaker needs a name")
        v = vector(vec) if not isinstance(vec, np.ndarray) else _unit(vec)
        if v is None:
            raise ValueError(f"a print is {DIM} numbers")
        added = added or time.strftime("%Y-%m-%dT%H:%M:%S")
        row = {"id": _new_id(), "name": _name(name) if name is not None else _date_name(added), "print": v,
               "voices": _voices(voices, strict=True), "added": added, "from": str(source)[:16],
               "speech_s": round(float(speech_s), 1) if isinstance(speech_s, (int, float))
                           and not isinstance(speech_s, bool) else None}
        with self._lock:
            self._rows = self._rows + [row]
            rows = list(self._rows)
        self._save(rows)
        self._tell()
        return row

    def update(self, sid, name=None, voices=None):
        """Rename a speaker, or choose a voice for him: voices {provider: voice_id, or None for none}."""
        if name is not None and not _name(name):
            raise ValueError("a speaker needs a name")
        got = _voices(voices, strict=True) if voices is not None else {}
        with self._lock:
            row = next((r for r in self._rows if r["id"] == sid), None)
            if row is None:
                raise KeyError(sid)
            new = {**row, "voices": {**row["voices"], **{p: got[p] for p in (voices or {}) if p in got}}}
            if name is not None:
                new["name"] = _name(name)
            self._rows = [new if r is row else r for r in self._rows]
            rows = list(self._rows)
        self._save(rows)
        self._tell()
        return new

    def remove(self, sid):
        """Forget a speaker, and his print."""
        with self._lock:
            keep = [r for r in self._rows if r["id"] != sid]
            if len(keep) == len(self._rows):
                return False
            self._rows = keep
            rows = list(keep)
        self._save(rows)
        self._tell()
        return True

    def unmap(self, provider, voice_id):
        """A voice is gone (a captured voice deleted): no speaker is spoken in it. How many were."""
        with self._lock:
            n, rows = 0, []
            for r in self._rows:
                if r["voices"].get(provider) == voice_id:
                    r = {**r, "voices": {**r["voices"], provider: None}}
                    n += 1
                rows.append(r)
            self._rows = rows
            rows = list(rows)
        if n:
            self._save(rows)
            self._tell()
        return n

    def _tell(self):
        for fn in list(self.changed):
            try:
                fn()
            except Exception as exc:                   # noqa: BLE001 -- the table is saved either way
                self._log(f"[speaker] {exc}", flush=True)

    def _save(self, rows):
        out = {"model": MODEL,
               "what": "Áron's speakers (Settings › Voice › Voiceprint match): each has the name the operator gave "
                       "him, his CAM++ voiceprint, and the ElevenLabs and Soniox voices that speak for him. Made on "
                       "this computer; keep it here.",
               "speakers": [{**{k: r[k] for k in ("id", "name", "voices", "added", "from", "speech_s")},
                             "print": [round(float(x), 5) for x in r["print"]]} for r in rows]}
        try:
            os.makedirs(os.path.dirname(self._path) or ".", exist_ok=True)
            tmp = self._path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self._path)
        except OSError as exc:
            self._log(f"[speaker] could not keep the voiceprints: {exc}", flush=True)


def _new_id():
    return secrets.token_hex(6)


def _date_name(added):
    """A speaker's name until he is renamed: when he was made, "2026-12-08 18:42"."""
    m = re.match(r"(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d)", str(added or ""))
    return f"{m.group(1)} {m.group(2)}" if m else (str(added)[:10] if added else "Unnamed")


def _name(x):
    """A speaker's name as the operator typed it: one line, at most 80 characters."""
    return " ".join(str(x).split())[:80] if isinstance(x, str) else ""


def _voices(x, strict=False):
    """{provider: voice_id or None} for each provider. strict: a voice that is not one is refused."""
    out = {p: None for p in PROVIDERS}
    if x is None:
        return out
    if not isinstance(x, dict):
        if strict:
            raise ValueError("voices")
        return out
    for p, v in x.items():
        if p not in PROVIDERS:
            if strict:
                raise ValueError(f"no voice service {p!r}")
            continue
        if v in (None, ""):
            out[p] = None
        elif isinstance(v, str) and len(v) <= 128 and v.isprintable() and v.strip() == v:
            out[p] = v
        elif strict:
            raise ValueError("voice")
    return out


def _persons(rows):
    """Each row's person: rows whose prints are SAME alike, and so on, are one."""
    who = list(range(len(rows)))

    def root(i):
        while who[i] != i:
            who[i] = who[who[i]]
            i = who[i]
        return i
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            if float(rows[i]["print"] @ rows[j]["print"]) >= SAME:
                who[root(i)] = root(j)
    return [root(i) for i in range(len(rows))]


class Speaker:
    """What the room's readings say about who is speaking (the engine's thread), and the voice for
    a line (any thread). tell(state): who is speaking changed, for the page (the status part
    "hearing"); the state is {"who", "id", "voices", "score", "prints"}: his name and row, the voices
    that speak for him ({provider: voice_id or None}), and how many speakers the table has."""

    def __init__(self, engine, prints, tell=None, log=print):
        self._e, self._prints, self._tell, self._log = engine, prints, tell, log
        self._lock = threading.Lock()
        self._rows, self._P, self._who = [], np.zeros((0, DIM), np.float32), []
        self._run, self._hist, self._last_t = [], [], None
        self._on = None                       # the row heard now: {id, name, print, voices, ...}
        self._newest, self._score = None, None
        self.readings = 0
        self._said = None
        self._table()
        prints.changed.append(lambda: engine.post("speaker.table"))
        engine.on("speaker.table", self._table)
        engine.sensor("voiceprint", self._reading)

    # ---- the engine's thread --------------------------------------------------------
    def _table(self):
        rows = self._prints.rows()
        with self._lock:
            self._rows = rows
            self._P = np.stack([r["print"] for r in rows]) if rows else np.zeros((0, DIM), np.float32)
            self._who = _persons(rows)
            self._hist = []                   # its people may be numbered afresh
            if self._on is not None:          # forgotten, or renamed or given another voice
                self._on = next((r for r in rows if r["id"] == self._on["id"]), None)
        self._say()

    def _reading(self, data, t):
        vec = decode(data.get("p"))
        if vec is None or not speechy(data):
            return
        t = float(t) if isinstance(t, (int, float)) and not isinstance(t, bool) else self._e.clock.mono() * 1000.0
        with self._lock:
            self.readings += 1
            if self._last_t is None or t - self._last_t > GAP_S * 1000.0 or t < self._last_t:
                self._run, self._hist, self._on = [], [], None
            self._last_t = t
            self._run = (self._run + [vec])[-N:]
            self._newest = vec
            if not self._rows:
                return
            m = _unit(np.mean(self._run, axis=0))
            s = self._P @ m
            best = int(np.argmax(s))
            rival = max((float(s[j]) for j in range(len(s)) if self._who[j] != self._who[best]), default=-1.0)
            self._hist = (self._hist + [(self._who[best], float(s[best]), float(s[best]) - rival)])[-K:]
            if self._on is not None:
                r = _unit(np.mean(self._run[-2:], axis=0))
                if float(self._on["print"] @ r) < OFF:
                    self._on = None
            if self._on is None and len(self._run) == N and len(self._hist) == K and \
                    all(h[0] == self._who[best] and h[1] >= ON and h[2] >= MARGIN for h in self._hist):
                self._on = self._rows[best]
            self._score = float(self._on["print"] @ m) if self._on is not None else float(s[best])
        self._e.timer("speaker.quiet", GAP_S, self._quiet)      # a song, a silence, Stop: nobody, after GAP_S
        self._say()

    def _quiet(self):
        with self._lock:
            self._run, self._hist, self._on, self._newest, self._last_t = [], [], None, None, None
        self._say()

    def _say(self):
        st = self.state()
        key = (st["who"], st["id"], tuple(sorted(st["voices"].items())) if st["voices"] else None, st["prints"])
        if key != self._said:
            self._said = key
            if self._tell is not None:
                self._tell(st)

    # ---- any thread -------------------------------------------------------------------
    def state(self):
        with self._lock:
            on, n = self._on, len(self._rows)
            score = self._score
        if on is None:
            return {"who": None, "id": None, "voices": None, "score": None, "prints": n}
        mine = self._person_rows(on)
        return {"who": mine[-1]["name"], "id": mine[-1]["id"], "voices": {p: self._his(mine, p) for p in PROVIDERS},
                "score": round(score, 2) if score is not None else None, "prints": n}

    @staticmethod
    def _his(mine, provider):
        """His voice from `provider`: the newest of his rows that has one, or None."""
        return next((r["voices"][provider] for r in reversed(mine) if r["voices"].get(provider)), None)

    def _person_rows(self, row):
        """The rows of `row`'s person, oldest first (by when each was added)."""
        with self._lock:
            rows, who = self._rows, self._who
        me = next((who[i] for i, r in enumerate(rows) if r["id"] == row["id"]), None)
        mine = [r for i, r in enumerate(rows) if who[i] == me] if me is not None else [row]
        return sorted(mine, key=lambda r: r["added"])

    def voice(self, provider):
        """The voice a line is spoken in now, as Voiceprint match has it: {voice_id, name, score}
        of the speaker heard (the voice from `provider` chosen for him), or None (the voice picked)."""
        with self._lock:
            on, newest = self._on, self._newest
        if on is None or newest is None or float(on["print"] @ newest) < GATE:
            return None
        mine = self._person_rows(on)
        vid = self._his(mine, provider)
        if not vid:
            return None
        return {"voice_id": vid, "name": mine[-1]["name"], "score": round(float(on["print"] @ newest), 2)}
