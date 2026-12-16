"""A voice provider at its limit of voices at once answers 429 straight away (Soniox counts them across
the organisation: two or three Árons speaking together can meet it). The sentence is asked for again
after a moment, a few times, rather than going unsaid (scripts/synthesize.py)."""
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "scripts")]
import synthesize                                                 # noqa: E402

LIMIT = b'{"error_message": "Concurrent requests limit for text-to-speech has been exceeded for your organization."}'


class Provider:
    """Answers each request with the next of `answers`, (status, body); the last one again after that."""

    def __init__(self, answers):
        self.answers, self.asked = list(answers), 0
        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                status, body = outer.answers[min(outer.asked, len(outer.answers) - 1)]
                outer.asked += 1
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_port}/tts"

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class Busy(unittest.TestCase):
    def say(self, *answers):
        p = Provider(answers)
        self.addCleanup(p.close)
        waits, stats = [], {}
        with mock.patch.object(synthesize, "SX_TTS_URL", p.url), \
                mock.patch.object(synthesize, "busy_wait", waits.append), \
                mock.patch.dict(os.environ, {"SONIOX_API_KEY": "sk-not-a-real-key"}):
            try:
                audio = b"".join(synthesize.synthesize_stream("Hello.", stats=stats, provider="soniox", sx_voice="v",
                                                              sx_model="tts-rt-v2", language="en"))
            except synthesize.Busy as exc:
                audio = exc
        return audio, waits, stats, p.asked

    def test_asked_again_once_a_voice_is_free(self):
        audio, waits, stats, asked = self.say((429, LIMIT), (429, LIMIT), (200, b"MP3"))
        self.assertEqual((audio, waits, stats["busy"], asked), (b"MP3", [0.4, 0.8], 2, 3))

    def test_still_busy_after_the_last_wait_it_is_left_unsaid_as_before(self):
        audio, waits, _, asked = self.say((429, LIMIT))
        self.assertIsInstance(audio, synthesize.Busy)
        self.assertIn("Concurrent requests limit", str(audio))
        self.assertEqual((waits, asked), ([0.4, 0.8, 1.6], 4))

    def test_any_other_refusal_is_not_asked_again(self):
        p = Provider([(400, b'{"error_message": "Missing required field: model"}')])
        self.addCleanup(p.close)
        with mock.patch.object(synthesize, "SX_TTS_URL", p.url), \
                mock.patch.dict(os.environ, {"SONIOX_API_KEY": "sk-not-a-real-key"}):
            with self.assertRaises(RuntimeError) as got:
                list(synthesize.synthesize_stream("Hello.", provider="soniox", sx_voice="v", sx_model="m", language="en"))
        self.assertNotIsInstance(got.exception, synthesize.Busy)
        self.assertEqual(p.asked, 1)


if __name__ == "__main__":
    unittest.main()
