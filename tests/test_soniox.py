"""Soniox's stream kept on the server (aron/soniox.py): what each stream hears first, after a
hold, a failure and a reopen, and what the engine is told."""
import json
import os
import queue
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aron import soniox                                                   # noqa: E402

RATE = 1000                         # 1000 samples a second: a frame of n bytes is n/2 ms


def frame(ms, tag):
    """ms of audio whose bytes say which frame it is."""
    return bytes([tag % 256]) * int(ms * 2)


class Sock:
    def __init__(self, n):
        self.n, self.sent, self.closed, self._in = n, [], False, queue.Queue()

    def send(self, x):
        if self.closed:
            raise OSError("closed")
        self.sent.append(x)

    def recv(self, timeout):
        try:
            x = self._in.get(timeout=min(timeout, 0.05))
        except queue.Empty:
            raise TimeoutError from None
        if x is None:
            raise OSError("gone")
        return x

    def say(self, msg):
        self._in.put(json.dumps(msg))

    def die(self):
        self._in.put(None)

    def close(self):
        self.closed = True

    def audio(self):
        return [x[0] for x in self.sent if isinstance(x, bytes) and x]


class Hears:
    def __init__(self, conn):
        self.tap, self.fed, self.heard, self.closed, self.asked = f"tap{conn}", [], [], False, []

    def feed(self, pcm):
        self.fed.append(pcm[0])

    def said(self, msg):
        self.heard.append(msg)

    def packet(self, seq, text, prev, send):
        self.asked.append((seq, text, prev))
        send(json.dumps({"id": seq, "packet_ear": "e", "text": "heard " + text}))

    def close(self):
        self.closed = True


class Engine:
    def __init__(self):
        self.got, self._lock = [], threading.Lock()

    def post(self, kind, **d):
        with self._lock:
            self.got.append((kind, d))

    def told(self, ev):
        with self._lock:
            return [d for k, d in self.got if d["ev"] == ev]


class Clock:
    def __init__(self):
        self.t = 100.0

    def monotonic(self):
        return self.t


