"""The request guard (aron/guard.py, V3-DESIGN.md §13): who may ask for what."""
import mimetypes
import os
import re
import sys
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aron import guard                                               # noqa: E402
from support import load_server, need_flask                          # noqa: E402

HERE, THERE = "127.0.0.1", "192.168.1.77"


class Rules(unittest.TestCase):
    def ask(self, g=None, **kw):
        g = g or guard.Guard(own={"booth", "booth.local"}, names=["aron.church.lan"])
        a = dict(method="GET", path="/", peer=HERE, host="localhost:5000", port=5000)
        a.update(kw)
        return g.check(**a)[1]

    def test_host(self):
        for h in ("localhost:5000", "LOCALHOST", "127.0.0.5:5000", "[::1]:5000", "192.168.1.50:5000",
                  "booth:5000", "Booth.Local", "aron.church.lan", "localhost."):
            self.assertIsNone(self.ask(host=h), h)
        for h in ("evil.example", "localhost.evil.example", "booth.evil.example", "", None, "a@localhost",
                  "localhost:5000@evil.example", "localhost/x", "localhost:x", "pi.tail1234.ts.net", "[::1"):
            self.assertEqual(self.ask(host=h), "host", h)

    def test_origin(self):
        post = dict(method="POST", path="/caption", length=2)
        for o in ("http://localhost:5000", "http://127.0.0.1:5000", "http://booth:5000"):
            self.assertIsNone(self.ask(origin=o, **post), o)
        self.assertIsNone(self.ask(origin="http://192.168.1.50:5000", host="192.168.1.50:5000", **post))
        for o in ("https://evil.example", "http://localhost:3000", "http://localhost", "null", "", "file://",
                  "http://192.168.1.77:5000", "http://localhost:5000.evil.example", "chrome-extension://x"):
            self.assertEqual(self.ask(origin=o, **post), "origin", o)
        self.assertIsNone(self.ask(**post))                  # a tool on this computer

    def test_a_websocket_is_held_to_its_origin_too(self):
        self.assertEqual(self.ask(path="/stt-stream", websocket=True, origin="https://evil.example"), "origin")

    def test_requests_another_site_makes_without_an_origin(self):
        self.assertEqual(self.ask(path="/netdiag", fetch_site="cross-site"), "site")
        self.assertEqual(self.ask(path="/record/download", fetch_site="same-site"), "site")
        self.assertIsNone(self.ask(path="/", fetch_site="cross-site"))          # a link to the page
        self.assertIsNone(self.ask(path="/netdiag", fetch_site="same-origin"))
        self.assertEqual(self.ask(method="POST", path="/", fetch_site="cross-site"), "site")

    def test_who_is_local(self):
        g = guard.Guard(own=())
        for p in ("127.0.0.1", "127.0.0.7", "::1", "::ffff:127.0.0.1"):
            self.assertTrue(g.is_local(p), p)
        self.assertTrue(g.is_local("192.168.1.50", "192.168.1.50"))     # this computer, by its own address
        self.assertFalse(g.is_local("192.168.1.77", "192.168.1.50"))
        self.assertFalse(g.is_local("127.0.0.1", forwarded=True))       # through a tunnel
        for p in (None, "", "x"):
            self.assertFalse(g.is_local(p))

    def test_other_computers(self):
        shut, lan = guard.Guard(own=()), guard.Guard(own=(), lan=True)
        host = dict(peer=THERE, host="192.168.1.50:5000")
        self.assertEqual(self.ask(shut, path="/projector", **host), "remote")
        for p in guard.LAN_PATHS:
            self.assertIsNone(self.ask(lan, path=p, **host), p)
        self.assertEqual(self.ask(lan, path="/", **host), "remote")
        self.assertEqual(self.ask(lan, path="/caption-feed", method="POST", **host), "remote")
        self.assertEqual(self.ask(lan, path="/projector", websocket=True, **host), "remote")
        self.assertEqual(self.ask(lan, path="/stt-stream", websocket=True, **host), "remote")
        self.assertIsNone(self.ask(lan, path="/ws", websocket=True, **host))
        self.assertEqual(self.ask(shut, path="/ws", websocket=True, **host), "remote")
        self.assertEqual(self.ask(lan, path="/ws", websocket=True, origin="https://evil.example", **host), "origin")

    def test_rate(self):
        now = [0.0]
        g = guard.Guard(own=(), lan=True, clock=lambda: now[0])
        a = dict(path="/caption-feed", peer=THERE, host="192.168.1.50:5000")
        got = [self.ask(g, **a) for _ in range(100)]
        self.assertEqual(got.count(None), 60)
        self.assertIsNone(self.ask(g, **dict(a, peer="192.168.1.78")))   # others are not slowed
        self.assertIsNone(self.ask(g, path="/caption-feed"))             # nor this computer
        now[0] = 1.0
        self.assertEqual([self.ask(g, **a) for _ in range(40)].count(None), 30)
        for i in range(200):
            self.ask(g, **dict(a, peer=f"10.0.0.{i}"))
        self.assertLessEqual(len(g._buckets), guard.LAN_CLIENTS)

    def test_a_projector_is_never_rate_limited(self):
        now = [0.0]
        g = guard.Guard(own=(), lan=True, clock=lambda: now[0])
        for _ in range(2000):                                            # four a second
            now[0] += 0.25
            self.assertIsNone(self.ask(g, path="/caption-feed", peer=THERE, host="192.168.1.50:5000"))

    def test_size(self):
        post = dict(method="POST")
        self.assertEqual(self.ask(path="/caption", length=20_000_000, **post), "size")
        self.assertEqual(self.ask(path="/speak", chunked=True, **post), "length")
        self.assertIsNone(self.ask(path="/voice-clone", length=20_000_000, **post))
        self.assertIsNone(self.ask(path="/speak", length=100_000, **post))

    def test_refusals_are_counted(self):
        g = guard.Guard(own=())
        self.ask(g, host="evil.example")
        self.assertEqual(g.refused, {"host": 1})


