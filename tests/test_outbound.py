"""No call follows a redirect (V3-DESIGN.md §13, R10): every client Áron calls out with is made in
scripts/outbound.py, a host's redirect is a failed call, and the host it points to hears nothing:
not the key, not the words."""
import json
import os
import re
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "scripts"), os.path.dirname(os.path.abspath(__file__))]
import outbound                                                   # noqa: E402
from support import HAVE_FLASK, load_server                       # noqa: E402

KEY = "sk-not-a-real-key"
REDIRECTS = (301, 302, 303, 307, 308)


class Host:
    """A host that answers every request with `status`, pointing elsewhere with `location`, and
    keeps what it was asked: (method, path, headers, body)."""

    def __init__(self, status=200, location=None, body=b""):
        self.status, self.location, self.got = status, location, []
        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def answer(self):
                n = int(self.headers.get("Content-Length") or 0)
                outer.got.append((self.command, self.path, dict(self.headers), self.rfile.read(n)))
                self.send_response(outer.status)
                if outer.location:
                    self.send_header("Location", outer.location)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = do_PUT = do_DELETE = answer

            def log_message(self, *a):
                pass
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class Case(unittest.TestCase):
    def host(self, *a, **k):
        h = Host(*a, **k)
        self.addCleanup(h.close)
        return h

    def redirecting(self, status=307, scheme="http"):
        """(the host that redirects, the one it points to)."""
        other = self.host()
        return self.host(status, f"{scheme}{other.url[4:]}/next"), other


class Clients(Case):
    def test_a_session_refuses_every_redirect(self):
        for status in REDIRECTS:
            host, other = self.redirecting(status)
            for follow in (True, False):
                with self.assertRaises(outbound.Redirected) as e:
                    outbound.session().post(host.url + "/x", json={"text": "words"}, headers={"xi-api-key": KEY},
                                            timeout=5, allow_redirects=follow)
                self.assertEqual((e.exception.status, e.exception.host), (status, other.url[7:]))
            self.assertEqual(len(host.got), 2)
            self.assertEqual(other.got, [], status)

    def test_a_refused_redirect_is_a_failed_connection(self):
        """Caught where a call's failure already is."""
        self.assertTrue(issubclass(outbound.Redirected, requests.RequestException))
        self.assertTrue(issubclass(outbound.Redirected, OSError))
        self.assertIn("redirects to example.org", str(outbound.Redirected(302, "https://example.org/a?key=1")))
        self.assertNotIn("key=1", str(outbound.Redirected(302, "https://example.org/a?key=1")))

    def test_a_session_answers_as_before(self):
        host = self.host(200, body=b'{"ok": true}')
        self.assertEqual(outbound.session().get(host.url, timeout=5).json(), {"ok": True})
        self.assertEqual(outbound.session().get(self.host(404).url, timeout=5).status_code, 404)

    def test_a_socket_refuses_a_redirect(self):
        host, other = self.redirecting(307, scheme="ws")
        with self.assertRaises(outbound.Redirected) as e:
            outbound.socket("ws" + host.url[4:], additional_headers={"xi-api-key": KEY}, open_timeout=5)
        self.assertEqual(e.exception.status, 307)
        self.assertEqual(len(host.got), 1)
        self.assertEqual(host.got[0][2].get("xi-api-key"), KEY)
        self.assertEqual(other.got, [])

    def test_a_socket_connects_as_before(self):
        from websockets.sync.server import serve
        echo = serve(lambda ws: ws.send(ws.recv()), "127.0.0.1", 0)
        threading.Thread(target=echo.serve_forever, daemon=True).start()
        self.addCleanup(echo.shutdown)
        with outbound.socket(f"ws://127.0.0.1:{echo.socket.getsockname()[1]}", open_timeout=5) as ws:
            ws.send("hello")
            self.assertEqual(ws.recv(timeout=5), "hello")

    def test_the_claude_client_refuses_a_redirect(self):
        import anthropic
        host, other = self.redirecting(307)
        client = outbound.claude(api_key=KEY, base_url=host.url, max_retries=0)
        with self.assertRaises(anthropic.APIStatusError):
            client.messages.create(model="m", max_tokens=1, messages=[{"role": "user", "content": "words"}])
        self.assertEqual(host.got[0][2].get("X-Api-Key") or host.got[0][2].get("x-api-key"), KEY)
        self.assertEqual(other.got, [])


