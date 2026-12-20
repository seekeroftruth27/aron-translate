"""The session record on the server (aron/record.py)."""
import json
import os
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aron import engine as eng, hub, record                          # noqa: E402
from aron.clock import FakeClock                                     # noqa: E402
from support import load_server, need_flask                          # noqa: E402

A, B = "session-2026-01-01_10-00-00", "session-2026-01-01_11-00-00"


class Kept(unittest.TestCase):
    def setUp(self):
        self.clock, self.written = FakeClock(), []
        self.heard = []
        self.e = eng.Engine(self.clock, lambda s: hub.Hub(self.clock, s), log=lambda *a, **k: None,
                            journal=lambda k, d: self.heard.append(k))
        self.r = record.Record(self.e, self.written.append)
        self.n = 0
        self.page = self.join("p")

    def drain(self):
        while self.e.step():
            pass

    def join(self, name):
        c = hub.Client("operator")
        self.e.post("hello", client=c, hello={"protocol": 1, "client": name, "topics": [], "since": None})
        self.drain()
        return c

    def put(self, c=None, **a):
        c = c or self.page
        self.n += 1
        self.e.post("cmd", client=c, cid=str(self.n), name="record.put", args={"id": A, **a})
        self.drain()
        out = None
        while True:
            t = c.take(0)
            if t is None:
                return out
            m = json.loads(t)
            if m["type"] == "ack" and m["cid"] == str(self.n):
                out = m.get("error") or "ok"

    def test_rows_events_and_log_build_up(self):
        self.assertEqual(self.put(new=True, head={"started": 5}, rows=[[0, {"n": 1}]], events=[{"k": 1}], log=[{"msg": "a"}]), "ok")
        self.put(rows=[[1, {"n": 2}], [0, {"n": 1, "tgt": "x"}]], events_from=1, events=[{"k": 2}], log_from=1, log=[{"msg": "b"}])
        got = self.r.get(A)
        self.assertEqual(got["rows"], [{"n": 1, "tgt": "x"}, {"n": 2}])
        self.assertEqual((got["events"], [x["msg"] for x in got["log"]], got["started"]), ([{"k": 1}, {"k": 2}], ["a", "b"], 5))
        self.assertNotIn("cmd", self.heard)                  # it has its own file

    def test_a_piece_sent_twice_is_once(self):
        for _ in range(2):
            self.put(new=True, rows=[[0, {"n": 1}]], events=[{"k": 1}], log=[{"msg": "a"}, {"msg": "b"}])
        self.put(events_from=0, events=[{"k": 1}, {"k": 2}], log_from=1, log=[{"msg": "b"}, {"msg": "c"}])
        got = self.r.get(A)
        self.assertEqual((len(got["rows"]), [e["k"] for e in got["events"]], [x["msg"] for x in got["log"]]),
                         (1, [1, 2], ["a", "b", "c"]))

    def test_a_server_that_restarted_asks_for_it_all(self):
        self.assertEqual(self.put(rows=[[5, {"n": 6}]]), "unknown")
        self.assertEqual(self.put(new=True, rows=[[5, {"n": 6}]]), "gap")
        self.assertEqual(self.put(events_from=3, events=[{}]), "gap")
        self.assertEqual(self.put(rows=[[0, {"n": 1}], [1, {"n": 2}]]), "ok")

    def test_a_refused_piece_changes_nothing(self):
        self.put(new=True, rows=[[0, {"n": 1}]])
        for a in ({"rows": [[0, "x"]]}, {"rows": [[0]]}, {"rows": [[-1, {}]]}, {"rows": [[True, {}]]}, {"rows": {"a": 1}},
                  {"events": ["x"]}, {"log": [1]}, {"head": []}, {"rows": [[0, {"n": 9}], [7, {}]]}, {"events_from": "1"},
                  {"id": "../x"}, {"id": A + "\n"}, {"id": 5}):
            self.assertNotEqual(self.put(**a), "ok", a)
        self.assertEqual(self.r.get(A)["rows"], [{"n": 1}])

    def test_only_known_head_fields(self):
        self.put(new=True, head={"started": 1, "closed": 5, "id": "x", "owner": 1})
        self.assertEqual(set(self.r.get(A)), {"id", "started", "events", "rows", "log", "saved"})

    def test_the_log_is_bounded_and_counted(self):
        self.put(new=True)
        n = record.LOG_MAX + 500
        for i in range(0, n, 500):
            self.put(log_from=i, log=[{"msg": str(j)} for j in range(i, i + 500)])
        got = self.r.get(A)["log"]
        self.assertEqual((len(got), got[0]["msg"], got[-1]["msg"], self.r.log_n(A)), (record.LOG_MAX, "500", str(n - 1), n))

    def test_written_at_most_every_five_seconds_and_at_once_when_asked(self):
        self.put(new=True)
        for i in range(20):
            self.put(rows=[[i, {"n": i}]])
        self.assertEqual(self.written, [])
        self.clock.advance(5)
        self.drain()
        self.assertEqual([len(w["rows"]) for w in self.written], [20])
        self.put(rows=[[20, {}]], flush=True)
        self.assertEqual(len(self.written), 2)
        self.clock.advance(60)
        self.drain()
        self.assertEqual(len(self.written), 2)

    def test_what_was_handed_out_does_not_change(self):
        self.put(new=True, rows=[[0, {"n": 1}]])
        was = self.r.get(A)
        self.put(rows=[[0, {"n": 1, "tgt": "x"}], [1, {}]])
        self.assertEqual(was["rows"], [{"n": 1}])

    def test_a_page_that_leaves_marks_it_one_that_comes_back_takes_it_up(self):
        self.put(new=True, rows=[[0, {"n": 1}]])
        other = self.join("q")
        self.e.post("bye", client=other)
        self.drain()
        self.assertNotIn("closed", self.r.get(A))
        self.e.post("bye", client=self.page)
        self.drain()
        self.assertIn("closed", self.r.get(A))
        self.assertEqual(len(self.written), 1)
        again = self.join("p2")
        self.put(again, rows=[[1, {"n": 2}]])
        self.assertNotIn("closed", self.r.get(A))

    def test_only_a_few_sessions_are_held(self):
        for i in range(10):
            self.put(id=f"session-2026-01-01_10-00-0{i}", new=True)
        self.assertEqual(len(self.r._sessions), record.KEEP)

    def test_a_whole_record_from_a_page_without_the_socket(self):
        self.put(new=True, rows=[[0, {"n": 1}]])
        self.r.replace({"id": A, "started": 1, "rows": [{"n": 1}, {"n": 2}], "events": [], "log": [{"msg": "x"}], "log_n": 9})
        self.put(rows=[[2, {"n": 3}]], log_from=9, log=[{"msg": "y"}])
        got = self.r.get(A)
        self.assertEqual((len(got["rows"]), [x["msg"] for x in got["log"]]), (3, ["x", "y"]))


