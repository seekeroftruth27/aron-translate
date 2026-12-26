"""The engine: the one thread that changes the model (V3-DESIGN.md §5).

Anything may post() an input; only the engine's thread handles it. A handler is
handle(engine, **data): it changes state, publishes, sets timers. It must not block.
"""
import heapq
import itertools
import queue
import threading
import time

from . import protocol

SLOW_S, STUCK_S = 0.2, 2.0
INPUTS_MAX = 20_000


class Engine:
    def __init__(self, clock, hub_of, log=print, journal=None):
        """hub_of(snapshot) -> the hub. `journal(kind, data)` hears of commands and sensors."""
        self.clock, self._log, self._journal = clock, log, journal
        self._q = queue.Queue(maxsize=INPUTS_MAX)
        self._timers, self._n, self._live = [], itertools.count(), {}
        self._handlers, self._commands, self._sensors, self._snap, self._also = {}, {}, {}, {}, {}
        self._comers, self._goners = [], []
        self.hub = hub_of(lambda topic: self._snap[topic]() if topic in self._snap else None)
        self.by = None                     # the client whose command or reading is being applied
        self.errors = self.slow = self.lost = 0
        self.turned = clock.mono()
        self._thread = None
        for kind, fn in (("hello", self._hello), ("bye", self._bye), ("cmd", self._cmd), ("sensor", self._sensor),
                         ("reading", self._reading)):
            self.on(kind, fn)

    # ---- wiring (before start) -------------------------------------------------
    def on(self, kind, fn):
        self._handlers[kind] = fn

    def command(self, name, fn, journal=True):
        """fn(args) does it; a ValueError refuses it, and its text goes back."""
        self._commands[name] = (fn, journal)

    def also(self, name, fn):
        """fn(args) once the command `name` has been done: another part that it concerns."""
        self._also.setdefault(name, []).append(fn)

    def sensor(self, name, fn, views=False):
        """fn(data, t), t being the sender's own clock, or None. views: a view on this
        computer may send it too. The input "reading" {client, name, data} is what the server
        measured in a page's audio (aron/sound.py), as that page's."""
        self._sensors[name] = (fn, views)

    def coming(self, fn):
        """fn(client, hello): a client is about to be shown how things stand."""
        self._comers.append(fn)

    def gone(self, fn):
        """fn(client): a client left."""
        self._goners.append(fn)

    def snapshot(self, topic, fn):
        self._snap[topic] = fn

    # ---- any thread ------------------------------------------------------------
    def post(self, kind, /, **data):
        try:
            self._q.put_nowait((kind, data))
        except queue.Full:
            self.lost += 1

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True, name="engine")
        self._thread.start()
        threading.Thread(target=self._watch, daemon=True, name="engine-watch").start()

    def depth(self):
        return self._q.qsize()

    # ---- the engine's thread -----------------------------------------------------
    def timer(self, name, delay_s, fn):
        """Call fn() after delay_s; a second timer of the same name replaces the first."""
        n = next(self._n)
        self._live[name] = n
        heapq.heappush(self._timers, (self.clock.mono() + delay_s, n, name, fn))

    def cancel(self, name):
        self._live.pop(name, None)

    def due(self):
        """Seconds to the next timer, or None."""
        while self._timers and self._live.get(self._timers[0][2]) != self._timers[0][1]:
            heapq.heappop(self._timers)
        return max(0.0, self._timers[0][0] - self.clock.mono()) if self._timers else None

    def step(self, wait=False):
        """Handle one thing. False if there was nothing to do."""
        due = self.due()
        if due == 0.0:
            _, _, name, fn = heapq.heappop(self._timers)
            self._live.pop(name, None)
            self._guarded("timer " + name, fn)
            return True
        try:
            kind, data = self._q.get(wait, min(0.5, due) if due is not None else 0.5) if wait else self._q.get_nowait()
        except queue.Empty:
            return False
        fn = self._handlers.get(kind)
        if fn is None:
            self.errors += 1
            self._log(f"[engine] no handler for {kind!r}", flush=True)
        else:
            self._guarded(kind, fn, **data)
        return True

    def _guarded(self, what, fn, /, **data):
        t = time.perf_counter()
        try:
            fn(**data)
        except Exception as exc:                        # noqa: BLE001 -- drop the input, go on
            self.errors += 1
            self._log(f"[engine] ERROR in {what}: {type(exc).__name__}: {str(exc)[:160]}", flush=True)
        took = time.perf_counter() - t
        if took > SLOW_S:
            self.slow += 1
            self._log(f"[engine] slow: {what} took {took * 1000:.0f} ms", flush=True)

    def _run(self):
        while True:
            self.turned = self.clock.mono()
            try:
                self.step(wait=True)
            except Exception as exc:                    # noqa: BLE001 -- whatever it was, the loop goes on
                self.errors += 1
                self._log(f"[engine] ERROR: {type(exc).__name__}: {str(exc)[:160]}", flush=True)

    def stuck_s(self):
        """Seconds since the loop last turned, if that is too long; else 0."""
        s = self.clock.mono() - self.turned
        return s if s > STUCK_S else 0.0

    def _watch(self):
        said = False
        while True:
            time.sleep(0.5)
            s = self.stuck_s()
            if s and not said:
                self._log(f"[engine] STUCK for {s:.1f} s", flush=True)
            said = bool(s)

    # ---- clients -------------------------------------------------------------------
    def _hello(self, client, hello):
        if self._journal:
            self._journal("hello", {"client": hello.get("client") if isinstance(hello, dict) else None})
        for fn in self._comers:
            fn(client, hello)
        self.hub.join(client, hello)

    def _bye(self, client):
        was = client in self.hub.clients
        self.hub.leave(client)
        if self._journal and was:
            self._journal("bye", {"client": client.name})
        for fn in self._goners if was else ():
            fn(client)

    def _cmd(self, client, cid, name, args):
        if client not in self.hub.clients or self.hub.seen(client, cid):
            return
        if client.role != "operator":
            return self.hub.ack(client, cid, "this page may only watch")
        fn, journal = self._commands.get(name, (None, False))
        if fn is None:
            return self.hub.ack(client, cid, "unknown command")
        if self._journal and journal:
            self._journal("cmd", {"client": client.name, "cid": cid, "name": name, "args": args})
        self.by = client.name
        try:
            fn(args)
            for more in self._also.get(name, ()):
                more(args)
        except ValueError as exc:
            return self.hub.ack(client, cid, str(exc)[:160] or "refused")
        except Exception:
            self.hub.ack(client, cid, "failed")
            raise
        finally:
            self.by = None
        self.hub.ack(client, cid)

    def _sensor(self, client, name, data, t=None):
        fn, views = self._sensors.get(name, (None, False))
        if fn is not None and client in self.hub.clients and \
                (client.role == "operator" or (views and client.local)):
            self._reading(client.name, name, data, t)

    def _reading(self, client, name, data, t=None):
        if self._journal:
            self._journal("sensor", {"client": client, "name": name, "t": t, "data": data})
        self.by = client
        try:
            self._sensors[name][0](data, t)
        finally:
            self.by = None


