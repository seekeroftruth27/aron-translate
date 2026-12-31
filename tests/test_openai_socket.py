"""OpenAI's captions over a WebSocket kept open (scripts/openai_socket.py), against a server of our own:
no caption's words are ever another's, and whatever goes wrong before the first word is asked over HTTPS."""
import json
import os
import sys
import threading
import time
import unittest
from unittest import mock

from websockets.sync.server import serve

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import openai_socket as sock                              # noqa: E402
import translate_openai as to                             # noqa: E402

USED = {"input_tokens": 5500, "output_tokens": 9, "input_tokens_details": {"cached_tokens": 5200}}


def answer(ws, text, end=True):
    ws.send(json.dumps({"type": "response.created"}))
    for w in text.split(" "):
        ws.send(json.dumps({"type": "response.output_text.delta", "delta": w + " "}))
    if end:
        ws.send(json.dumps({"type": "response.completed", "response": {"usage": USED}}))


class Https:
    """What the Chat Completions endpoint streams."""

    def __init__(self, text):
        self.text, self.status_code = text, 200

    def iter_lines(self, decode_unicode=True):
        yield "data: " + json.dumps({"choices": [{"delta": {"content": self.text}}]})
        yield "data: [DONE]"

    def json(self):
        return {"choices": [{"message": {"content": self.text}}],
                "usage": {"prompt_tokens": 700, "completion_tokens": 5, "prompt_tokens_details": {"cached_tokens": 0}}}

    def close(self):
        pass