@need_flask
class Served(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.srv = load_server(CT_SESSION_SAVE=1, CT_JOURNAL=0)
        self.srv.RECORDING.save_dir = lambda: self.dir
        self.addCleanup(lambda: self.srv.parts.channel._record_q.join())
        self.http = self.srv.app.test_client()
        self.c = hub.Client("operator")
        self.srv.ENGINE.post("hello", client=self.c, hello={"protocol": 1, "client": "p", "topics": [], "since": None})

    def put(self, **a):
        self.cid = getattr(self, "cid", 0) + 1
        self.srv.ENGINE.post("cmd", client=self.c, cid=str(self.cid), name="record.put", args={"id": A, **a})

    def until(self, cond):
        end = time.time() + 5
        while time.time() < end:
            if cond():
                return
            time.sleep(0.02)
        self.fail("not in time")

    def test_the_files(self):
        self.put(new=True, head={"opened": 1, "started": 2}, rows=[[0, {"n": 1, "src": "</script>ș"}]], flush=True)
        p = os.path.join(self.dir, A, "session.json")
        self.until(lambda: os.path.exists(p))
        self.srv.parts.channel._record_q.join()
        with open(p, encoding="utf-8") as f:
            rec = json.load(f)
        self.assertEqual(rec["rows"][0]["src"], "</script>ș")
        self.assertIn("server", rec)
        with open(os.path.join(self.dir, A, "session.html"), encoding="utf-8") as f:
            self.assertNotIn("</script>ș", f.read())

    def test_resume_download_and_start_fresh(self):
        self.put(new=True, rows=[[0, {"n": 1}]], log=[{"msg": "a"}])
        self.until(lambda: self.srv.RECORD.get(A))
        self.assertEqual(self.http.get("/session/resume").get_json(), {})     # a page has it
        self.assertEqual(self.http.get("/session/download?fmt=json").get_json()["rows"], [{"n": 1}])
        self.srv.ENGINE.post("bye", client=self.c)
        self.until(lambda: self.http.get("/session/resume").get_json())
        got = self.http.get("/session/resume").get_json()
        self.assertEqual((got["id"], got["log_n"]), (A, 1))
        c = hub.Client("operator")                       # a page opened again: Start fresh
        self.srv.ENGINE.post("hello", client=c, hello={"protocol": 1, "client": "q", "topics": [], "since": None})
        self.srv.ENGINE.post("cmd", client=c, cid="f", name="session.new", args={"id": A})
        self.until(lambda: self.http.get("/session/resume").get_json() == {})

    def test_saves_that_queue_up_are_all_accounted_for(self):
        for i in range(50):
            self.put(new=True, rows=[[0, {"n": i}]], flush=True)
        self.until(lambda: (self.srv.RECORD.get(A) or {}).get("rows") == [{"n": 49}])
        self.until(lambda: self.srv.parts.channel._record_q.unfinished_tasks == 0)

    def test_the_recordings_zip_carries_it(self):
        self.put(new=True, rows=[[0, {"n": 1}]])
        self.until(lambda: self.srv.RECORD.get(A))
        self.assertIn("session.json", self.srv.parts.channel._latest_session_files())


if __name__ == "__main__":
    unittest.main()
