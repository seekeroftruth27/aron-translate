"""The mark between two captions: when it is doubted, what the Model is told of the screen, and what is done with
what it says (aron/pipeline/joins.py); Luna's question (scripts/join_judge.py); and the mark at the head of a
reply (scripts/translate_claude.py)."""
import json
import os
import random
import re
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from support import load_server, need_flask                          # noqa: E402
from test_early import Speaking                                      # noqa: E402
from test_pipeline import Box, src, xl                               # noqa: E402
from aron.pipeline import joins, quotes                              # noqa: E402
from aron.pipeline.early import after                                # noqa: E402
import join_judge as judge                                           # noqa: E402
import translate_claude as tc                                        # noqa: E402

LATE = object()                    # the answer does not come


class Room(Box):
    """The Router on. Every check comes back at once, unless it is `slow`, and so does the Model."""

    def __init__(self, **cfg):
        self.slow, self.checks, self.lines, self.score, self.why, self.writes = False, [], [], None, "", None
        super().__init__(**{"router": True, "model": "m", "join_judge": "on", **cfg})

    def do(self, what, **data):
        got = super().do(what, **data)
        for call, kind, body in self.of("ask", got):
            if kind == "route":
                self.checks.append(body)
                if not self.slow:
                    got = got + self.do("answer", call=call, data=self.check())
            elif kind == "translate":
                self.lines.append(body)
                if self.writes is not LATE:
                    m = self.writes
                    got = got + self.do("answer", call=call, data=m if m is None or isinstance(m, dict) else {"text": m[1], **({} if m[0] is None else {"mark": m[0]})})
        return got

    def check(self):
        return {"route": bool(self.why), "why": self.why, "join": self.score}

    def says(self, text, writes=None, score=None, why="", lang="en"):
        """Soniox's caption. score: Luna's of the mark before it; why: what the Router says of the line; writes: (the
        mark, the line) of the Model, should it be asked. -> the effects"""
        self.writes, self.score, self.why = writes, score, why
        n = len(self.fx)
        self.hear(src(f"[{text}]", lang="ro" if lang == "en" else "en"), xl(text, lang))
        return self.fx[n:]

    def all(self, *captions, lang="en"):
        for text in captions:
            self.says(text, lang=lang)

    def asked(self, n):
        """What the Model was told of the screen, of its n-th line."""
        return self.lines[n]["flagged"].get("before")

    def notes(self, n):
        return self.p.lines[n].get("joins")

    def fixes(self):
        return [c[1:3] for c in self.of("caption") if c[0] == "fix"]


def into(lang):
    """A room whose captions are in it."""
    return Room(langs=[lang, "ro" if lang == "en" else "en"])


class Stops(unittest.TestCase):
    """A full stop in the middle of a sentence."""

    def test_the_mark_comes_with_the_next_caption(self):
        b = Room()
        b.says("He gave them bread.")
        fx = b.says("So that none went hungry.", (",", "so that none went hungry."), score=1)
        self.assertEqual(b.caps(), ["He gave them bread,", "so that none went hungry."])
        self.assertEqual([c[:3] for c in b.of("caption", fx)], [("fix", "s1", "He gave them bread,"), ("final", "s2", "so that none went hungry.")])    # in one moment
        self.assertEqual((b.lines[0]["text"], b.lines[0]["flagged"]), ("[So that none went hungry.]", {
            "en": "So that none went hungry.", "why": "join", "before": {"text": "He gave them bread.", "mark": ".", "quote": False}}))

    def test_nothing_belongs_there(self):
        b = Room()
        b.says("He gave them bread.")
        b.says("So that none went hungry.", ("", "so that none went hungry."), score=1)
        self.assertEqual(b.caps(), ["He gave them bread", "so that none went hungry."])

    def test_it_stays(self):
        for score, writes, asked, last in ((joins.DOUBT["en"], None, 0, "So that none went hungry."), (None, None, 0, "So that none went hungry."),
                                           (1, (".", "This was so that none went hungry."), 1, "This was so that none went hungry."),
                                           (1, (None, "This was so that none went hungry."), 1, "This was so that none went hungry."),       # it does not say
                                           (1, None, 1, "So that none went hungry."), (1, {"error": "x"}, 1, "So that none went hungry.")):   # it does not answer
            with self.subTest(score=score, writes=writes):
                b = Room()
                b.says("He gave them bread.")
                b.says("So that none went hungry.", writes, score=score)
                self.assertEqual((b.caps(), len(b.lines), b.fixes()), (["He gave them bread.", last], asked, []))

    def test_an_answer_that_is_late_is_none(self):
        b = Room()
        b.says("He gave them bread.")
        b.says("So that none went hungry.", LATE, score=1)
        self.assertEqual(b.caps(), ["He gave them bread."])
        b.do("timer", name=f"call {b.of('ask')[-1][0]}")
        self.assertEqual(b.caps(), ["He gave them bread.", "So that none went hungry."])

    def test_a_doubted_line_says_what_is_before_it_too(self):
        """Whatever Luna thinks of the mark: the Model writes the line, and sees how the sentence goes on."""
        for one, writes, now in (("He gave them bread.", (",", "so that none went hungry."), "He gave them bread,"), ("He gave them bread", (".", "None went hungry."), "He gave them bread."),
                                 ("He gave them bread,", ("", "so that none went hungry."), "He gave them bread")):
            b = Room()
            b.says(one)
            b.says("So none was hungry.", writes, why="translation")
            self.assertEqual((b.caps(), b.asked(0)["text"]), ([now, writes[1]], one))
            self.assertEqual(b.lines[0]["flagged"]["why"], "translation")

    def test_a_small_letter_needs_no_question(self):
        b = Room()
        b.all("He gave them bread.", "so that none went hungry.")
        self.assertEqual((b.caps(), b.lines, "join" in b.checks[1]), (["He gave them bread", "so that none went hungry."], [], False))

    def test_two_sides_that_contradict_each_other(self):
        """A question mark, and then a small letter."""
        b = Room()
        b.says("Is it not strange?")
        b.says("that Peter knew it?", ("", "that Peter knew it?"))
        self.assertEqual((b.caps(), b.lines[0]["flagged"]["why"]), (["Is it not strange", "that Peter knew it?"], "join"))

    def test_the_model_contradicts_itself(self):
        """'It goes on', and then a word that begins a sentence: the mark that is there stays. A name may go on."""
        for line, now in (("The rest went home.", "He gave them bread."), ("“Take, eat.”", "He gave them bread."), ("Zacchaeus and his house.", "He gave them bread")):
            b = Room()
            b.says("He gave them bread.")
            b.says("The rest left.", ("", line), score=1)
            self.assertEqual(b.caps(), [now, line])
        b = Room()
        b.says("And He said to them:")
        b.says("Take this.", ("", "“Take this.”"), why="translation")
        self.assertEqual(b.caps()[0], "And He said to them:")

    def test_a_question_stays_one(self):
        """Soniox heard how he asked it."""
        for one, mark, now in (("Is this the one?", ".", "Is this the one?"), ("Is this the one.", "?", "Is this the one?"), ("What a day!", ".", "What a day!"),
                               ("Is this the one?", ",", "Is this the one,"), ("And then...", ".", "And then...")):
            b = Room()
            b.says(one)
            b.says("Go home.", (mark, "who went home." if mark == "," else "They went home."), score=1)
            self.assertEqual(b.caps()[0], now)

    def test_a_caption_kept_keeps_the_stop_before_it(self):
        """The Model left its line open where Soniox ended a sentence, and the next is Soniox's own, undoubted."""
        for score, writes, now in ((-2, None, ["They all ate.", "And they sat down."]), (None, None, ["They all ate.", "And they sat down."]),
                                   (1, (",", "and they sat down."), ["They all ate,", "and they sat down."])):
            b = Room()
            b.says("All ate.", (None, "They all ate"), why="translation")
            b.says("And they sat down.", writes, score=score)
            self.assertEqual((b.caps(), b.checks[1]["join"]["on"]), (now, "They all ate."))

    def test_in_a_script_without_capitals_too(self):
        for lang, one, left, two in (("ko", "그들이 먹었습니다.", "그들은 모두 먹었습니다", "그리고 앉았습니다."), ("hi", "सब ने खाया।", "सब ने खा लिया", "और वे बैठ गए।")):
            b = into(lang)
            b.says(one, (None, left), why="translation", lang=lang)
            b.says(two, lang=lang)
            self.assertEqual(b.caps(), [left + one[-1], two])

    def test_a_sentence_closed_by_its_verb_keeps_its_stop(self):
        """Also where the Model says that it goes on. Whose words they are it does say."""
        for left, now in ((None, "그들이 먹었습니다."), ("그들은 모두 먹었습니다", "그들은 모두 먹었습니다."), ("그들은 모두 먹었습니다,", "그들은 모두 먹었습니다.")):
            for mark in ("", ","):
                b = into("ko")
                b.says("그들이 먹었습니다.", *([(None, left)] if left else []), why="translation" if left else "", lang="ko")
                b.says("그리고 앉았습니다.", (mark, "그리고 앉았습니다."), why="translation", lang="ko")
                self.assertEqual(b.caps(), [now, "그리고 앉았습니다."], (left, mark))
        b = into("ko")
        b.says("그가 말했습니다: “다 먹었습니다.”", lang="ko")
        b.says("그리고 앉았습니다.", ("", "그리고 앉았습니다.”"), why="quote", lang="ko")
        self.assertEqual(b.caps(), ["그가 말했습니다: “다 먹었습니다.", "그리고 앉았습니다.”"])

    def test_one_that_begins_after_a_line_left_open(self):
        b = Room()
        b.says("He was young.", (None, "He was still young"), why="misheard")
        b.says("Then he grew old.", ("", "Then he grew old."), why="misheard")
        self.assertEqual(b.caps(), ["He was still young.", "Then he grew old."])

    def test_and_the_comma_or_the_colon(self):
        for theirs, new, now in (("When he was old,", "you will reach out your hands.", "When you were old,"), ("So he asked them:", "“Will you?”", "When you were old:"),
                                 ("When he was old", "you will reach out your hands.", "When you were old")):
            b = Room()
            b.says(theirs, (None, "When you were old"), why="misheard")
            b.says(new)
            self.assertEqual(b.caps(), [now, new])

    def test_dots_of_a_line_nobody_doubted_are_no_caption(self):
        b = Room()
        b.says("He gave them bread.")
        b.says("Con malo.", (".", "..."), score=1)
        self.assertEqual(b.caps()[1], "Con malo.")
        b.says("Mumbled.", ("", "..."), why="misheard")
        self.assertEqual(b.caps()[2], "...")                            # the Router's own doubt: as ever

    def test_what_the_room_has_read_never_changes(self):
        b = Room()
        b.all("One.", "Two.", "Three.")
        b.says("Four.", ("", "four"), score=1)
        self.assertEqual(b.fixes(), [("s3", "Three")])


