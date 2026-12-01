"""One output's queue and worker. Nothing here is the engine thread's to wait for:
put() only queues, and a slow or dead destination holds up its own queue alone."""
import collections
import threading
import time


class Output:
    """send(item) -> True (sent), False (refused: go on), None (no answer: try again).

    coalesce: an item with a `key` already waiting replaces it, in its place.
    latest:   only the newest item waits, and one being tried again (ever more rarely) gives
              way to it.
    retry_s:  how long an item with no answer is tried again before it is dropped.
    """

    def __init__(self, name, send, maxlen=500, coalesce=False, latest=False, retry_s=0.0, wait_s=2.0,
                 log=print, clock=time.monotonic):
        self.name, self._send, self._max = name, send, 1 if latest else maxlen
        self._coalesce, self._latest, self._retry_s, self._wait_s = coalesce, latest, retry_s, wait_s
        self._log, self._clock = log, clock
        self._cond = threading.Condition()
        self._q = collections.OrderedDict()      # n or key -> (item, queued at)
        self._n, self.sent, self.dropped, self.failed = 0, 0, 0, 0
        self._busy_since, self._thread, self._epoch = None, None, 0

    def put(self, item, key=None):
        with self._cond:
            if self._coalesce and key is not None and key in self._q:
                self._q[key] = (item, self._q[key][1])
            else:
                self._n += 1
                self._q[key if self._coalesce and key is not None else self._n] = (item, self._clock())
                while len(self._q) > self._max:
                    self._q.popitem(last=False)
                    self.dropped += 1
                    if self._max > 1 and self.dropped % 50 == 1:
                        self._log(f"[{self.name}] too far behind: dropping the oldest ({self.dropped} so far)", flush=True)
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, daemon=True, name=self.name)
                self._thread.start()
            self._cond.notify()

    def drop_waiting(self):
        """Everything queued and not being sent (a Clear makes it moot)."""
        with self._cond:
            self._q.clear()
            self._epoch += 1
            self._cond.notify_all()

    def _moot(self, epoch):
        return epoch != self._epoch or (self._latest and bool(self._q))

    def state(self):
        with self._cond:
            ages = [at for _, at in self._q.values()] + ([self._busy_since] if self._busy_since else [])
            return {"waiting": len(self._q) + (1 if self._busy_since else 0),
                    "age_s": round(self._clock() - min(ages)) if ages else 0,
                    "sent": self.sent, "failed": self.failed, "dropped": self.dropped}

    def _run(self):
        while True:
            with self._cond:
                while not self._q:
                    self._cond.wait()
                _, (item, at) = self._q.popitem(last=False)
                self._busy_since = at
                epoch = self._epoch
            wait = self._wait_s
            while True:
                try:
                    got = self._send(item)
                except Exception as exc:                       # noqa: BLE001 -- one item
                    self._log(f"[{self.name}] ERROR: {type(exc).__name__}", flush=True)
                    got = False
                if got is not None or self._clock() - at >= self._retry_s:
                    break
                with self._cond:
                    if self._cond.wait_for(lambda: self._moot(epoch), wait):
                        break
                if self._latest:
                    wait = min(30.0, wait * 2)
            with self._cond:
                self._busy_since = None
                if got:
                    self.sent += 1
                else:
                    self.failed += 1
