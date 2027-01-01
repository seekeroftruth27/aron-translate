"""The Model writes every line at the pieces Soniox cuts (Pace on Soniox, the Router off), and what happens with a
line that it is late with, or fails: aron/pipeline/router.py. The Router's own lines go the same way, and so do the
units of any other Pace: aron/pipeline/pump.py."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_pipeline import Box, src, xl                                # noqa: E402
from aron.pipeline.router import Answers, brief, untranslated         # noqa: E402

QUICK = 500                        # what the Model takes when all is well


class Line(Box):
    """A service on a clock: its timers ring as it goes (pass_). The Model is "m", its backup "b"."""

    def __init__(self, **cfg):
        self.due, self.n = {}, 0
        super().__init__(**{"every": True, "model": "m", "backups": {"en": "b", "ro": "b"}, "join_judge": "on", "mark_models": ["m"], **cfg})
        self.do("open", base=0.0)                                        # its place in the audio is told, as in a live service

    def do(self, what, **data):
        got = super().do(what, **data)
        for e in got:
            if e[0] == "timer":
                self.n += 1
                self.due[e[1]] = (self.now + e[2], self.n)
            elif e[0] == "cancel":
                self.due.pop(e[1], None)
        return got

    def pass_(self, ms):
        end = self.now + ms
        while self.due and min(self.due.values())[0] <= end:
            name = min(self.due, key=self.due.get)
            self.now = self.due.pop(name)[0]
            self.do("timer", name=name)
        self.now = end

    def says(self, en, ro=None):
        """Soniox has a segment: the preacher's words, and what it makes of them."""
        self.hear(src(ro or f"[{en}]"), xl(en))

    def asked(self):
        """[(call, whom, what)] of every line that was sent on."""
        return [(call, body["model"], body) for call, what, body in self.of("ask") if what == "translate"]

    def whom(self):
        return [m for _, m, _ in self.asked()]

    def answers(self, text, call=None, **more):
        """The newest one asked says it, or `call`."""
        self.answer({"text": text, **more} if isinstance(text, str) else text, call or self.asked()[-1][0])

    def settled(self, n=3):
        """The Model has been quick for a while."""
        for i in range(n):
            self.says(f"Line {i}.")
            self.pass_(QUICK)
            self.answers(f"Line {i}, by m.")
        self.fx.clear()
        return self

    def row(self, n=-1):
        return self.p.lines[n]


class NobodyIsAskedFirst(unittest.TestCase):
    def test_every_line_goes_to_the_model_as_it_comes(self):
        b = Line()
        b.says("One", ro="Una")
        self.assertEqual(b.of("ask"), [(1, "translate", {"text": "Una", "target_lang": "en", "model": "m", "tts": False, "pair": ["en", "ro"], "conf": [.99]})])
        self.assertEqual(b.caps(), [])                                  # Soniox's own is not shown meanwhile
        b.says("Two.", ro="Două.")                                      # it waits for its turn: it is told what the screen says
        self.assertEqual((len(b.asked()), b.p.waiting()), (1, 1))
        b.pass_(QUICK)
        b.answers("The first,")
        self.assertEqual(b.asked()[1][2]["flagged"], {"before": {"text": "The first,", "mark": ",", "quote": False}})
        b.pass_(QUICK)
        b.answers("the second.", mark=",")
        self.assertEqual(b.caps(), ["The first,", "the second."])
        self.assertEqual([x for x in b.of("ask") if x[1] != "translate"], [])         # nothing of Luna

    def test_what_is_kept_of_it(self):
        b = Line()
        b.says("One.", ro="Una.")
        b.pass_(QUICK)
        b.answers("The first one.")
        j = b.row()
        self.assertEqual((j["tgt"], j["by"], j["why"], j["soniox_en"], j["hold_ms"]), ("The first one.", "m", "every", "One.", QUICK))
        self.assertEqual([k for k in ("route", "late") if k in j], [])
        self.assertNotIn("by", j["packets"][0])                         # the page names who wrote a line only where it was not the Model
        self.assertEqual(b.of("history"), [({"src": "Una.", "tgt": "The first one.", "target_lang": "en", "pair": ["en", "ro"]},)])
        self.assertEqual(b.of("reason"), [("every",)])

    def test_it_can_be_corrected_with_a_click(self):
        b = Line()
        b.says("One.")
        b.answers("The furst one.")
        b.do("edit", cap="s1", text="The first one.")
        self.assertEqual((b.caps(), b.row()["tgt"]), (["The first one."], "The first one."))

    def test_the_router_says_nothing_of_such_a_line_when_it_is_turned_on(self):
        b = Line()
        b.says("One.")
        b.do("set", every=False, router=True)                           # the same line before the wall: what is in it goes on
        self.assertEqual(b.caps(), [])
        b.answers("The first one.")
        b.says("Two.")
        self.assertEqual((b.caps(), b.of("ask")[-1][1], b.p.router.tally["checks"]), (["The first one."], "route", 1))

    def test_from_another_pace_and_back(self):
        """What is on its way goes up, and the next begins after it: nothing twice, nothing lost (HandedOver has more)."""
        b = Line()
        b.says("One.")
        b.do("set", every=False, pace=1)
        self.assertEqual(b.caps(), ["One."])                            # the Pace rule cuts from here: the line goes up as Soniox had it
        self.assertNotIn("route", b.row())
        self.assertEqual(b.of("drop"), [(1,)])

    def test_a_segment_without_words_of_its_own_keeps_its_place(self):
        b = Line()
        b.says("One.")
        b.hear(xl("more"))
        self.assertEqual((len(b.asked()), b.caps()), (1, []))
        b.answers("The first one.")
        self.assertEqual(b.caps(), ["The first one", "more"])

    def test_a_question_stays_one(self):
        """The next line's Model says only that a sentence ends there."""
        b = Line()
        b.says("Is it so?")
        b.answers("Is it so?")
        b.says("It is.")
        b.answers("It is.", mark=".")
        self.assertEqual(b.caps(), ["Is it so?", "It is."])

    def test_with_several_languages_each_in_its_own_stream(self):
        b = Line(langs=["ro", "en", "hu"], heard=["ro", "en", "hu"], targets_only=True, sx_targets=["en", "hu"], shared_target="en", backups={"en": "b", "hu": "c"})
        self.assertEqual((b.p.sx_langs(), b.p.cfg.by_segments(), b.p.cfg.soniox_cuts()), (["en", "hu"], False, True))
        for lang in ("en", "hu"):
            b.p.sx[lang].router.commit("Una.", f"One {lang}.", b.p.row_at(None), [], None, lang, [], "ro")
        b.do("tap", tap=9)
        self.assertEqual([(m, body["target_lang"]) for _, m, body in b.asked()], [("m", "en"), ("m", "hu")])
        b.pass_(3000)
        self.assertEqual([(m, body["target_lang"]) for _, m, body in b.asked()][4:], [("b", "en"), ("c", "hu")])