class Asked(unittest.TestCase):
    """What Luna is shown, and when she is not asked."""

    def test_what_it_shows(self):
        b = Room()
        b.all(*(f"Caption {i}." for i in range(20)), "He gave them,", "that day,", "bread.", "So that none went hungry.")
        q = b.checks[-1]["join"]
        self.assertEqual((q["lang"], q["src_lang"], q["on"], q["on_src"]), ("en", "ro", "He gave them, that day, bread.", "[He gave them,] [that day,] [bread.]"))
        self.assertEqual((q["new"], q["new_src"]), ("So that none went hungry.", "[So that none went hungry.]"))
        self.assertEqual(q["earlier"], " ".join(f"Caption {i}." for i in range(6, 20)))
        self.assertEqual(q["ways"], [["keep", "He gave them, that day, bread. So that none went hungry."], ["comma", "He gave them, that day, bread, so that none went hungry."],
                                     ["none", "He gave them, that day, bread so that none went hungry."]])

    def test_the_one_before_is_still_at_the_router(self):
        """It is shown as Soniox wrote it."""
        b = Room()
        b.slow = True
        b.all("He gave them bread.", "So that none went hungry.")
        self.assertEqual((b.caps(), b.checks[1]["join"]["on"]), ([], "He gave them bread."))
        b.slow, b.writes = False, (",", "so that none went hungry.")
        for (call, kind, _), score in zip([x for x in b.of("ask") if x[1] == "route"], (None, 1)):
            b.score = score
            b.do("answer", call=call, data=b.check())
        self.assertEqual(b.caps(), ["He gave them bread,", "so that none went hungry."])

    def test_the_screen_as_the_model_is_told_of_it(self):
        b = Room()
        b.all("Amen.", "He gave them,", "that day,")
        b.says("Bread.", (None, "bread."), why="translation")
        self.assertEqual(b.asked(0), {"text": "He gave them, that day,", "mark": ",", "quote": False})
        b = Room()
        b.says("Bread.", (None, "Bread."), why="translation")
        self.assertIsNone(b.asked(0))                                  # nothing is on it

    def nothing(self, *captions, lang="en", gap=0, **cfg):
        b = Room(**cfg)
        b.says(captions[0], lang=lang)
        b.wait(gap)
        for text in captions[1:]:
            b.says(text, ("", "never."), score=9, lang=lang)
        self.assertEqual((b.caps(), b.lines), (list(captions), []))
        return b

    def test_where_no_mark_is(self):
        self.nothing("He gave them bread,", "so that none went hungry.")
        self.nothing("He gave them bread", "So that none went hungry.")

    def test_a_quotation_begins(self):
        self.assertNotIn("join", self.nothing("He gave them bread.", "And He said: “Take, eat.”").checks[1])

    def test_words_that_introduce_a_quotation(self):
        self.nothing("Jesus said: “Come to Me.”", "And then He says:")

    def test_a_long_pause(self):
        self.assertNotIn("join", self.nothing("He gave them bread.", "So that none went hungry.", gap=joins.GAP_MS + 1).checks[1])

    def test_off_or_without_the_router(self):
        self.nothing("He gave them bread.", "So that none went hungry.", join_judge="off")
        self.nothing("He gave them bread.", "So that none went hungry.", router=False, model="none-fast")

    def test_a_model_that_sets_marks_badly(self):
        """It translates the doubtful lines as ever, and the marks stay Soniox's."""
        self.nothing("He gave them bread.", "So that none went hungry.", mark_models=["other"])
        b = Room(mark_models=["other"])
        b.says("He gave them bread.")
        b.says("So none was hungry.", (",", "So that none went hungry."), why="translation")
        self.assertEqual((b.caps(), b.asked(0)), (["He gave them bread.", "So that none went hungry."], None))
        b.do("set", model="other")
        b.says("Not even the children.", (",", "not even the children."), score=1)
        self.assertEqual(b.caps()[1:], ["So that none went hungry.", "Not even the children."])        # the one before is from before
        b.says("Nor the old.", (",", "nor the old."), score=1)
        self.assertEqual(b.caps()[2:], ["Not even the children,", "nor the old."])

    def test_after_stop_a_hold_or_the_router_off(self):
        for end in (lambda b: (b.do("stop"), b.do("start"), b.do("open")), lambda b: (b.do("mic", mode="singing"), b.do("mic", mode="speaking"), b.do("open")),
                    lambda b: (b.do("set", router=False, model="none-fast"), b.do("set", router=True, model="m"))):
            b = Room()
            b.says("He gave them bread.")
            end(b)
            b.says("So that none went hungry.", ("", "never."), score=9)
            self.assertEqual((b.caps(), b.lines), (["He gave them bread.", "So that none went hungry."], []))
            b.says("Not even the children.", (",", "not even the children."), score=1)
            self.assertEqual(b.caps()[1:], ["So that none went hungry,", "not even the children."])

    def test_a_hold_with_one_still_at_the_router(self):
        """It belongs to what was said before; the next one does not."""
        b = Room()
        b.says("He gave them bread.")
        b.slow = True
        b.says("So that none went hungry.")
        b.do("mic", mode="singing")
        b.slow, b.score, b.writes = False, 1, (",", "so that none went hungry.")
        b.do("answer", call=b.of("ask")[-1][0], data=b.check())
        self.assertEqual(b.caps(), ["He gave them bread,", "so that none went hungry."])
        b.do("mic", mode="speaking")
        b.do("open")
        b.says("Not even the children.", ("", "never."), score=9)
        self.assertEqual(b.caps()[2], "Not even the children.")

    def test_a_doubt_weighs_more(self):
        """Where Luna is less sure of a stray full stop, a smaller doubt is enough."""
        for lang, asked in (("en", 0), ("ro", 0), ("es", 1), ("ja", 1)):
            b = into(lang)
            b.says("Les dio pan.", lang=lang)
            b.says("Para que nadie pasara hambre.", (",", "para que nadie pasara hambre."), score=(joins.DOUBT["en"] + joins.DOUBT_ELSE) / 2, lang=lang)
            self.assertEqual(len(b.lines), asked, lang)


