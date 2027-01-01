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
        self.assertNotIn("", s.sent)                                      # told that the audio has ended, it would go through it first
        for i in range(10, 50):                                           # 4 s while muted
            self.feed(100, i)
        self.src.open()
        s2 = self.opened(2)
        self.assertEqual(s2.audio(), list(range(20, 50)))                 # the last 3 s, back to back

    def test_the_next_does_not_wait_until_the_last_is_closed(self):
        """Soniox keeps the connection a second longer, or ten; one opened anew because it was behind was
        further behind for it, and so was opened anew again (2026-12-15)."""
        self.src.open()
        s, gone = self.opened(1), threading.Event()
        self.addCleanup(gone.set)
        s.close = lambda: gone.wait(10) and setattr(s, "closed", True)
        self.src.reopen()
        self.opened(2)
        self.assertFalse(s.closed)
        gone.set()
        until(lambda: s.closed)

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



class OtherSettings(Base):
    """What Soniox is told changes: the same source, the same audio, and every stream opened anew (2026-12-15)."""

    def told(self, name):
        """Another way to connect, whose sockets say which it is."""
        def connect():
            s = Sock(len(self.socks))
            s.name = name
            self.socks.append(s)
            return s
        return connect

    def test_the_next_stream_is_told_the_new_ones(self):
        self.src.open()
        s = self.opened(1)
        for i in range(8):
            self.feed(100, i)
        self.src.since = 500.0
        self.src.tune("v6", self.told("v6"), self.src._hears)
        self.assertEqual((self.src.key, s.closed), ("v6", False))          # the old one hears on until then
        self.src.reopen()
        s2 = self.opened(2)
        until(lambda: s.closed)
        self.assertEqual((s2.name, s2.audio()), ("v6", [5, 6, 7]))

    def test_one_opening_as_they_come_is_not_kept(self):
        """It was told the old ones; what it says would be read as if it had been told the new."""
        entered, gate, real = threading.Event(), threading.Event(), self.src._connect

        def slow():
            entered.set()
            gate.wait(2)
            return real()
        self.src._connect = slow
        self.feed(100, 1)
        self.src.open()
        entered.wait(2)
        self.src.tune("v6", self.told("v6"), self.src._hears)
        self.src.reopen()
        gate.set()
        s2 = self.opened(1)
        self.assertEqual((s2.name, s2.audio(), self.socks[0].closed), ("v6", [1], True))

    def test_asked_twice_it_is_opened_anew_once(self):
        """Soniox had stopped punctuating as the setting changed: two requests, one after the other."""
        self.src.open()
        self.opened(1)
        self.src.reopen()
        self.src.reopen()
        self.opened(2)
        time.sleep(0.05)
        self.assertEqual((len(self.engine.told("open")), [s.closed for s in self.socks]), (2, [True, False]))

    def test_one_try_at_a_time(self):
        """A setting changed while Soniox is away: the try it asks for takes the place of the one to come."""
        self.refuse[:] = ["no", "no", "no"]
        self.src.open()
        until(lambda: len(self.engine.told("lost")) == 1)
        for _ in range(3):
            self.src.reopen()
        self.opened(1)
        time.sleep(0.15)                                                   # longer than any wait
        self.assertEqual((len(self.engine.told("open")), len(self.socks)), (1, 1))
        self.assertIsNone(self.src._again)

    def test_the_languages_own_are_made_anew(self):
        made = []

        def lane(lang):
            made.append(lang)
            f = soniox.Source(self.engine, self.told(lang), self.src._hears, RATE, log=lambda *a, **k: None, clock=self.clock)
            self.addCleanup(f.end)
            return f
        self.src._make_lane = lane
        self.src.set_lanes({"en": 0.0, "hu": 0.0})
        old = self.src.lanes["en"]
        self.src.tune("v6", self.told("v6"), self.src._hears, lane)
        self.assertEqual(self.src.lanes, {})
        until(lambda: old._ended)
        self.src.set_lanes({"en": 0.0, "hu": 0.0})
        self.assertEqual((made, self.src.lanes["en"] is old), (["en", "hu"] * 2, False))