class Everywhere(unittest.TestCase):
    """Nothing else makes a client: it would follow redirects by its library's default."""
    MAKERS = re.compile(r"requests\.(Session|get|post|put|patch|delete|head|request)\(|httpx\.(Client|AsyncClient|get|post|stream|request)\("
                        r"|anthropic\.(Anthropic|AsyncAnthropic)\(|websockets\.[\w.]*import[^\n]*\bconnect\b|websockets\.(sync\.client\.)?connect\("
                        r"|urlopen\(|http\.client|aiohttp|urllib3\.")

    def test_every_client_is_outbounds(self):
        found = []
        for top in ("app", "aron", "scripts"):
            for folder, _, files in os.walk(os.path.join(ROOT, top)):
                for name in files:
                    path = os.path.join(folder, name)
                    if not name.endswith(".py") or path == outbound.__file__:
                        continue
                    with open(path, encoding="utf-8") as f:
                        for n, line in enumerate(f, 1):
                            if self.MAKERS.search(line.split("#")[0]):
                                found.append(f"{os.path.relpath(path, ROOT)}:{n}: {line.strip()}")
        self.assertEqual(found, [])


class Net:
    """Every HTTP request answered with a redirect to elsewhere.invalid: where each went, and
    with which headers."""

    def __init__(self):
        self.asked = []

    def send(self, adapter, request, **kw):
        self.asked.append((request.url.split("/")[2], dict(request.headers)))
        r = requests.Response()
        r.status_code, r.reason, r.url, r.request = 307, "Temporary Redirect", request.url, request
        r.headers["Location"] = "https://elsewhere.invalid/next"
        r._content, r._content_consumed, r.raw = b"", True, None
        return r


class Providers(Case):
    """Each call that carries a key, every answer a redirect: none reaches the host it points to."""

    def setUp(self):
        from aron.outputs import youtube
        self.net = Net()
        for p in (mock.patch.object(requests.adapters.HTTPAdapter, "send", autospec=True, side_effect=self.net.send),
                  mock.patch.object(youtube, "CT_YOUTUBE_CAPTION_URL", "http://upload.example/cc?cid=x"),
                  mock.patch.dict(os.environ, {k: KEY for k in ("ELEVENLABS_API_KEY", "SONIOX_API_KEY", "OPENAI_API_KEY",
                                                                "XAI_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY")})):
            p.start()
            self.addCleanup(p.stop)

    def calls(self):
        import model_pins
        import router_gate
        import synthesize
        import translate_gemini
        import translate_openai
        import translate_xai
        import verse_detect
        import voice_director
        from aron import usage, voices
        from aron.outputs import web, youtube
        return {
            "the voice, ElevenLabs": lambda: list(synthesize.synthesize_stream("Hello.", provider="elevenlabs", el_voice="v")),
            "the voice, Soniox": lambda: list(synthesize.synthesize_stream("Hello.", provider="soniox", sx_voice="v", language="en")),
            "the translator, OpenAI": lambda: translate_openai.translate("Bună ziua.", target_lang="en"),
            "the translator, xAI": lambda: translate_xai.translate("Bună ziua.", target_lang="en"),
            "the translator, Gemini": lambda: translate_gemini.translate("Bună ziua.", target_lang="en"),
            "the Router": lambda: router_gate.decide("Bună ziua.", "Good day.", [], timeout=3),
            "the quotation judge": lambda: router_gate.quote_check([{"src": "Și a zis", "tgt": "And he said"}] * 2, 0, timeout=3),
            "the Attendant": lambda: verse_detect.gate_luna("", "Ioan 3:16"),
            "the voice director": lambda: voice_director._luna("s", "u", {}, "{}"),
            "the model pins": lambda: model_pins.check_pins(),
            "the voice menu, ElevenLabs": voices._elevenlabs_voices,
            "the voice menu, Soniox": voices._soniox_voices,
            "deleting a captured voice": lambda: voices._soniox_delete_voice("v"),
            "the credit meter": usage._el_subscription,
            "the website": lambda: web._relay_post("https://host.example/publish.php", {"id": "s1"}, "publish", 3),
            "YouTube": lambda: youtube._yt_post(0, "x"),
        }

    def test_no_call_follows_a_redirect(self):
        for name, call in self.calls().items():
            del self.net.asked[:]
            try:
                call()
            except Exception:                              # noqa: BLE001 -- each fails in its own way
                pass
            self.assertTrue(self.net.asked, name)
            self.assertEqual([h for h, _ in self.net.asked if h == "elsewhere.invalid"], [], name)


