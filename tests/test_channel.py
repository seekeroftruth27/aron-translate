"""The channel: engine, hub, protocol, connection (aron/, V3-DESIGN.md §5-6)."""
import ast
import json
import os
import queue
import random
import sys
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from aron import engine as eng, hub, protocol                        # noqa: E402
from aron.clock import FakeClock                                     # noqa: E402


def make(**kw):
    clock, out = FakeClock(), []
    e = eng.Engine(clock, lambda snap: hub.Hub(clock, snap, "9"), log=lambda *a, **k: out.append(a[0]), **kw)
    e.out = out
    return e, clock


def drain(e):
    while e.step():
        pass


def got(c):
    out = []
    try:
        while True:
            t = c.take(0)
            if t is None:
                return out
            out.append(json.loads(t))
    except EOFError:
        return out


def join(e, role="operator", topics=("status",), since=None, name="p1", proto=1):
    c = hub.Client(role)
    e.post("hello", client=c, hello={"protocol": proto, "client": name, "topics": list(topics), "since": since})
    drain(e)
    return c


class Events(unittest.TestCase):
    def setUp(self):
        self.e, self.clock = make()
        self.parts = eng.Parts(self.e, "status")

    def test_in_order_and_only_the_topics_asked_for(self):
        c = join(self.e)
        for i in range(5):
            self.parts.set("cost", i)
            self.e.hub.publish("attendant", "attendant.event", i)
        ev = [m for m in got(c) if "seq" in m and m["type"] == "status.cost"]
        self.assertEqual([m["data"] for m in ev], [0, 1, 2, 3, 4])
        self.assertEqual(sorted(m["seq"] for m in ev), [m["seq"] for m in ev])

    def test_a_part_that_did_not_change_sends_nothing(self):
        c = join(self.e)
        got(c)
        self.parts.set("cost", {"a": 1})
        self.parts.set("cost", {"a": 1})
        self.assertEqual(len(got(c)), 1)

    def test_a_new_client_gets_where_things_stand(self):
        self.parts.set("cost", 7)
        m = got(join(self.e))
        self.assertEqual([x["type"] for x in m], ["welcome", "snapshot"])
        self.assertEqual(m[1]["data"], {"cost": 7})

    def test_a_resume_gets_exactly_what_it_missed(self):
        c = join(self.e)
        self.parts.set("cost", 1)
        last = got(c)[-1]["seq"]
        self.e.post("bye", client=c)
        drain(self.e)
        for i in (2, 3):
            self.parts.set("cost", i)
        m = got(join(self.e, since=(self.e.hub.epoch, last)))
        self.assertEqual([x["type"] for x in m], ["welcome", "status.cost", "status.cost"])
        self.assertEqual([x["data"] for x in m[1:]], [2, 3])

    def test_another_run_or_too_far_behind_gets_a_snapshot(self):
        for i in range(hub.RING + 10):
            self.parts.set("cost", i)
        for since in (("another", 5), (self.e.hub.epoch, 5), (self.e.hub.epoch, 10 ** 9)):
            self.assertEqual([x["type"] for x in got(join(self.e, since=since))], ["welcome", "snapshot"], since)

    def test_a_client_that_stops_reading_is_resynced_and_slows_no_one(self):
        stuck, ok = join(self.e, name="stuck"), join(self.e, name="ok")
        seen = []
        for i in range(hub.QUEUE_EVENTS + 50):
            self.parts.set("cost", i)
            seen += [m["data"] for m in got(ok) if m["type"] == "status.cost"]
        self.assertEqual(seen, list(range(hub.QUEUE_EVENTS + 50)))
        m = got(stuck)
        self.assertEqual([x["type"] for x in m[:2]], ["resync", "snapshot"])
        last = [x for x in m if x["type"] == "status.cost"]
        state = last[-1]["data"] if last else m[1]["data"]["cost"]
        self.assertEqual(state, hub.QUEUE_EVENTS + 49)
        self.assertEqual(self.e.hub.resyncs, 1)

    def test_resync_then_events_never_go_back_in_time(self):
        c = join(self.e)
        for i in range(3 * hub.QUEUE_EVENTS):
            self.parts.set("cost", i)
        seqs = [m["seq"] for m in got(c) if "seq" in m]
        self.assertEqual(seqs, sorted(seqs))

    def test_a_full_house_and_a_wrong_protocol(self):
        self.assertEqual(got(join(self.e, proto=2))[0]["refused"], "protocol")
        for i in range(hub.CLIENTS_MAX):
            join(self.e, name=f"c{i}")
        c = join(self.e, name="one more")
        self.assertEqual(got(c)[0]["refused"], "full")
        self.assertNotIn(c, self.e.hub.clients)