class Quoted(unittest.TestCase):
    """A quotation that Soniox closed at a pause."""

    def box(self, lang="en", one="Jesus said: “Come to Me.”"):
        b = into(lang)
        b.says(one, lang=lang)
        return b

    def test_the_mark_goes_where_the_words_end(self):
        b = self.box()
        b.says("All you who are weary,", (",", "all you who are weary,"))
        self.assertEqual((b.lines[0]["flagged"]["why"], b.asked(0)), ("quote", {"text": "Jesus said: “Come to Me.”", "mark": ".”", "quote": True}))
        self.assertEqual(b.caps(), ["Jesus said: “Come to Me,", "all you who are weary,"])
        b.says("and I will give you rest.", ("", "and I will give you rest.”"))        # Soniox thinks it is closed: only the Model can say where it ends
        self.assertEqual(b.asked(1), {"text": "Jesus said: “Come to Me, all you who are weary,", "mark": ",", "quote": True})
        self.assertEqual(b.caps(), ["Jesus said: “Come to Me,", "all you who are weary", "and I will give you rest.”"])
        b.says("He says this today.", None)
        self.assertEqual((b.caps()[3], len(b.lines), b.p.quotes.open), ("He says this today.", 3, None))      # after a closing mark: whose words?

    def test_his_own_words_again(self):
        b = self.box()
        b.says("I will give you rest.", (".", "I will give you rest."))
        self.assertEqual(b.caps(), ["Jesus said: “Come to Me.", "I will give you rest."])
        b.says("And we are tired.", (".”", "And we are tired."))
        self.assertEqual((b.caps(), b.p.quotes.open), (["Jesus said: “Come to Me.", "I will give you rest.”", "And we are tired."], None))

    def test_not_asked_in_the_middle_of_a_clause(self):
        b = self.box()
        b.says("And whoever comes", (".", "And whoever comes"))
        b.says("will find rest.", ("", "never."))
        self.assertEqual((b.caps()[1:], len(b.lines)), (["And whoever comes", "will find rest."], 1))
        b.says("He says this today.", (".”", "He says this today."))
        self.assertEqual(b.caps()[2], "will find rest.”")

    def test_it_was_closed_in_the_right_place(self):
        b = self.box()
        b.says("I will tell you why.", (".”", "I’ll tell you why."))
        self.assertEqual((b.caps(), b.fixes()), (["Jesus said: “Come to Me.”", "I’ll tell you why."], []))

    def test_closed_without_another_mark(self):
        """There the closing one is all that parts two sentences: it is asked about only where the next goes on in a small letter."""
        for new, n in (("But follow Me.", 0), ("but follow Me.", 1)):
            b = self.box(one="He told him: “When you are old”")
            b.says(new, None)
            self.assertEqual(len(b.lines), n, new)

    def test_one_that_soniox_has_open_is_its_own(self):
        b = Room()
        b.all("Jesus said: “Come to Me.", "I will give you rest.")
        self.assertEqual((b.lines, b.p.quotes.open is not None), ([], True))
        b.says("All of you.”")
        self.assertEqual((b.lines, b.p.quotes.open), ([], None))

    def test_the_model_opens_none_that_soniox_has_not(self):
        b = Room()
        b.says("He reads from Acts.")
        b.says("If one is in Christ,", (".", "“If anyone is in Christ,"), why="translation")
        self.assertEqual((b.caps()[1], b.p.quotes.open), ("If anyone is in Christ,", None))
        b.says("he is new.", ("", "“he is a new creation.”"), why="translation")       # closed again in the same line: it stays
        self.assertEqual(b.caps()[2], "“he is a new creation.”")

    def test_nothing_is_closed_that_was_not_open(self):
        b = Room()
        b.says("He gave them bread.")
        b.says("They ate.", (".”", "They ate."), score=1)
        self.assertEqual(b.caps()[0], "He gave them bread.")

    def test_a_quotation_inside_another(self):
        b = self.box(one="He said: ‘Give an account.’")
        b.says("The steward left.", (".", "The steward left."), score=1)
        self.assertEqual((b.caps()[0], b.asked(0)["mark"]), ("He said: ‘Give an account.’", ".’"))
        b = self.box(one="He said: ‘Give an account.’")
        b.says("Of all you have.", (",", "of all that you have."), score=1)
        self.assertEqual(b.caps()[0], "He said: ‘Give an account,")

    def test_where_the_words_stop(self):
        """It is closed on the last caption: nobody else will."""
        for stops in (lambda b: b.do("stop"), lambda b: b.do("mic", mode="singing"), lambda b: b.says("Iar noi credem.", lang="ro"), lambda b: b.do("clear"),
                      lambda b: b.do("clear_wall"), lambda b: b.do("fresh"), lambda b: (b.wait(joins.GAP_MS + 1), b.says("We go on."))):
            for last, now in (("I will give you", "I will give you”"), ("I will give you rest.", "I will give you rest.”")):
                b = self.box()
                b.says("I give rest.", (".", last))
                stops(b)
                self.assertEqual(b.caps()[:2], ["Jesus said: “Come to Me.", now])

    def test_as_each_language_writes_it(self):
        for lang, one, writes, now in (("ro", "Isus a spus: „Veniți la Mine.”", (",", "voi toți cei trudiți."), "Isus a spus: „Veniți la Mine,"),
                                       ("es", "Jesús dijo: «Venid a mí».", (",", "todos los cansados."), "Jesús dijo: «Venid a mí,"),
                                       ("fr", "Jésus dit : « Venez à moi. »", (". »", "Il le dit."), "Jésus dit : « Venez à moi. »"),
                                       ("de", "Jesus sprach: „Kommt zu mir.“", ("", "alle, die ihr müde seid."), "Jesus sprach: „Kommt zu mir"),
                                       ("ja", "イエスは言われた。「わたしに来なさい。」", ("。", "休ませてあげよう。"), "イエスは言われた。「わたしに来なさい。")):
            b = self.box(lang, one)
            b.says("X y z.", writes, lang=lang)
            self.assertEqual(b.caps()[0], now, lang)