@need_flask
class Served(unittest.TestCase):
    def routes(self, srv):
        for rule in srv.app.url_map.iter_rules():
            path = rule.rule
            for a in rule.arguments:
                path = path.replace("<path:%s>" % a, "x").replace("<%s>" % a, "x")
            for m in rule.methods - {"OPTIONS"}:
                yield m, path

    def walk(self, **env):
        srv = load_server(**env)
        c = srv.app.test_client()
        ok = set()
        for m, path in self.routes(srv):
            r = c.open(path, method=m, base_url="http://192.168.1.50:5000",
                       environ_overrides={"REMOTE_ADDR": THERE})
            self.assertIn(r.status_code, (200, 403, 404), (m, path))      # 404: /wallpaper with none set
            if r.status_code != 403:
                ok.add((m, path))
        return ok

    def test_nothing_is_open_to_another_computer(self):
        self.assertEqual(self.walk(), set())

    def test_with_ct_lan_only_the_projector_is(self):
        self.assertEqual(self.walk(CT_LAN=1), {(m, p) for m in ("GET", "HEAD") for p in guard.LAN_PATHS if "/static/" not in p})

    def test_another_computer_gets_the_projector_and_its_scripts(self):
        c = load_server(CT_LAN=1).app.test_client()
        far = dict(base_url="http://192.168.1.50:5000", environ_overrides={"REMOTE_ADDR": THERE})
        page = c.get("/projector", **far).get_data(as_text=True)
        for src in re.findall(r'<script[^>]*src="([^"]+)"', page) + ["/static/shared/channel.js"]:   # and what it imports
            r = c.get(src, **far)
            self.assertEqual((r.status_code, r.mimetype), (200, "text/javascript"), src)
            r.close()
        self.assertEqual(c.get("/static/operator/main.js", **far).status_code, 403)

    def test_scripts_are_javascript_whatever_the_registry_says(self):
        """Windows may map .js to text/plain, and a browser refuses a module served so."""
        mimetypes.add_type("text/plain", ".js")
        c = load_server().app.test_client()
        for path in ("/static/operator/main.js", "/static/operator/pcm-tap.js", "/static/projector/main.js",
                     "/static/shared/channel.js"):
            r = c.get(path)
            self.assertEqual((r.status_code, r.mimetype), (200, "text/javascript"), path)
            r.close()

    def test_another_computer_learns_only_the_projectors_settings(self):
        c = load_server(CT_LAN=1).app.test_client()
        got = c.get("/caps", base_url="http://192.168.1.50:5000", environ_overrides={"REMOTE_ADDR": THERE})
        self.assertTrue(all(k.startswith("projector_") for k in got.get_json()))
        self.assertIn("languages", c.get("/caps").get_json())

    def test_no_route_takes_a_foreign_origin(self):
        srv = load_server()
        c = srv.app.test_client()
        for m, path in self.routes(srv):
            r = c.open(path, method=m, headers={"Origin": "https://evil.example"})
            self.assertEqual(r.status_code, 403, (m, path))
            self.assertNotIn("Access-Control-Allow-Origin", r.headers)

    def test_a_refused_caption_never_reaches_the_wall(self):
        c = load_server().app.test_client()
        c.post("/caption", data='{"id":"x","text":"hi","done":true}', headers={"Origin": "https://evil.example"})
        self.assertEqual(c.get("/caption-feed").get_json()["segs"], [])

    def test_another_site_cannot_start_the_service(self):
        c = load_server().app.test_client()
        r = c.get("/?autostart=1", headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual((r.status_code, r.headers["Location"]), (302, "/"))
        self.assertEqual(c.get("/?autostart=1", headers={"Sec-Fetch-Site": "none"}).status_code, 200)

    def test_page_headers(self):
        c = load_server().app.test_client()
        r = c.get("/")
        self.assertIn("frame-ancestors 'none'", r.headers["Content-Security-Policy"])
        self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
        self.assertNotIn("Content-Security-Policy", c.get("/caps").headers)

    def test_the_pages_run_only_this_servers_script_files(self):
        """R12: no inline script, no script from a blob, on the operator page or the
        projector, and none is needed: neither page has a script of its own in it."""
        c = load_server().app.test_client()
        for path in ("/", "/projector"):
            r = c.get(path)
            script = next(x for x in r.headers["Content-Security-Policy"].split("; ") if x.startswith("script-src"))
            self.assertEqual(script, "script-src 'self' 'wasm-unsafe-eval'", path)
            html = r.get_data(as_text=True)
            self.assertNotRegex(html, r"<script(?![^>]*\bsrc=)[^>]*>\s*\S", path)     # a script with no src
            self.assertNotRegex(html, r"\son[a-z]+=", path)                           # onclick= and the like
            r.close()

    def test_the_wall_forgets_made_up_projectors(self):
        srv = load_server()
        c = srv.app.test_client()
        for i in range(300):
            c.get(f"/caption-feed?pid={i}")
        self.assertLessEqual(len(srv._PROJ_SEEN), 200)

    def test_a_real_server_and_its_socket(self):
        import requests
        from websockets.exceptions import InvalidStatus
        from websockets.sync.client import connect
        from werkzeug.serving import make_server
        srv = load_server()
        h = make_server("127.0.0.1", 0, srv.app, threaded=True)
        threading.Thread(target=h.serve_forever, daemon=True).start()
        self.addCleanup(h.shutdown)
        url = f"http://127.0.0.1:{h.server_port}"
        own = f"http://localhost:{h.server_port}"
        self.assertEqual(requests.get(url + "/caps", timeout=5).status_code, 200)
        self.assertEqual(requests.get(url + "/caps", headers={"Host": "evil.example"}, timeout=5).status_code, 403)
        self.assertEqual(requests.get(url + "/caps", headers={"X-Forwarded-For": "1.2.3.4"}, timeout=5).status_code, 403)
        self.assertEqual(requests.post(url + "/caption", json={"id": "a", "text": "b"}, headers={"Origin": own},
                                       timeout=5).status_code, 200)
        self.assertEqual(requests.post(url + "/caption", data=iter([b"{}"]), timeout=5).status_code, 411)
        ws = url.replace("http", "ws") + "/stt-stream"
        with self.assertRaises(InvalidStatus) as e:
            connect(ws, origin="https://evil.example")
        self.assertEqual(e.exception.response.status_code, 403)
        with connect(ws, origin=own) as w:
            self.assertIn("not configured", w.recv(timeout=5))


if __name__ == "__main__":
    unittest.main()