class Commands(unittest.TestCase):
    def setUp(self):
        self.heard = []
        self.e, self.clock = make(journal=lambda k, d: self.heard.append((k, d)))
        self.done = []
        self.e.command("do", self.done.append)

        def bad(args):
            raise ValueError("no such thing")

        def broken(args):
            raise KeyError("x")
        self.e.command("bad", bad)
        self.e.command("broken", broken)

    def send(self, c, cid, name="do", **args):
        self.e.post("cmd", client=c, cid=cid, name=name, args=args)
        drain(self.e)
        return [m for m in got(c) if m["type"] == "ack"]

    def test_applied_once_acknowledged_again(self):
        c = join(self.e)
        self.assertTrue(self.send(c, "1", a=1)[0]["ok"])
        self.e.post("bye", client=c)
        again = join(self.e)
        self.assertTrue(self.send(again, "1", a=1)[0]["ok"])
        self.assertEqual(self.done, [{"a": 1}])

    def test_another_page_may_use_the_same_number(self):
        self.send(join(self.e, name="p1"), "1")
        self.send(join(self.e, name="p2"), "1")
        self.assertEqual(len(self.done), 2)

    def test_refusals(self):
        c = join(self.e)
        self.assertEqual(self.send(c, "1", "bad")[0]["error"], "no such thing")
        self.assertEqual(self.send(c, "2", "nope")[0]["error"], "unknown command")
        self.assertEqual(self.send(c, "3", "broken")[0]["error"], "failed")
        self.assertFalse(self.send(join(self.e, role="view", name="v"), "4")[0]["ok"])
        self.assertEqual(self.done, [])
        self.assertTrue(self.send(c, "5")[0]["ok"])           # and it goes on

    def test_nothing_before_hello(self):
        c = hub.Client("operator")
        self.e.post("cmd", client=c, cid="1", name="do", args={})
        drain(self.e)
        self.assertEqual(self.done, [])

    def test_journalled(self):
        """With the page's socket coming and going: what a shadow judges by (aron/shadow.py)."""
        c = join(self.e)
        self.send(c, "1", a=2)
        self.e.post("bye", client=c)
        drain(self.e)
        self.assertEqual(self.heard, [("hello", {"client": "p1"}), ("cmd", {"client": "p1", "cid": "1", "name": "do", "args": {"a": 2}}),
                                      ("bye", {"client": "p1"})])

    def test_remembered_numbers_are_bounded(self):
        c = join(self.e)
        for i in range(hub.CIDS + 50):
            self.send(c, str(i))
        self.assertEqual(len(self.e.hub._cids["p1"]), hub.CIDS)