class Written(unittest.TestCase):
    """The marks as each language writes them."""

    def test_what_stays_and_what_changes(self):
        for lang, had, mark, now in (
                ("en", ".", ",", ","), ("en", ".", "", ""), ("en", ".", ".", "."), ("en", "", ".", "."), ("en", "", "", ""), ("en", ".", "?", "?"), ("en", "?", ".", "?"),
                ("en", "!", ".", "!"), ("en", "!", "?", "?"), ("en", "...", ".", "..."), ("en", ".", "?!", "?"), ("en", ".", "—", " –"), ("en", ",", ":", ":"),
                ("en", ".”", ",", ","), ("en", ".”", "”.", ".”"), ("en", ".”", ".", "."), ("en", ",", ",”", ",”"), ("en", "", "”", "”"), ("en", ".’", ".", ".’"),
                ("ro", ".", "”.", "”."), ("ro", ".”", ".“", ".”"), ("es", "».", ".»", "»."), ("es", "».", ",", ","), ("fr", ".", ":", " :"), ("fr", ". »", ".»", ". »"),
                ("fr", ",", ".»", ". »"), ("zh", "。", ",", "，"), ("zh", "。", "?", "？"), ("zh", "。”", "。", "。"), ("ja", "。", ",", "、"), ("hi", "।", ".", "।"),
                ("hi", ",", ".", "।"), ("ur", "۔", ",", "،"), ("ar", ".", "?", "؟"), ("ar", ".", "؛", "؛"), ("el", ".", "?", ";"), ("el", ";", ".", ";"), ("ko", ".", ",", ",")):
            self.assertEqual(joins.marks(lang).settle(had, mark), now, (lang, had, mark))

    def test_words_and_marks(self):
        for lang, t, words, end in (("en", "He said: “Come.”", "He said: “Come", "quotation"), ("en", "the disciples’", "the disciples’", ""), ("en", "a steward.’", "a steward", "sentence"),
                                    ("en", "write 50.”’", "write 50", ""), ("fr", "Il dit : « Venez. »", "Il dit : « Venez", "quotation"), ("el", "Είναι αυτός;", "Είναι αυτός", "sentence"),
                                    ("en", "and then;", "and then", ""), ("zh", "他给了他们饼。", "他给了他们饼", "sentence"), ("hi", "उसने उन्हें रोटी दी।", "उसने उन्हें रोटी दी", "sentence")):
            m = joins.marks(lang)
            self.assertEqual((m.cut(t)[0], m.end(t)), (words, end), t)

    def test_small_letters(self):
        for t in ("I was there.", "I'm there.", "I’ll go.", "NATO was there.", "— and so on.", "1:10."):
            self.assertEqual(joins.marks("en").small(t), t)
        self.assertEqual([joins.marks("en").small(t) for t in ("“And so.”", "Și așa.", "A man.")], ["“and so.”", "și așa.", "a man."])
        self.assertEqual([joins.marks(x).small("I discepoli") for x in ("en", "it", "pl")], ["I discepoli", "i discepoli", "i discepoli"])
        self.assertEqual([joins.marks(x).small("İsa geldi") for x in ("tr", "az")], ["isa geldi"] * 2)
        self.assertEqual([joins.marks(x).small(t) for x, t in (("nl", "'s Avonds"), ("nl", "“'t Is"), ("af", "Hy"), ("en", "'n It"))], ["'s avonds", "“'t is", "hy", "'n It"])

    def test_the_words_for_god_are_the_ones_the_translators_are_told(self):
        import languages
        self.assertEqual(set(joins.DIVINE), set(languages.DIVINE_CAPS))
        for lang in ("pl", "ru", "uk"):
            self.assertLessEqual(set(languages.DIVINE_CAPS[lang][1].split()), joins.DIVINE[lang], lang)

    def test_a_word_that_may_stand_for_god(self):
        """Luna sees the join with its capital kept, too."""
        b = Room()
        b.all("They saw Him there.", "His mercy never ends.")
        self.assertEqual([w for w, _ in b.checks[1]["join"]["ways"]], ["keep", "comma", "none", "comma-cap"])

    def test_a_first_word_where_there_is_no_list(self):
        """It is printed small to her until this service has shown it with a capital inside a line: a name, or in German any noun."""
        b = into("de")
        b.all("Er gab ihnen Brot.", "Damit niemand hungert.", "Brot vom Himmel.", lang="de")
        self.assertEqual([b.checks[i]["join"]["ways"][1][1] for i in (1, 2)], ["Er gab ihnen Brot, damit niemand hungert.", "Damit niemand hungert, Brot vom Himmel."])

    def test_no_space_where_a_language_has_none(self):
        b = into("zh")
        b.all("他坐下。", "他给了他们饼。", "免得有人挨饿。", lang="zh")
        q = b.checks[2]["join"]
        self.assertEqual((q["earlier"], q["on"], [text for _, text in q["ways"]]), ("他坐下。", "他给了他们饼。", ["他给了他们饼。免得有人挨饿。", "他给了他们饼，免得有人挨饿。", "他给了他们饼免得有人挨饿。"]))
        self.assertEqual(q["on_src"], "[他给了他们饼。]")
        b.says("也没有孩子。", (",", "也没有孩子。"), score=1, lang="zh")
        self.assertEqual((b.asked(0)["text"], b.caps()[2]), ("免得有人挨饿。", "免得有人挨饿，"))

    def test_a_sentence_closed_by_its_verb(self):
        """In Japanese and Korean it stays closed, whatever the speech does: the caption after it stands alone."""
        for lang, one, two in (("ja", "彼は彼らにパンを与えた。", "誰も飢えないように。"), ("ja", "神は私たちを召されました。", "その光のもとへ。"),
                               ("ko", "그가 그들에게 빵을 주었다.", "아무도 굶지 않도록."), ("ko", "우리를 부르셨습니다.", "그분의 빛으로요.")):
            b = into(lang)
            b.all(one, two, lang=lang)
            self.assertNotIn("join", b.checks[1], one)

    def test_thai_is_left_as_it_is(self):
        """It is written without full stops, so none is stray, and nothing says where quoted words end."""
        b = into("th")
        for t in ("พระเยซูตรัสว่า “จงมาหาเรา”", "เราจะให้ท่านหยุดพัก", "ท่านจะพบ.", "ความสงบ"):
            b.says(t, ("", "x"), score=9, lang="th")
        self.assertEqual((b.lines, any("join" in c for c in b.checks)), ([], False))