class OpenAISocket(unittest.TestCase):
    def setUp(self):
        self.asked, self.https, self.late, self.play = [], [], [], lambda ws, said: answer(ws, "to " + said)
        self.server = serve(self.talk, "127.0.0.1", 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.patch(sock, "URL", f"ws://127.0.0.1:{self.server.socket.getsockname()[1]}/")
        self.patch(sock, "_free", [])
        self.patch(sock, "_opening", 0)
        self.patch(sock, "_not_before", 0.0)
        self.patch(sock, "_ping", -1.0)                   # none yet; one that took less than a step of the clock is 0.0
        self.patch(sock, "SPARE", 0)                      # the tests below count those that are open
        self.patch(sock, "on_late", lambda model, what: self.late.append((model, what)))
        self.patch(to, "_post", lambda payload, *_, **__: self.https.append(payload["messages"][-1]["content"]) or Https("over HTTPS"))
        p = mock.patch.dict(os.environ, {"OPENAI_API_KEY": "k"})
        p.start()
        self.addCleanup(p.stop)
        os.environ.pop("CT_OPENAI_WS", None)
        self.addCleanup(lambda: [one[0].close() for one in sock._free])

    def tearDown(self):
        """While the server still answers: on Windows a connection to one that is gone is refused two seconds later, in
        the middle of another test, which could open none after that."""
        self.until(lambda: sock._opening <= 0)

    def patch(self, where, name, to_):
        p = mock.patch.object(where, name, to_)
        p.start()
        self.addCleanup(p.stop)

    def talk(self, ws):
        """One connection. asked: (which, the request)."""
        for x in ws:
            request = json.loads(x)
            self.asked.append((id(ws), request))
            self.play(ws, request["input"][-1]["content"][0]["text"].split(" ", 1)[1])

    def open(self, n=1):
        for _ in range(n):
            sock.prepare()
        self.until(lambda: len(sock._free) == n)

    def until(self, true):
        end = time.monotonic() + 5
        while not true() and time.monotonic() < end:
            time.sleep(0.01)
        self.assertTrue(true())

    def say(self, text, **kw):
        return "".join(to.translate_stream(text, **{"model": "gpt-6.1-terra-fast", **kw})).strip()

    def test_one_after_the_other_on_the_same_one(self):
        self.open()
        self.assertEqual([self.say("one"), self.say("two")], ["to one", "to two"])
        self.assertEqual((len({which for which, _ in self.asked}), len(sock._free), self.https), (1, 1, []))
        self.assertEqual(to.last_cache_stats(), {"read": 5200, "write": 0, "input": 5500, "output": 9})

    def test_what_is_asked(self):
        """As over HTTPS: the same prompt, history and clue, each a message of its own."""
        self.open()
        self.say("doi", history=[("unu", "one")], draft={"en": "too", "why": "misheard"})
        r = self.asked[0][1]
        chat = to._build_payload("doi", [("unu", "one")], "gpt-6.1-terra-fast", "en", True, {"en": "too", "why": "misheard"})
        self.assertEqual([(m["role"], m["content"][0]["text"]) for m in r["input"]],
                         [("developer" if m["role"] == "system" else m["role"], m["content"]) for m in chat["messages"]])
        self.assertEqual([m["role"] for m in r["input"]], ["developer", "user", "assistant", "developer", "user"])
        self.assertEqual([m["content"][0]["type"] for m in r["input"][:3]], ["input_text", "input_text", "output_text"])
        self.assertEqual([bool(m["content"][0].get("prompt_cache_breakpoint")) for m in r["input"]], [True] + [False] * 4)
        self.assertEqual((r["model"], r["service_tier"], r["reasoning"], r["store"]), ("gpt-6.1-terra", "fast", {"effort": "none"}, False))
        self.say("doi", model="gpt-6-luna")
        self.assertNotIn("service_tier", self.asked[1][1])

    def test_a_model_that_refuses_none_is_asked_at_its_lowest(self):
        self.open()
        for model in ("gpt-6.2-sol-fast", "gpt-6.2-sol"):
            self.say("one", model=model)
        self.assertEqual([(r["model"], r["reasoning"], r.get("service_tier")) for _, r in self.asked],
                         [("gpt-6.2-sol", {"effort": "low"}, "fast"), ("gpt-6.2-sol", {"effort": "low"}, None)])

    def test_none_open_goes_over_https_and_one_is_opened_for_the_next(self):
        self.assertEqual(self.say("one"), "over HTTPS")
        self.until(lambda: sock._free)
        self.assertEqual((self.say("two"), len(self.https)), ("to two", 1))

    def test_two_at_once_have_one_each(self):
        self.open(2)
        a, b = (to.translate_stream(x, model="gpt-6-luna-fast") for x in ("first", "second"))
        self.assertEqual((next(a), next(b)), ("to ", "to "))
        self.assertEqual(("".join(a).strip(), "".join(b).strip()), ("first", "second"))
        self.assertEqual((len({which for which, _ in self.asked}), len(sock._free)), (2, 2))

    def test_one_given_up_is_never_read_as_the_next_ones(self):
        self.open(2)
        gen = to.translate_stream("given up", model="gpt-6-sol-fast")
        next(gen)
        gen.close()
        self.assertEqual([self.say("one"), self.say("two")], ["to one", "to two"])
        self.assertEqual((len(sock._free), self.https), (1, []))

    def test_whatever_goes_wrong_before_the_first_word_is_asked_over_https(self):
        self.patch(sock, "FIRST_S", 0.2)
        for name, play in {
                "silence": lambda ws, said: None,
                "an error": lambda ws, said: ws.send(json.dumps({"type": "error", "error": {"message": "over the limit"}})),
                "a failure": lambda ws, said: ws.send(json.dumps({"type": "response.failed", "response": {"error": {"message": "x"}}})),
                "not JSON": lambda ws, said: ws.send("<html>"),
                "closed": lambda ws, said: ws.close()}.items():
            with self.subTest(name):
                self.play = play
                sock._free.clear()
                self.open()
                del self.https[:]
                self.assertEqual((self.say("one"), len(self.https), sock._free), ("over HTTPS", 1, []))

    def test_broken_after_the_first_word_it_fails_and_is_not_begun_again(self):
        self.open()
        self.play = lambda ws, said: (answer(ws, "to the", end=False), ws.close())
        gen, got = to.translate_stream("one", model="gpt-6.1-terra"), []
        with self.assertRaises(RuntimeError):
            for w in gen:
                got.append(w)
        self.assertEqual((got, self.https, sock._free), (["to ", "the "], [], []))

    def test_a_question_no_caption_waits_for_leaves_one_free(self):
        self.open()
        ask = lambda: to.short_answer("gpt-6.2-sol", "Answer with a digit.", "is it?", 4)      # noqa: E731
        self.assertEqual(ask(), ("over HTTPS", {"prompt": 700, "cached": 0, "output": 5}))
        self.until(lambda: len(sock._free) == 2)
        self.assertEqual(ask(), ("to it?", {"prompt": 5500, "cached": 5200, "output": 9}))
        self.assertEqual((len(sock._free), self.https), (2, ["is it?"]))
        r = self.asked[0][1]
        self.assertEqual((r["model"], r["reasoning"], r["max_output_tokens"], [m["role"] for m in r["input"]]),
                         ("gpt-6.2-sol", {"effort": "low"}, to.SHORT_TOKENS, ["developer", "user"]))

    def test_an_old_one_or_one_that_was_closed_is_not_used(self):
        self.open()
        with mock.patch.object(sock, "AGE_S", -1):
            self.assertEqual(self.say("one"), "over HTTPS")
        self.assertEqual(self.late, [])                                   # that is no news
        self.until(lambda: sock._free)
        sock._free[0][0].close()
        self.assertEqual((self.say("two"), self.asked), ("over HTTPS", []))
        (who, what), = self.late                                          # and this is: how often the line breaks
        self.assertRegex(what, r"^a free connection was closed \(.*\): another is opened$")

    def test_one_that_does_not_open_is_left_alone_for_a_while(self):
        with mock.patch.object(sock, "URL", "ws://127.0.0.1:9/"), mock.patch.object(sock.outbound, "socket", side_effect=OSError("no")) as dial:
            sock._open("k")
            sock.prepare()
            self.assertEqual((self.say("one"), dial.call_count), ("over HTTPS", 1))

    # ---- is the connection well? -------------------------------------------------------------
    def test_one_more_is_open_than_are_in_use(self):
        self.patch(sock, "SPARE", 1)
        self.open()
        self.assertEqual(self.say("one"), "to one")
        self.until(lambda: len(sock._free) == 2)
        a, b = (to.translate_stream(x, model="gpt-6-luna-fast") for x in ("first", "second"))
        self.assertEqual((next(a), next(b)), ("to ", "to "))           # both taken: a third is opened
        self.until(lambda: len(sock._free) == 1)
        self.assertEqual(("".join(a).strip(), "".join(b).strip(), self.https), ("first", "second", []))
        self.assertEqual((self.say("two"), len(sock._free), sock._opening), ("to two", 3, 0))       # enough: no more

    def dead(self, one):
        """A connection on which nothing arrives any more, as when a cable is pulled."""
        for name in ("send", "ping"):
            mock.patch.object(one[0], name, lambda *_: threading.Event()).start()
        self.addCleanup(mock.patch.stopall)

    def test_a_dead_one_is_known_at_once_and_the_next_is_asked(self):
        self.patch(sock, "ALIVE_S", 0.1)
        self.open(2)
        self.dead(sock._free[-1])
        t = time.monotonic()
        self.assertEqual((self.say("one"), self.https), ("to one", []))
        self.assertLess(time.monotonic() - t, 1)
        self.assertEqual((len(sock._free), self.late), (1, [("gpt-6.1-terra", "no sign of life on the connection in 0.1 s: asked on another")]))

    def test_two_dead_ones_and_it_goes_over_https(self):
        self.patch(sock, "ALIVE_S", 0.1)
        self.open(2)
        for one in sock._free:
            self.dead(one)
        self.assertEqual((self.say("one"), len(self.https), sock._free), ("over HTTPS", 1, []))

    def slow(self, one, s):
        """A connection on a slow line: what is sent on it, and a ping's answer, comes s later."""
        def later(what, *args):
            t = threading.Timer(s, what, args)
            t.daemon = True
            t.start()
        send, pong = one[0].send, threading.Event()
        mock.patch.object(one[0], "send", lambda x: later(send, x)).start()
        mock.patch.object(one[0], "ping", lambda: later(pong.set) or pong).start()
        self.addCleanup(mock.patch.stopall)

    def test_a_slow_line_is_not_a_dead_one(self):
        """A full uplink: every ping takes three times ALIVE_S. That is known before the first caption."""
        self.patch(sock, "ALIVE_S", 0.1)
        self.open()
        self.until(lambda: sock._ping >= 0)                              # taken as it was opened
        self.slow(sock._free[0], 0.3)
        sock._ping = 0.3
        self.assertEqual([self.say("one"), self.say("two")], ["to one", "to two"])
        self.assertEqual((self.https, self.late, len({which for which, _ in self.asked})), ([], [], 1))

    def test_a_line_that_turns_slow_costs_one_connection(self):
        self.patch(sock, "ALIVE_S", 0.2)
        self.open(2)
        self.until(lambda: sock._ping >= 0)
        for one in sock._free:
            self.slow(one, 0.35)
        self.assertEqual((self.say("one"), self.https, len(self.late)), ("to one", [], 1))      # the second had longer
        sock._free[0][0].latency = 0.35
        self.assertEqual((self.say("two"), self.https, len(self.late), len(sock._free)), ("to two", [], 1, 1))

    def test_two_dead_ones_take_no_longer_than_one_that_says_nothing(self):
        self.patch(sock, "ALIVE_S", 0.2)
        self.patch(sock, "FIRST_S", 0.3)
        self.open(2)
        for one in sock._free:
            self.dead(one)
        t = time.monotonic()
        self.assertEqual((self.say("one"), len(self.https)), ("over HTTPS", 1))
        self.assertLess(time.monotonic() - t, 0.6)

    def test_one_that_was_just_closed_is_not_the_end_of_it(self):
        self.open(2)
        self.play = lambda ws, said: ws.close() if len(self.asked) == 1 else answer(ws, "to " + said)
        self.assertEqual((self.say("one"), self.https), ("to one", []))

    def test_openai_is_slow_and_the_connection_is_well(self):
        """The ping comes back: it is waited for, and the record says whose fault it was."""
        self.patch(sock, "ALIVE_S", 0.05)
        self.patch(sock, "LATE_S", 0.2)
        self.open()

        def slow(ws, said):
            ws.send(json.dumps({"type": "response.created"}))
            time.sleep(0.3)
            answer(ws, "to " + said)
        self.play = slow
        self.assertEqual((self.say("one"), self.https, len(sock._free)), ("to one", [], 1))
        (model, what), = self.late
        self.assertRegex(what, r"^the first word came after 0\.[3-9] s\. OpenAI had begun after 0\.0 s, and the connection was well \(a ping took \d+ ms\)$")
        self.play = lambda ws, said: (time.sleep(0.3), answer(ws, "to " + said))      # not even that it has begun, but the ping is there
        self.assertEqual((self.say("two"), self.https), ("to two", []))

    def test_each_is_asked_now_and_then_whether_it_is_there(self):
        with mock.patch.object(sock.outbound, "socket", side_effect=OSError("no")) as dial:
            sock._open("k")
        self.assertEqual((dial.call_args.kwargs["ping_interval"], dial.call_args.kwargs["ping_timeout"]), (5, 5))

    def test_turned_off_or_another_model(self):
        self.open()
        self.assertEqual(self.say("one", model="gpt-5.2"), "over HTTPS")
        sock._free.clear()
        with mock.patch.dict(os.environ, {"CT_OPENAI_WS": "0"}), mock.patch.object(sock, "_open") as dial:
            self.assertEqual((self.say("two"), dial.called), ("over HTTPS", False))


if __name__ == "__main__":
    unittest.main()