class Parts:
    """State that is replaced whole, part by part: an event only when a part changed."""

    def __init__(self, engine, topic):
        self._engine, self._topic, self.parts = engine, topic, {}
        engine.snapshot(topic, lambda: dict(self.parts))

    def set(self, name, value):
        if name not in self.parts or self.parts[name] != value:
            self.parts[name] = value
            self._engine.hub.publish(self._topic, f"{self._topic}.{name}", value)


class Connection:
    """One /ws socket. `recv(timeout)` -> text or None; `send(text)`; `shut()` breaks a
    blocked send. run() returns when the client is gone."""

    PING_S, DEAD_S, HELLO_S, RATE, BURST = 5.0, 15.0, 10.0, 300.0, 600.0

    def __init__(self, engine, client, recv, send, shut):
        self.engine, self.client, self.recv, self.send, self.shut = engine, client, recv, send, shut
        self.heard = time.monotonic()

    def run(self):
        writer = threading.Thread(target=self._write, daemon=True)
        writer.start()
        tokens, at, greeted = self.BURST, time.monotonic(), False
        try:
            while True:
                text = self.recv(1.0)
                now = time.monotonic()
                if text is None:
                    if now - self.heard > (self.DEAD_S if greeted else self.HELLO_S) or not writer.is_alive():
                        return
                    continue
                self.heard = now
                tokens, at = min(self.BURST, tokens + (now - at) * self.RATE) - 1, now
                if tokens < 0:
                    return                                # a flood: hang up
                try:
                    m = protocol.parse(text)
                except protocol.Bad:
                    return
                t = m.pop("type")
                if t == "hello" and not greeted:
                    greeted = True
                    self.engine.post("hello", client=self.client, hello=m)
                elif t in ("cmd", "sensor") and greeted:
                    self.engine.post(t, client=self.client, **m)
                elif t != "pong":
                    return
        except Exception:                                 # noqa: BLE001 -- the socket closed
            return
        finally:
            self.client.close()
            self.engine.post("bye", client=self.client)
            self.shut()

    def _write(self):
        try:
            ping = time.monotonic() + self.PING_S         # on time however busy the link is:
            while True:                                   # the answer is how we know it lives
                text = self.client.take(max(0.0, ping - time.monotonic()))
                if text is not None:
                    self.send(text)
                if time.monotonic() >= ping:
                    self.send(protocol.dump("ping"))
                    ping = time.monotonic() + self.PING_S
        except Exception:                                 # noqa: BLE001 -- closed, by either side
            pass
