"""The service on this computer: the recording of what was spoken (aron/recorder.py), the
journal (aron/journal.py), what the record adds of the server's own (its warnings and the requests
it answered), and the operator's settings, kept beside the recordings.
"""
import itertools
import json
import os
import queue
import threading
import time
from collections import deque

from aron.journal import Journal
from aron.recorder import Recording
from synthesize import AUDIO_MIME
from aron.config import _env_on, _pp_int_env, APP_VERSION, GUARD, HERE, LITE


# The session's spoken audio, kept clip by clip so a service can be saved off
# afterwards with its own timestamps and text (see aron/recorder.py). Buffered
# HERE rather than in the browser: the mp3 bytes already exist on this side, and
# a tab that is closed takes a browser-side buffer with it.
RECORDING = Recording(mime=AUDIO_MIME)


# ---- the session record -----------------------------------------------------
# The account of a service (aron/record.py): every row with when it was heard,
# what each extra ear heard, the Router's scores, who translated it and why,
# timings and hand edits; the settings at the first Start and every change after;
# and its event log. The page sends what changed and the engine writes its own
# rows; the record is written to recordings/<session id>/ as it changes, as
# session.json (the data) and session.html (the same data inside app/session.html,
# which renders it), off the engine's thread (aron/channel.py _record_writer). A
# speech recording's save and .zip carry the same two files. What only the server
# knows (model ids, pins, latency, spend) is added at each write. CT_SESSION_SAVE=0
# keeps them off disk (the ⭳ HTML download still works).
SESSION_SAVE = os.environ.get("CT_SESSION_SAVE", "1").strip().lower() not in ("0", "false", "no", "off")
SESSION_TEMPLATE = os.path.join(HERE, "session.html")

# ---- the journal (aron/journal.py) --------------------------------------------
# What reached the server, with its times, beside the session record: Soniox's
# messages and the pipeline's requests and answers, no audio. It only records.
# CT_JOURNAL=0 turns it off (so does CT_SESSION_SAVE=0); journals older than
# CT_JOURNAL_DAYS (30; 0 = keep) are deleted.
JOURNAL = (Journal(RECORDING.save_dir, APP_VERSION, _pp_int_env("CT_JOURNAL_DAYS", 30, 0, 3650))
           if SESSION_SAVE and _env_on("CT_JOURNAL", "1") else None)
_JOURNAL_PATHS = {"/caption"}       # a tool's captions; the engine journals its own (aron/transcript.py)
_journal_ids = itertools.count(1)

# Requests a minute by endpoint, for the session record: {minute: {path: n}}.
_REQ_KEEP_MIN = 12 * 60
_req_counts = {}
_req_lock = threading.Lock()


def _req_summary(since_ms):
    """{path: {n, peak}} from the minute of `since_ms` on, and how many minutes that is."""
    first, out = int((since_ms or 0) // 60000), {}
    with _req_lock:
        kept = {m: dict(c) for m, c in _req_counts.items() if m >= first}
    for c in kept.values():
        for path, n in c.items():
            o = out.setdefault(path, {"n": 0, "peak": 0})
            o["n"] += n
            o["peak"] = max(o["peak"], n)
    return {"minutes": max(kept) - min(kept) + 1 if kept else 0, "by_path": out,
            "refused": dict(GUARD.refused)}         # since the server started, by reason

# What the server cut out of a caption before the page ever saw it (the Router's
# clue, copied into a reply), which the page's own log therefore cannot hold.
# Each record carries the ones since its page opened, as server.warnings, in the
# page log's shape ({at, level, msg}, plus a `kind`); session.html shows them in
# its event log.
SERVER_WARNINGS = deque(maxlen=200)
_warnings_lock = threading.Lock()


def _server_warn(msg, kind):
    with _warnings_lock:
        SERVER_WARNINGS.append({"at": int(time.time() * 1000), "level": "warn",
                                "kind": kind, "msg": msg})


def _write_files(folder, files):
    os.makedirs(folder, exist_ok=True)
    for fn, data in files.items():
        tmp = os.path.join(folder, fn + ".part")
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, os.path.join(folder, fn))     # never a half-written file


# ---- the operator's settings ------------------------------------------------
# The server's copy counts (aron/settings.py), so a different browser, a private
# window or a cleared cache opens on them rather than on defaults. Kept in
# operator-settings.json beside the recordings, so they survive a restart. Áron Lite has a file of
# its own, or the full version, opened again, would find its settings gone.
_OP_SETTINGS_KEYS = ("ct_router", "ct_webstream", "ct_ppstream")   # flags kept outside ct_settings


def _op_settings_path(lite=LITE):
    return os.path.join(RECORDING.save_dir(), "lite-settings.json" if lite else "operator-settings.json")


def _op_settings_clean(data):
    """The stored shape, or None if `data` is not a usable settings post."""
    if not isinstance(data, dict) or not isinstance(data.get("settings"), dict):
        return None
    try:
        at = int(data.get("at") or 0)
    except (TypeError, ValueError):
        return None
    keys = data.get("keys") if isinstance(data.get("keys"), dict) else {}
    return {"at": at, "settings": data["settings"],
            "keys": {k: str(keys[k])[:8] for k in _OP_SETTINGS_KEYS if keys.get(k) is not None}}


def _op_settings_load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return _op_settings_clean(json.load(f)) or {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        print(f"[settings] could not read {path}: {exc}", flush=True)
        return {}


OP_SETTINGS = _op_settings_load(_op_settings_path())
if LITE and not OP_SETTINGS:                 # its first run: the languages the full version was left on
    _langs = _op_settings_load(_op_settings_path(False)).get("settings", {}).get("langs")
    OP_SETTINGS = {"settings": {"langs": _langs}} if isinstance(_langs, str) else {}


def _op_settings_write(new):
    path = _op_settings_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(new, f, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError as exc:              # still served from memory this run
        print(f"[settings] could not write {path}: {exc}", flush=True)


_settings_q = queue.Queue()


def _settings_saver():
    """The newest settings to the file, off the engine's thread."""
    while True:
        new = _settings_q.get()
        while not _settings_q.empty():
            new = _settings_q.get()
            _settings_q.task_done()
        _op_settings_write(new)
        _settings_q.task_done()
