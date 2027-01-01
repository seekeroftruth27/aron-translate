"""Session records. The engine owns identity, rows, configuration and service events.
The active browser contributes only local observations and a recovery copy of missing rows.
"""
import datetime
import json
import re
from pathlib import Path
import threading

ID = re.compile(r"session-\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d")
ROWS_MAX, EVENTS_MAX, LOG_MAX, KEEP = 50_000, 50_000, 10_000, 3
WRITE_S = 5.0
# What a page may say about the session besides its rows, events and log.
HEAD = {"opened", "started", "saved", "page", "config_start", "config_now", "router", "reasons",
        "latency_recent", "long_tasks"}


def _count(x, limit):
    if isinstance(x, bool) or not isinstance(x, int) or not 0 <= x <= limit:
        raise ValueError("count")
    return x


class _Session:
    def __init__(self, sid):
        self.head, self.rows, self.events, self.log, self.log_n = {"id": sid}, [], [], [], 0
        self.active = False
        self.owner, self.mine, self.partial = None, set(), False      # the rows the engine wrote; begun by it


class Record:
    """Changed on the engine's thread, and by a page without the socket; read by any."""

    def __init__(self, engine, write=None, on_session=lambda sid: None):
        """write(record) is called off the engine's thread's way: it must only queue."""
        self._engine, self._write, self._on_session = engine, write, on_session
        self._lock = threading.Lock()
        self._sessions = {}                       # id -> _Session, the newest few
        self.last = None
        self._reserved = set()
        self._due = False
        engine.command("record.put", self.put, journal=False)      # it has its own file
        engine.command("session.new", self._decline)
        engine.coming(self._coming)
        engine.gone(self._gone)
        engine.command("record.browser", self.browser, journal=False)
        engine.command("record.recover", self.recover, journal=False)

    @staticmethod
    def _id(a):
        sid = a.get("id")
        if not isinstance(sid, str) or not ID.fullmatch(sid):
            raise ValueError("bad session id")
        return sid

    # ---- the engine's thread ---------------------------------------------------
    def restore(self, directory, load=True):
        """At startup only, before the engine runs. Reserve names even for unreadable records."""
        root = Path(directory)
        if not root.is_dir():
            return
        try:
            self._reserved = {p.name for p in root.iterdir() if ID.fullmatch(p.name)}
            if not self._reserved or not load:
                return
            sid = max(self._reserved)
            path = root / sid / "session.json"
            if self._engine.clock.wall_ms() - path.stat().st_mtime * 1000 > 1200000:
                return
            rec = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(rec, dict) or rec.get("id") != sid or rec.get("resume_declined"):
                return
            rec.pop("server", None)
            rec.setdefault("closed", int(path.stat().st_mtime * 1000))
            self.replace(rec)
        except (OSError, ValueError, TypeError) as exc:
            print(f"[session] unable to restore: {exc}")

    def _decline(self, a):
        sid = self._id(a)
        self.mark(sid, resume_declined=self._engine.clock.wall_ms())
        if sid == self.last:
            self._soon(0)

    def _coming(self, client, hello):
        # The control link can drop and return while the same page still streams audio.
        with self._lock:
            s = self._sessions.get(self.last)
            if s and s.active and s.owner and s.owner == hello.get("client"):
                s.head.pop("closed", None)

    def started(self, sid):
        with self._lock:
            s = self._sessions.get(sid)
            return s.head.get("started") if s else None

    def recovery(self):
        """Only the count crosses the channel on a normal connection."""
        with self._lock:
            s = self._sessions.get(self.last)
            return {"id": self.last, "rows": len(s.rows) if s else 0}

    def recover(self, a):
        """Reconcile the last saved rows with newer revisions the engine sent before it stopped."""
        sid = self._id(a)
        offset = _count(a.get("offset"), ROWS_MAX)
        started = _count(a.get("started"), 2 ** 53 - 1)
        rows = a.get("rows")
        if not isinstance(rows, list) or offset + len(rows) > ROWS_MAX or not all(isinstance(r, dict) for r in rows):
            raise ValueError("rows")
        for i, r in enumerate(rows, offset):
            if r and r.get("n") != i + 1:
                raise ValueError("row number")
            _count(r.get("_rev", 0), 10**9)
        with self._lock:
            s = self._sessions.get(sid)
            if s is None:
                if offset or sid in self._reserved or self.last:
                    raise ValueError("another service")
                s = self._sessions[sid] = _Session(sid)
                s.head.update(started=started, opened=started, closed=self._engine.clock.wall_ms())
                self.last = sid
            if s.head.get("resume_declined") or "closed" not in s.head or s.owner not in (None, self._engine.by):
                raise ValueError("another service")
            if len(s.rows) < offset:
                raise ValueError("gap")
            s.owner = self._engine.by
            for i, r in enumerate(rows, offset):
                if i == len(s.rows):
                    s.rows.append(r)
                elif r.get("_rev", 0) > s.rows[i].get("_rev", 0):
                    s.rows[i] = r
                else:
                    continue
                if type(r.get("seq")) is int:
                    s.head["seq"] = max(s.head.get("seq", 0), min(10**9, r["seq"]))

    def begin(self, sid, client, settings):
        now = self._engine.clock.wall_ms()
        with self._lock:
            s = self._sessions.get(sid) if isinstance(sid, str) and sid == self.last else None
            if s is None or s.head.get("resume_declined"):
                at = datetime.datetime.fromtimestamp(now / 1000)
                sid = at.strftime("session-%Y-%m-%d_%H-%M-%S")
                while sid in self._sessions or sid in self._reserved:
                    at += datetime.timedelta(seconds=1)
                    sid = at.strftime("session-%Y-%m-%d_%H-%M-%S")
                self._reserved.add(sid)
                s = self._sessions[sid] = _Session(sid)
                while len(self._sessions) > KEEP:
                    self._sessions.pop(next(iter(self._sessions)))
            s.owner, s.partial = client, False
            s.head.setdefault("opened", now)
            s.head.setdefault("started", now)
            if not s.active:
                s.head["caps"] = max(s.head.get("caps", 0), now)
                s.active = True
            if s.head.pop("closed", None):
                s.events.append(dict(at=now, kind="resume", rows=len(s.rows)))
            head = dict(s.head)
        self._current(sid)
        self.configure(settings)
        return head

    def configure(self, settings):
        config = settings.service.describe(settings.values, settings.plan)
        with self._lock:
            s = self._sessions.get(self.last)
            if not s or "closed" in s.head:
                return
            config.update(s.head.get("devices", {}))
            self._config(s, config)
        self._soon(WRITE_S)

    def _config(self, s, config):
        s.head.setdefault("config_start", config)
        old = s.head.get("config_now") or config
        for key in sorted(old.keys() | config.keys()):
            if old.get(key) != config.get(key) and len(s.events) < EVENTS_MAX:
                s.events.append({"at": self._engine.clock.wall_ms(), "kind": "set", "key": key,
                                 "from": old.get(key), "to": config.get(key)})
        s.head["config_now"] = config

    def event(self, sid, kind, **fields):
        with self._lock:
            s = self._sessions.get(sid)
            if not s:
                return
            if len(s.events) < EVENTS_MAX:
                s.events.append(dict(at=self._engine.clock.wall_ms(), kind=kind, **fields))
        self._soon(0 if kind == "listen" and not fields["on"] else WRITE_S)

    def log(self, level, msg):
        with self._lock:
            s = self._sessions.get(self.last)
            if not s or not s.active:
                return
            s.log.append(dict(at=self._engine.clock.wall_ms(), level=level, msg=msg))
            s.log_n += 1
            del s.log[:-LOG_MAX]
        self._soon(WRITE_S)

    def browser(self, a):
        sid = self._id(a)
        events, log = a.get("events", []), a.get("log", [])
        if not (isinstance(events, list) and isinstance(log, list) and all(isinstance(x, dict) for x in events + log)):
            raise ValueError("browser")
        with self._lock:
            s = self._sessions.get(sid)
            if not s or s.owner != self._engine.by:
                raise ValueError("not listening here")
            for k in ("page", "long_tasks"):
                if isinstance(a.get(k), dict):
                    s.head[k] = a[k]
            if isinstance(a.get("devices"), dict):
                devices = {k: str(v)[:200] for k, v in a["devices"].items() if k in ("Input device", "Voice output", "Default output", "Gain")}
                if devices and devices != s.head.get("devices"):
                    s.head["devices"] = devices
                    self._config(s, {**s.head.get("config_now", {}), **devices})
            s.events.extend(x for x in events if isinstance(x.get("kind"), str)
                            and x["kind"] not in ("listen", "set", "clear", "mode", "resume", "push_gap", "hearing"))
            del s.events[EVENTS_MAX:]
            s.log.extend(log)
            s.log_n += len(log)
            del s.log[:-LOG_MAX]
        self._soon(0 if a.get("flush") else WRITE_S)

    def put(self, a):
        sid = self._id(a)
        rows, events, log, head = a.get("rows", []), a.get("events", []), a.get("log", []), a.get("head", {})
        if not (isinstance(rows, list) and isinstance(events, list) and isinstance(log, list) and isinstance(head, dict)):
            raise ValueError("shape")
        if not all(isinstance(x, list) and len(x) == 2 and isinstance(x[1], dict) for x in rows) or \
                not all(isinstance(x, dict) for x in events + log):
            raise ValueError("shape")
        for i, _ in rows:
            _count(i, ROWS_MAX)
        ef, lf = _count(a.get("events_from", 0), EVENTS_MAX), _count(a.get("log_from", 0), 10 ** 9)
        with self._lock:
            s = self._sessions.get(sid)
            if (s is None or s.partial) and a.get("new") is not True:
                raise ValueError("unknown")
            if s is None:
                s = self._sessions[sid] = _Session(sid)
                while len(self._sessions) > KEEP:
                    self._sessions.pop(next(iter(self._sessions)))
            if s.active:
                raise ValueError("engine record")
            s.partial = False
            n = len(s.rows)
            for i, _ in sorted(rows, key=lambda x: x[0]):
                if i > n:
                    raise ValueError("gap")
                n = max(n, i + 1)
            if ef > len(s.events) and events:
                raise ValueError("gap")
            for i, r in sorted(rows, key=lambda x: x[0]):
                if i == len(s.rows):
                    s.rows.append(r)
                elif i not in s.mine:
                    s.rows[i] = r
            s.events += events[max(0, len(s.events) - ef):]
            del s.events[EVENTS_MAX:]
            if log:
                if lf > s.log_n:                                # lines the page itself had dropped
                    s.log_n = lf
                s.log += log[s.log_n - lf:]
                s.log_n = max(s.log_n, lf + len(log))
                del s.log[:-LOG_MAX]
            s.head.update({k: v for k, v in head.items() if k in HEAD})
            s.head.pop("closed", None)                          # it is open again
            s.owner = self._engine.by
        self._current(sid)
        self._soon(0 if a.get("flush") is True else WRITE_S)

    def row(self, sid, i, row, owner):
        """A row the engine made or changed, as it now stands: its own copy. A session not held yet
        is begun, for the page that listens (`owner`); rows it does not have yet are left empty for
        the page to fill."""
        _count(i, ROWS_MAX)
        with self._lock:
            s = self._sessions.get(sid)
            if s is None:
                s = self._sessions[sid] = _Session(sid)
                s.owner, s.partial = owner, True
                while len(self._sessions) > KEEP:
                    self._sessions.pop(next(iter(self._sessions)))
            s.rows += [{} for _ in range(i + 1 - len(s.rows))]
            if s.active:
                row["_rev"] = s.rows[i].get("_rev", 0) + 1
            s.rows[i] = row
            s.mine.add(i)
        if sid != self.last:
            self._current(sid)
        self._soon(WRITE_S)

    def _current(self, sid):
        self.last = sid
        self._on_session(sid)

    def _soon(self, wait):
        if self._write is None:
            return
        if wait == 0:
            self._engine.cancel("record")
            self._due = False
            self._out()
        elif not self._due:
            self._due = True
            self._engine.timer("record", wait, self._out)

    def again(self, sid):
        """What goes with this record is another now."""
        if sid == self.last:
            self._soon(WRITE_S)

    def _out(self):
        self._due = False
        with self._lock:
            s = self._sessions.get(self.last)
            if s is not None and s.partial:
                return                              # the page has the rest of it
        rec = self.get(self.last)
        if rec is not None and self._write is not None:
            self._write(rec)

    def _gone(self, client):
        """The page that kept a session left: it may be resumed, by a page that opens."""
        with self._lock:
            ours = [sid for sid, s in self._sessions.items() if s.owner == client.name and "closed" not in s.head]
        for sid in ours:
            self.mark(sid, closed=self._engine.clock.wall_ms())
        if self.last in ours:
            self._soon(0)

    # ---- any thread ----------------------------------------------------------------
    def get(self, sid):
        """The record as it stands: its own lists, of rows that are replaced, never changed."""
        with self._lock:
            s = self._sessions.get(sid)
            return None if s is None else {**s.head, "saved": self._engine.clock.wall_ms(), "events": list(s.events), "rows": list(s.rows), "log": list(s.log)}

    def log_n(self, sid):
        """How many log lines the session has had, dropped ones too."""
        with self._lock:
            s = self._sessions.get(sid)
            return s.log_n if s else 0

    def mark(self, sid, **fields):
        with self._lock:
            s = self._sessions.get(sid)
            if s is not None:
                s.head.update(fields)

    def replace(self, rec):
        """A whole record, from a page without the socket."""
        s = _Session(rec["id"])
        s.rows, s.events, s.log = ([x for x in rec.get(k) or [] if isinstance(x, dict)] for k in ("rows", "events", "log"))
        n = rec.get("log_n")
        s.log_n = n if isinstance(n, int) and not isinstance(n, bool) and n >= len(s.log) else len(s.log)
        s.head.update({k: v for k, v in rec.items() if k not in ("rows", "events", "log", "log_n", "patch")})
        with self._lock:
            old = self._sessions.pop(rec["id"], None)
            s.owner = old.owner if old else None
            if n is None and old is not None:               # a closing page's tail: the same log
                s.log_n = max(old.log_n, len(s.log))
            if old is not None and old.mine:                # the engine's rows stand
                s.rows += [{} for _ in range(max(old.mine) + 1 - len(s.rows))]
                for i in old.mine:
                    s.rows[i] = old.rows[i]
                s.mine = old.mine
            self._sessions[rec["id"]] = s
            while len(self._sessions) > KEEP:
                self._sessions.pop(next(iter(self._sessions)))
        self.last = rec["id"]
