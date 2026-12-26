"""Other Arons (aron/instances.py): another operator page, another server on this computer, and
another on the network (CT_LAN). Each is on the light; two listening at once is an error."""
import json
import os
import socket
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aron import engine as eng, health, hub, instances, transcript            # noqa: E402
from aron.clock import FakeClock                                             # noqa: E402
from support import load_server, need_flask                                  # noqa: E402
import test_transcript as T                                                  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.e = eng.Engine(self.clock, lambda s: hub.Hub(self.clock, s), log=lambda *a, **k: None)
        self.told, self.parts = [], []
        self.h = health.Health(self.e, self.told.append)
        self.me = instances.me(5000, "3.0.1", host="MEDIA-PC")
        self.i = instances.Instances(self.e, self.h, self.me, tell=self.parts.append)

    def drain(self):
        while self.e.step():
            pass

    def page(self, name, view=False, topics=("status", "mic", "voice", "transcript")):
        c = hub.Client("operator")
        self.e.post("hello", client=c, hello={"protocol": 1, "client": name, "topics": list(topics), "since": None,
                                               "view": view})
        self.drain()
        return c

    def seen(self, *others, listening=False):
        self.e.post("instances", others=list(others), listening=listening)
        self.drain()


class Pages(Base):
    def test_a_second_operator_page_is_on_the_light_until_it_closes(self):
        a = self.page("A")
        self.assertIsNone(self.h.get("pages"))
        b = self.page("B")
        self.assertEqual(self.h.get("pages")["level"], "warn")
        self.assertEqual(self.parts[-1]["pages"], 2)
        self.e.post("bye", client=b)
        self.drain()
        self.assertIsNone(self.h.get("pages"))
        self.e.post("bye", client=a)
        self.drain()
        self.assertEqual(self.parts[-1]["pages"], 0)

    def test_a_projector_is_not_a_page(self):
        self.page("A")
        self.page("P", view=True)
        self.assertIsNone(self.h.get("pages"))

    def test_a_tool_on_the_channel_is_not_a_page(self):
        self.page("A")
        self.page("bench-notes", topics=["transcript"])          # the bench's listener, coming and going
        self.page("exe-check", topics=["status"])
        self.assertIsNone(self.h.get("pages"))

    def test_a_page_whose_socket_came_back_is_one_page(self):
        self.page("A")
        self.page("A")                                           # the old socket not yet seen to be dead
        self.assertIsNone(self.h.get("pages"))
        self.assertEqual(self.parts[-1]["pages"], 1)


class Servers(Base):
    OTHER = {"app": "aron", "id": "b1", "port": 5001, "host": "MEDIA-PC", "version": "3.0.0", "here": True}
    LAN = {"app": "aron", "id": "c2", "port": 5000, "host": "JOHN-LAPTOP", "ip": "192.168.1.20", "version": "3.0.1"}

    def test_another_on_this_computer(self):
        self.seen(dict(self.OTHER, listening=False))
        i = self.h.get("instances")
        self.assertEqual((i["level"], i["text"]), ("warn", "Another Aron is running on this computer (port 5001)"))
        self.assertEqual(self.parts[-1]["others"], [{"where": "on this computer (port 5001)", "listening": False,
                                                     "version": "3.0.0"}])

    def test_two_listening_is_an_error_and_one_listening_a_warning(self):
        self.seen(dict(self.LAN, listening=True), listening=True)
        i = self.h.get("instances")
        self.assertEqual(i["level"], "error")
        self.assertIn("Two Arons are listening", i["text"])
        self.assertIn("on JOHN-LAPTOP (192.168.1.20)", i["text"])
        self.seen(dict(self.LAN, listening=True), listening=False)
        self.assertEqual(self.h.get("instances")["text"], "Another Aron is listening on JOHN-LAPTOP (192.168.1.20)")
        self.seen()
        self.assertIsNone(self.h.get("instances"))


