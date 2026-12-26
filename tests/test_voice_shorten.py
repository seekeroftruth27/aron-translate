"""scripts/voice_shorten.py: a clip said shorter only when the answer is a line of the clip's own
words, and left out only on Luna's say-so; anything else, the clip as it was."""
import json
import os
import sys
import threading
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import voice_shorten as vs   # noqa: E402

RO = ("Și tot ce aș vrea să faceți este să deschideți Biblia, să o așezați întinsă în poala voastră, "
      "și vom parcurge împreună textul.")
EN = "And all I would like you to do is just open your Bible, lay it flat in your lap, and we will walk through it."


class Check(unittest.TestCase):
    def test_a_cut_of_its_own_words_is_said(self):
        self.assertEqual(vs.check(RO, "Deschideți Biblia și vom parcurge împreună textul.", "ro"),
                         "Deschideți Biblia și vom parcurge împreună textul.")

    def test_a_mended_word_or_two_is_allowed(self):
        line = "Nu vorbește despre dreptul constituțional al Statelor Unite sau al statului de la Roma."
        was = "Nu vorbește despre dreptul constituțional a Statelor Unite sau a, sau a statului de la Roma, din vechime."
        self.assertEqual(vs.check(was, line, "ro"), line)

    def test_a_note_or_a_second_line_never_is(self):
        self.assertIsNone(vs.check(RO, "Deschideți Biblia.\n\nWait, I may only delete words.", "ro"))
        self.assertIsNone(vs.check(RO, "Deschideți Biblia.\nDeschideți Biblia și vom parcurge textul.", "ro"))

    def test_another_language_or_reasoning_is_not_said(self):
        self.assertIsNone(vs.check(RO, "Open your Bible and we will walk through the text together.", "ro"))
        self.assertIsNone(vs.check(RO, "I removed the aside: Deschideți Biblia și vom parcurge textul.", "ro"))

    def test_markup_and_invisible_marks_are_not_said(self):
        self.assertIsNone(vs.check(RO, "[calm] Deschideți Biblia și vom parcurge împreună textul.", "ro"))
        self.assertIsNone(vs.check(RO, "**Deschideți** Biblia și vom parcurge împreună textul.", "ro"))
        self.assertIsNone(vs.check(RO, "Deschideți Bi­blia și vom parcurge împreună textul.", "ro"))

    def test_a_negation_that_goes_comes_or_changes_form_means_the_whole_line(self):
        was = "Și sper ca această bucurie să nu dureze doar o oră, ci ca bucuria nu doar să dureze, ci să crească."
        self.assertIsNone(vs.check(was, "Sper ca această bucurie să dureze doar o oră, ci să crească.", "ro"))
        self.assertIsNone(vs.check("de a avea un plan E care să se împlinească planul A să ajungă la un plan B.",
                                   "de a avea un plan B, dacă planul A nu se împlinește.", "ro"))
        self.assertIsNone(vs.check("Este slava lui Dumnezeu care nu este onorată, sfințenia lui nevenerată, "
                                   "măreția lui neadmirată.", "Slava lui Dumnezeu neonorată, sfințenia nevenerată.", "ro"))
        self.assertIsNone(vs.check("You don't have to earn it, and nobody can, not even the best of us, ever.",
                                   "You have to earn it, and nobody can, ever.", "en"))

    def test_too_little_gone_or_too_much_and_it_is_said_whole(self):
        self.assertIsNone(vs.check(RO, RO, "ro"))
        self.assertIsNone(vs.check(RO, RO.replace("Și tot", "Tot"), "ro"))
        self.assertIsNone(vs.check(RO, "Biblia.", "ro"))

    def test_nothing_or_not_text(self):
        for answer in (None, "", "   ", 3, ["Deschideți Biblia."]):
            self.assertIsNone(vs.check(RO, answer, "ro"))

    def test_a_language_without_a_negation_list_relies_on_the_prompt(self):
        self.assertEqual(vs.check("Wir wollen heute Abend nicht lange bleiben, aber doch das Wort Gottes hören.",
                                  "Wir wollen heute Abend das Wort Gottes hören.", "de"),
                         "Wir wollen heute Abend das Wort Gottes hören.")


class Prompt(unittest.TestCase):
    def test_it_names_the_language_and_keeps_scripture_and_negations(self):
        p = vs.system("ro")
        self.assertIn("Romanian", p)
        self.assertIn("Bible quotation whole", p)
        self.assertIn("negation", p)

    def test_the_earlier_lines_come_first_and_only_two(self):
        u = vs.user("C.", ["", "A.", "B1.", "B2."])
        self.assertEqual(u, "Earlier lines: B1. B2.\nThe line: C.")
        self.assertEqual(vs.user("C."), "The line: C.")


