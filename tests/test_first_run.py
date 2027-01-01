"""Áron Lite's first start (aron/first_run.py): the page that asks for the keys, tries them, and
writes them into .env. The services are stood in for."""
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "scripts"), os.path.dirname(os.path.abspath(__file__))]
from support import HAVE_FLASK, need_flask                         # noqa: E402

if HAVE_FLASK:
    import requests
    from aron import first_run


@need_flask
class FirstStart(unittest.TestCase):
    """No Soniox key: a page asks for it where the operator's will be."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.env, self.example, self.done = Path(tmp.name, ".env"), Path(ROOT, "lite.env.example"), []
        for p in (mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(first_run.outbound, "session", lambda: self)):
            p.start()
            self.addCleanup(p.stop)
        for k in ("SONIOX_API_KEY", "OPENAI_API_KEY"):
            os.environ.pop(k, None)
        os.environ["CT_LITE"] = "1"
        self.asked = []
        self.c = first_run.pages(5000, self.env, self.example, lambda: self.done.append(1)).test_client()

    def get(self, url, headers, timeout):                          # the services
        self.asked.append((url, headers["Authorization"]))
        if "unplugged" in headers["Authorization"]:
            raise requests.ConnectionError()
        said = {"wrong": '{"error": {"message": "Incorrect API key provided: sk-w***1234.", "code": "invalid_api_key"}}',
                "limited": '{"error": {"message": "You have insufficient permissions for this operation. Missing scopes: api.model.read."}}'}
        text = next((x for k, x in said.items() if k in headers["Authorization"]), "")
        return mock.Mock(status_code=401 if text else 200, text=text)

    def take(self, **keys):
        return self.c.post("/keys", json=keys, base_url="http://localhost:5000", headers={"Origin": "http://localhost:5000"}).get_json()

    def test_when_it_is_wanted(self):
        self.assertTrue(first_run.wanted())
        for blank in ("", "your-soniox-key-here"):                  # .env.example, copied as it is
            with mock.patch.dict(os.environ, SONIOX_API_KEY=blank):
                self.assertTrue(first_run.wanted(), blank)
        with mock.patch.dict(os.environ, SONIOX_API_KEY="k"):
            self.assertFalse(first_run.wanted())
        for off in ("0", ""):                                       # the full version, which opens unless .env says otherwise, has its own ways
            with mock.patch.dict(os.environ, CT_LITE=off):
                self.assertFalse(first_run.wanted())

    def test_the_page_and_its_script(self):
        page = self.c.get("/", base_url="http://localhost:5000")
        self.assertIn(str(self.env), page.text)
        self.assertIn("script-src 'self'", page.headers["Content-Security-Policy"])
        script = self.c.get("/static/lite/first-run.js", base_url="http://localhost:5000")
        self.assertTrue(script.content_type.startswith("text/javascript"))
        script.close()
        self.assertEqual(self.c.get("/instance", base_url="http://localhost:5000").get_json()["app"], "aron")

    def test_a_good_key_is_kept_and_put_in_the_environment(self):
        self.assertEqual(self.take(SONIOX_API_KEY=' "sx-12345678" ', OPENAI_API_KEY=" "), {"ok": True, "note": ""})
        self.assertEqual((os.environ["SONIOX_API_KEY"], self.done), ("sx-12345678", [1]))
        self.assertEqual(self.asked, [("https://api.soniox.com/v1/models", "Bearer sx-12345678")])
        lines = self.env.read_text(encoding="utf-8").splitlines()
        self.assertIn("SONIOX_API_KEY=sx-12345678", lines)
        self.assertIn("OPENAI_API_KEY=", lines)
        self.assertIn("CT_LITE=1", lines)                              # the next start is Áron Lite too
        self.assertEqual(len(lines), len(self.example.read_text(encoding="utf-8").splitlines()))
        if os.name == "posix":
            self.assertEqual(self.env.stat().st_mode & 0o77, 0)

    def test_a_file_already_there_keeps_the_rest(self):
        self.env.write_text("﻿CT_LAN=1\n#SONIOX_API_KEY=old\n  SONIOX_API_KEY = \nCT_PROJECTOR_WALLPAPER=hall.jpg", encoding="utf-8")
        self.take(SONIOX_API_KEY="sx-12345678", OPENAI_API_KEY="sk-12345678")
        self.assertEqual(self.env.read_text(encoding="utf-8"),
                         "CT_LAN=1\n#SONIOX_API_KEY=old\nSONIOX_API_KEY=sx-12345678\nCT_PROJECTOR_WALLPAPER=hall.jpg\nOPENAI_API_KEY=sk-12345678\n")

    def test_what_is_wrong_is_said_beside_its_key(self):
        self.assertEqual(list(self.take()["errors"]), ["SONIOX_API_KEY"])
        self.assertEqual(list(self.take(OPENAI_API_KEY="sk-12345678")["errors"]), ["SONIOX_API_KEY"])
        self.assertIn("Soniox does not accept", self.take(SONIOX_API_KEY="sx-wrong-1234")["errors"]["SONIOX_API_KEY"])
        got = self.take(SONIOX_API_KEY="sx-12345678", OPENAI_API_KEY="sk-wrong-1234")
        self.assertEqual(list(got["errors"]), ["OPENAI_API_KEY"])
        self.asked.clear()
        self.assertIn("whole key", self.take(SONIOX_API_KEY="two words\nCT_LAN=1")["errors"]["SONIOX_API_KEY"])
        self.assertFalse(self.asked or self.done or self.env.exists())

    def test_a_key_that_may_not_list_the_models_is_taken(self):
        """OpenAI answers 401 to a good key that may use its models and not list them, too."""
        self.assertTrue(self.take(SONIOX_API_KEY="sx-12345678", OPENAI_API_KEY="sk-limited-1234")["ok"])

    def test_a_service_out_of_reach_asks_once_then_takes_it(self):
        self.assertEqual(self.take(SONIOX_API_KEY="sx-unplugged"), {"unasked": ["Soniox"]})
        self.assertFalse(self.done)
        self.assertTrue(self.take(SONIOX_API_KEY="sx-unplugged", unchecked=True)["ok"])
        self.assertEqual(self.done, [1])

    def test_a_folder_it_may_not_write_in(self):
        with mock.patch.object(first_run, "keep", side_effect=PermissionError(13, "Permission denied")):
            got = self.take(SONIOX_API_KEY="sx-12345678")
        self.assertIn("could not be saved", got["note"])
        self.assertEqual((got["ok"], os.environ["SONIOX_API_KEY"]), (True, "sx-12345678"))

    def test_nobody_else_may_use_it(self):
        self.assertEqual(self.c.post("/keys", json=dict(SONIOX_API_KEY="sx-12345678"), base_url="http://localhost:5000",
                                     headers={"Origin": "http://evil.example"}).status_code, 403)
        self.assertEqual(self.c.get("/", base_url="http://evil.example:5000").status_code, 403)          # another name for this address
        self.assertEqual(self.c.get("/", base_url="http://localhost:5000", environ_base={"REMOTE_ADDR": "10.0.0.7"}).status_code, 403)
        self.assertFalse(self.done or self.asked)

    def test_from_its_address_to_its_end(self):
        """ask(): served, answered over a socket, and its port free for the server."""
        import socket
        import urllib.request
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        shown = threading.Event()
        t = threading.Thread(target=first_run.ask, args=(port, self.env, self.example, lambda url: shown.set()), daemon=True)
        with mock.patch("builtins.print"):
            t.start()
            self.assertTrue(shown.wait(10))
            body = json.dumps(dict(SONIOX_API_KEY="sx-12345678")).encode()
            req = urllib.request.Request(f"http://localhost:{port}/keys", body, {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=10) as r:
                self.assertTrue(json.load(r)["ok"])
            t.join(10)
        self.assertFalse(t.is_alive())
        with socket.socket() as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("127.0.0.1", port))


if __name__ == "__main__":
    unittest.main()