class Loop(unittest.TestCase):
    def test_a_handler_that_throws_does_not_stop_it(self):
        e, _ = make()
        seen = []

        def boom():
            raise RuntimeError("x")
        e.on("boom", boom)
        e.on("ok", lambda: seen.append(1))
        for k in ("boom", "ok", "unheard", "ok"):
            e.post(k)
        drain(e)
        self.assertEqual((seen, e.errors), ([1, 1], 2))

    def test_an_inputs_fields_may_have_any_name(self):
        e, _ = make()
        seen = []
        e.on("x", lambda **d: seen.append(sorted(d)))
        e.post("x", what=1, fn=2, kind=3, data=4)
        drain(e)
        self.assertEqual((seen, e.errors), ([["data", "fn", "kind", "what"]], 0))

    def test_nothing_ends_the_loop(self):
        e, _ = make()
        step, seen = e.step, []

        def broken(wait=False):
            if not seen:
                seen.append(1)
                raise TypeError("x")
            return step(wait)
        e.step = broken
        e.on("ok", lambda: seen.append(2))
        e.start()
        e.post("ok")
        end = time.time() + 3
        while time.time() < end and 2 not in seen:
            time.sleep(0.01)
        self.assertEqual((seen, e.errors), ([1, 2], 1))

    def test_timers_fire_in_order_ties_by_creation_and_can_be_replaced(self):
        e, clock = make()
        seen = []
        for n, d in (("b", 2), ("a", 1), ("c", 2), ("gone", 1), ("again", 1)):
            e.timer(n, d, lambda n=n: seen.append(n))
        e.cancel("gone")
        e.timer("again", 3, lambda: seen.append("again2"))
        drain(e)
        self.assertEqual(seen, [])
        clock.advance(2)
        drain(e)
        self.assertEqual(seen, ["a", "b", "c"])
        clock.advance(1)
        drain(e)
        self.assertEqual(seen[-1], "again2")

    def test_stuck(self):
        e, clock = make()
        self.assertEqual(e.stuck_s(), 0)
        clock.advance(3)
        self.assertEqual(e.stuck_s(), 3)

    def test_a_full_input_queue_never_blocks_the_caller(self):
        e, _ = make()
        e._q = queue.Queue(maxsize=1)
        e.post("a")
        e.post("a")
        self.assertEqual(e.lost, 1)


class Protocol(unittest.TestCase):
    def test_good(self):
        m = protocol.parse('{"type":"hello","protocol":1,"client":"p","topics":["status","x"],"since":{"epoch":"e","seq":3}}')
        self.assertEqual((m["topics"], m["since"]), (["status"], ("e", 3)))
        self.assertEqual(protocol.parse('{"type":"cmd","cid":"1","name":"n"}')["args"], {})

    def test_bad(self):
        for t in ("", "[]", "1", "{}", '{"type":"hello"}', '{"type":"cmd","cid":"","name":"n"}', "[" * 20000,
                  '{"type":"cmd","cid":"1","name":"n","args":[]}', '{"type":"cmd","cid":"1\\n","name":"n"}',
                  '{"type":"hello","protocol":1,"client":"p","topics":[],"since":{"epoch":"e","seq":true}}',
                  '{"type":"hello","protocol":1,"client":"p","topics":[],"since":{"epoch":"e","seq":-1}}',
                  '"' + "x" * protocol.MESSAGE_MAX + '"', b"{}", None):
            with self.assertRaises(protocol.Bad, msg=repr(t)[:60]):
                protocol.parse(t)

    def test_a_readings_time_is_a_number_or_none(self):
        def read(t):
            return protocol.parse('{"type":"sensor","name":"m","data":{},"t":%s}' % t)["t"]
        self.assertEqual([read(t) for t in ("1.5", "0", "null")], [1.5, 0, None])
        self.assertIsNone(protocol.parse('{"type":"sensor","name":"m","data":{}}')["t"])
        for t in ('"1"', "true", "NaN", "-Infinity", "1e300", "[]", "{}"):
            with self.assertRaises(protocol.Bad, msg=t):
                read(t)

    def test_noise_only_ever_raises_bad(self):
        rnd = random.Random(1)
        seeds = ['{"type":"hello","protocol":1,"client":"p","topics":["status"],"since":{"epoch":"e","seq":3}}',
                 '{"type":"cmd","cid":"1","name":"n","args":{"a":[1,null]}}', '{"type":"sensor","name":"m","data":{}}']
        for _ in range(5000):
            s = list(rnd.choice(seeds))
            for _ in range(rnd.randint(1, 6)):
                s[rnd.randrange(len(s))] = rnd.choice('{}[]",:0aé\x00\ud800-')
            try:
                protocol.parse("".join(s))
            except protocol.Bad:
                pass


class Socket:
    """A stand-in for the WebSocket."""

    def __init__(self):
        self.inbox, self.sent, self.shut_ = queue.Queue(), [], False
        self.stall = threading.Event()
        self.stall.set()

    def recv(self, timeout):
        try:
            x = self.inbox.get(timeout=min(timeout, 0.05))
        except queue.Empty:
            return None
        if x is None:
            raise ConnectionError
        return x

    def send(self, text):
        self.stall.wait()
        self.sent.append(json.loads(text))

    def shut(self):
        self.shut_ = True