def claude_reply(text, stop="end_turn"):
    r = mock.Mock()
    r.stop_reason = stop
    r.content = [mock.Mock(type="text", text=text)]
    r.usage = mock.Mock(input_tokens=400, output_tokens=30, cache_read_input_tokens=0)
    return r


class Shorten(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k", "OPENAI_API_KEY": "o"})
        self.env.start()
        self.client = mock.Mock()
        self.client.with_options.return_value = self.client
        vs._anthropic = self.client

    def tearDown(self):
        self.env.stop()
        vs._anthropic = None

    def ask(self, text, stop="end_turn", timeout=3.0):
        self.client.messages.create.return_value = claude_reply(text, stop)
        return vs.shorten(RO, ["Înainte."], "ro", timeout=timeout)

    def test_the_checked_line_comes_back(self):
        line, info = self.ask(json.dumps({"line": "Deschideți Biblia și vom parcurge împreună textul."}))
        self.assertEqual(line, "Deschideți Biblia și vom parcurge împreună textul.")
        self.assertNotIn("why", info)
        kw = self.client.messages.create.call_args.kwargs
        self.assertEqual(kw["model"], "claude-sonnet-5-5")
        self.assertEqual(kw["thinking"], {"type": "between_tools"})
        self.assertEqual(kw["output_config"]["format"]["type"], "json_schema")
        self.client.with_options.assert_called_with(timeout=3.0)

    def test_what_is_not_the_line_is_never_said(self):
        for text, why in ((json.dumps({"line": "Open your Bible."}), "checked out"),
                          ("Deschideți Biblia și vom parcurge împreună textul.", "not json"),
                          (json.dumps({"line": RO}), "unchanged")):
            line, info = self.ask(text)
            self.assertIsNone(line)
            self.assertEqual(info["why"], why)

    def test_a_refusal_a_cut_off_answer_or_an_error_means_the_whole_line(self):
        self.assertEqual(self.ask(json.dumps({"line": "Deschideți Biblia."}), stop="refusal")[1]["why"], "refusal")
        self.assertEqual(self.ask('{"line": "Deschi', stop="max_tokens")[1]["why"], "max_tokens")
        self.client.messages.create.side_effect = TimeoutError("slow")
        line, info = vs.shorten(RO, (), "ro", timeout=3.0)
        self.assertIsNone(line)
        self.assertEqual(info["why"], "TimeoutError")

    def test_without_time_enough_it_is_not_asked(self):
        line, info = self.ask(json.dumps({"line": "Deschideți Biblia."}), timeout=vs.MIN_TIME_S - 0.1)
        self.assertIsNone(line)
        self.assertEqual(info["why"], "no time")
        self.client.messages.create.assert_not_called()

    def test_without_an_anthropic_key_terra_shortens_and_with_neither_nothing_does(self):
        session = mock.Mock()
        session.post.return_value.json.return_value = {
            "choices": [{"finish_reason": "stop",
                         "message": {"content": json.dumps({"line": "Deschideți Biblia și vom parcurge împreună textul."})}}],
            "usage": {"prompt_tokens": 300, "completion_tokens": 80}}
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}), mock.patch.object(vs, "_session", session):
            self.assertEqual(vs.backend(), "openai")
            line, info = vs.shorten(RO, (), "ro", timeout=3.0)
            self.assertEqual(line, "Deschideți Biblia și vom parcurge împreună textul.")
            self.assertEqual(session.post.call_args.kwargs["json"]["model"], "gpt-6.1-terra")
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "", "OPENAI_API_KEY": ""}):
            self.assertIsNone(vs.backend())
            self.assertEqual(vs.shorten(RO, (), "ro")[1]["why"], "off")

    def test_it_can_be_turned_off(self):
        with mock.patch.object(vs, "ON", False):
            self.assertIsNone(vs.backend())
            self.assertFalse(vs.can_leave_out())