class TheTape(Base):
    """One tape of the page's audio, for every stream there is (2026-12-15). Each begins where the
    engine stands (`since`): after the last word taken for a caption."""

    def test_a_stream_begins_where_the_engine_stands_and_says_where(self):
        self.src.open()
        s = self.opened(1)
        for i in range(10):
            self.feed(100, i)
        s.say({"tokens": [{"text": "a", "is_final": True, "end_ms": 900}]})      # final, and no caption yet
        until(lambda: self.engine.told("msg"))
        self.src.since = 600.0
        s.die()
        s2 = self.opened(2)
        self.assertEqual(s2.audio(), [6, 7, 8, 9])
        self.assertEqual([d["base"] for d in self.engine.told("open")], [0.0, 600.0])
        self.src.since = 900.0                                            # and a reopen too
        self.src.reopen()
        self.assertEqual(self.opened(3).audio(), [9])

    def test_the_pages_next_socket_goes_on_with_the_audio_of_its_last(self):
        self.src.open()
        self.opened(1)
        for i in range(10):
            self.feed(100, i)
        last, self.src = self.src, soniox.Source(self.engine, self.src._connect, self.src._hears, RATE, log=lambda *a, **k: None, clock=self.clock)
        self.addCleanup(self.src.end)
        self.feed(100, 10)                                                # the new socket's, before the engine has heard of it
        self.src.follow(last)
        self.src.since = 700.0
        self.feed(100, 11)
        self.src.open()
        s2 = self.opened(2)
        self.assertEqual(s2.audio(), [7, 8, 9, 10, 11])
        self.assertEqual(self.engine.told("open")[-1]["base"], 700.0)

    def test_what_was_said_while_muted_is_not_heard_by_any_stream(self):
        self.src.open()
        self.opened(1)
        self.src.since = 0.0
        for i in range(3):
            self.feed(100, i)
        self.src.shut()                                                   # muted
        for i in range(10, 60):                                           # 5 s
            self.feed(100, i)
        last, self.src = self.src, soniox.Source(self.engine, self.src._connect, self.src._hears, RATE, log=lambda *a, **k: None, clock=self.clock)
        self.addCleanup(self.src.end)
        self.src.follow(last)                                             # a setting changed meanwhile: another socket
        self.src.shut()
        for i in range(60, 70):
            self.feed(100, i)
        self.src.open()
        self.assertEqual(self.opened(2).audio(), list(range(40, 70)))     # the last 3 s before it was let go
        self.src.reopen()
        self.assertEqual(self.opened(3).audio(), list(range(40, 70)))     # nor later

    def test_it_keeps_the_newest_twenty_seconds(self):
        for i in range(250):
            self.feed(100, i)
        self.assertEqual((len(self.src.tape.frames), self.src.tape.end), (200, 25000.0))
        self.src.open()
        self.opened(1)
        self.assertEqual(self.engine.told("open")[0]["base"], 5000.0)

    def test_what_comes_while_it_is_sent_the_rest_goes_in_order(self):
        """The page's thread goes on feeding while a stream is sent what was kept."""
        for i in range(20):
            self.feed(100, i)
        real, more = self.src._send, iter(range(20, 25))

        def send(link, pcm):
            real(link, pcm)
            i = next(more, None)
            if i is not None:
                self.feed(100, i)
        self.src._send = send
        self.src.open()
        s = self.opened(1)
        self.feed(100, 25)
        self.assertEqual(s.audio(), list(range(26)))


class OwnStreams(Base):
    """Each language's own stream (the Router with three languages or more): a source made by the
    page's, fed what it is fed, opened and shut with it, and ended with it."""

    def setUp(self):
        super().setUp()
        self.made = {}

        def lane(lang):
            socks = self.made.setdefault(lang, [])

            def connect():
                s = Sock(len(socks))
                socks.append(s)
                return s
            return soniox.Source(self.engine, connect, Hears, RATE, log=lambda *a, **k: None, clock=self.clock)
        self.src._make_lane = lane

    def lane_opened(self, lang, n=1):
        until(lambda: len(self.made.get(lang, [])) >= n and [d for d in self.engine.told("open") if d["src"] is self.src.lanes.get(lang)])
        return self.made[lang][-1]

    def test_made_opened_and_fed_with_the_pages(self):
        self.src.set_lanes(dict.fromkeys(["en", "hu"]))
        self.assertEqual([(f.lane, f.main) for f in self.src.lanes.values()], [("en", self.src), ("hu", self.src)])
        self.feed(100, 1)                                                 # before the open: kept, as the page's
        self.src.open()
        s, en, hu = self.opened(1), self.lane_opened("en"), self.lane_opened("hu")
        self.feed(100, 2)
        until(lambda: en.audio() == [1, 2] and hu.audio() == [1, 2])
        self.assertEqual(s.audio(), [1, 2])

    def test_one_added_begins_where_it_is_told(self):
        self.src.open()
        self.opened(1)
        for i in range(10):
            self.feed(100, i)
        self.src.set_lanes({"en": 400.0, "hu": 800.0})
        en, hu = self.lane_opened("en"), self.lane_opened("hu")
        self.assertEqual((en.audio(), hu.audio()), ([4, 5, 6, 7, 8, 9], [8, 9]))
        self.assertEqual({d["src"].lane: d["base"] for d in self.engine.told("open")[1:]}, {"en": 400.0, "hu": 800.0})

    def test_one_added_while_open_opens_one_taken_away_ends(self):
        self.src.open()
        self.opened(1)
        self.src.set_lanes(dict.fromkeys(["en"]))
        en = self.lane_opened("en")
        self.src.set_lanes(dict.fromkeys(["hu"]))
        until(lambda: en.closed)
        self.lane_opened("hu")
        self.assertEqual(list(self.src.lanes), ["hu"])

    def test_shut_and_ended_with_the_pages(self):
        self.src.set_lanes(dict.fromkeys(["en"]))
        self.src.open()
        en = self.lane_opened("en")
        self.src.shut()
        until(lambda: en.closed)
        self.src.open()
        en2 = self.lane_opened("en", 2)
        f = self.src.lanes["en"]
        self.src.end()
        until(lambda: en2.closed)
        self.assertEqual(self.src.lanes, {})
        self.src.set_lanes(dict.fromkeys(["en"]))                         # ended: none is made
        self.assertEqual(self.src.lanes, {})
        self.assertIsNot(f, None)

    def test_its_own_finalize_is_its_own(self):
        self.src.set_lanes(dict.fromkeys(["en"]))
        self.src.open()
        s, en = self.opened(1), self.lane_opened("en")
        self.src.lanes["en"].finalize()
        until(lambda: any(x == json.dumps({"type": "finalize"}) for x in en.sent))
        self.assertFalse(any(x == json.dumps({"type": "finalize"}) for x in s.sent))

    def test_none_without_a_maker(self):
        self.src._make_lane = None
        self.src.set_lanes(dict.fromkeys(["en"]))
        self.assertEqual(self.src.lanes, {})

if __name__ == "__main__":
    unittest.main()
