"""Who is listening, and what each has been sent (V3-DESIGN.md §6). Events are
numbered here. Every method but Client's is the engine thread's alone."""
import collections
import secrets
import threading

from . import protocol

RING = 10_000
QUEUE_EVENTS, QUEUE_BYTES = 5_000, 4 * 1024 * 1024
CLIENTS_MAX, VIEWS_MAX = 32, 16        # views may not crowd the operator out
VIEW_TOPICS = {"wall"}
CIDS = 500


class Client:
    """One connection. The engine thread puts, the connection's writer thread takes."""

    def __init__(self, role):
        self.local = role == "operator"          # on this computer, whatever it asks to be
        self.role, self.name, self.topics = role, "", ()
        self.shows = ["0"]                       # a projector page's window; or the languages it shows, whatever window
        self._cond = threading.Condition()
        self._q, self._bytes, self._closed = collections.deque(), 0, False

    def put(self, text):
        """False when the queue is full: the text was not queued."""
        with self._cond:
            if self._closed:
                return True
            if len(self._q) >= QUEUE_EVENTS or self._bytes + len(text) > QUEUE_BYTES:
                return False
            self._q.append(text)
            self._bytes += len(text)
            self._cond.notify()
            return True

    def clear(self):
        with self._cond:
            self._q.clear()
            self._bytes = 0

    def take(self, timeout):
        """The next text, None after `timeout` seconds without one; EOFError once closed."""
        with self._cond:
            if not self._q and not self._closed:
                self._cond.wait(timeout)
            if self._q:
                text = self._q.popleft()
                self._bytes -= len(text)
                return text
            if self._closed:
                raise EOFError
            return None

    def close(self):
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    def depth(self):
        with self._cond:
            return len(self._q)


class Hub:
    def __init__(self, clock, snapshot, version=""):
        self._clock, self._snapshot, self._version = clock, snapshot, version
        self.epoch, self.seq = secrets.token_hex(6), 0
        self._ring = collections.deque(maxlen=RING)          # (seq, topic, text)
        self.clients = []
        self._cids = {}                                      # client name -> {cid: ack text}
        self.resyncs = 0

    def publish(self, topic, type_, data, cause=None, keep=True):
        """keep=False: for those listening now, not for one that comes back (audio)."""
        self.seq += 1
        fields = {"seq": self.seq, "at": self._clock.wall_ms(), "data": data}
        if cause is not None:
            fields["cause"] = cause
        text = protocol.dump(type_, **fields)
        self._ring.append((self.seq, topic, text if keep else None))
        for c in self.clients:
            if topic in c.topics and not c.put(text):
                self._resync(c)

    def join(self, client, hello):
        """A client said hello: what it missed, or where things stand."""
        if client in self.clients:
            return
        if hello.get("view"):
            client.role = "view"
        topics = [t for t in hello["topics"] if client.role == "operator" or t in VIEW_TOPICS]
        full = len(self.clients) >= CLIENTS_MAX or \
            (client.role == "view" and sum(c.role == "view" for c in self.clients) >= VIEWS_MAX)
        if hello["protocol"] != protocol.PROTOCOL or full:
            client.put(protocol.dump("welcome", protocol=protocol.PROTOCOL, version=self._version,
                                     refused="protocol" if hello["protocol"] != protocol.PROTOCOL else "full"))
            client.close()
            return
        client.name, client.topics = hello["client"], tuple(topics)
        client.put(protocol.dump("welcome", protocol=protocol.PROTOCOL, version=self._version,
                                 epoch=self.epoch, seq=self.seq, role=client.role))
        self.clients.append(client)
        epoch, seq = hello["since"] or (None, 0)
        oldest = self._ring[0][0] if self._ring else self.seq + 1
        if epoch == self.epoch and oldest - 1 <= seq <= self.seq:
            for n, topic, text in self._ring:
                if n > seq and text is not None and topic in client.topics and not client.put(text):
                    return self._resync(client)
        else:
            self._snapshots(client)

    def leave(self, client):
        if client in self.clients:
            self.clients.remove(client)
        client.close()

    def _snapshots(self, client):
        for t in client.topics:
            data = self._snapshot(t)
            if data is not None:
                client.put(protocol.dump("snapshot", topic=t, seq=self.seq, data=data))

    def _resync(self, client):
        self.resyncs += 1
        client.clear()
        client.put(protocol.dump("resync", seq=self.seq))
        self._snapshots(client)

    # ---- commands ------------------------------------------------------------
    def seen(self, client, cid):
        """A command already answered: answer it again. True if it was."""
        text = self._cids.get(client.name, {}).get(cid)
        if text is not None:
            client.put(text)
        return text is not None

    def ack(self, client, cid, error=None):
        text = protocol.dump("ack", cid=cid, ok=error is None, **({"error": error} if error else {}))
        if client.name not in self._cids and len(self._cids) >= 4 * CLIENTS_MAX:
            self._cids.pop(next(iter(self._cids)))
        mine = self._cids.setdefault(client.name, collections.OrderedDict())
        mine[cid] = text
        while len(mine) > CIDS:
            mine.popitem(last=False)
        client.put(text)