class Importance(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"OPENAI_API_KEY": "o"})
        self.env.start()
        self.session = mock.Mock()
        self.patch = mock.patch.object(vs, "_session", self.session)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.env.stop()

    def test_the_score_weighs_essential_and_useful(self):
        self.session.post.return_value.json.return_value = {"answers": [{"type": "choice", "probabilities": [
            {"value": "essential", "probability": 0.2}, {"value": "useful", "probability": 0.5},
            {"value": "skippable", "probability": 0.3}]}], "usage": {"input_tokens": 300, "output_tokens": 1}}
        score, _ms = vs.importance("Amin.", ["A.", "B.", "C.", "D.", "E."], "ro")
        self.assertAlmostEqual(score, 1.35)
        body = self.session.post.call_args.kwargs["json"]
        self.assertEqual(body["model"], "gpt-6-luna")
        self.assertEqual(body["input"], "Earlier, spoken by the voice: B. C. D. E.\n\nNewest segment: Amin.")
        self.assertIn("Romanian", body["questions"][0]["instructions"])

    def test_no_answer_is_no_opinion(self):
        self.session.post.side_effect = OSError("down")
        self.assertIsNone(vs.importance("Amin.", (), "ro")[0])
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            self.assertIsNone(vs.importance("Amin.", (), "ro")[0])


if __name__ == "__main__":
    unittest.main()


sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from support import load_server, need_flask   # noqa: E402
import voice_clauses as vc   # noqa: E402

LONG = "Deci aveți o problemă, și anume păcatul, și Isus Însuși este soluția la acel păcat, pentru noi toți."
SHORT = "Păcatul este problema și Isus Însuși este soluția."


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class Sync:
    """An executor that runs what it is given at once, and keeps what it was given."""
    def __init__(self):
        self.calls = []

    def submit(self, fn, *args):
        self.calls.append(args)
        fut = mock.Mock()
        try:
            out = fn(*args)
            fut.result = lambda timeout=None: out
        except Exception as exc:                       # noqa: BLE001
            def boom(timeout=None, exc=exc):
                raise exc
            fut.result = boom
        return fut


class Recording:
    def __init__(self, enabled=False):
        self.enabled, self.added = enabled, []

    def add(self, audio, **kw):                         # as aron/recorder.py: nothing while it is off
        if self.enabled:
            self.added.append((audio, kw))