class HeadStart(unittest.TestCase):
    """The Model is asked when a segment's words are final, not when Soniox's translation of them is there."""

    def test_it_does_not_wait_for_sonioxs_translation(self):
        b = Line().settled()
        b.hear(src("Una."))
        (call, _, body), = b.asked()
        self.assertEqual((body["text"], body["target_lang"], body["flagged"]["before"]["text"]), ("Una.", "en", "Line 2, by m."))
        b.wait(40)
        b.hear(xl("One."))
        self.assertEqual((len(b.asked()), b.of("drop")), (1, []))       # it is the line's own request
        b.pass_(QUICK - 40)
        b.answers("One, by m.", call)
        self.assertEqual((b.caps(), b.row()["by"], b.row()["hold_ms"], b.row()["soniox_en"]), (["One, by m."], "m", QUICK - 40, "One."))
        self.assertIn(("mt", QUICK), b.of("lat"))                       # what the Model took, from when it was asked
        self.assertEqual([x for x in b.of("lat") if x[0] == "sxmt"], [])      # nobody waited for it: it is no part of the way

    def test_words_that_come_after_all_are_asked_with_them(self):
        """One segment in a hundred has its words in two messages."""
        b = Line().settled()
        b.hear(src("Una"))
        b.wait(20)
        b.hear(src("și două."))
        (first, _, _), (whole, _, body) = b.asked()
        self.assertEqual((body["text"], b.of("drop")), ("Una și două.", [(first,)]))
        b.wait(20)
        b.hear(xl("One and two."))
        self.assertEqual(len(b.asked()), 2)
        b.answers("One and two, by m.", whole)
        self.assertEqual(b.caps(), ["One and two, by m."])

    def test_a_request_the_line_would_not_make_is_not_its_own(self):
        b = Line().settled()
        b.hear(src("Una."))
        b.do("edit", cap=b.p.last.id, text="Another line.")             # the screen says something else meanwhile
        b.hear(xl("One."))
        (first, _, _), (_, _, body) = b.asked()
        self.assertEqual((body["flagged"]["before"]["text"], b.of("drop")), ("Another line.", [(first,)]))

    def test_behind_another_it_waits_for_that_one(self):
        b = Line().settled()
        b.hear(src("Una."))
        b.hear(xl("One."))
        b.wait(100)
        b.hear(src("Două."))
        b.hear(xl("Two."))
        self.assertEqual([body["text"] for _, _, body in b.asked()], ["Una."])
        b.answers("One, by m.")
        self.assertEqual([body["text"] for _, _, body in b.asked()], ["Una.", "Două."])
        self.assertEqual(b.asked()[1][2]["flagged"]["before"]["text"], "One, by m.")

    def test_an_answer_before_the_translation_goes_up_with_it(self):
        b = Line().settled()
        b.hear(src("Una."))
        b.pass_(QUICK)
        b.answers("One, by m.")
        self.assertEqual(b.caps(), [])                                  # its row is made when Soniox has closed it
        b.hear(xl("One."))
        self.assertEqual((b.caps(), len(b.asked()), b.p.router.idle()), (["One, by m."], 1, True))
        b.pass_(9000)
        self.assertEqual((len(b.asked()), b.due), (1, {}))

    def test_an_error_before_the_translation_too(self):
        b = Line().settled()
        b.hear(src("Una."))
        b.answers({"error": "HTTP 500"})
        b.hear(xl("One."))
        self.assertEqual(b.whom(), ["m", "b"])
        b.answers("One, by b.")
        self.assertEqual((b.caps(), b.row()["late"]["why"]), (["One, by b."], "HTTP 500"))

    def test_late_is_counted_from_when_it_was_asked(self):
        b = Line().settled()
        b.hear(src("Una."))
        b.pass_(150)
        b.hear(xl("One."))
        b.pass_(849)
        self.assertEqual(b.whom(), ["m"])
        b.pass_(1)
        self.assertEqual(b.whom(), ["m", "m"])
        b.pass_(1000)
        self.assertEqual(b.whom(), ["m", "m", "b"])
        b.answers("One, by b.")
        self.assertEqual(b.row()["late"], {"of": "m", "again": 1000, "backup": 2000})

    def test_where_the_model_is_ill_the_backup_is_asked_with_the_line(self):
        b = Line().settled()
        for i in range(2):
            b.says(f"Late {i}.")
            b.pass_(4000)
        b.fx.clear()
        b.hear(src("Una."))
        self.assertEqual(b.whom(), ["m"])
        b.hear(xl("One."))
        self.assertEqual(b.whom(), ["m", "b"])

    def test_what_ends_it(self):
        """Its line never comes, or is another's to write: it is not waited for."""
        for name, end in {"the Mic is muted": lambda b: b.do("mic", mode="muted"), "another Pace": lambda b: b.do("set", every=False, pace=1),
                          "the Router is turned on": lambda b: (b.do("set", router=True, every=False), b.hear(xl("One.")))}.items():
            with self.subTest(name):
                b = Line().settled()
                b.hear(src("Una."))
                (call, _, _), = b.asked()
                end(b)
                self.assertIn((call,), b.of("drop"))
                self.assertIsNone(b.p.router._ahead)

    def test_another_model_is_picked_meanwhile(self):
        b = Line().settled()
        b.hear(src("Una."))
        b.do("set", model="n")
        b.hear(xl("One."))
        self.assertEqual(b.whom(), ["m", "n"])

    def test_not_with_ears_which_are_told_of_a_line_once_it_is_cut(self):
        b = Line(ears=["gemini"])
        b.hear(src("Una."))
        self.assertEqual(b.asked(), [])
        b.wait(40)
        b.hear(xl("One."))
        self.assertEqual((b.asked()[0][2]["packets"], b.of("lat")[-1]), ([b.row()["seq"]], ("sxmt", 40)))

    def test_nor_where_the_router_asks_or_soniox_writes(self):
        for cfg in ({"every": False, "router": True}, {"every": False, "model": "none-fast"}):
            b = Line(**cfg)
            b.hear(src("Una."))
            self.assertEqual(b.of("ask"), [])

    def test_a_pair_goes_into_the_other_one(self):
        b = Line(targets_only=True, sx_targets=[], heard=["en", "ro"])
        self.assertTrue(b.p.cfg.two_way())
        for ro, en, to in (("Una.", "One.", "en"), ("Two.", "Două.", "ro")):
            b.hear(src(ro, "ro" if to == "en" else "en"))
            self.assertEqual(b.asked()[-1][2]["target_lang"], to)
            b.hear(xl(en, to))
            b.answers(en)
        self.assertEqual((len(b.asked()), b.of("drop")), (2, []))

    def test_each_of_several_languages_has_its_own(self):
        b = Line(langs=["ro", "en", "hu"], heard=["ro", "en", "hu"], targets_only=True, sx_targets=["en", "hu"], shared_target="en", backups={})
        words = src("Una.", translation_status="original")
        b.hear(words)                                                   # the first shares the stream of the original
        b.do("lane_soniox", lang="hu", msg={"tokens": words})
        self.assertEqual([body["target_lang"] for _, _, body in b.asked()], ["en", "hu"])
        b.hear(xl("One."))
        b.do("lane_soniox", lang="hu", msg={"tokens": xl("Egy.", "hu")})
        self.assertEqual((len(b.asked()), b.of("drop")), (2, []))
        for (call, _, body), text in zip(b.asked(), ("One, by m.", "Egy, by m.")):
            b.answers(text, call)
        self.assertEqual(sorted(b.caps()), ["Egy, by m.", "One, by m."])