class Elsewhere(unittest.TestCase):
    """The record, the translator's context, and what the operator does meanwhile."""

    def test_where_it_is_kept(self):
        b = Room()
        b.says("He gave them bread.")
        b.wait(500)
        b.says("So that none went hungry.", (",", "so that none went hungry."), score=1)
        one, two = b.p.lines
        self.assertEqual((one["tgt"], one["went_up"], one.get("joins")), ("He gave them bread,", "He gave them bread.", None))
        self.assertEqual((two["tgt"], two.get("went_up"), two["soniox_en"], two["by"]), ("so that none went hungry.", None, "So that none went hungry.", "m"))
        self.assertEqual((two["joins"], two["route"]["why"], two["route"]["sent"]), ([{"doubt": 1, "did": ["comma"], "mark": ","}], "join", True))
        self.assertEqual(b.of("history_fix"), [({"src": "[He gave them bread.]", "tgt": "He gave them bread,", "target_lang": "en", "pair": ["en", "ro"]},)])
        self.assertEqual(len(b.said("join: comma · He gave them bread, | so that none went")), 1)
        b.says("Not even one.", None, score=-2)
        self.assertEqual((b.notes(2), b.p.lines[2]["route"]["why"]), ([{"doubt": -2}], ""))
        self.assertEqual((b.p.router.tally["sent"], b.p.router.tally["why"]), (1, {"join": 1}))

    def test_a_stop_that_a_small_letter_takes_off(self):
        """By rule, and nobody is asked (seams.patch). The row says it too, for the record and the downloads."""
        b = Room()
        b.says("He gave them bread.")
        b.says("so that none went hungry.")
        self.assertEqual((b.caps(), [j["tgt"] for j in b.p.lines]), (["He gave them bread", "so that none went hungry."],) * 2)
        self.assertEqual((b.p.lines[0]["went_up"], b.of("ask")[-1][1]), ("He gave them bread.", "route"))

    def test_the_translator_is_told_what_the_screen_says(self):
        """Its quotation marks too, in the language's own way."""
        b = Room(langs=["ro", "en"])
        b.says('El a spus: "Veniți."', lang="ro")
        self.assertEqual([h[0]["tgt"] for h in b.of("history") + b.of("history_fix")], ['El a spus: "Veniți."', "El a spus: „Veniți.”"])

    def test_cleared_it_is_forgotten(self):
        for clear in ("clear", "clear_wall"):
            b = Room()
            b.says("He gave them bread.")
            b.do(clear)
            b.says("So that none went hungry.", ("", "never."), score=9)
            self.assertEqual((b.caps(), b.fixes()), (["He gave them bread.", "So that none went hungry."], []))

    def test_what_was_at_the_router_as_the_wall_was_cleared(self):
        """It goes up, but no transcript has it any more, and it can't be changed: nor is the one after it."""
        b = Room()
        b.slow = True
        b.says("He gave them bread.")
        b.do("clear")
        b.do("answer", call=b.of("ask")[-1][0], data={"route": False})
        b.slow = False
        b.says("So that none went hungry.", ("", "never."), score=9)
        self.assertEqual(b.caps(), ["He gave them bread.", "So that none went hungry."])
        b.says("Not even the children.", (",", "not even the children."), score=1)
        self.assertEqual(b.caps()[1:], ["So that none went hungry,", "not even the children."])

    def test_two_captions_in_one_row(self):
        """The cell holds both, and each is mended in it: here the later of two equal ones."""
        b = Room()
        b.says("Amen.")
        row = list(b.p.rows.values())[-1]
        b.p.show("Amen.", row, [], "en", "soniox", src="[x]")
        b.fx += b.p._fx
        b.says("So be it.", (",", "so be it."), score=1)
        self.assertEqual((b.caps(), row.j["tgt"], row.j["went_up"]), (["Amen.", "Amen,", "so be it."], "Amen. Amen,", "Amen. Amen."))

    def test_each_language_has_its_own(self):
        b = Room(langs=["ro", "en", "hu"], heard=["ro", "en", "hu"])
        for lang in ("en", "hu"):
            b.do("lane_open", lang=lang, tap=None)

        def say(lang, ro, text, writes=None, score=None):
            b.writes, b.score = writes, score
            b.do("lane_soniox", lang=lang, msg={"tokens": src(ro) + xl(text, lang)}, audio=(b.now, 0))
        say("en", "Le-a dat pâine.", "He gave them bread.")
        say("hu", "Le-a dat pâine.", "Kenyeret adott nekik.")
        say("hu", "Ca nimeni să nu flămânzească.", "Hogy senki se éhezzen.", (",", "hogy senki se éhezzen."), 1)
        self.assertEqual((b.checks[-1]["join"]["lang"], b.asked(0)["text"]), ("hu", "Kenyeret adott nekik."))
        say("en", "Ca nimeni să nu flămânzească.", "So that none went hungry.", (",", "so that none went hungry."), 1)
        self.assertEqual((b.checks[-1]["join"]["src_lang"], b.checks[-1]["join"]["on"]), ("ro", "He gave them bread."))
        self.assertEqual(b.caps(), ["He gave them bread,", "Kenyeret adott nekik,", "hogy senki se éhezzen.", "so that none went hungry."])

    def test_a_language_goes_with_its_quotation_open(self):
        b = Room(langs=["ro", "en", "hu"], heard=["ro", "en", "hu"])
        b.do("lane_open", lang="en", tap=None)
        for ro, text, b.writes in (("A spus.", "He said: “Come.”", None), ("Veniți.", "All of you.", (",", "all of you"))):
            b.do("lane_soniox", lang="en", msg={"tokens": src(ro) + xl(text, "en")}, audio=(b.now, 0))
        self.assertEqual(b.caps(), ["He said: “Come,", "all of you"])
        b.do("set", langs=["ro", "hu", "de"])
        self.assertEqual(b.caps(), ["He said: “Come,", "all of you”"])

    def test_an_answer_of_no_known_shape(self):
        """The line goes up, and the marks stay."""
        for data in ({"text": "so that none.", "mark": 7}, {"text": "so that none.", "mark": None}, {"text": 7, "mark": ","}, {"mark": ","}, 7):
            b = Room()
            b.says("He gave them bread.")
            b.says("So that none went hungry.", LATE, score=1)
            b.do("answer", call=b.of("ask")[-1][0], data=data)
            self.assertEqual((len(b.caps()), b.of("error")), (2, []), data)

    def test_any_service(self):
        """Anything said, any answer, in any order, whatever the operator does: a caption changes only at its end, and only as
        the next one comes, no word turns into another, the record has what the wall has, and no quotation is left open on
        the screen that Soniox has closed."""
        ends_ = ["", "", ",", ".", ".", "?", "!", ".”", "”.", "”", "...", "...”", ":", ".’", " –"]
        for lang, seeds, starts, more, marks in (
                ("en", 250, "He gave|So that none|Which|And|and so|of whom|I|God|“Come|Wine|– But|Lord,|2|‘Give", "bread|them all|who came|hungry away|them. He ate", ends_),
                ("ru", 50, "Он дал|Чтобы|И|и так|Бог|«Придите|Вино|– Но|Господь,|2", "хлеб|им всем|голодных. Он ел", [m.replace("”", "»") for m in ends_]),
                ("fr", 50, "Il donna|Afin que|Et|et ainsi|Dieu|« Venez|2", "du pain|à tous. Il mangea", [m.replace("”", " »") for m in ends_]),
                ("el", 50, "Έδωσε|Ώστε|Και|και|Θεός|«Ελάτε", "ψωμί|σε όλους", [m.replace("”", "»").replace("?", ";") for m in ends_]),
                ("zh", 50, "他给了|免得|而且|神|“来吧|酒|2", "饼|他们|众人。他吃了", ["", "", "，", "。", "。", "？", "！", "。”", "”。", "”", "......", "："]),
                ("ko", 50, "그가|아무도|그리고|하나님|“오라", "빵을 주었다|그들을|보면", ends_),
                ("ar", 50, "أعطاهم|لكي|والله|«تعالوا", "خبزا|جميعا", [m.replace("”", "»").replace(",", "،").replace("?", "؟") for m in ends_]),
                ("th", 10, "เขาให้|เพื่อ|“มาเถิด", "ขนมปัง|พวกเขา", ends_)):
            with self.subTest(lang):
                self.any_service(lang, seeds, starts.split("|"), more.split("|"), marks)

    def any_service(self, lang, seeds, starts, more, ends_):
        opener, closer = joins.quotes.style(lang)
        words = lambda t: re.sub(r"[^\w\s]", "", t).lower().split()          # noqa: E731
        for seed in range(seeds):
            r, b, gap = random.Random(seed), into(lang), joins.marks(lang).gap
            say = lambda: f"{r.choice(starts)}{gap}{r.choice(more)}{r.choice(ends_)}"      # noqa: E731, B023
            waiting = []
            for _ in range(40):
                x, n = r.random(), len(b.fx)
                b.slow = r.random() < .1
                if x < .8:
                    m = r.choice([None, (None, say()), *[(r.choice(["", ".", ",", "?", ":", ".”", "”", ",”", "–", "!"]), say())] * 5])
                    b.says(say(), m, r.choice([None, -1, 1, 1]), r.choice(["", "", "", "translation", "misheard"]), lang=lang if r.random() >= .05 else "ro" if lang == "en" else "en")
                elif x < .9:
                    b.wait(r.choice([100, 2000, 25000]))
                elif x < .93:
                    b.do(r.choice(["clear", "clear_wall"]))
                elif x < .96:
                    b.do("mic", mode="singing")
                    b.do("mic", mode="speaking")
                    b.do("open")
                else:
                    waiting = [e[0] for e in b.of("ask") if e[1] == "route"]
                    b.slow = False
                    for call in waiting:
                        b.do("answer", call=call, data=b.check())
            b.slow, b.writes = False, None
            b.do("stop")
            for call in [e[0] for e in b.of("ask") if e[1] == "route"]:
                b.do("answer", call=call, data=b.check())
            up, order, langs = {}, [], {}
            for kind, cap, text, said, *_ in b.of("caption"):
                if kind == "final":
                    up[cap], langs[cap] = text, said
                    order.append(cap)
                elif cap != order[-1]:                                 # not the newest: it lost its full stop to a small letter as the
                    old = re.sub(r"\.$", "", up[cap])                  # next went up, or an opening mark that was never closed
                    self.assertIn(re.sub(f"[“„{opener}] ?", "", text), [re.sub(f"[“„{opener}] ?", "", t) for t in (up[cap], old)], seed)
                self.assertEqual(words(up[cap]), words(text), seed)
                up[cap] = text
            self.assertFalse(b.of("error") + b.said("join: ")[:0] + [t for t in b.said("Router: ") if "slow" not in t and "over" not in t], seed)
            wall = "".join(t for cap, t in up.items() if langs[cap] == lang)
            self.assertTrue(not b.p.joins._quoted() or b.p.joins._open, seed)
            self.assertLessEqual(wall.count(closer), wall.count(opener), seed)
            for text, row in zip(b.caps(), [x for x in b.p.lines if x.get("tgt")], strict=True):
                bare = [re.sub(f"[“„{opener}] ?", "", t) for t in (text, text + ".", row["tgt"])]     # what quotes.py and seams.py take off is not taken out of it
                self.assertIn(bare[2], bare[:2], seed)


ASK = {"lang": "en", "src_lang": "ro", "earlier": "They sat down.", "on": "He gave them bread.", "on_src": "Le-a dat pâine.",
       "new": "So that none went hungry.", "new_src": "Ca nimeni să nu flămânzească.", "ways": [["keep", "bread. So"], ["comma", "bread, so"], ["none", "bread so"]]}