@need_flask
class VoicePath(unittest.TestCase):
    """aron/tts.py _clause_tts_lines, as Settings › Voice › When behind says: on time, said as cut;
    far behind, said shorter; farther, and mattering little, left out -- and only ever the clip, a
    checked line, or nothing, with a note for its row. The recording and the website still get
    every clip whole."""

    def setUp(self):
        self.s = load_server(ELEVENLABS_API_KEY="k")
        self.tts = self.s.parts.tts
        self.clock = Clock()
        self.clauses = vc.ClauseVoice(None, clock=self.clock, ticker=False)
        self.synth, self.asked, self.wholes = [], [], []
        self.rec, self.pool = Recording(), Sync()
        self.patches = [mock.patch.object(self.tts, "out_voice", lambda out="": mock.Mock(clauses=self.clauses)),
                        mock.patch.object(self.tts, "_safe_tts_chunk", self.fake_tts),
                        mock.patch.object(self.tts, "_SCORES", Sync()),
                        mock.patch.object(self.tts, "_WHOLE", self.pool),
                        mock.patch.object(self.tts, "RECORDING", self.rec),
                        mock.patch.object(self.tts, "synthesize_stream", self.fake_stream),
                        mock.patch.object(self.tts.voice_shorten, "can_leave_out", lambda: True),
                        mock.patch.object(self.tts.voice_shorten, "importance", self.fake_imp),
                        mock.patch.object(self.tts.voice_shorten, "shorten", self.fake_short)]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.imp, self.short = 2.5, (SHORT, {"ms": 1200, "model": "claude-sonnet-5-5"})
        self.tts.on_shorten_trouble = None
        self.tts.on_whole = lambda token, audio: self.wholes.append((token, audio))
        self.addCleanup(setattr, self.tts, "on_whole", None)
        self.tts._shorten_fails[0] = 0

    def fake_tts(self, text, opts, meta=None):
        self.synth.append((text, (meta or {}).get("record", True)))
        yield json.dumps({"type": "audio_chunk", "seq": 0, "data": "QQ==", "text": text}) + "\n"
        yield json.dumps({"type": "audio_chunk", "seq": 1, "data": "QQ==", "last": True}) + "\n"

    def fake_stream(self, text, stats=None, **opts):
        self.asked.append(("whole", text))
        yield b"whole:" + text.encode()

    def fake_imp(self, line, earlier=(), lang=None, timeout=1.0):
        self.asked.append(("imp", line))
        return self.imp, 150

    def fake_short(self, line, earlier=(), lang=None, timeout=5.0):
        self.asked.append(("short", line, round(timeout, 1)))
        return self.short

    def speak(self, behind, text=LONG, fit=None, web=False):
        """A clip cut now that the voice will start `behind` s behind its moment."""
        part = self.clauses.push(text, ("elevenlabs", "v", "m", "ro"), behind, due=0.0)
        opts = self.tts._tts_opts({"tts_provider": "elevenlabs"}, "ro")
        meta = {"fit": fit, "web": web}
        return [json.loads(x) for x in self.tts._clause_tts_lines(part, opts, meta)], part

    def said(self):
        return [t for t, _ in self.synth]

    def kinds(self):
        return [a[0] for a in self.asked]

    def test_on_time_the_clip_is_said_as_cut_and_luna_scores_it_for_the_record(self):
        out, _ = self.speak(3.0)
        self.assertEqual(self.said(), [LONG])
        self.assertEqual(self.kinds(), ["imp"])
        self.assertEqual(out[-1], {"type": "note", "chars": len(LONG), "behind": 3.0, "imp": 2.5})
        self.assertEqual([x["type"] for x in out], ["audio_chunk", "audio_chunk", "note"])

    def test_behind_a_long_clip_is_said_shorter_and_its_note_says_so(self):
        out, part = self.speak(8.0)
        self.assertEqual(self.said(), [SHORT])
        self.assertEqual(self.kinds(), ["imp", "short"])
        self.assertEqual(out[-1], {"type": "note", "chars": len(LONG), "behind": 8.0, "ms": 1200, "now": len(SHORT),
                                   "said": SHORT, "imp": 2.5})
        self.assertAlmostEqual(part.speech_s, len(SHORT.split()) / vc.SPEECH_WPS)
        self.assertAlmostEqual(self.asked[1][2], 8.0 - vc.FIRST_AUDIO_S)   # the time left for the answer

    def test_a_short_clip_is_not_sent_to_be_shortened(self):
        self.speak(8.0, text="Amin, da?")
        self.assertEqual(self.said(), ["Amin, da?"])
        self.assertEqual(self.kinds(), ["imp"])

    def test_far_behind_a_clip_that_matters_little_is_left_out(self):
        self.imp = 0.9
        out, part = self.speak(14.0)
        self.assertEqual(self.said(), [])
        self.assertEqual(out, [{"type": "note", "chars": len(LONG), "behind": 14.0, "imp": 0.9, "left": True}])
        self.assertEqual(part.speech_s, 0.0)
        self.assertEqual(self.kinds(), ["imp"])

    def test_far_behind_one_that_matters_is_said_shorter(self):
        out, _ = self.speak(14.0)
        self.assertEqual(self.said(), [SHORT])
        self.assertEqual(out[-1]["imp"], 2.5)

    def test_no_opinion_means_it_is_spoken(self):
        self.imp = None
        out, _ = self.speak(14.0)
        self.assertEqual(self.said(), [SHORT])
        self.assertNotIn("imp", out[-1])

    def test_whatever_the_shortener_does_the_voice_still_speaks(self):
        self.short = (None, {"ms": 900, "why": "checked out"})
        out, _ = self.speak(8.0)
        self.assertEqual(self.said(), [LONG])
        self.assertEqual(out[-1], {"type": "note", "chars": len(LONG), "behind": 8.0, "ms": 900, "why": "checked out",
                                   "imp": 2.5})
        with mock.patch.object(self.tts, "_fit", side_effect=RuntimeError("bug")):
            out, _ = self.speak(8.0)
        self.assertEqual(self.said(), [LONG, LONG])
        self.assertEqual(out[-1], {"type": "note", "chars": len(LONG)})

    def test_a_shortener_that_keeps_failing_is_told_once(self):
        told = []
        self.tts.on_shorten_trouble = told.append
        self.short = (None, {"ms": 5000, "why": "AuthenticationError"})
        for _ in range(4):
            self.speak(8.0)
        self.assertEqual(told, ["AuthenticationError"])
        self.short = (None, {"why": "checked out"})                # turned away is not trouble
        self.tts._shorten_fails[0] = 0
        for _ in range(4):
            self.speak(8.0)
        self.assertEqual(told, ["AuthenticationError"])

    # ---- Settings › Voice › When behind ----------------------------------------------------------
    def test_late_the_server_neither_asks_nor_changes_anything(self):
        out, _ = self.speak(14.0, fit="late")
        self.assertEqual(self.said(), [LONG])
        self.assertEqual(self.asked, [])
        self.assertEqual(out[-1], {"type": "note", "chars": len(LONG), "behind": 14.0})

    def test_luna_leaves_out_what_matters_little_and_never_shortens(self):
        out, _ = self.speak(8.0, fit="luna")
        self.assertEqual(self.said(), [LONG])
        self.assertEqual(self.kinds(), ["imp"])
        self.imp = 0.9
        out, _ = self.speak(14.0, fit="luna")
        self.assertTrue(out[-1]["left"])
        self.assertEqual(self.said(), [LONG])

    def test_off_on_the_server_means_late_whatever_the_page_says(self):
        with mock.patch.object(self.tts.voice_shorten, "ON", False):
            self.speak(14.0, fit="condense")
        self.assertEqual(self.said(), [LONG])
        self.assertEqual(self.asked, [])

    def test_an_unknown_choice_is_the_default(self):
        self.speak(8.0, fit="bogus")
        self.assertEqual(self.said(), [SHORT])

    # ---- the recording and the website get every clip whole ----------------------------------------
    def test_said_shorter_the_recording_gets_it_whole_and_not_the_shorter_one(self):
        self.rec.enabled = True
        self.speak(8.0)
        self.assertEqual(self.synth, [(SHORT, False)])                # the room's line is not recorded
        self.assertEqual([a for a in self.asked if a[0] == "whole"], [("whole", LONG)])
        audio, kw = self.rec.added[0]
        self.assertEqual((audio, kw["text"], kw["heard"]), (b"whole:" + LONG.encode(), LONG, SHORT))
        self.assertEqual(self.wholes, [])                             # no website

    def test_left_out_the_recording_still_gets_it(self):
        self.rec.enabled, self.imp = True, 0.9
        self.speak(14.0)
        self.assertEqual(self.said(), [])
        self.assertEqual([(kw["text"], kw["heard"]) for _, kw in self.rec.added], [(LONG, "")])

    def test_the_website_gets_it_whole_in_its_place_and_the_room_lines_are_marked(self):
        out, _ = self.speak(8.0, web=True)
        self.assertEqual(out[0]["type"], "whole")
        token = out[0]["token"]
        self.assertTrue(all(x.get("room") for x in out if x["type"] == "audio_chunk"))
        self.assertEqual(self.wholes, [(token, b"whole:" + LONG.encode())])
        self.assertEqual(self.rec.added, [])                          # the recording was off

    def test_said_as_cut_nothing_is_made_twice(self):
        self.rec.enabled = True
        out, _ = self.speak(3.0, web=True)
        self.assertEqual(self.synth, [(LONG, True)])
        self.assertEqual(self.pool.calls, [])
        self.assertFalse(any(x.get("room") for x in out))

    def test_a_failed_whole_clip_still_frees_the_websites_place(self):
        def broken(text, stats=None, **opts):
            raise RuntimeError("quota")
            yield b""
        with mock.patch.object(self.tts, "synthesize_stream", broken):
            out, _ = self.speak(8.0, web=True)
        self.assertEqual(self.wholes, [(out[0]["token"], b"")])
        self.assertEqual(self.said(), [SHORT])

    def test_a_score_still_on_its_way_holds_nothing(self):
        # The score after a clip is only for the record: the clip, the caption's next clip and its end
        # (the website's audio, the row's end time) never wait for it.
        slow = mock.Mock()
        slow.result = mock.Mock(side_effect=TimeoutError())
        with mock.patch.object(self.tts._SCORES, "submit", return_value=slow):
            out, _ = self.speak(3.0)
        self.assertEqual(self.said(), [LONG])
        self.assertEqual(out[-1], {"type": "note", "chars": len(LONG), "behind": 3.0})
        slow.result.assert_called_once_with(timeout=0)

    def test_the_whole_clip_takes_no_slot_from_the_live_voice(self):
        # Every live slot taken: the whole clip is still made (it would wait forever for a slot).
        full = threading.BoundedSemaphore(1)
        full.acquire()
        self.rec.enabled = True
        with mock.patch.object(self.tts, "TTS_SEM", full):
            t = threading.Thread(target=self.speak, args=(8.0,), kwargs={"web": True}, daemon=True)
            t.start()
            t.join(5)
        self.assertFalse(t.is_alive())
        self.assertEqual([kw["text"] for _, kw in self.rec.added], [LONG])