class Late(unittest.TestCase):
    """The Model does not answer as it usually does."""

    def test_how_long_a_line_waits(self):
        a = Answers()
        self.assertEqual(a.patience("m"), (1200, 3400))                 # until it is known
        for ms in (500, 520, 9000):                                     # one that is late does not make it slow
            a.took("m", ms)
        self.assertEqual(a.patience("m"), (1040, 3240))
        self.assertEqual(a.patience("m", 700), (1740, 3940))            # the ears are waited for first
        for ms in [100] * 9:
            a.took("m", ms)
        self.assertEqual(a.patience("m")[0], 800)
        for ms in [5000] * 15:
            a.took("m", ms)
        self.assertEqual(a.patience("m")[0], 2000)
        self.assertEqual(a.patience("another")[0], 1200)

    def test_at_twice_its_usual_time_it_is_asked_again(self):
        b = Line().settled()
        b.says("One.", ro="Una.")
        b.pass_(999)
        self.assertEqual(b.whom(), ["m"])
        b.pass_(1)
        self.assertEqual(b.whom(), ["m", "m"])
        (first, _, body), (again, _, same) = b.asked()
        self.assertEqual(body, same)
        b.pass_(400)
        b.answers("The first one.", again)
        self.assertEqual((b.caps(), b.of("drop")), (["The first one."], [(first,)]))
        self.assertEqual((b.row()["by"], b.row()["late"], b.row()["hold_ms"]), ("m", {"of": "m", "again": 1000}, 1400))
        self.assertEqual((b.p.router.tally["again"], b.p.router.tally["backup"], b.of("trouble")), (1, 0, []))
        self.assertEqual(b.answer({"text": "late"}, first), [])         # and is not heard any more
        b.pass_(9000)
        self.assertEqual((b.whom(), b.due), (["m", "m"], {}))

    def test_or_the_first_one_comes_after_all(self):
        b = Line().settled()
        b.says("One.")
        b.pass_(1200)
        first, again = (x[0] for x in b.asked())
        b.answers("The first one.", first)
        self.assertEqual((b.caps(), b.of("drop")), (["The first one."], [(again,)]))

    def test_a_second_later_another_model_is(self):
        b = Line().settled()
        b.says("One.", ro="Una.")
        b.pass_(2000)
        self.assertEqual(b.whom(), ["m", "m", "b"])
        self.assertEqual(b.asked()[2][2], {"text": "Una.", "target_lang": "en", "model": "b", "tts": False, "pair": ["en", "ro"], "conf": [.99], "backup": True})
        self.assertEqual(b.of("light")[-1], ("held", "m is late with the last line sent on: b writes it"))
        b.pass_(500)
        b.answers("One, by b.")
        j = b.row()
        self.assertEqual((b.caps(), j["by"], j["late"], len(b.of("drop"))), (["One, by b."], "b", {"of": "m", "again": 1000, "backup": 2000}, 2))
        self.assertEqual(j["packets"][-1]["by"], "b")                   # it was another: the page says so
        self.assertEqual(b.of("history")[-1][0]["tgt"], "One, by b.")
        self.assertEqual(b.p.router.tally["backup"], 1)

    def test_a_backup_that_sets_marks_is_asked_for_them_too(self):
        for models, told in ((["m"], None), (["m", "b"], {"before": {"text": "Line 2, by m.", "mark": ".", "quote": False}})):
            b = Line(mark_models=models).settled()
            b.says("One.")
            b.pass_(2000)
            self.assertEqual(b.asked()[2][2].get("flagged"), told)
            self.assertIn("before", b.asked()[0][2]["flagged"])

    def test_nobody_answers_and_soniox_has_it(self):
        b = Line().settled()
        b.says("One.")
        b.pass_(3199)
        self.assertEqual(b.caps(), [])
        b.pass_(1)
        self.assertEqual((b.caps(), b.row()["by"], b.row()["late"]), (["One."], "Soniox", {"of": "m", "again": 1000, "backup": 2000, "why": "late"}))
        self.assertNotIn("route", b.row())
        self.assertEqual((len(b.of("drop")), b.due, b.p.router.tally["mtFail"]), (3, {}, 1))

    def test_those_behind_it_go_after_it(self):
        b = Line().settled()
        b.says("One.")
        b.says("Two.")
        b.pass_(1500)
        b.answers("The first one.")
        self.assertEqual((b.caps(), b.whom()), (["The first one."], ["m", "m", "m"]))
        b.pass_(QUICK)
        b.answers("The second one.")
        self.assertEqual(b.caps(), ["The first one.", "The second one."])

    def test_without_another_there_is_only_the_model(self):
        b = Line(backups={}).settled()
        b.says("One.")
        b.pass_(3200)
        self.assertEqual((b.whom(), b.caps(), b.of("light")[-1]), (["m", "m"], ["One."], ("held", "m ran past 2.2 s on the last line sent on; Soniox kept")))


