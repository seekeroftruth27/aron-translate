"""The journal (aron/journal.py), and what the server puts in it."""
import gzip
import json
import os
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aron import journal                                             # noqa: E402
from support import load_server, need_flask                          # noqa: E402

A, B = "session-2026-01-01_10-00-00", "session-2026-01-01_11-00-00"


class JournalFiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.j = journal.Journal(lambda: self.dir, "9")
        self.addCleanup(lambda: self.j.close())

    def lines(self, sid):
        return list(journal.read(os.path.join(self.dir, sid)))

    def test_lines_wait_for_the_session_and_keep_their_order(self):
        self.j.stream_opened(1)
        self.j.add("soniox", raw='{"tokens": []}', conn=1)
        self.j.session(A)
        self.j.add("req", id=1, path="/route", body={"ro": "ș"})
        self.j.close()
        got = self.lines(A)
        self.assertEqual([x["k"] for x in got], ["start", "stream", "soniox", "req"])
        self.assertEqual(got[2]["msg"], {"tokens": []})
        self.assertEqual(got[3]["body"]["ro"], "ș")

    def test_a_new_stream_goes_to_the_session_that_follows(self):
        self.j.stream_opened(1)
        self.j.session(A)
        self.j.stream_opened(2)
        self.j.add("soniox", raw="{}", conn=2)
        self.j.session(B)
        self.j.close()
        self.assertNotIn(2, [x.get("conn") for x in self.lines(A)])
        self.assertEqual([x["conn"] for x in self.lines(B)], [2, 2])

    def test_a_reconnect_carries_on_the_same_session(self):
        self.j.stream_opened(1)
        self.j.session(A)
        self.j.stream_opened(2)
        self.j.session(A)
        self.j.session(A)
        self.j.close()
        self.assertEqual(len(journal.files(os.path.join(self.dir, A))), 2)
        self.assertEqual([x.get("conn") for x in self.lines(A)], [None, 1, 2])

    def test_a_file_cut_short_yields_what_it_holds(self):
        self.j.session(A)
        for i in range(500):
            self.j.add("req", id=i)
        self.j.close()
        p = journal.files(os.path.join(self.dir, A))[0]
        with open(p, "rb") as f:
            data = f.read()
        with open(p, "wb") as f:
            f.write(data[:len(data) // 2])
        self.assertTrue(0 < len(self.lines(A)) < 500)

    def test_a_write_error_never_reaches_the_caller(self):
        bad = journal.Journal(lambda: os.path.join(self.dir, "x\0y"), "9")
        bad.session(A)
        bad.add("req", id=1)
        bad.close()
        self.assertTrue(bad._thread.is_alive())     # and the writer lives on

    def test_a_full_queue_counts_what_it_lost(self):
        self.j._q.maxsize = 1
        self.j._thread = object()                   # the writer is not running yet
        self.j.add("req", id=1)
        self.j.add("req", id=2)
        self.j.add("req", id=3)
        self.j._q.maxsize, self.j._thread = 0, None
        self.j.session(A)
        self.j.close()
        self.assertEqual([x["n"] for x in self.lines(A) if x["k"] == "lost"], [2])

    def test_only_old_journals_are_deleted(self):
        old = os.path.join(self.dir, A)
        os.makedirs(old)
        for n in ("journal.jsonl.gz", "session.json"):
            p = os.path.join(old, n)
            with open(p, "wb") as f:
                f.write(gzip.compress(b""))
            os.utime(p, (time.time() - 31 * 86400,) * 2)
        self.j.session(B)
        self.j.close()
        self.assertEqual(os.listdir(old), ["session.json"])

    def test_captures_start_each_connection_at_its_open(self):
        self.j.stream_opened(1)
        self.j.add("soniox", raw='{"tokens": [1]}', conn=1)
        self.j.session(A)
        self.j.close()
        out = journal.captures(os.path.join(self.dir, A), os.path.join(self.dir, "out"))
        with open(out[0], encoding="utf-8") as f:
            row = json.loads(f.readline())
        self.assertEqual(row["msg"], {"tokens": [1]})
        self.assertLess(row["t_ms"], 1000)


@need_flask
class ServerJournal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.srv = load_server(CT_SESSION_SAVE=1, CT_JOURNAL=1)
        self.srv.RECORDING.save_dir = lambda: self.dir
        self.srv.JOURNAL.root = lambda: self.dir
        self.addCleanup(lambda: self.srv.JOURNAL.close())
        self.http = self.srv.app.test_client()

    def lines(self):
        self.srv.JOURNAL.session(A)                      # as the record says a session has begun
        self.srv.JOURNAL.close()
        return list(journal.read(os.path.join(self.dir, A)))

    def test_a_request_and_its_answer(self):
        # the projector's post is text/plain (see caption_ep)
        self.http.post("/caption", data=json.dumps({"id": "s1", "text": "hi", "done": True}),
                       content_type="text/plain")
        got = [x for x in self.lines() if x["k"] in ("req", "ans")]
        self.assertEqual([x["k"] for x in got], ["req", "ans"])
        self.assertEqual(got[0]["body"]["text"], "hi")
        self.assertEqual(got[0]["id"], got[1]["id"])
        self.assertTrue(got[1]["body"]["ok"])

    def test_other_requests_are_not_journalled(self):
        self.http.get("/caps")
        self.http.post("/record", json={"action": "on"})
        self.assertFalse([x for x in self.lines() if x["k"] == "req"])

    def test_a_kill_writes_what_was_held(self):
        """SIGTERM ends the process without its atexit: what the journal and the record hold is
        written first."""
        from unittest import mock
        with mock.patch.object(self.srv.os, "kill") as kill, mock.patch.object(self.srv.parts.channel.signal, "signal"), \
                mock.patch.object(self.srv.parts.channel, "_record_exit", side_effect=OSError("disk full")) as rec, \
                mock.patch.object(self.srv.JOURNAL, "close") as close:
            self.srv.parts.channel._autosave_signal(15, None)
        self.assertEqual((rec.call_count, close.call_count, kill.call_count), (1, 1, 1))   # and it still dies

    def test_off(self):
        self.assertIsNone(load_server(CT_SESSION_SAVE=1, CT_JOURNAL=0).JOURNAL)
        self.assertIsNone(load_server(CT_SESSION_SAVE=0, CT_JOURNAL=1).JOURNAL)

    def test_requests_are_counted_by_endpoint(self):
        for _ in range(3):
            self.http.get("/caption-feed?since=1")
        self.http.get("/nothing-here")
        s = self.srv.parts.session._req_summary(0)["by_path"]
        self.assertEqual(s["/caption-feed"]["n"], 3)
        self.assertEqual(s["(none)"]["n"], 1)
        self.assertEqual(self.srv.parts.session._req_summary(time.time() * 1000 + 120000)["by_path"], {})

    def test_sonioxs_words_are_speech_to_whoever_waits_for_it(self):
        """The box's silence is counted from them: a finalize marker is not a word."""
        from unittest import mock
        heard = []
        with mock.patch.object(self.srv.parts.channel, "FOLLOW", object()), \
                mock.patch.object(self.srv.parts.channel, "ENGINE", mock.Mock(post=lambda kind, **d: heard.append(kind))):
            h = self.srv._Hears(16000, ["en"], [])
            for m in ({"tokens": []}, {"tokens": [{"text": "<fin>", "is_final": True}]},
                      {"tokens": [{"text": "Pace", "is_final": False}]}, {"tokens": [{"text": "<end>", "is_final": True}]}):
                h.said(m)
            h.close()
        self.assertEqual(heard, ["speech", "speech"])

    def audio_socket(self, hello):
        import threading
        from unittest import mock
        from websockets.sync.client import connect
        from werkzeug.serving import make_server
        httpd = make_server("127.0.0.1", 0, self.srv.app, threaded=True)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.shutdown)
        with mock.patch.object(self.srv, "HAS_SONIOX_KEY", True), \
                mock.patch.object(self.srv, "_page_gone_later", lambda gen: None), \
                mock.patch.dict(os.environ, SONIOX_API_KEY="not-a-key"):
            with connect(f"ws://127.0.0.1:{httpd.server_port}/stt-stream") as page:
                page.send(json.dumps(hello))
                said = json.loads(page.recv(timeout=5))
                if said.get("engine"):
                    page.send(json.dumps({"type": "stop", "why": "stop"}))
            time.sleep(0.5)
        return said

    def test_the_audio_socket(self):
        """The page's hello is answered {"engine": true}, and it is journalled with the stream's
        opening and close; no key."""
        said = self.audio_socket({"hints": ["ro"], "sample_rate": 16000, "engine": {
            "client": "p", "session": A, "langs": ["en"], "model": "none-fast", "router": True, "auto_flip": False,
            "min_chars": 25, "pace": 2, "ears": []}})
        self.assertEqual(said, {"engine": True})
        got = [x for x in self.lines() if x["k"] in ("stream", "ctl")]
        self.assertEqual([x["k"] for x in got][:2] + [got[-1]["k"]], ["stream", "ctl", "stream"])
        self.assertEqual(got[1]["msg"]["hints"], ["ro"])
        self.assertEqual((got[-1].get("ev"), got[-1].get("stopped")), ("close", True))
        self.assertNotIn("not-a-key", json.dumps(self.lines()))

    def test_an_older_pages_hello_is_told_to_reload(self):
        self.assertEqual(self.audio_socket({"hints": ["ro"], "sample_rate": 16000}),
                         {"error": "this page is older than the server: reload it"})


if __name__ == "__main__":
    unittest.main()
