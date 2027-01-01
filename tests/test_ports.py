"""A port for each projector window (aron/ports.py), and what the app answers there (app/server.py)."""
import json
import socket
import time
import unittest
import urllib.request
from unittest import mock

from aron import ports
from support import load_server, need_flask


def two_free():
    """A port with a free one after it."""
    for _ in range(50):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            n = s.getsockname()[1]
        if n < 65000 and ports.free(n) and ports.free(n + 1) and ports.free(n + 2):
            return n
    raise unittest.SkipTest("no free ports")


class Table(unittest.TestCase):
    """Its thread is not used here: once() is what it does with the newest table."""

    def setUp(self):
        self.did, self.said, self.taken = [], [], set()

        class Listener:
            def __init__(this, port):
                self.did.append(("open", port))
                this.port = port

            def close(this):
                self.did.append(("close", this.port))
        self.p = ports.Ports(5000, Listener, lambda port, why: self.said.append((port, why)), lambda port: port not in self.taken)

    def test_a_window_has_a_port_while_it_is_in_the_table(self):
        self.p.once({5001, 5002})
        self.p.once({5002})
        self.p.once({5002})
        self.assertEqual((self.did, sorted(self.p.open), self.said), ([("open", 5001), ("open", 5002), ("close", 5001)], [5002], []))

    def test_one_that_is_taken_is_said_once_it_is_and_once_it_is_not(self):
        self.taken = {5001}
        self.p.once({5001, 5002})
        self.assertEqual((sorted(self.p.open), self.said), ([5002], [(5001, "another program is using it")]))
        self.p.once({5002})                              # the window is gone, and its trouble with it
        self.assertEqual(self.said[1:], [(5001, None)])
        self.taken = set()
        self.p.once({5001, 5002})
        self.assertEqual((sorted(self.p.open), self.said[2:]), ([5001, 5002], []))

    def test_one_that_is_taken_opens_by_itself_once_it_is_free(self):
        self.taken = {5001}
        with mock.patch.object(ports, "AGAIN_S", .02):
            self.p.want([1])
            end = time.time() + 5
            while time.time() < end and not self.said:
                time.sleep(.01)
            time.sleep(.2)                               # tried again and again, and said once
            self.assertEqual((self.did, self.said), ([], [(5001, "another program is using it")]))
            self.taken = set()                           # the program is closed: nobody touches the table
            while time.time() < end and len(self.said) < 2:
                time.sleep(.01)
        self.assertEqual((self.did, self.said[1:]), ([("open", 5001)], [(5001, None)]))

    def test_the_first_window_is_at_arons_own_port(self):
        self.p.want([0, 2])
        end = time.time() + 5
        while time.time() < end and not self.p.open:
            time.sleep(.01)
        self.assertEqual(self.did, [("open", 5002)])


@need_flask
class Served(unittest.TestCase):
    def setUp(self):
        self.port = two_free()
        self.s = load_server(CT_PORT=self.port)
        self.s.SETTINGS.values = {**self.s.SETTINGS.values, "projectors": {"0": ["en"], "1": ["es"]}}

    def get(self, port, path, **headers):
        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=headers), timeout=5) as r:
            return r.read(), r.headers

    def test_the_same_app_at_the_next_port_is_the_next_projector(self):
        made = self.s._projector_ports("127.0.0.1")
        try:
            end = time.time() + 10
            while time.time() < end and not made.open:   # not ports.free(): it holds the port as it looks
                time.sleep(.02)
            page, headers = self.get(self.port + 1, "/")
            self.assertIn(b"static/projector/main.js", page)
            self.assertEqual(headers["X-Frame-Options"], "SAMEORIGIN")           # as /projector: software may frame it
            self.assertEqual(json.loads(self.get(self.port + 1, "/caps")[0])["projector_screen"], "1")
            self.get(self.port + 1, "/caption-feed?since=-1&pid=a")
            self.get(self.port + 1, "/caption-feed?since=-1&pid=b")
            self.get(self.port + 1, "/caption-feed?since=-1&pid=c&lang=hu")
            self.assertEqual(self.s.parts.channel._pipe_status()["screens"], {"1": 2, "hu": 1})
        finally:
            made.want([])
            end = time.time() + 5
            while time.time() < end and not ports.free(self.port + 1):
                time.sleep(.02)
        self.assertTrue(ports.free(self.port + 1))

    def test_a_port_another_program_has_is_the_projectors_once_that_is_closed(self):
        light = lambda: [i["text"] for i in self.s.parts.channel.HEALTH.value()["issues"] if i["key"].startswith("projector.")]       # noqa: E731
        made = None
        with socket.socket() as other, mock.patch.object(ports, "AGAIN_S", .05):
            other.bind(("127.0.0.1", self.port + 1))
            other.listen()
            try:
                made, end = self.s._projector_ports("127.0.0.1"), time.time() + 10
                while time.time() < end and not light():
                    time.sleep(.02)
                self.assertEqual(light(), [f"The projector at {self.port + 1} cannot open: another program is using it"])
                other.close()
                while time.time() < end and (light() or not made.open):
                    time.sleep(.02)
                self.assertEqual(light(), [])
                self.assertIn(b"static/projector/main.js", self.get(self.port + 1, "/")[0])
            finally:
                if made:
                    made.want([])

    def test_arons_own_port_is_the_operators_here_and_the_projector_for_others(self):
        c = self.s.app.test_client()
        here = dict(base_url=f"http://localhost:{self.port}")
        self.assertIn(b"static/operator/main.js", c.get("/", **here).data)
        self.assertEqual(c.get("/caps", **here).get_json()["projector_screen"], "0")
        self.assertEqual(c.get("/", base_url=f"http://192.168.1.50:{self.port}", environ_overrides={"REMOTE_ADDR": "192.168.1.20"}).status_code, 403)
        lan = load_server(CT_PORT=self.port, CT_LAN="1").app.test_client()
        far = lan.get("/", base_url=f"http://192.168.1.50:{self.port}", environ_overrides={"REMOTE_ADDR": "192.168.1.20"})
        self.assertIn(b"static/projector/main.js", far.data)
        self.assertNotIn(b"static/operator", far.data)

    def test_a_page_says_which_captions_it_shows(self):
        for path, port, shows in (("/ws", 0, ["0"]), ("/ws", 1, ["1"]), ("/ws?lang=es", 1, ["es"]), ("/ws?lang=<x>", 0, ["0"]), ("/ws", 40, ["0"])):
            with self.s.app.test_request_context(path, base_url=f"http://localhost:{self.port + port}"):
                self.assertEqual(self.s._shows(), shows, (path, port))


if __name__ == "__main__":
    unittest.main()