class Unfit(unittest.TestCase):
    """It answers, and that is no caption: another is asked at once."""

    def test_an_error_nothing_a_mark_or_the_words_as_they_were_said(self):
        for said, why in (({"error": "HTTP 500"}, "HTTP 500"), (None, "no answer"), ("", "said nothing"), ("…", "only a mark"),
                          ("și urmez calea", "not translated"), ({"text": "", "clue_dropped": True}, "ran past the caption"),
                          ({"text": "and so on and on", "runaway": True}, "ran past the caption")):
            with self.subTest(why=why):
                b = Line().settled()
                b.says("And I follow the path", ro="și urmez calea")
                b.pass_(300)
                b.answers(said)
                self.assertEqual((b.whom(), b.caps()), (["m", "b"], []))
                b.pass_(400)
                b.answers("And I follow the way")
                self.assertEqual((b.caps(), b.row()["by"], b.row()["late"]), (["And I follow the way"], "b", {"of": "m", "why": why, "backup": 300}))
                self.assertEqual(b.due, {})

    def test_neither_has_one(self):
        b = Line().settled()
        b.says("And I follow the path", ro="și urmez calea")
        b.answers("și urmez calea")
        b.answers({"error": "overloaded"})
        self.assertEqual((b.caps(), b.row()["by"], b.whom()), (["And I follow the path"], "Soniox", ["m", "b"]))

    def test_the_models_other_try_is_still_waited_for(self):
        b = Line().settled()
        b.says("One.")
        b.pass_(1100)
        first, again = (x[0] for x in b.asked())
        b.answers({"error": "HTTP 500"}, first)
        self.assertEqual(b.whom(), ["m", "m", "b"])
        b.answers("The first one.", again)
        self.assertEqual((b.caps(), b.row()["by"], len(b.of("drop"))), (["The first one."], "m", 1))

    def test_a_name_stays_as_it_was_said(self):
        """Two models leave the words alone: they are not left over."""
        b = Line().settled()
        b.says("Alexander Cuza John", ro="Alexandru Ioan Cuza")
        b.answers("Alexandru Ioan Cuza")
        b.answers("Alexandru Ioan Cuza")
        self.assertEqual((b.caps(), b.row()["by"]), (["Alexandru Ioan Cuza"], "m"))

    def test_what_is_left_untranslated(self):
        for text, said, theirs, left in (("Amin.", "Amin.", "Amen.", True), ("Amen.", "Amen.", "Amen.", False), ("Amen.", "Amin.", "Amen.", False),
                                         ("care este.", "care este.", "that is.", True), ("am compus colinde cu argint și aur", "am compus cântări din alea cu argint și aur,",
                                                                                         "we composed those songs with silver and gold,", True),
                                         ("Maria, Marta", "Maria, Marta", "Maria, Marta", False), ("John 3:16", "Ioan 3:16", "John 3:16", False), ("", "Una", "One", False)):
            self.assertEqual(untranslated(text, said, theirs), left, text)


    def test_what_went_wrong_is_kept_in_a_few_words_and_no_key_with_them(self):
        b = Line().settled()
        b.says("One.")
        b.answers({"error": "OpenAI API: HTTP 401: Incorrect API key provided: sk-proj-a*****************0000. You can find your API key at https://platform.openai.com"})
        b.answers("One, by b.")
        self.assertEqual(b.row()["late"]["why"], "OpenAI API: HTTP 401: Incorrect API key provided: (hidden). You can find your API key at h")
        for text in ("HTTP 401: sk-abcdefghijkl is wrong", "HTTP 401: AIzaSyA1234567 is wrong", "HTTP 401: abc****xyz is wrong"):
            self.assertEqual(brief(text), "HTTP 401: (hidden) is wrong")
        self.assertEqual((brief("skipped a line"), brief(None)), ("skipped a line", "null"))


