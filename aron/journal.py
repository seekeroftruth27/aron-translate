"""The journal: what reached the server during a service, with its times, so the
service can be replayed (V3-DESIGN.md §10).

One JSON object a line, in recordings/<session>/journal.jsonl.gz, beside the session
record and under the same switch. No audio. Every line has `t_ms` (monotonic, since
the server started), `at` (epoch ms) and `k`:

    start    server version
    stream   {conn, ev: open|close, ...}       an /stt-stream connection
    ctl      {conn, msg}                       a text frame from the page (hello, packet, stop)
    soniox   {conn, msg}                       one Soniox message, as relayed
    req      {id, path, body}                  a pipeline request
    ans      {id, status, body}                its JSON answer
    line     {id, body}                        one line of its NDJSON answer (audio left out)
    end      {id, done}                        the end of an NDJSON answer (done: false = given up)
    cmd      {client, cid, name, args}         a command on /ws, as it is applied
    sensor   {client, name, t, data}           a reading on /ws, `t` by the page's clock
    lost     {n}                               lines dropped (the queue was full)

A `soniox` line carries `t_ms` and `msg`, as validation/captures/*.jsonl do.

The session's id is the page's, and comes a few seconds after its first audio, so
lines wait in memory until it does. A crash can cut a file short; read() takes what
is there, and the next run writes journal-2.jsonl.gz and so on.
"""
import collections
import glob
import gzip
import json
import os
import queue
import sys
import threading
import time

QUEUE_MAX = 20000
WAIT_MAX = 20000            # lines held while no session id is known; the oldest go first
FLUSH_S = 2.0
FULL_FLUSH = 2              # zlib.Z_SYNC_FLUSH: what is written survives a crash


class Journal:
    """Never raises and never blocks the caller: lines go to a writer thread."""

    def __init__(self, root, version="", keep_days=30, clock=time):
        self.root, self.version, self.keep_days = root, version, keep_days
        self._clock, self._t0 = clock, clock.monotonic()
        self._q = queue.Queue(maxsize=QUEUE_MAX)
        self._lock = threading.Lock()
        self._lost = 0
        self._thread = None
        self._wait = collections.deque()
        self._wait_lost = 0
        self._sid = None
        self._f = None
        self._broken = False
        self._greeted = False

    # ---- callers -------------------------------------------------------------
    def add(self, k, raw=None, **fields):
        """One line. `raw` is a JSON text to put in as `msg` without parsing it."""
        head = {"t_ms": round((self._clock.monotonic() - self._t0) * 1000),
                "at": round(self._clock.time() * 1000), "k": k, **fields}
        self._put(("line", head, raw))

    def session(self, sid):
        """The page's record names its session: lines from the last stream on are its."""
        self._put(("session", sid, None))

    def stream_opened(self, conn):
        """A new stream may belong to another session: hold lines until it says which."""
        self._put(("hold", None, None))
        self.add("stream", conn=conn, ev="open")

    def close(self, timeout=3.0):
        with self._lock:
            t = self._thread
        if t is None:
            return
        done = threading.Event()
        try:
            self._q.put(("close", done, None), timeout=timeout)
        except queue.Full:
            return
        done.wait(timeout)

    def _put(self, item):
        with self._lock:
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, daemon=True, name="journal")
                self._thread.start()
        try:
            self._q.put_nowait(item)
        except queue.Full:
            with self._lock:
                self._lost += 1

    # ---- the writer thread ---------------------------------------------------
    def _run(self):
        self._prune()
        flushed = self._clock.monotonic()
        while True:
            try:
                kind, a, raw = self._q.get(timeout=FLUSH_S)
            except queue.Empty:
                kind = a = raw = None
            try:
                if kind == "line":
                    self._line(a, raw)
                elif kind == "hold":
                    self._hold()
                elif kind == "session":
                    self._session(a)
                elif kind == "close":
                    self._shut()
                    a.set()
                if self._f is not None and self._clock.monotonic() - flushed >= FLUSH_S:
                    self._f.flush(FULL_FLUSH)
                    flushed = self._clock.monotonic()
            except Exception as exc:                     # noqa: BLE001 -- e.g. the disk is full
                if not self._broken:
                    print(f"[journal] ERROR: {str(exc)[:160]}", flush=True)
                self._broken = True
                self._f = None

    def _line(self, head, raw):
        if not self._greeted:
            self._greeted = True
            self._line({"t_ms": head["t_ms"], "at": head["at"], "k": "start",
                        "version": self.version}, None)
        with self._lock:
            lost, self._lost = self._lost, 0
        if lost:
            self._write({"t_ms": head["t_ms"], "at": head["at"], "k": "lost", "n": lost})
        self._write(head, raw)

    def _write(self, head, raw=None):
        text = json.dumps(head, ensure_ascii=False)
        if raw is not None:
            text = text[:-1] + ', "msg": ' + raw.replace("\n", " ") + "}"
        if self._f is not None:
            self._f.write((text + "\n").encode("utf-8", "replace"))
            return
        if self._broken:
            return
        self._wait.append(text)
        if len(self._wait) > WAIT_MAX:
            self._wait.popleft()
            self._wait_lost += 1

    def _hold(self):
        # self._sid stays: the next session() says whether it is the same one.
        self._shut_file()

    def _session(self, sid):
        if sid == self._sid and (self._f is not None or self._broken):
            return                              # open already, or it could not be written
        self._shut_file()
        self._sid, self._broken = sid, False
        folder = os.path.join(self.root(), sid)
        os.makedirs(folder, exist_ok=True)
        n, path = 1, os.path.join(folder, "journal.jsonl.gz")
        while os.path.exists(path):
            n += 1
            path = os.path.join(folder, f"journal-{n}.jsonl.gz")
        self._f = gzip.open(path, "wb", compresslevel=6)
        if self._wait_lost:
            self._write({"k": "lost", "n": self._wait_lost})
            self._wait_lost = 0
        while self._wait:
            self._f.write((self._wait.popleft() + "\n").encode("utf-8", "replace"))
        self._f.flush(FULL_FLUSH)

    def _shut_file(self):
        f, self._f = self._f, None
        if f is not None:
            f.close()

    def _shut(self):
        self._shut_file()

    def _prune(self):
        """Journals older than keep_days go; nothing else in a session folder does."""
        if not self.keep_days:
            return
        try:
            cut = self._clock.time() - self.keep_days * 86400
            for p in glob.glob(os.path.join(glob.escape(self.root()), "session-*", "journal*.jsonl.gz")):
                if os.path.getmtime(p) < cut:
                    os.remove(p)
        except Exception as exc:                         # noqa: BLE001 -- the writer must go on
            print(f"[journal] could not delete an old journal: {exc}", flush=True)