class Cut(unittest.TestCase):
    """Pronto, Moderato and Lento: Áron cuts, one Model writes every caption, and is asked for the mark before each (pump.py)."""
    CFG = {"model": "m", "pace": 1, "join_judge": "on", "langs": ["en"], "targets_only": True, "min_chars": 5}
    OVER = [('Zice el: "Merg acasă acum.', None, "He says, “I am going home now."), ("Vreau să vă spun ceva.", ".”", "I want to tell you something.")]
    ON = [("El le-a dat pâine.", None, "He gave them bread."), ("Ca nimeni să nu flămânzească.", ",", "that none might go hungry.")]

    def said(self, lines, **kw):
        """lines: [(what is said, the mark before it as the Model has it, its caption)]; a word every 300 ms."""
        there = {src: (mark, line) for src, mark, line in lines}
        return Speaking(" ".join(src for src, _, _ in lines), every=300, writes=lambda text, up, to: there[text], **{**self.CFG, "early": False, **kw})

    def wall(self, s, to=None):
        """The captions as the room ends up reading them."""
        out = {}
        for c in s.of("caption", to):
            out[c[2]] = c[3]
        return list(out.values())

    def flags(self, s):
        return ["flagged" in body for _, body in s.asked("translate")]

    def test_a_quotation_that_was_over_is_closed(self):
        """Nobody knew it before the next words were there. Both go up in one moment."""
        s = self.said(self.OVER)
        self.assertEqual(self.wall(s), ["He says, “I am going home now.”", "I want to tell you something."])
        fix, final = s.of("caption")[-2:]
        self.assertEqual((fix[0], fix[1], final[1]), (final[0], "fix", "final"))
        rows = [j for j in s.p.lines if j.get("src")]
        self.assertEqual(([j["tgt"] for j in rows], rows[1]["joins"]), (self.wall(s), [{"did": ["closed"], "mark": ".”"}]))
        self.assertEqual(s.of("history_fix")[0][1], {"src": self.OVER[0][0], "tgt": "He says, “I am going home now.”", "target_lang": "en"})

    def test_without_it_the_opening_mark_goes(self):
        """As it was at all three until 2026-12-30: nothing closes it, and many words on it is taken back."""
        more = [(f"Acesta este cuvântul numărul {i} din multe.", None, "And so he went on for a long while.") for i in range(quotes.MAX_WORDS // 8 + 1)]
        for judge, one in (("off", "He says, I am going home now."), ("on", "He says, “I am going home now.”")):
            s = self.said([*self.OVER, *more], join_judge=judge)
            self.assertEqual((self.wall(s)[0], self.flags(s)[1]), (one, judge == "on"))

    def test_what_the_model_is_told_of_the_screen(self):
        s = self.said([("El a zis:", None, "He said:"), ('"Veniți la Mine.', ":", "“Come to Me."), ('Eu vă voi odihni."', ".", "I will give you rest.")])
        self.assertEqual([b.get("flagged") for _, b in s.asked("translate")], [
            None, {"before": {"text": "He said:", "mark": ":", "quote": False}}, {"before": {"text": "“Come to Me.", "mark": ".", "quote": True}}])
        self.assertEqual(self.wall(s), ["He said:", "“Come to Me.", "I will give you rest.”"])          # Stop: it is over as Soniox has it

    def test_a_sentence_that_goes_on(self):
        for mark, line, one in ((",", "that none might go hungry.", "He gave them bread,"), ("", "that none might go hungry.", "He gave them bread"),
                                (None, "None went hungry.", "He gave them bread."), (".", "None went hungry.", "He gave them bread.")):
            self.assertEqual(self.wall(self.said([self.ON[0], (self.ON[1][0], mark, line)])), [one, line], mark)

    def test_a_question_mark_only_where_a_question_was_heard(self):
        """Where the next caption begins with a question the Model may give its mark, and not the one before it."""
        for said, had, mark, now in (("Acesta este adevărul.", "This is the truth.", "?", "This is the truth."), ("Acesta este adevărul?", "This is the truth.", "?", "This is the truth?"),
                                     ("Acesta este adevărul,", "This is the truth,", "?", "This is the truth,"), ('Zice: "Acesta este adevărul.', "He says, “This is the truth.", "?”", "He says, “This is the truth.”")):
            s = self.said([(said, None, had), ("Bine? Mergem mai departe.", mark, "Right? Let us go on.")])
            self.assertEqual(self.wall(s)[0], now, (said, mark))

    def test_a_few_words_quoted_in_a_sentence_do_not_go_on(self):
        """The closing mark that stands before the comma, or the question mark, closes them."""
        for had, mark, now in (("He sang “Joy to the World”,", ",", None), ("He sang “Joy to the World”,", "", None), ("What is “grace”?", "?", None),
                               ("He said, “Come to Me.”", ".", "He said, “Come to Me."), ("He said, “Come to Me,”", ",", "He said, “Come to Me,")):
            s = self.said([("Vedeți ce scrie aici.", None, had), ("Mergem mai departe acum.", mark, "Let us go on now.")])
            self.assertEqual(self.wall(s)[0], now or had, (had, mark))

    def test_a_comma_is_not_taken_off_for_nothing(self):
        """The Model set it itself, and is right more often then than when it says that none belongs there."""
        for had, mark, now in (("First of all,", "", "First of all,"), ("First of all,", None, "First of all,"), ("First of all", ",", "First of all,"),
                               ("He said, “I know,”", "", "He said, “I know,"), ("He said, “I know,", "”", "He said, “I know,”")):
            s = self.said([("În primul rând,", None, had), ("vă mulțumesc că ați venit.", mark, "thank you for coming.")])
            self.assertEqual(self.wall(s)[0], now, (had, mark))

    def test_where_the_model_says_nothing_of_it_the_mark_stays_as_the_model_set_it(self):
        """Not as Soniox did, which stands in what was said."""
        s = self.said([("El este păstorul nostru,", None, "He is our shepherd"), ("cel care ne iubește.", None, "who loves us.")])
        self.assertEqual(self.wall(s), ["He is our shepherd", "who loves us."])

    def test_a_reply_that_comes_bit_by_bit(self):
        """The mark is set before the first words go up, and once."""
        b = Box(**self.CFG)
        for (src_, mark, line), bits in zip(self.OVER, ((), ("I want ", "to tell you something."))):
            b.hear(src(src_ + " "))
            call, n = b.of("ask")[-1][0], len(b.fx)
            for i, text in enumerate(bits):
                b.do("line", call=call, line={"type": "delta", "text": text, **({} if i else {"mark": mark})})
            b.do("line", call=call, line={"type": "final", "text": line, **({"mark": mark} if mark else {})})
            b.do("end", call=call)
        self.assertEqual([c[:3] for c in b.of("caption", b.fx[n:])], [("fix", "s1", "He says, “I am going home now.”"), ("partial", "s2", "I want "),
                                                                      ("partial", "s2", "I want to tell you "), ("final", "s2", "I want to tell you something.")])

    def test_a_caption_that_begins_before_its_end(self):
        """It is asked for with the beginning, and set as that goes up; who writes the rest is not asked."""
        long = "Vreau să vă spun ceva despre omul acesta care a venit la mine într-o seară târzie ca să mă întrebe."
        s = Speaking(self.OVER[0][0] + " " + long, **{**self.CFG, "pace": 3}, drafts=lambda text, up, to: (".”", after(text, len(up.split()))),
                     writes=lambda text, up, to: self.OVER[0][2] if text == self.OVER[0][0] else ("?", after(text, len(up.split()))))
        self.assertGreater(len(s.up()), 1)
        self.assertEqual([("flagged" in b, not b["early"]["up"]) for _, b in s.asked()], [(i == 0, i == 0) for i in range(len(s.asked()))])
        fix, *others = [c for c in s.of("caption") if c[1] == "fix"]
        self.assertEqual((fix[0], fix[3], others), (s.up()[0][0], "He says, “I am going home now.”", []))
        self.assertEqual((self.flags(s), self.wall(s)[1]), ([False, False], long))
        self.assertEqual(s.p.lines[1]["joins"], [{"did": ["closed"], "mark": ".”"}])

    def test_where_there_is_nothing_to_go_on_from(self):
        """And a Model that sets marks badly is not asked."""
        self.assertEqual(self.flags(self.said(self.ON)), [False, True])
        self.assertEqual(self.flags(self.said(self.ON, mark_models=["other"])), [False, False])
        self.assertEqual(self.flags(self.said(self.ON, at=[(2500, "set", {"min_chars": 20})])), [False, True])      # a setting is changed, and it goes on
        with mock.patch.object(joins, "GAP_MS", -60_000):                                 # after a long silence
            self.assertEqual(self.flags(self.said([self.ON[0], (self.ON[1][0], None, "None went hungry.")])), [False, False])

    def test_the_backup_is_asked_for_it_where_it_sets_marks_well(self):
        for able in (["m"], ["m", "other"]):
            s = self.said(self.OVER, backups={"en": "other"}, mark_models=able, took=lambda what, text: 3000 if text == self.OVER[1][0] else 550)
            self.assertEqual([(b["model"], "flagged" in b) for _, b in s.asked("translate")][1:], [("m", True), ("m", True), ("other", "other" in able)])
            self.assertEqual((self.wall(s)[0], len([c for c in s.of("caption") if c[1] == "fix"])), ("He says, “I am going home now.”", 1))

    def test_each_language_has_marks_of_its_own(self):
        s = self.said(self.OVER, langs=["ro", "en", "es"], heard=["ro", "en", "es"], home="ro")
        self.assertEqual(self.wall(s, "en"), ["He says, “I am going home now.”", "I want to tell you something."])
        self.assertEqual(self.wall(s, "es"), ["He says, «I am going home now.»", "I want to tell you something."])

    def test_another_speaks_in_between(self):
        """What an English reader has of him is his English, so what comes next in Romanian does not go on from the caption before it."""
        lines = [*self.ON, ("And none of them was hungry that day.", None, "Și nimeni nu a flămânzit."), ("Domnul este bun cu noi.", None, "The Lord is good to us.")]
        s = self.said(lines, langs=["ro", "en"], heard=["ro", "en"], home="ro", lang=lambda i: "en" if 9 <= i < 17 else "ro")
        self.assertEqual([(b["target_lang"], "flagged" in b) for _, b in s.asked("translate")], [("en", False), ("en", True), ("ro", False), ("en", False)])

    def test_the_pace_changes_from_and_to_soniox(self):
        """One line has the marks of both languages there, and each language its own here: what is not used any more is over, and what was open in it is closed."""
        b = Box(**{**self.CFG, "langs": ["en", "ro"], "sx_targets": []}, home="ro")
        b.hear(src('Zice el: "Merg acasă acum." '))
        b.do("line", call=b.of("ask")[-1][0], line={"type": "final", "text": "He says, “I am going home now."})
        b.do("end", call=b.of("ask")[-1][0])
        self.assertEqual(b.caps(), ["He says, “I am going home now."])
        b.do("set", pace=0, every=True)
        self.assertEqual(b.caps(), ["He says, “I am going home now.”"])


class Luna(unittest.TestCase):
    """What she is asked, and how her answers are read."""

    def ask(self, luna, **q):
        self.seen = []

        def answers(text, qs, timeout, line):
            self.seen.append((text, qs, line))
            return {x["name"]: luna(x) for x in qs}
        with mock.patch.object(judge.router_gate, "answers", answers):
            return judge.doubt({**ASK, **q})

    def test_what_is_shown(self):
        half = lambda x: {c["value"]: .5 for c in x["choices"]}                     # noqa: E731
        self.ask(half)
        self.assertEqual(self.seen[0][0], "Earlier on the screen: They sat down.\n\nSENTENCE ON THE SCREEN (English): He gave them bread.\nas it was spoken (Romanian): Le-a dat pâine.\n\n"
                                          "NEW CAPTION (English): So that none went hungry.\nas it was spoken (Romanian): Ca nimeni să nu flămânzească.")
        self.ask(half, earlier="", src_lang="xx")
        self.assertTrue(self.seen[0][0].startswith("SENTENCE ON THE SCREEN (English): He gave them bread.\nas it was spoken (the other language): "))

    def test_both_orders_make_one_score(self):
        def first(x):                                                  # she likes whatever is printed first
            return {c["value"]: .6 if not i else .4 / (len(x["choices"]) - 1) for i, c in enumerate(x["choices"])}
        got = self.ask(first)
        self.assertEqual((got["keep"], got["comma"], got["none"], got["tail"]), (.4, .2, .4, .5))
        self.assertAlmostEqual(got["s"], .203, 3)
        qs = self.seen[0][1]
        self.assertEqual([[c["description"] for c in q["choices"]] for q in qs[:2]], [["bread. So", "bread, so", "bread so"], ["bread so", "bread, so", "bread. So"]])
        self.assertEqual([[c["value"] for c in q["choices"]] for q in qs[2:]], [["own", "tail"], ["tail", "own"]])
        self.assertEqual(self.seen[0][2], "Punctuation")

    def test_refused(self):
        self.assertIsNone(self.ask(lambda x: None if x["name"] == "t2" else {c["value"]: .5 for c in x["choices"]}))


class TheReply(unittest.TestCase):
    """The mark at its head."""

    def read(self, *chunks):
        f, out = tc.MarkBefore(), ""
        for c in chunks:
            out += f.feed(c)
        return f.mark, out + f.flush()

    def test_taken_off_however_it_comes(self):
        for reply, mark, line in ((",⟫ when the days", ",", "when the days"), (".⟫When the days", ".", "When the days"), ("⟫ may not be", "", "may not be"), (".” ⟫ And he went", ".”", "And he went"),
                                  ("。⟫他给了", "。", "他给了"), (" »,⟫ dit-il", "»,", "dit-il"), ("�⟫we need", "", "we need"), (".⟫", ".", ""), (",⟫ keep watch.\u00ad”", ",", "keep watch.”"),
                                  ("When the days", None, "When the days"), ("“Come.”", None, "“Come.”"), ("So⟫ that", None, "So that"), ("...", None, "..."), ("", None, ""),
                                  ("— – — – — – — – —⟫ a", None, "— – — – — – — – — a")):
            for size in (1, 2, 5, 99):
                self.assertEqual(self.read(*(reply[i:i + size] for i in range(0, len(reply), size))), (mark, line), (reply, size))

    def test_what_the_model_is_told(self):
        before = {"text": "He gave them bread.", "mark": ".", "quote": False}
        draft = {"en": "So that none", "why": "join", "before": before}
        turns = tc.chat_turns("→English:", "Ca nimeni", draft)
        self.assertEqual([t["role"] for t in turns], ["system", "system", "user"])
        self.assertTrue(turns[1]["content"].startswith("THE MARK BEFORE THIS SEGMENT. The text on the screen ends: He gave them bread.\nThe mark at its end now (.) is only"))
        self.assertNotIn("quotation", turns[1]["content"])
        self.assertIn("as French prints it", tc.chat_turns("→French:", "x", {**draft, "before": {**before, "quote": True}})[1]["content"])
        self.assertIn("(there is none now)", tc.mark_note({"text": "He gave", "mark": ""}, "→English:"))
        self.assertEqual([lang for lang in ("English", "Romanian", "German", "Hungarian", "Russian", "Spanish") if "subordinate clause" in tc.mark_note(before, f"→{lang}:")],
                         ["German", "Hungarian", "Russian"])
        self.assertEqual([lang for lang in ("English", "Japanese", "Korean", "Turkish", "Spanish") if "as it is printed" in tc.mark_note(before, f"→{lang}:")], ["Japanese", "Korean", "Turkish"])
        one = tc.anchored_turn("→English:", "Ca nimeni", draft)                    # where a turn is all there is: the note in front of it
        self.assertLess(one.index("THE MARK BEFORE"), one.index("→English: Ca nimeni"))
        self.assertLess(one.index("→English: Ca nimeni"), one.index(tc.CLUE_HEAD))
        for none in ({"en": "x", "why": "join"}, {**draft, "before": {"text": " "}}, {**draft, "before": "x"}, None, "x"):
            self.assertIsNone(tc.before_line(none))
            self.assertNotIn("THE MARK", json.dumps(tc.chat_turns("→English:", "Ca nimeni", none)))

    def test_a_line_that_nobody_was_asked_about(self):
        """The Model writes them all: it is told of the mark before the line, and there is no clue."""
        before = {"text": "He gave them bread.", "mark": ".", "quote": False}
        turns = tc.chat_turns("→English:", "Ca nimeni", {"before": before})
        self.assertEqual([(t["role"], t["content"][:15]) for t in turns], [("system", "THE MARK BEFORE"), ("user", "→English: Ca ni")])
        self.assertEqual(tc.chat_turns("→English:", "Ca nimeni", {}), [{"role": "user", "content": "→English: Ca nimeni"}])
        one = tc.anchored_turn("→English:", "Ca nimeni", {"before": before})
        self.assertEqual(one, tc.mark_note(before, "→English:") + "\n\n→English: Ca nimeni")

    def test_the_prompt(self):
        """The rule stands where the prompt speaks of stitching, so all that never changes comes first and is cached."""
        plain, marked = tc.system_prompt_for(("en", "ro")), tc.system_prompt_for(("en", "ro"), before=True)
        self.assertIn("STITCH THE CAPTIONS TOGETHER. ", plain)
        self.assertNotIn("STITCH THE CAPTIONS TOGETHER. ", marked)
        self.assertEqual((plain.count("⟫"), marked.count("THE MARK FIRST"), marked.count("ONLY the mark before it, ⟫")), (0, 1, 1))
        self.assertEqual(plain.replace(tc._ONLY, ""), re.sub(re.escape(tc.MARK_RULE), lambda m: tc._STITCH.search(plain)[0], marked).replace(tc._ONLY_MARKED, ""))
        with mock.patch.object(tc, "_system_prompt_for", lambda *a: "A prompt of the church's own."):      # it may have been edited
            tc.system_prompt_for.cache_clear()
            self.assertTrue(tc.system_prompt_for(before=True).endswith("own.\n\n" + tc.MARK_RULE))
        tc.system_prompt_for.cache_clear()

    def test_every_provider_sends_it(self):
        import translate_gemini as tg
        import translate_openai as to
        import translate_xai as tx
        draft, plain = {"en": "x", "why": "join", "before": {"text": "He gave them bread.", "mark": "."}}, {"en": "x", "why": "join"}
        bodies = {"openai": lambda d: to._build_payload("y", [], "gpt-6.2-sol", "en", True, d), "xai": lambda d: tx._build_payload("y", [], "grok", "en", True, .2, d),
                  "gemini": lambda d: tg._build_payload("y", [], tg.GEMINI_MODELS[0], "en", .2, d)}
        with mock.patch.object(tc, "_get_client", lambda: None):
            bodies["claude"] = lambda d: tc._build_request("y", [], "claude-sonnet-5-5", .2, "en", d)[1]
            for name, body in bodies.items():
                self.assertEqual([("THE MARK FIRST" in x, "THE MARK BEFORE THIS SEGMENT" in x) for x in (json.dumps(body(draft)), json.dumps(body(plain)))], [(True, True), (False, False)], name)


@need_flask
class TheServer(unittest.TestCase):
    """aron/translate.py: the check, the Model's reply, and the translator's context."""

    def test_asked_only_with_a_key_and_unless_turned_off(self):
        for key, setting, now in ((False, "on", "off"), (True, "", "on"), (True, " Log", "off"), (True, "0ff", "on"), (True, "off", "off")):
            s = load_server(CT_JOIN_JUDGE=setting)
            t, status = s.parts.translate, s.parts.status
            with mock.patch.object(t, "HAS_OPENAI_KEY", key), mock.patch.object(status, "HAS_OPENAI_KEY", key), \
                    mock.patch.object(t.router_gate, "decide", lambda *a, **kw: {"route": False, "why": "", "ms": 5}), \
                    mock.patch.object(t.join_judge, "doubt", lambda data, timeout: {"s": .7, "ms": 5}):
                self.assertEqual((status._caps()["join_judge"], status._pipeline_env()["join_judge"]), (now, now), setting)
                self.assertEqual(t.route_check({"ro": "a", "en": "b", "join": ASK}).get("join"), .7 if now == "on" else None)
                self.assertNotIn("join", t.route_check({"ro": "a", "en": "b"}))
        self.assertEqual(status._pipeline_env()["mark_models"], list(judge.MODELS))

    def test_a_check_without_her(self):
        """No answer about the mark, or a late one: what the Router says of the line stands."""
        t = load_server().parts.translate
        for doubt in (lambda d, timeout: None, lambda d, timeout: 1 / 0):
            with mock.patch.object(t, "HAS_OPENAI_KEY", True), mock.patch.object(t.router_gate, "decide", lambda *a, **kw: {"route": True, "why": "misheard", "ms": 5}), \
                    mock.patch.object(t.join_judge, "doubt", doubt):
                out = t.route_check({"ro": "a", "en": "b", "join": ASK})
                self.assertEqual((out["route"], out.get("join")), (True, None))

    def test_the_models_reply(self):
        t = load_server().parts.translate
        t.HISTORY.clear()
        seen, body = [], {"text": "Ca nimeni să nu flămânzească.", "target_lang": "en", "pair": ["en", "ro"], "model": "gpt-6.2-sol",
                          "flagged": {"en": "So that none", "why": "join", "before": {"text": "He gave them bread.", "mark": ".", "quote": False}}}
        for reply, mark, line in (([",", "⟫ so that", " none went hungry."], ",", "so that none went hungry."), (["So that none", " went hungry."], None, "So that none went hungry.")):
            def stream(text, **kw):
                seen.append(kw["draft"])
                yield from reply                                       # noqa: B023
            with mock.patch.object(t, "HAS_OPENAI_KEY", True), mock.patch.object(t, "_provider_for", lambda model: stream):
                got = [json.loads(x) for x in t.translate_lines(dict(body), 0)]
            self.assertEqual("".join(m["text"] for m in got if m["type"] == "delta"), line)
            self.assertEqual((got[-1]["text"], got[-1].get("mark")), (line, mark))
        self.assertEqual(seen[0], {"en": "So that none", "why": "join", "before": body["flagged"]["before"]})
        self.assertEqual([x[1:3] for x in t.HISTORY["en-ro"]], [(body["text"], "so that none went hungry."), (body["text"], "So that none went hungry.")])       # without the mark

    def test_the_reply_to_a_line_without_a_clue(self):
        """Every line is the Model's. Its reply is cut by what was said, there being nothing of Soniox's to go by; what is kept
        of it for the next is the pipeline's to say, for more than one may be asked; and a backup's cost is a line of its own."""
        t = load_server().parts.translate
        t.HISTORY.clear()
        seen, before = [], {"text": "He gave them bread.", "mark": ".", "quote": False}
        body = {"text": "Ca nimeni să nu flămânzească.", "target_lang": "en", "pair": ["en", "ro"], "model": "gpt-6.2-sol", "flagged": {"before": before}, "keep": False}

        def ask(reply, **more):
            def stream(text, **kw):
                seen.append(kw["draft"])
                yield reply
            with mock.patch.object(t, "HAS_OPENAI_KEY", True), mock.patch.object(t, "_provider_for", lambda model: stream), \
                    mock.patch.object(t, "openai_translate_stream", stream), mock.patch.object(t, "openai_cache_stats", lambda: {"read": 0, "write": 0, "input": 9}), \
                    mock.patch.object(t.costs, "llm") as paid:
                return [json.loads(x) for x in t.translate_lines({**body, **more}, 0)][-1], paid.call_args.kwargs["line"]
        got, line = ask(",⟫ so that none went hungry.")
        self.assertEqual((got["text"], got["mark"], line, seen[-1]), ("so that none went hungry.", ",", None, {"before": before}))
        self.assertEqual(list(t.HISTORY.get("en-ro", ())), [])
        got, line = ask("So that none went hungry.", flagged={}, backup=True)
        self.assertEqual((got["text"], "mark" in got, line, seen[-1]), ("So that none went hungry.", False, "Backup", ""))
        got, _ = ask("⟫ So that none went hungry. " + "And then he told them about it. " * 5)       # three times as long: up to where the line ends
        self.assertEqual(got["text"], "So that none went hungry.")
        t.history_add({"src": "Una.", "tgt": "One.", "target_lang": "en", "pair": ["en", "ro"]})
        got, _ = ask("⟫ so " + "on and on " * 40)                    # and with no end to it: no caption, and what led there is forgotten
        self.assertEqual((got["runaway"], list(t.HISTORY["en-ro"])), (True, []))
        ask(",⟫ so that none went hungry.", keep=True)
        self.assertEqual([x[2] for x in t.HISTORY["en-ro"]], ["so that none went hungry."])

    def test_the_translator_is_told_the_line_as_it_now_is(self):
        t = load_server().parts.translate
        t.HISTORY.clear()
        line = {"src": "Le-a dat pâine.", "tgt": "He gave them bread.", "target_lang": "en", "pair": ["en", "ro"]}
        t.history_add(line)
        t.history_add({"src": "Ca nimeni", "tgt": "So that none", "target_lang": "en", "pair": ["en", "ro"]})
        t.history_add(line)
        self.assertTrue(t.history_fix({**line, "tgt": "He gave them bread,"}))
        self.assertEqual([(src_, tgt, lang) for _, src_, tgt, lang in t.HISTORY["en-ro"]],       # said twice: the newer
                         [("Le-a dat pâine.", "He gave them bread.", "en"), ("Ca nimeni", "So that none", "en"), ("Le-a dat pâine.", "He gave them bread,", "en")])
        for gone in ({**line, "src": "Altceva."}, {**line, "target_lang": "ro"}, {**line, "pair": None}, {**line, "tgt": ""}):
            self.assertFalse(t.history_fix(gone))
        self.assertEqual(list(t.HISTORY), ["en-ro"])


if __name__ == "__main__":
    unittest.main()