class Ill(unittest.TestCase):
    """Late or failing line after line."""

    def ill(self, n=2, **cfg):
        b = Line(**cfg).settled()
        for i in range(n):
            b.says(f"Late {i}.")
            b.pass_(1000 if i else 2000)
            b.answers(f"Late {i}, by b.")
        return b

    def test_the_line_after_a_late_one_waits_a_second_less(self):
        b = self.ill(1)
        b.fx.clear()
        b.says("One.")
        b.pass_(999)
        self.assertEqual(b.whom(), ["m"])
        b.pass_(1)
        self.assertEqual((b.whom(), b.of("trouble")), (["m", "m", "b"], [("m", "late", "b")]))
        b.pass_(400)
        b.answers("One, by m.", b.asked()[1][0])                         # and if the Model's other try is quicker after all, it is its own
        self.assertEqual((b.caps(), b.row()["by"], b.row()["late"], b.due), (["One, by m."], "m", {"of": "m", "again": 1000, "backup": 1000}, {}))

    def test_from_the_third_line_on_both_are_asked_at_once(self):
        b = self.ill()
        self.assertEqual(b.of("trouble"), [("m", "late", "b")])          # said once
        b.fx.clear()
        b.says("One.")
        self.assertEqual(b.whom(), ["m", "b"])
        b.pass_(450)
        b.answers("One, by b.")
        self.assertEqual((b.caps(), b.of("drop"), b.row()["late"]), (["One, by b."], [], {"of": "m", "backup": 0}))
        b.pass_(1050)                                                    # it was still listened for: no better
        self.assertEqual((b.of("drop"), b.of("trouble"), b.due), ([(b.asked()[0][0],)], [], {}))

    def test_until_it_answers_in_time_again(self):
        b = self.ill()
        b.fx.clear()
        b.says("One.")
        model, backup = (x[0] for x in b.asked())
        b.pass_(400)
        b.answers("One, by b.", backup)
        b.pass_(100)
        b.answers("One, by m.", model)
        self.assertEqual((b.caps(), b.of("trouble")), (["One, by b."], [("m", "", "")]))      # what is up stays
        self.assertEqual(len(b.of("history")), 1)                        # and is what the next is told
        b.fx.clear()
        b.says("Two.")
        self.assertEqual(b.whom(), ["m"])

    def test_or_is_first(self):
        b = self.ill()
        b.fx.clear()
        b.says("One.")
        b.pass_(400)
        b.answers("One, by m.", b.asked()[0][0])
        self.assertEqual((b.caps(), b.row()["by"], b.of("drop"), b.of("trouble")), (["One, by m."], "m", [(b.asked()[1][0],)], [("m", "", "")]))

    def test_with_nobody_answering_the_captions_keep_up(self):
        """OpenAI and the other are gone, or this computer's network: a line has 1.5 s, and one comes every two or so."""
        b = self.ill(0)
        for i in range(2):
            b.says(f"Late {i}.")
            b.pass_(3200)
        b.fx.clear()
        b.says("One.")
        b.pass_(1500)
        self.assertEqual((b.caps(), b.whom(), b.due), (["One."], ["m", "b"], {}))
        b = Line(backups={}).settled()
        for i in range(2):
            b.says(f"Late {i}.")
            b.pass_(3200)
        self.assertEqual(b.of("trouble"), [("m", "late", "Soniox")])
        b.fx.clear()
        b.says("One.")
        b.pass_(1500)
        self.assertEqual((b.caps(), b.whom()), (["One."], ["m"]))

    def test_errors_count_and_what_it_says_does_not(self):
        b = Line().settled()
        for _ in range(3):                                               # it answers: what came was only no caption
            b.says("Amen.", ro="Amin.")
            b.answers("Amin.")
            b.answers("Amen.")
        self.assertEqual(b.of("trouble"), [])
        for _ in range(2):
            b.says("One.")
            b.answers({"error": "HTTP 401: no such key"})
            b.answers("One, by b.")
        self.assertEqual(b.of("trouble"), [("m", "HTTP 401: no such key", "b")])

    def test_one_late_line_between_good_ones_is_nothing(self):
        b = Line().settled()
        for _ in range(4):
            b.says("Late.")
            b.pass_(2000)
            b.answers("Late, by b.")
            b.says("One.")
            b.answers("One, by m.")
        self.assertEqual(b.of("trouble"), [])

    def test_another_model_is_picked_or_a_service_begins(self):
        b = self.ill()
        b.fx.clear()
        b.do("set", model="n")
        self.assertEqual(b.of("trouble"), [("m", "", "")])
        b = self.ill()
        b.do("start")
        b.do("open")
        b.fx.clear()
        b.says("One.")
        self.assertEqual(b.whom(), ["m"])