def until(test, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        if test():
            return True
        time.sleep(0.005)
    raise AssertionError("never happened")


class Base(unittest.TestCase):
    def setUp(self):
        self.socks, self.refuse, self.hears = [], [], []
        self.engine, self.clock = Engine(), Clock()
        p = mock.patch.object(soniox, "RETRY_MS", (20, 40, 80, 100))
        p.start()
        self.addCleanup(p.stop)

        def connect():
            if self.refuse:
                raise OSError(self.refuse.pop(0))
            s = Sock(len(self.socks))
            self.socks.append(s)
            return s

        def hears(conn):
            h = Hears(conn)
            self.hears.append(h)
            return h
        self.src = soniox.Source(self.engine, connect, hears, RATE, log=lambda *a, **k: None, clock=self.clock)
        self.addCleanup(self.src.end)

    def feed(self, ms, tag, dt=None):
        self.clock.t += (ms if dt is None else dt) / 1000
        self.src.feed(frame(ms, tag))

    def opened(self, n):
        until(lambda: len(self.engine.told("open")) >= n)
        return self.socks[-1]


class Streams(Base):
    def test_audio_before_the_first_open_goes_first_then_straight_on(self):
        for i in range(5):
            self.feed(100, i)
        self.src.open()
        s = self.opened(1)
        self.assertEqual(s.audio(), [0, 1, 2, 3, 4])
        self.feed(100, 5)
        self.assertEqual(s.audio(), [0, 1, 2, 3, 4, 5])
        self.assertEqual(self.hears[0].fed, [0, 1, 2, 3, 4, 5])          # the tap and the ears hear it all
        self.assertEqual(self.engine.told("open")[0]["tap"], "tap" + str(self.engine.told("open")[0]["conn"]))
        self.clock.t += 0.25
        s.say({"tokens": [{"text": "a", "is_final": True, "end_ms": 300}]})
        until(lambda: self.engine.told("msg"))
        m = self.engine.told("msg")[0]
        self.assertEqual((m["msg"]["tokens"][0]["text"], m["audio"]), ("a", (600.0, 250.0)))

    def test_a_hold_keeps_the_newest_three_seconds_for_the_reopen(self):
        self.src.open()
        s = self.opened(1)
        self.feed(100, 1)
        self.src.shut()
        until(lambda: s.closed)
        self.assertEqual(s.sent[-1], "")                                  # the audio has ended
        for i in range(10, 50):                                           # 4 s while muted
            self.feed(100, i)
        self.src.open()
        s2 = self.opened(2)
        self.assertEqual(s2.audio(), list(range(20, 50)))                 # the last 3 s, back to back

    def test_what_a_failed_stream_had_not_finalised_is_heard_again(self):
        self.src.open()
        s = self.opened(1)
        for i in range(10):
            self.feed(100, i)
        s.say({"tokens": [{"text": "a", "is_final": True, "end_ms": 450}, {"text": "b", "end_ms": 700}]})
        until(lambda: self.engine.told("msg"))
        s.die()
        until(lambda: self.engine.told("lost"))
        lost = self.engine.told("lost")[0]
        self.assertEqual((lost["tries"], lost["wait_ms"], lost["why"]), (1, 20, "socket closed"))
        self.feed(100, 10)                                                # while it waits
        s2 = self.opened(2)
        self.assertEqual(s2.audio(), [5, 6, 7, 8, 9, 10])                 # from the first frame after its last final word

    def test_and_after_it_what_came_while_it_was_let_go(self):
        self.src.open()
        s = self.opened(1)
        for i in range(4):
            self.feed(100, i)
        s.say({"tokens": [{"text": "a", "is_final": True, "end_ms": 250}]})
        until(lambda: self.engine.told("msg"))
        self.hears[0].close = lambda: (self.feed(100, 20), self.feed(100, 21))    # while its ears are closing
        s.die()
        s2 = self.opened(2)
        self.assertEqual(s2.audio(), [3, 20, 21])

    def test_retries_wait_longer_each_time_until_one_opens(self):
        self.refuse[:] = ["no", "no", "no", "no"]
        self.feed(100, 1)
        self.src.open()
        s = self.opened(1)
        self.assertEqual([d["wait_ms"] for d in self.engine.told("lost")], [20, 40, 80, 100])
        self.assertEqual(s.audio(), [1])                                  # what was kept outlived them
        self.assertIn("connect failed: no", self.engine.told("lost")[0]["why"])

    def test_soniox_answering_starts_the_count_again(self):
        self.refuse[:] = ["no"]
        self.src.open()
        s = self.opened(1)
        self.assertEqual(self.src.tries, 1)
        s.say({"tokens": []})
        until(lambda: self.src.tries == 0)

    def test_its_own_error_says_why(self):
        self.src.open()
        s = self.opened(1)
        s.say({"error_code": 402, "error_message": "no credit"})
        until(lambda: self.engine.told("lost"))
        self.assertEqual(self.engine.told("lost")[0]["why"], "no credit")
        self.opened(2)

    def test_a_reopen_hears_what_came_after_the_finalize(self):
        self.src.open()
        s = self.opened(1)
        for i in range(5):
            self.feed(100, i)
        self.src.finalize()
        until(lambda: '{"type": "finalize"}' in s.sent)
        for i in range(5, 8):
            self.feed(100, i)
        self.src.reopen()
        s2 = self.opened(2)
        self.assertTrue(s.closed)
        self.assertEqual(s2.audio(), [5, 6, 7])

    def test_nothing_is_told_of_a_stream_shut_by_us(self):
        self.src.open()
        s = self.opened(1)
        self.src.shut()
        until(lambda: s.closed)
        s._in.put(json.dumps({"tokens": [{"text": "late", "is_final": True}]}))
        time.sleep(0.1)
        self.assertEqual(self.engine.told("msg"), [])
        self.assertEqual(self.engine.told("lost"), [])
        self.assertTrue(self.hears[0].closed)

    def test_the_ears_readings_come_back_as_inputs(self):
        self.src.open()
        self.opened(1)
        self.src.packet(7, "una", "")
        until(lambda: self.engine.told("ear"))
        e = self.engine.told("ear")[0]
        self.assertEqual((e["seq"], e["name"], e["text"]), (7, "e", "heard una"))

    def test_no_reading_is_asked_of_a_shut_stream(self):
        self.src.shut()
        self.src.packet(7, "una", "")
        time.sleep(0.05)
        self.assertEqual(self.hears, [])

    def test_shut_while_it_is_being_opened(self):
        entered, gate = threading.Event(), threading.Event()
        real = self.src._connect

        def slow():
            entered.set()
            gate.wait(2)
            return real()
        self.src._connect = slow
        self.src.open()
        entered.wait(2)
        self.src.shut()
        gate.set()
        until(lambda: self.socks and self.socks[0].closed)
        time.sleep(0.05)
        self.assertEqual(self.engine.told("open"), [])

    def test_the_end(self):
        self.src.open()
        s = self.opened(1)
        self.src.end()
        until(lambda: s.closed)
        self.feed(100, 1)
        self.assertEqual(s.audio(), [])


if __name__ == "__main__":
    unittest.main()