def files(folder):
    """A session's journal files, oldest first."""
    def order(p):
        stem = os.path.basename(p).split(".")[0]
        return int(stem.split("-")[1]) if "-" in stem else 1
    return sorted(glob.glob(os.path.join(glob.escape(folder), "journal*.jsonl.gz")), key=order)


def read(path):
    """Yield a journal's lines (a file, or a session folder). A file cut short by a
    crash yields what it holds."""
    for p in files(path) if os.path.isdir(path) else [path]:
        try:
            with gzip.open(p, "rt", encoding="utf-8") as f:
                for text in f:
                    if text.endswith("\n"):
                        yield json.loads(text)
        except (EOFError, gzip.BadGzipFile):
            pass


def captures(path, out):
    """Write each stream connection's Soniox messages as a capture the lab tools read
    (t_ms from the connection's first line). Returns the file names."""
    by, first, names = {}, {}, []
    os.makedirs(out, exist_ok=True)
    part, last = 0, -1
    for j in read(path):
        if j.get("t_ms", 0) < last:            # a new run of the server: its clock restarted
            part += 1
        last = j.get("t_ms", last)
        if j["k"] not in ("stream", "ctl", "soniox"):
            continue
        key = (part, j["conn"])
        first.setdefault(key, j["t_ms"])
        if j["k"] == "soniox":
            by.setdefault(key, []).append({"t_ms": j["t_ms"] - first[key], "msg": j["msg"]})
    for (p, conn), rows in by.items():
        names.append(os.path.join(out, f"run{p}-conn{conn}.jsonl"))
        with open(names[-1], "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    return names


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "captures":
        print("\n".join(captures(sys.argv[2], sys.argv[3])))
    else:
        sys.exit("usage: python -m aron.journal captures JOURNAL_OR_SESSION_FOLDER OUT_FOLDER")