class TheRoutersToo(unittest.TestCase):
    """A doubtful line waits no longer than any other."""

    def test_its_clue_is_the_models_alone(self):
        b = Line(every=False, router=True)
        b.says("One.", ro="Una.")
        b.answer({"route": True, "why": "misheard", "bad": .9})
        b.pass_(1200)
        b.pass_(1000)
        self.assertEqual(b.whom(), ["m", "m", "b"])
        self.assertEqual([x[2].get("flagged") for x in b.asked()], [{"en": "One.", "why": "misheard"}] * 2 + [None])
        b.answers("The first one.")
        self.assertEqual((b.row()["by"], b.row()["why"], b.row()["route"]["why"], b.row()["packets"][0]["by"]), ("b", "router-misheard", "misheard", "b"))

    def test_the_ears_are_the_models_too_and_are_waited_for_once(self):
        b = Line(every=False, router=True, ears=["gemini"])
        b.hear(src("Una", start_ms=10, end_ms=90), xl("One"))
        b.answer({"route": True, "why": "misheard"})
        b.pass_(1900)
        self.assertEqual([x[2].get("ear_wait_ms") for x in b.asked()], [700, None])
        b.pass_(1000)
        self.assertEqual(sorted(b.asked()[2][2]), ["backup", "conf", "model", "pair", "target_lang", "text", "tts"])

    def test_dots_of_a_line_that_was_doubted(self):
        b = Line(every=False, router=True)
        b.says("Mumbled.")
        b.answer({"route": True, "why": "misheard"})
        b.answers("...")
        b.answers("...")
        self.assertEqual((b.whom(), b.caps(), b.row()["by"]), (["m", "b"], ["..."], "m"))       # both say that there is nothing


class Cut(Line):
    """Another Pace: what is heard is cut into units, and the answer comes word by word."""

    def __init__(self, **cfg):
        super().__init__(**{"every": False, "langs": ["en"], "pace": 0, "min_chars": 20, **cfg})

    def says(self, ro):
        self.hear(src(ro))

    def word(self, text, call=None):
        self.do("line", call=call or self.asked()[-1][0], line={"type": "delta", "text": text})

    def final(self, text, call=None):
        call = call or self.asked()[-1][0]
        self.do("line", call=call, line={"type": "final", "text": text})
        self.do("end", call=call)

    def settled(self, n=3):
        for i in range(n):
            self.says(f"Rândul numărul {i} este gata.")
            self.pass_(QUICK)
            self.word(f"Line {i} ")
            self.final(f"Line {i} is done.")
        self.fx.clear()
        return self


ONE, TWO, THREE = "Domnul este păstorul meu.", "Nu voi duce lipsă de nimic.", "El mă paște în pășuni verzi."