HELLO = '{"type":"hello","protocol":1,"client":"p","topics":["status"]}'


class Connections(unittest.TestCase):
    def setUp(self):
        self.e, _ = make()
        self.done = []
        self.e.command("do", self.done.append)
        self.parts = eng.Parts(self.e, "status")
        self.s = Socket()
        self.c = eng.Connection(self.e, hub.Client("operator"), self.s.recv, self.s.send, self.s.shut)

    def start(self):
        self.t = threading.Thread(target=self.c.run, daemon=True)
        self.t.start()

    def until(self, cond, timeout=3):
        end = time.time() + timeout
        while time.time() < end:
            drain(self.e)
            if cond():
                return True
            time.sleep(0.01)
        return False

    def test_hello_command_goodbye(self):
        self.start()
        self.s.inbox.put(HELLO)
        self.s.inbox.put('{"type":"cmd","cid":"1","name":"do"}')
        self.assertTrue(self.until(lambda: [m["type"] for m in self.s.sent][-1:] == ["ack"]))
        self.s.inbox.put(None)
        self.assertTrue(self.until(lambda: not self.e.hub.clients and self.s.shut_))

    def test_bad_messages_and_floods_hang_up(self):
        for texts in (["nonsense"], ['{"type":"cmd","cid":"1","name":"do"}'], [HELLO, HELLO],
                      [HELLO] + ['{"type":"pong"}'] * 900):
            self.setUp()
            self.start()
            for t in texts:
                self.s.inbox.put(t)
            self.assertTrue(self.until(lambda: self.s.shut_), texts[:1])
            self.assertEqual(self.done, [])

    def test_silence_is_pinged_then_dropped(self):
        self.c.PING_S, self.c.DEAD_S = 0.05, 0.4
        self.start()
        self.s.inbox.put(HELLO)
        self.assertTrue(self.until(lambda: any(m["type"] == "ping" for m in self.s.sent)))
        for _ in range(10):
            self.s.inbox.put('{"type":"pong"}')
            time.sleep(0.06)
        self.assertFalse(self.s.shut_)
        self.assertTrue(self.until(lambda: self.s.shut_))

    def test_a_busy_link_is_pinged_too(self):
        self.c.PING_S, self.c.DEAD_S = 0.1, 0.5
        self.start()
        self.s.inbox.put(HELLO)
        self.until(lambda: self.e.hub.clients)
        for i in range(60):                                # an event more often than a ping
            self.parts.set("cost", i)
            drain(self.e)
            if any(m["type"] == "ping" for m in self.s.sent):
                self.s.inbox.put('{"type":"pong"}')
            time.sleep(0.02)
        self.assertTrue(any(m["type"] == "ping" for m in self.s.sent))
        self.assertFalse(self.s.shut_)

    def test_a_socket_that_will_not_take_does_not_hold_the_engine(self):
        self.s.stall.clear()
        self.start()
        self.s.inbox.put(HELLO)
        self.until(lambda: self.e.hub.clients)
        t = time.time()
        for i in range(2000):
            self.parts.set("cost", i)
        self.assertLess(time.time() - t, 2)
        self.s.stall.set()


class Pure(unittest.TestCase):
    def test_what_decides_does_no_io(self):
        """aron/pipeline may not reach the network, threads or the clock."""
        folder = os.path.join(ROOT, "aron", "pipeline")
        banned = {"socket", "requests", "httpx", "threading", "time", "subprocess", "urllib", "http"}
        for f in os.listdir(folder) if os.path.isdir(folder) else ():
            if f.endswith(".py"):
                with open(os.path.join(folder, f), encoding="utf-8") as fh:
                    for node in ast.walk(ast.parse(fh.read())):
                        names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                            [node.module or ""] if isinstance(node, ast.ImportFrom) else []
                        for n in names:
                            self.assertNotIn(n.split(".")[0], banned, f)


if __name__ == "__main__":
    unittest.main()
