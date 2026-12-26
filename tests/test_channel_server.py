"""/ws on the real server: what the page is pushed instead of polling."""
import json
import os
import socket
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from support import load_server, need_flask                          # noqa: E402


@need_flask
class Pushed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from werkzeug.serving import make_server
        cls.srv = load_server()
        cls.httpd = make_server("127.0.0.1", 0, cls.srv.app, threaded=True)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.url = f"ws://127.0.0.1:{cls.httpd.server_port}/ws"
        cls.http = cls.srv.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def page(self, name, since=None, topics=("status", "attendant"), **kw):
        from websockets.sync.client import connect
        ws = connect(self.url, **kw)
        self.addCleanup(ws.close)
        ws.send(json.dumps({"type": "hello", "protocol": 1, "client": name, "topics": list(topics), "since": since}))
        return ws

    def until(self, ws, type_, timeout=6):
        end = time.time() + timeout
        while time.time() < end:
            m = json.loads(ws.recv(timeout=timeout))
            if m["type"] == type_:
                return m
        self.fail(type_)

    def test_the_values_the_server_reads(self):
        snap = self.until(self.page("a", topics=["status"]), "snapshot")["data"]
        while not {"outputs", "record", "cost"} <= set(snap):
            time.sleep(0.2)
            snap = self.until(self.page("a2", topics=["status"]), "snapshot")["data"]
        usage = self.http.get("/usage").get_json()
        self.assertEqual(snap["cost"], {k: usage[k] for k in ("session", "cost", "used")})
        self.assertEqual(snap["record"], self.srv.RECORDING.status())
        self.assertEqual(set(snap["outputs"]), set(self.srv.parts.channel._pipe_status()))

    def test_a_change_is_pushed(self):
        ws = self.page("b")
        self.until(ws, "welcome")
        self.http.post("/record", json={"action": "off"})
        while self.until(ws, "status.record")["data"]["enabled"]:
            pass
        self.http.get("/caption-feed?pid=zz")
        self.assertGreaterEqual(self.until(ws, "status.outputs")["data"]["projectors"], 1)

    def test_the_attendants_events(self):
        ws = self.page("c")
        self.until(ws, "welcome")
        ev = {"seq": 1, "type": "state", "state": "armed", "ref": "John 1:1", "level": "weak", "why": "citation"}
        self.srv.parts.attendant._verse_emit(ev)
        self.assertEqual(self.until(ws, "attendant.event")["data"], ev)

    def test_a_resume(self):
        ws = self.page("d")
        w = self.until(ws, "welcome")
        ws.close()
        self.srv.parts.attendant._verse_emit({"seq": 2, "type": "state", "state": "idle", "ref": "x", "level": "weak"})
        again = self.page("d", since={"epoch": w["epoch"], "seq": w["seq"]})
        self.assertEqual(self.until(again, "attendant.event")["data"]["seq"], 2)

    def test_each_event_goes_at_once(self):
        """Not held back until the page has acknowledged the one before it (Nagle's algorithm)."""
        got, said = threading.Event(), threading.Event()
        at_once = []

        def run(c):
            at_once.append(c.send.__self__.sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY))
            got.set()
            said.wait(5)                               # returning closes the socket, which the page still writes to
        with mock.patch.object(self.srv.aron_engine.Connection, "run", run):
            self.page("n", close_timeout=0.2)
            said.set()
            self.assertTrue(got.wait(5))
        self.assertTrue(at_once[0])

    def test_foreign_pages_are_refused(self):
        from websockets.exceptions import InvalidStatus
        with self.assertRaises(InvalidStatus):
            self.page("e", origin="https://evil.example")

    def test_a_client_that_vanishes_is_forgotten(self):
        ws = self.page("f")
        self.until(ws, "welcome")
        ws.close()
        end = time.time() + 5
        while time.time() < end and any(c.name == "f" for c in self.srv.ENGINE.hub.clients):
            time.sleep(0.05)
        self.assertFalse(any(c.name == "f" for c in self.srv.ENGINE.hub.clients))

    def test_the_script_is_served_as_script(self):
        r = self.http.get("/static/shared/channel.js")
        self.assertEqual((r.status_code, r.mimetype), (200, "text/javascript"))
        self.assertEqual(self.http.get("/static/../server.py").status_code, 404)


if __name__ == "__main__":
    unittest.main()