class TheRegistry(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.now = 1_800_000_000.0

    def reg(self, port):
        return instances.Registry(self.dir.name, instances.me(port, "3"), now=lambda: self.now)

    def test_servers_on_this_computer_see_each_other_until_one_stops(self):
        a, b = self.reg(5000), self.reg(5001)
        a.write()
        b.write()
        self.assertEqual([d["port"] for d in a.others()], [5001])
        self.assertEqual([d["port"] for d in b.others()], [5000])
        b.remove()
        self.assertEqual(a.others(), [])

    def test_one_that_crashed_goes_quiet_then_its_file_goes(self):
        a, b = self.reg(5000), self.reg(5001)
        b.write()                                        # and then nothing: it crashed
        self.now += instances.STALE_S + 1
        self.assertEqual(a.others(), [])
        self.assertTrue(os.path.exists(b.path))
        self.now += instances.FORGET_S
        a.others()
        self.assertFalse(os.path.exists(b.path))

    def test_the_one_this_replaces_is_not_another(self):
        """Its window was closed, which ends a program on Windows without a word, and Áron started again:
        on the same port, seconds later. Until 2026-12-24 its file was another Áron for 20 s."""
        old = self.reg(5000)
        old.write()
        self.now += 4
        new = self.reg(5000)
        new.me["started"] = int(self.now * 1000)
        self.assertEqual(new.others(), [])
        self.now += instances.LOOK_S
        old.write()                                      # it runs after all
        self.assertEqual([d["port"] for d in new.others()], [5000])

    def test_anything_else_in_the_folder_is_left_alone(self):
        a = self.reg(5000)
        open(os.path.join(self.dir.name, "x.json"), "w").write("{not json")
        open(os.path.join(self.dir.name, "y.json"), "w").write(json.dumps({"app": "other", "seen": self.now * 1000}))
        self.assertEqual(a.others(), [])


class TheBeacon(unittest.TestCase):
    def setUp(self):
        self.t = 100.0
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", 0))
        self.port = s.getsockname()[1]
        s.close()
        self.b = instances.Beacon(instances.me(5000, "3"), self.port, now=lambda: self.t, to="127.0.0.1")
        self.addCleanup(self.b.sock.close)

    def test_another_is_heard_and_forgotten_when_quiet(self):
        other = instances.me(5000, "3", host="JOHN-LAPTOP")
        out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        out.sendto(json.dumps(other).encode(), ("127.0.0.1", self.port))
        out.close()
        raw, (ip, _) = self.b.sock.recvfrom(2048)
        self.b.heard(raw, ip)
        self.assertEqual([(d["host"], d["ip"]) for d in self.b.others()], [("JOHN-LAPTOP", "127.0.0.1")])
        self.t += instances.STALE_S + 1
        self.assertEqual(self.b.others(), [])

    def test_its_own_and_strangers_are_not_heard(self):
        self.b.heard(json.dumps(self.b.me).encode(), "127.0.0.1")
        self.b.heard(b"\xff\xfe", "127.0.0.1")
        self.b.heard(json.dumps({"app": "x", "id": "1", "port": 1, "host": "h"}).encode(), "127.0.0.1")
        self.assertEqual(self.b.others(), [])


class TakenOver(T.Base):
    """The newest page's stream wins; the page it took over from is told, and stands down."""

    def test_another_page_takes_the_stream(self):
        a, b = T.Src(), T.Src()
        self.open(src=a, client="A")
        self.open(src=b, client="B")
        self.assertEqual((a.did[-1], getattr(a, "taken_by", None)), (("end",), "B"))
        self.assertEqual(self.t.state()["client"], "B")

    def test_the_same_page_coming_back_is_not_a_take_over(self):
        a, a2 = T.Src(), T.Src()
        self.open(src=a, client="A")
        self.open(src=a2, client="A")
        self.assertIsNone(getattr(a, "taken_by", None))


@need_flask
class TheLaunchersQuestion(unittest.TestCase):
    def test_instance_says_it_is_aron(self):
        s = load_server()
        d = s.app.test_client().get("/instance").get_json()
        self.assertEqual((d["app"], d["listening"]), ("aron", False))


class TheLauncher(unittest.TestCase):
    """A second launch opens the Aron already running instead of starting another on the next port."""

    def serve(self, answers):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                body = answers.get(self.path)
                self.send_response(200 if body is not None else 404)
                self.end_headers()
                if body is not None:
                    self.wfile.write(json.dumps(body).encode())

            def log_message(self, *a):
                pass
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        import threading
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def launcher(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("launcher_t", os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), "launcher.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_unused_ports_do_not_cost_a_connection_timeout(self):
        launcher = self.launcher()
        with mock.patch.object(launcher, "port_free", return_value=True), mock.patch.object(socket, "create_connection") as dial:
            self.assertIsNone(launcher.running_aron())
            dial.assert_not_called()

    def test_it_finds_aron_and_what_it_is_doing(self):
        port = self.serve({"/instance": {"app": "aron", "version": "3.0.1", "listening": True}})
        self.assertEqual(self.launcher().running_aron(port, port + 1), {"port": port, "version": "3.0.1", "listening": True})

    def test_an_older_aron_answers_caps(self):
        port = self.serve({"/caps": {"tts_providers": [], "version": "3.0.0"}})
        self.assertEqual(self.launcher().running_aron(port, port + 1)["port"], port)

    @unittest.skipUnless(sys.platform.startswith("linux"), "the wait after a close is Linux's")
    def test_a_port_just_closed_is_free_again_and_one_in_use_is_not(self):
        L = self.launcher()
        srv = socket.socket()
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        self.assertFalse(L.port_free(port))                  # listening: in use
        cli = socket.create_connection(("127.0.0.1", port))
        conn, _ = srv.accept()
        conn.close()                                         # the server's side closes first, so its port waits
        srv.close()
        self.addCleanup(cli.close)
        self.assertTrue(L.port_free(port))                   # Áron started again at once keeps its port

    def test_something_else_on_the_port_is_not_aron(self):
        port = self.serve({"/caps": {"hello": 1}})
        self.assertIsNone(self.launcher().running_aron(port, port + 1))

    def test_a_port_that_is_not_http_does_not_stop_the_launch(self):
        import threading
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(4)
        self.addCleanup(srv.close)

        def garbage():
            for _ in range(2):
                try:
                    c, _ = srv.accept()
                except OSError:
                    return
                c.recv(1024)
                c.sendall(b"\x00\x01 not http at all\r\n\r\n")
                c.close()
        threading.Thread(target=garbage, daemon=True).start()
        port = srv.getsockname()[1]
        self.assertIsNone(self.launcher().running_aron(port, port + 1))


if __name__ == "__main__":
    unittest.main()
