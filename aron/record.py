"""The session record on the server (V3-DESIGN.md §10). The page sends what changed;
this keeps the record and has it written.

record.put {id, new?, head?, rows?: [[i, row], ...], events_from?, events?, log_from?, log?, flush?}
    Rows are replaced by their index; events and log lines are appended at theirs, and
    what is already held is skipped, so the same piece twice is once. A session this
    server does not hold is refused ("unknown") unless `new`: the page sends it all again.
session.new {id}
    The page chose to start fresh: that session is not offered again.

Where the engine decides a stream (aron/transcript.py), it writes those rows itself (row()), and a
page's copy of one of them is not taken over it. A session the engine begins (this server started
again mid-service) is the page's to fill: it is "unknown" to the page until the page has sent it
all, and is not written before.
"""
import re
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
        self.owner, self.mine, self.partial = None, set(), False      # the rows the engine wrote; begun by it


class Record:
    """Changed on the engine's thread, and by a page without the socket; read by any."""

    def __init__(self, engine, write=None, on_session=lambda sid: None):
        """write(record) is called off the engine's thread's way: it must only queue."""
        self._engine, self._write, self._on_session = engine, write, on_session
        self._lock = threading.Lock()
        self._sessions = {}                       # id -> _Session, the newest few
        self.last = None
        self._due = False
        engine.command("record.put", self.put, journal=False)      # it has its own file
        engine.command("session.new", lambda a: self.mark(self._id(a), resume_declined=engine.clock.wall_ms()))
        engine.gone(self._gone)

    @staticmethod
    def _id(a):
        sid = a.get("id")
        if not isinstance(sid, str) or not ID.fullmatch(sid):
            raise ValueError("bad session id")
        return sid

    # ---- the engine's thread ---------------------------------------------------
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
            return None if s is None else {**s.head, "events": list(s.events), "rows": list(s.rows), "log": list(s.log)}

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