class OtherPaces(unittest.TestCase):
    """Pronto, Moderato and Lento, the Router off; and with any Pace a language that Soniox does not write."""

    def test_with_no_word_at_twice_the_usual_time_it_is_asked_again(self):
        b = Cut().settled()
        b.says(ONE)
        b.pass_(999)
        self.assertEqual(b.whom(), ["m"])
        b.pass_(1)
        (first, _, body), (again, _, same) = b.asked()
        self.assertEqual((b.whom(), body), (["m", "m"], same))
        b.pass_(400)
        b.word("The Lord is ")                                           # the first to say a word has the line
        self.assertEqual((b.of("drop"), b.caps()), ([(first,)], ["The Lord is "]))
        b.word("My shepherd ", first)                                    # and the other is not heard any more
        b.final("The Lord is my shepherd.", again)
        j = b.row()
        self.assertEqual((b.caps(), j["by"], j["late"]), (["The Lord is my shepherd."], "m", {"of": "m", "again": 1000}))
        self.assertEqual((b.p.router.tally["again"], b.p.router.tally["backup"], b.of("trouble"), b.of("failed")), (1, 0, [], []))
        self.assertNotIn("by", j["packets"][0])
        b.pass_(20000)
        self.assertEqual((b.whom(), b.due, b.p.pump.calls, b.p.pump.translating), (["m", "m"], {}, {}, False))

    def test_or_the_first_one_comes_after_all(self):
        b = Cut().settled()
        b.says(ONE)
        b.pass_(1200)
        first, again = (x[0] for x in b.asked())
        b.word("The Lord ", first)
        b.final("The Lord is my shepherd.", first)
        self.assertEqual((b.caps(), b.of("drop"), b.row()["by"]), (["The Lord is my shepherd."], [(again,)], "m"))

    def test_a_second_later_another_model_is(self):
        b = Cut().settled()
        b.says(ONE)
        b.says(TWO)
        b.pass_(2000)
        self.assertEqual(b.whom(), ["m", "m", "b"])
        self.assertEqual(b.asked()[2][2], {"text": ONE, "target_lang": "en", "model": "b", "tts": False, "conf": [.99] * 4, "backup": True})
        self.assertEqual(b.of("light")[-1], ("held", "m is late with this caption: b is asked too"))
        b.pass_(500)
        b.word("The Lord ")
        self.assertEqual(len(b.of("drop")), 2)
        b.final("The Lord is my shepherd.")
        j = b.row(-2)
        self.assertEqual((b.caps(), j["by"], j["late"], j["packets"][0]["by"]), (["The Lord is my shepherd."], "b", {"of": "m", "again": 1000, "backup": 2000}, "b"))
        self.assertEqual((b.p.router.tally["backup"], b.of("trouble")), (1, []))
        self.assertEqual((b.whom()[3:], b.asked()[-1][2]["text"]), (["m"], TWO))      # the next is the Model's again

    def test_where_the_model_fails_another_is_asked_at_once(self):
        for how, why in ((lambda b: b.do("line", call=b.asked()[0][0], line={"type": "error", "error": "HTTP 500"}), "HTTP 500"),
                         (lambda b: b.answer(None, b.asked()[0][0]), "network"),
                         (lambda b: b.final(""), "said nothing"), (lambda b: b.final("…"), "said nothing")):
            with self.subTest(why=why):
                b = Cut().settled()
                b.says(ONE)
                b.pass_(300)
                how(b)
                self.assertEqual((b.whom(), b.caps(), b.p.pump.translating), (["m", "b"], [], True))
                b.pass_(400)
                b.word("The Lord ")
                b.final("The Lord is my shepherd.")
                self.assertEqual((b.caps(), b.row()["by"], b.row()["late"]), (["The Lord is my shepherd."], "b", {"of": "m", "why": why, "backup": 300}))
                b.pass_(20000)
                self.assertEqual((b.of("failed"), b.due, b.p.pump.translating), ([], {}, False))

    def test_the_models_other_try_is_still_waited_for(self):
        b = Cut().settled()
        b.says(ONE)
        b.pass_(1100)
        first, again = (x[0] for x in b.asked())
        b.answer({"error": "HTTP 500"}, first)
        self.assertEqual(b.whom(), ["m", "m", "b"])
        b.final("The Lord is my shepherd.", again)
        self.assertEqual((b.caps(), b.row()["by"], len(b.of("drop"))), (["The Lord is my shepherd."], "m", 1))

    def test_the_backup_fails_while_the_models_is_out(self):
        """In its place, for the Model was ill: then the Model was asked too. That one is waited for, and not asked a second time."""
        b = self.ill()
        b.says(THREE)
        b.pass_(1200)
        backup, model = b.asked()[0][0], b.asked()[-1][0]
        b.answer({"error": "overloaded"}, backup)
        b.pass_(900)
        self.assertEqual((b.whom(), b.of("failed")), (["b", "m", "m"], []))
        b.final("He makes me lie down.", model)
        self.assertEqual((b.caps(), b.row()["by"]), (["He makes me lie down."], "m"))
        b.pass_(20000)
        self.assertEqual((b.whom(), b.due), (["b", "m", "m"], {}))

    def test_what_it_says_is_no_failure(self):
        """It answers: what came was only no caption."""
        b = Cut().settled()
        for ro in (ONE, TWO, THREE):
            b.says(ro)
            b.final("", b.asked()[-1][0])
            b.final("Said by b.")
        self.assertEqual((b.whom(), b.of("trouble")), (["m", "b"] * 3, []))

    def test_the_ears_are_the_models(self):
        b = Cut(ears=["gemini"]).settled()
        b.hear(src(ONE, start_ms=10, end_ms=90))
        b.pass_(2000)
        first, again, backup = (x for _, _, x in b.asked())
        self.assertEqual(first, again)
        self.assertEqual((sorted(set(first) - set(backup)), sorted(set(backup) - set(first))), (["audio", "ears", "flagged", "packets", "readings"], ["backup"]))      # nor the mark: it sets none well

    def test_two_say_nothing_and_so_does_the_wall(self):
        b = Cut().settled()
        b.says(ONE)
        b.final("")
        b.final("")
        self.assertEqual((b.whom(), b.caps(), b.of("failed"), b.p.pump.translating), (["m", "b"], [""], [], False))

    def test_it_stops_in_the_middle(self):
        """The other's words take the place of its own."""
        b = Cut().settled()
        b.says(ONE)
        b.pass_(400)
        b.word("The Lord ")
        b.pass_(900)
        b.word("is ")                                                    # that was slow, and it goes on
        b.pass_(999)
        self.assertEqual(b.whom(), ["m"])
        b.pass_(1)
        self.assertEqual((b.whom(), b.caps()), (["m", "m"], ["The Lord is "]))
        b.word("My shepherd ")
        self.assertEqual((b.caps(), b.of("drop")), (["My shepherd "], [(b.asked()[0][0],)]))
        b.final("My shepherd is the Lord.")
        self.assertEqual((b.caps(), len(b.p.lines)), (["My shepherd is the Lord."], 4))

    def test_nobody_answers_and_the_next_goes(self):
        b = Cut().settled()
        b.says(ONE)
        b.says(TWO)
        b.pass_(5999)
        self.assertEqual((b.whom(), b.of("failed")), (["m", "m", "b"], []))
        b.pass_(1)
        self.assertEqual((b.whom(), len(b.of("failed")), len(b.of("drop"))), (["m", "m", "b", "m"], 1, 3))
        self.assertIn("translator stalled (4.0s) — dropped", b.of("failed")[0][1])
        j = b.row(-2)
        self.assertEqual((j["error"], j["by"], j["late"]), ("translator stalled (4.0s)", "m", {"of": "m", "again": 1000, "backup": 2000, "why": "late"}))
        b.final("I shall not want.")
        self.assertEqual(b.caps(), ["I shall not want."])

    def test_without_another_there_is_only_the_model(self):
        b = Cut(backups={}).settled()
        b.says(ONE)
        b.pass_(3000)
        self.assertEqual((b.whom(), b.of("trouble")), (["m", "m"], []))
        b.final("The Lord is my shepherd.")
        b.says(TWO)
        b.pass_(3000)
        self.assertEqual((b.whom(), b.of("trouble")), (["m"] * 4, [("m", "late", "")]))       # nobody has its lines meanwhile
        b.final("I shall not want.")
        self.assertEqual((b.caps(), b.of("trouble")[1:]), (["The Lord is my shepherd.", "I shall not want."], []))
        b.says(THREE)                                                    # it is asked all the same, and answers
        b.pass_(400)
        b.word("He makes ")
        self.assertEqual((b.whom(), b.of("trouble")[1:]), (["m"] * 5, [("m", "", "")]))

    def test_nor_after_an_error(self):
        b = Cut(backups={}).settled()
        b.says(ONE)
        b.answer({"error": "HTTP 500"})
        self.assertEqual((b.whom(), b.of("failed")), (["m"], [(4, "⚠ HTTP 500 — resending…")]))
        b.pass_(250)
        self.assertEqual(b.whom(), ["m", "m"])
        b.answer({"error": "HTTP 500"})
        self.assertIn("HTTP 500 — dropped", b.of("failed")[1][1])
        b.pass_(20000)
        self.assertEqual((b.whom(), b.due, b.p.pump.translating), (["m", "m"], {}, False))

    def ill(self, **cfg):
        b = Cut(**cfg).settled()
        for i, ro in enumerate((ONE, TWO)):
            b.says(ro)
            b.pass_(1000 if i else 2000)                                 # the second in a row waits a second less
            b.final(f"Late {i}, by b.")
        self.assertEqual((b.whom(), b.of("trouble")), (["m", "m", "b"] * 2, [("m", "late", "b")]))
        b.fx.clear()
        return b

    def test_late_twice_in_a_row_its_lines_are_the_others(self):
        b = self.ill()
        b.says(THREE)
        self.assertEqual(b.whom(), ["b", "m"])
        (one, _, body), (two, _, unseen) = b.asked()
        self.assertEqual((body["backup"], "backup" in unseen, two in b.p.pump.calls), (True, False, False))
        b.pass_(400)
        b.word("He makes ", one)
        b.final("He makes me lie down.", one)
        self.assertEqual((b.caps(), b.row()["by"], b.row()["late"]), (["He makes me lie down."], "b", {"of": "m", "backup": 0}))
        b.pass_(3000)                                                    # it was listened for: no better
        self.assertEqual((b.of("trouble"), b.due, b.p.pump.translating), ([], {}, False))

    def test_until_it_answers_in_time_again(self):
        b = self.ill()
        b.says(THREE)
        (one, _, _), (two, _, _) = b.asked()
        b.answer({"text": "Unseen."}, two)
        b.final("He makes me lie down.", one)
        self.assertEqual((b.caps(), b.of("trouble")), (["He makes me lie down."], [("m", "", "")]))
        b.fx.clear()
        b.says("Îmi înviorează sufletul acum.")
        self.assertEqual(b.whom(), ["m"])

    def test_the_other_is_late_or_fails_then(self):
        b = self.ill()
        b.says(THREE)
        b.pass_(1200)                                                    # what it usually takes is not known
        self.assertEqual(b.whom(), ["b", "m", "m"])
        b.word("He makes ")
        b.final("He makes me lie down, by m.")
        self.assertEqual((b.caps(), b.row()["by"]), (["He makes me lie down, by m."], "m"))
        b = self.ill()
        b.says(THREE)
        b.answer({"error": "overloaded"}, b.asked()[0][0])
        b.pass_(250)
        self.assertEqual(b.whom(), ["b", "m", "m"])
        b.final("He makes me lie down, by m.")
        self.assertEqual((b.caps(), b.row()["late"]), (["He makes me lie down, by m."], {"of": "m", "backup": 0, "again": 250}))
        b = self.ill()
        b.says(THREE)
        b.final("", b.asked()[0][0])                                     # or it says nothing, where the Model has not been asked
        b.pass_(250)
        self.assertEqual((b.whom(), b.caps()), (["b", "m", "m"], []))

    def test_a_language_soniox_does_not_write(self):
        """With the Router on, or Pace on Soniox: that language's captions are the Model's own way, and have the backup too."""
        for how in (dict(router=True), dict(every=True)):
            b = Cut(langs=["ro", "en", "la"], heard=["ro", "en"], targets_only=True, sx_targets=["en"], shared_target="en", backups={"en": "b", "la": "c"}, **how)
            b.says(ONE)
            la = lambda: [(m, x["text"]) for _, m, x in b.asked() if x["target_lang"] == "la"]      # noqa: E731
            self.assertEqual(la(), [("m", ONE)], how)
            b.pass_(2200)
            self.assertEqual(la(), [("m", ONE), ("m", ONE), ("c", ONE)], how)
            b.final("Dominus pastor meus.", next(n for n, m, _ in b.asked() if m == "c"))
            more = b.row()["more"]["la"]
            self.assertEqual((more["tgt"], more["by"], more["late"]), ("Dominus pastor meus.", "c", {"of": "m", "again": 1200, "backup": 2200}), how)

    def test_none_fast_is_picked_while_it_is_late(self):
        """Asked of another just now, the line is still theirs: Soniox does not hear it again beside them."""
        for waited, theirs in ((2500, True), (4100, False)):
            b = Cut().settled()
            b.says(ONE)
            b.pass_(waited)
            b.do("set", model="none-fast", backups={})
            self.assertEqual((bool(b.p.pump.calls), len(b.of("drop"))), (True, 0) if theirs else (False, 3), waited)

    def test_a_new_session_does_not_ask_again(self):
        b = Cut().settled()
        b.says(ONE)
        b.do("stop")
        b.do("start")
        b.do("open", base=9000.0)
        b.pass_(9000)
        self.assertEqual((b.whom(), b.p.pump.translating), (["m"], False))


if __name__ == "__main__":
    unittest.main()