@unittest.skipUnless(HAVE_FLASK, "needs flask")
class Sockets(Case):
    def test_soniox_hears_nothing_from_a_redirect(self):
        """The key is the stream's first message, sent to wherever the socket opened."""
        from websockets.sync.client import connect
        from websockets.sync.server import serve
        from werkzeug.serving import make_server
        heard = []
        fake = serve(lambda ws: heard.append(ws.recv()), "127.0.0.1", 0)
        port = fake.socket.getsockname()[1]
        host = self.host(307, f"ws://127.0.0.1:{port}/")
        srv = load_server()
        httpd = make_server("127.0.0.1", 0, srv.app, threaded=True)
        for s in (fake, httpd):
            threading.Thread(target=s.serve_forever, daemon=True).start()
            self.addCleanup(s.shutdown)
        hello = {"hints": ["en", "ro"], "translate_to": "auto", "sample_rate": 16000,
                 "engine": {"client": "A", "session": "s-outbound", "first": True, "resumed": False, "seq": 0, "rows": 0, "caps": 0,
                            "home": "", "langs": ["en", "ro"], "model": "none-fast", "router": False, "auto_flip": True,
                            "min_chars": 25, "ears": [], "voice": {"on": False}, "out": {}}}
        with mock.patch.object(srv, "SONIOX_WS_URL", "ws" + host.url[4:]), mock.patch.object(srv, "HAS_SONIOX_KEY", True), \
                mock.patch.dict(os.environ, {"SONIOX_API_KEY": KEY}), mock.patch.object(srv, "_page_gone_later", lambda gen: None):
            with connect(f"ws://127.0.0.1:{httpd.server_port}/stt-stream") as page:
                page.send(json.dumps(hello))
                page.recv(timeout=5)
                page.send(b"\0" * 3200)
                end = time.time() + 5
                while not host.got and time.time() < end:
                    time.sleep(0.05)
                time.sleep(0.5)
        self.assertTrue(host.got)
        self.assertEqual(heard, [])

    def test_the_voice_stream_refuses_a_redirect(self):
        import voice_stream
        host, other = self.redirecting(307, scheme="ws")
        with mock.patch.object(voice_stream, "URL", "ws" + host.url[4:] + "/stream-input"):
            with self.assertRaises(outbound.Redirected):
                voice_stream._Conn("k", "v", "m", KEY)
        self.assertEqual(other.got, [])

    def test_the_openai_translators_socket_refuses_a_redirect(self):
        import openai_socket
        host, other = self.redirecting(307, scheme="ws")
        with mock.patch.object(openai_socket, "URL", "ws" + host.url[4:] + "/v1/responses"), mock.patch.object(openai_socket, "_free", []) as free, \
                mock.patch.object(openai_socket, "_opening", 1), mock.patch.object(openai_socket, "_not_before", 0.0):
            openai_socket._open(KEY)
            self.assertGreater(openai_socket._not_before, 0)
        self.assertEqual((other.got, free), ([], []))


class Claude(Case):
    def test_the_claude_translator_refuses_a_redirect(self):
        import translate_claude
        host, other = self.redirecting(307)
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": KEY, "ANTHROPIC_BASE_URL": host.url}), \
                mock.patch.object(translate_claude, "_client", None), mock.patch.object(translate_claude, "MAX_RETRIES", 0):
            with self.assertRaises(Exception):
                translate_claude.translate("Bună ziua.", target_lang="en")
        self.assertTrue(host.got)
        self.assertEqual(other.got, [])


if __name__ == "__main__":
    unittest.main()
