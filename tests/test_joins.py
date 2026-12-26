"""Where one caption meets the next: when its questions are asked, what is done with the answers
(aron/pipeline/joins.py), and the questions themselves (scripts/join_judge.py)."""
import os
import random
import re
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from support import load_server, need_flask                          # noqa: E402
from test_pipeline import Box, src, xl                               # noqa: E402
from aron.pipeline import joins                                      # noqa: E402
import join_judge as judge                                           # noqa: E402


def doubt(s, comma=.4, none=.3):
    return {"s": s, "tail": .5, "keep": 1 - comma - none, "comma": comma, "none": none}


class Room(Box):
    """The Router on, and every line Soniox's own: its check comes back at once, unless it is `slow`."""

    def __init__(self, **cfg):
        self.slow, self.answered, self.rung = False, [], set()
        super().__init__(**{"router": True, "model": "m", "join_judge": "on", **cfg})

    def do(self, what, **data):
        got = super().do(what, **data)
        for call, kind, _ in self.of("ask", got):
            if kind == "route" and not self.slow:
                got = got + self.do("answer", call=call, data={"route": False})
        return got

    def checked(self):
        """What was slow comes back from the Router."""
        for call, kind, _ in self.of("ask"):
            if kind == "route":
                self.do("answer", call=call, data={"route": False})

    def says(self, *captions, lang="en"):
        for text in captions:
            self.hear(src(f"[{text}]", lang="ro" if lang == "en" else "en"), xl(text, lang))

    def out(self):
        """The question that waits for its answer: (its call, the question), or None."""
        gone = {e[1] for e in self.fx if e[0] == "drop"} | set(self.answered)
        return next(((call, body) for call, what, body in self.of("ask") if what == "join" and call not in gone), None)

    def tell(self, *answers):
        """Each question in its turn. -> what was asked"""
        asked = []
        for data in answers:
            call, body = self.out()
            asked.append(body["ask"])
            self.answered.append(call)
            self.do("answer", call=call, data=data)
        return asked

    def rings(self, ms):
        """The timers of the calls still out, as they ring."""
        self.wait(ms)
        off = {e[1] for e in self.fx if e[0] == "cancel"} | self.rung
        for name, after in self.of("timer"):
            if name.startswith("call ") and name not in off and after <= ms:
                self.rung.add(name)
                self.do("timer", name=name)

    def notes(self, n):
        return self.p.lines[n].get("joins")


SURE = doubt(1)


def into(lang):
    """A room whose captions are in it."""
    return Room(langs=[lang, "ro" if lang == "en" else "en"])


class Stops(unittest.TestCase):
    """A full stop in the middle of a sentence."""

    def test_taken_off(self):
        b = Room()
        b.says("He gave them bread.", "So that none went hungry.")
        self.assertEqual(b.caps(), ["He gave them bread.", "So that none went hungry."])       # up at once, as ever
        self.assertEqual(b.tell(SURE, {"digit": "2"}), ["doubt", "stop"])
        self.assertEqual(b.caps(), ["He gave them bread", "so that none went hungry."])
        self.assertEqual([c[:3] for c in b.of("caption") if c[0] == "fix"], [("fix", "s1", "He gave them bread"), ("fix", "s2", "so that none went hungry.")])

    def test_a_comma(self):
        b = Room()
        b.says("He gave them bread.", "So that none went hungry.")
        b.tell(SURE, {"digit": "1"})
        self.assertEqual(b.caps(), ["He gave them bread,", "so that none went hungry."])

    def test_a_word_said_twice_keeps_a_comma(self):
        for one, two, now in (("It is said in.", "In Corinthians Paul writes.", ["It is said in,", "in Corinthians Paul writes."]),
                              ("in Christ, and.", "And, called to be saints.", ["in Christ, and,", "and, called to be saints."]),
                              ("It is said in.", "Into the world.", ["It is said in", "into the world."])):
            b = Room()
            b.says(one, two)
            b.tell(SURE, {"digit": "2"})
            self.assertEqual(b.caps(), now)

    def test_it_stays(self):
        for answers, asked in (([doubt(joins.DOUBT["en"])], ["doubt"]), ([None], ["doubt"]), ([{"error": "x"}], ["doubt"]), ([SURE, {"digit": "3"}], ["doubt", "stop"]),
                               ([SURE, None], ["doubt", "stop"])):
            with self.subTest(answers):
                b = Room()
                b.says("He gave them bread.", "So that none went hungry.")
                self.assertEqual(b.tell(*answers), asked)
                self.assertEqual((b.caps(), b.out()), (["He gave them bread.", "So that none went hungry."], None))

    def test_an_answer_that_is_late_is_none(self):
        b = Room()
        b.says("He gave them bread.", "So that none went hungry.")
        b.rings(joins.LUNA_MS)
        self.assertIsNone(b.out())
        self.assertEqual(b.notes(1), [{"doubt": None, "ms": joins.LUNA_MS}])
        b.do("answer", call=b.of("ask")[-1][0], data=SURE)
        self.assertIsNone(b.out())

    def test_where_it_is_kept(self):
        """The record has what the room reads, what it read first, and what was thought of it; and the
        translator is told the line as it now is."""
        b = Room()
        b.says("He gave them bread.")
        b.says("So that none went hungry.")
        b.wait(120)
        b.tell(SURE)
        b.wait(480)
        b.tell({"digit": "2"})
        one, two = b.p.lines
        self.assertEqual((one["tgt"], one["went_up"], one.get("joins")), ("He gave them bread", "He gave them bread.", None))
        self.assertEqual((two["tgt"], two["went_up"]), ("so that none went hungry.", "So that none went hungry."))
        self.assertEqual(two["joins"], [{"doubt": 1, "judge": "2", "did": ["no mark"], "ms": 600}])
        self.assertEqual(b.of("history_fix"), [({"src": "[He gave them bread.]", "tgt": "He gave them bread", "target_lang": "en", "pair": ["en", "ro"]},),
                                               ({"src": "[So that none went hungry.]", "tgt": "so that none went hungry.", "target_lang": "en", "pair": ["en", "ro"]},)])
        self.assertEqual(len(b.said("join: no mark · He gave them bread | so that none went")), 1)

    def test_a_question_mark_goes_to_the_end_of_the_sentence(self):
        b = Room()
        b.says("Is this the one?", "Which came down")
        self.assertEqual(b.tell(SURE), ["doubt"])
        b.says("from heaven.")
        b.tell({"digit": "2"})
        self.assertEqual(b.caps(), ["Is this the one", "which came down", "from heaven?"])
        self.assertEqual(b.notes(2), [{"did": ["question mark on"], "ms": 0}])

    def test_the_sentence_ends_inside_the_caption(self):
        b = Room()
        b.says("Do you know?", "That Mr. Pop loves you. He gave his coat for you.")
        b.tell(SURE, {"digit": "2"})
        self.assertEqual(b.caps(), ["Do you know", "that Mr. Pop loves you? He gave his coat for you."])
        for t, now in (("in 1 Cor. 3.", "in 1 Cor. 3?"), ("heaven? Yes.", "heaven? Yes."), ("heaven... and so.", "heaven... and so?"), ("heaven.”", "heaven?”"),
                       ("heaven. “Yes.”", "heaven? “Yes.”"), ("from heaven,", None), ("at 3.30", None), ("...", "...")):
            self.assertEqual(joins.marks("en").asked(t), now)

    def test_a_question_whose_words_stop(self):
        for new, now in (("Which came down", "which came down?"), ("Which came down,", "which came down?")):
            for stops in (lambda b: b.do("stop"), lambda b: b.do("mic", mode="singing"), lambda b: b.rings(joins.NEXT_MS)):
                b = Room()
                b.says("Is this the one?", new)
                b.tell(SURE)
                stops(b)                                               # judged alone
                b.tell({"digit": "2"})
                stops(b)
                self.assertEqual(b.caps(), ["Is this the one", now])
                self.assertEqual([n["did"] for n in b.notes(1)], [["no mark"], ["question mark on"]])
        b.says("From heaven.")                                         # after 8 s he goes on
        b.tell(SURE, {"digit": "2"})
        self.assertEqual(b.caps(), ["Is this the one", "which came down", "from heaven?"])

    def test_a_question_whose_end_has_its_own_mark(self):
        for rest, now in ((["Which came down from heaven!"], ["which came down from heaven!"]), (["Which came down", "from heaven!"], ["which came down", "from heaven!"])):
            b = Room()
            b.says("Is this the one?", *rest)
            b.tell(SURE, {"digit": "2"})
            b.says("Amen.")
            b.tell(doubt(-2))
            self.assertEqual(b.caps(), ["Is this the one", *now, "Amen."])

    def test_three_dots_are_no_full_stop(self):
        b = Room()
        b.says("Is this the one?", "Which came down...")
        b.tell(SURE, {"digit": "2"})
        self.assertEqual(b.caps()[1], "which came down...")


class Unfinished(unittest.TestCase):
    """A caption that stops in mid-sentence is judged with the next one."""

    def box(self):
        b = Room()
        b.says("He gave them bread.", "So that none")
        self.assertEqual(b.tell(SURE), ["doubt"])
        self.assertIsNone(b.out())
        return b

    def test_with_the_next(self):
        b = self.box()
        b.wait(1500)
        b.says("went hungry.")
        q = b.out()[1]
        self.assertEqual((q["ask"], q["on"], q["new"], q["new_src"]), ("stop", "He gave them bread.", "So that none went hungry.", "[So that none] [went hungry.]"))
        b.tell({"digit": "2"})
        self.assertEqual(b.caps(), ["He gave them bread", "so that none", "went hungry."])

    def test_alone_when_none_comes(self):
        b = self.box()
        b.rings(joins.NEXT_MS)
        self.assertEqual(b.out()[1]["new"], "So that none")
        b.tell({"digit": "2"})
        self.assertEqual(b.caps(), ["He gave them bread", "so that none"])

    def test_alone_when_another_language_is_next(self):
        b = self.box()
        b.says("Iar noi credem.", lang="ro")
        self.assertEqual(b.out()[1]["new"], "So that none")

    def test_alone_at_stop(self):
        b = self.box()
        b.do("stop")
        self.assertEqual(b.out()[1]["new"], "So that none")
        b.tell({"digit": "1"})
        self.assertEqual(b.caps(), ["He gave them bread,", "so that none"])

    def test_stop_with_the_next_still_at_the_router(self):
        b = self.box()
        b.slow = True
        b.says("went hungry.")
        b.do("stop")
        self.assertIsNone(b.out())
        b.do("answer", call=b.of("ask")[-1][0], data={"route": False})
        self.assertEqual(b.out()[1]["new"], "So that none went hungry.")

    def test_the_full_stop_it_lost_meanwhile(self):
        """seams.patch takes it off as the next caption goes up in a small letter."""
        b = Room()
        b.says("He gave them bread.", "So that none went.", "hungry away.")
        b.tell(SURE, {"digit": "2"})
        self.assertEqual(b.caps(), ["He gave them bread", "so that none went", "hungry away."])


class InTheirTurn(unittest.TestCase):
    def test_each_sees_the_one_before_it_mended(self):
        b = Room()
        b.says("He gave them bread.", "So that none went hungry.", "Not even the children.")
        self.assertEqual(b.tell(SURE, {"digit": "2"}), ["doubt", "stop"])
        self.assertEqual(b.out()[1]["on"], "He gave them bread so that none went hungry.")
        b.tell(SURE, {"digit": "1"})
        self.assertEqual(b.caps(), ["He gave them bread", "so that none went hungry,", "not even the children."])

    def test_what_was_up_too_long_is_not_asked_about(self):
        b = Room()
        b.says("One.", "Two.", "Three.")
        b.wait(joins.LATE_MS + 1)
        b.tell(doubt(-2))
        self.assertIsNone(b.out())

    def test_what_it_shows(self):
        b = Room()
        b.says(*(f"Caption {i}." for i in range(20)), "He gave them,", "that day,", "bread.")
        while b.out():
            b.tell(doubt(-2))
        b.says("So that none went hungry.")
        q = b.out()[1]
        self.assertEqual((q["lang"], q["src_lang"], q["on"], q["on_src"]), ("en", "ro", "He gave them, that day, bread.", "[He gave them,] [that day,] [bread.]"))
        self.assertEqual(q["earlier"], " ".join(f"Caption {i}." for i in range(6, 20)))
        self.assertEqual(q["ways"], [["keep", "He gave them, that day, bread. So that none went hungry."], ["comma", "He gave them, that day, bread, so that none went hungry."],
                                     ["none", "He gave them, that day, bread so that none went hungry."]])


class NotAsked(unittest.TestCase):
    def nothing(self, *captions, lang="en", gap=0, **cfg):
        b = Room(**cfg)
        b.says(captions[0], lang=lang)
        b.wait(gap)
        b.says(*captions[1:], lang=lang)
        self.assertIsNone(b.out(), captions)
        self.assertEqual(b.caps(), list(captions))

    def test_where_no_mark_is(self):
        self.nothing("He gave them bread,", "so that none went hungry.")
        self.nothing("He gave them bread", "So that none went hungry.")

    def test_a_quotation_begins(self):
        self.nothing("He gave them bread.", "And He said: “Take, eat.”")

    def test_marks_alone(self):
        """As a translator may write them; Soniox's do not go up."""
        b = Room()
        b.says("He gave them bread.")
        for text in ("...", "So that none went hungry."):
            b.p.show(text, b.p.add_row(), [], "en", "router-misheard", src="[x]")
        b.fx += b.p._fx
        self.assertEqual((b.caps(), b.out()), (["He gave them bread.", "...", "So that none went hungry."], None))

    def test_words_that_introduce_a_quotation(self):
        self.nothing("Jesus said: “Come to Me.”", "And then He says:")

    def test_a_long_pause(self):
        self.nothing("He gave them bread.", "So that none went hungry.", gap=joins.GAP_MS + 1)

    def test_off_or_without_the_router(self):
        self.nothing("He gave them bread.", "So that none went hungry.", join_judge="off")
        self.nothing("He gave them bread.", "So that none went hungry.", router=False, model="none-fast")

    def test_after_stop_a_hold_or_the_router_off(self):
        for end in (lambda b: (b.do("stop"), b.do("start"), b.do("open")), lambda b: (b.do("mic", mode="singing"), b.do("mic", mode="speaking"), b.do("open")),
                    lambda b: (b.do("set", router=False, model="none-fast"), b.do("set", router=True, model="m"))):
            b = Room()
            b.says("He gave them bread.")
            end(b)
            b.says("So that none went hungry.")
            self.assertEqual((len(b.caps()), b.out()), (2, None))


class Letters(unittest.TestCase):
    """The first letter of the caption that goes on."""

    def test_a_word_not_met_yet_is_asked_about(self):
        for small, now in ((True, "wine too."), (False, "Wine too.")):
            b = Room()
            b.says("He gave them bread.", "Wine too.")
            self.assertEqual(b.tell(SURE, {"digit": "1"}, {"small": small}), ["doubt", "stop", "spelling"])
            self.assertEqual(b.caps(), ["He gave them bread,", now])

    def test_a_word_this_service_has_shown_small_is_not(self):
        b = Room()
        b.says("There was wine for all.", "He gave them bread.")
        b.tell(doubt(-2))
        b.says("Wine too.")
        self.assertEqual(b.tell(SURE, {"digit": "1"}), ["doubt", "stop"])
        self.assertEqual(b.caps()[2], "wine too.")

    def test_shown_both_ways_it_is(self):
        b = Room()
        b.says("They saw that He gave them bread.", "Him they praised.")
        self.assertEqual([w for w, _ in b.out()[1]["ways"]], ["keep", "comma", "none", "comma-cap"])        # God, or a man?
        b.tell(doubt(-2))
        b.says("For They saw Him there.", "Him alone.")
        b.tell(doubt(-2))
        self.assertEqual(b.tell(SURE, {"digit": "1"}, {"small": False}), ["doubt", "stop", "spelling"])
        self.assertEqual(b.caps()[2:], ["For They saw Him there,", "Him alone."])

    def test_what_may_stand_for_god_is_always_asked_about(self):
        for before, new in (("Every morning, Lord, You renew Yourself.", "Your goodness and Your mercy."), ("They kept his word, and his alone.", "His mercy never ends.")):
            b = Room()
            b.says("Amen.", before)
            b.tell(doubt(-2))
            b.says(new)
            self.assertEqual(b.tell(SURE, {"digit": "1"}, {"small": False}), ["doubt", "stop", "spelling"])
            self.assertEqual(b.caps()[1:], [before[:-1] + ",", new])

    def test_no_answer_keeps_the_capital(self):
        b = Room()
        b.says("He gave them bread.", "Wine too.")
        b.tell(SURE, {"digit": "1"}, None)
        self.assertEqual(b.caps(), ["He gave them bread,", "Wine too."])

    def test_i_and_words_in_capitals_stay(self):
        for t in ("I was there.", "I'm there.", "I’ll go.", "NATO was there.", "— and so on.", "1:10."):
            self.assertEqual(joins.marks("en").small(t), t)
        self.assertEqual([joins.marks("en").small(t) for t in ("“And so.”", "Și așa.", "A man.")], ["“and so.”", "și așa.", "a man."])

    def test_a_caption_that_begins_with_a_dash(self):
        b = Room()
        b.says("He gave them bread.", "– So that none went hungry.")
        b.tell(SURE, {"digit": "2"})
        self.assertEqual(b.caps(), ["He gave them bread", "– So that none went hungry."])


class Quoted(unittest.TestCase):
    """A quotation closed before the quoted words are over."""

    def box(self, *more):
        b = Room()
        b.says("Jesus said: “Come to Me.”", *more)
        return b

    def test_the_mark_goes_where_they_end(self):
        b = self.box("All you who are weary,")
        self.assertEqual((b.out()[1]["ask"], b.out()[1]["on"]), ("quote", "Jesus said: “Come to Me.”"))
        self.assertEqual(b.tell({"digit": "1"}, SURE), ["quote", "doubt"])
        b.says("and I will give you rest.")
        self.assertEqual(b.tell({"digit": "1"}, {"digit": "1"}), ["stop", "quote"])
        self.assertEqual(b.caps(), ["Jesus said: “Come to Me,", "all you who are weary,", "and I will give you rest.”"])
        self.assertEqual([b.notes(1)[0]["did"], b.notes(2)[0]["did"]], [["goes on", "comma"], ["mark on"]])

    def test_he_goes_on_in_his_own_words(self):
        """In mid-sentence, after a comma: it is asked again there while the mark is owed."""
        for d, now in (({"digit": "2"}, ["David said: “Blessed be the Lord.”", "God is our salvation,", "and I greet you from the same book."]),
                       ({"digit": "1"}, ["David said: “Blessed be the Lord.", "God is our salvation,", "and I greet you from the same book.”"]),
                       (None, ["David said: “Blessed be the Lord.", "God is our salvation,", "and I greet you from the same book.”"])):
            b = Room()
            b.says("David said: “Blessed be the Lord.”", "God is our salvation,")
            b.tell({"digit": "1"}, doubt(-2))
            b.says("and I greet you from the same book.")
            q = b.out()[1]
            self.assertEqual((q["ask"], q["on"], q["new"]), ("quote", "David said: “Blessed be the Lord. God is our salvation,”", "and I greet you from the same book."))
            b.tell(d)
            self.assertEqual((b.caps(), b.out()), (now, None))
        for lang, one, two, three, now in (                            # where the quoted sentence itself ran on, it ends there; before the comma, but in English
                ("en", "David said: “Blessed be the Lord.”", "God our salvation,", "and I greet you.", ["David said: “Blessed be the Lord,", "God our salvation,”", "and I greet you."]),
                ("es", "Dijo: «Bendito sea el Señor.»", "Dios de nuestra salvación,", "y os saludo.", ["Dijo: «Bendito sea el Señor,", "Dios de nuestra salvación»,", "y os saludo."])):
            b = into(lang)
            b.says(one, two, lang=lang)
            b.tell({"digit": "1"}, SURE)
            b.says(three, lang=lang)
            self.assertEqual(b.tell({"digit": "1"}, {"small": False}, {"digit": "2"}), ["stop", "spelling", "quote"])
            self.assertEqual(b.caps(), now)
        b = self.box("And whoever comes")
        b.tell({"digit": "1"}, doubt(-2))
        b.says("will find rest.")
        self.assertEqual((b.out(), b.caps()[1:]), (None, ["And whoever comes", "will find rest.”"]))       # in the middle of a clause it is not

    def test_as_a_sentence_of_its_own(self):
        b = self.box("I will give you rest.")
        self.assertEqual(b.tell({"digit": "1"}, doubt(-2)), ["quote", "doubt"])
        self.assertEqual(b.caps(), ["Jesus said: “Come to Me.", "I will give you rest.”"])

    def test_in_a_small_letter_it_needs_no_judge(self):
        for comma, one in ((.4, "Jesus said: “Come to Me,"), (.2, "Jesus said: “Come to Me")):
            b = self.box("all you who are weary.")
            self.assertEqual(b.tell({"digit": "1"}, doubt(-2, comma)), ["quote", "doubt"])
            self.assertEqual(b.caps(), [one, "all you who are weary.”"])

    def test_the_caption_after_them_is_up_already(self):
        """In a small letter it has taken the full stop off (seams.patch): they end there all the same,
        and whose words come next is asked in its turn."""
        for more, answers in ((["I will give you rest."], [{"digit": "1"}, doubt(-2)]),
                              (["All you who are weary,", "I will give you rest."], [{"digit": "1"}, doubt(-2), {"digit": "1"}])):
            b = self.box(*more, "and this He does today.")
            self.assertEqual(b.caps()[-2], "I will give you rest")
            b.tell(*answers)
            self.assertEqual((b.caps()[-2:], b.out()[1]["ask"]), (["I will give you rest.”", "and this He does today."], "quote"))
            b.tell({"digit": "2"})
            self.assertEqual(b.caps()[-2:], ["I will give you rest,”", "and this He does today."])

    def test_a_question_in_it(self):
        """Its mark is owed with the closing one, and never comes after it."""
        def box(*more):
            b = Room()
            b.says("Jesus said: “Do you believe this?”", *more)
            b.tell({"digit": "1"}, SURE)
            return b
        b = box("That I am the life.")
        b.tell({"digit": "2"})
        self.assertEqual(b.caps(), ["Jesus said: “Do you believe this", "that I am the life?”"])
        for stops in (lambda b: b.do("stop"), lambda b: b.says("And He adds:")):
            b = box("That I am")
            b.do("stop")
            b.tell({"digit": "2"})
            stops(b)
            self.assertEqual(b.caps()[:2], ["Jesus said: “Do you believe this", "that I am?”"])

    def test_closed_without_another_mark(self):
        """There the closing one is all that parts two sentences: it stays, unless the next goes on in a small letter."""
        for new, asked in (("But follow Me.", None), ("but follow Me.", "quote")):
            b = Room()
            b.says("He told him: “When you are old”", new)
            self.assertEqual(b.out() and b.out()[1]["ask"], asked, new)

    def test_three_dots_stay(self):
        b = Room()
        b.says("He said: “I only wanted to...”", "and he fell silent.")
        b.tell({"digit": "2"})
        self.assertEqual(b.caps(), ["He said: “I only wanted to...”", "and he fell silent."])

    def test_the_mark_goes_back_on_as_it_was_written(self):
        """The full stop before it or after it; French has a space before it too."""
        for lang, one, two, now in (("en", "Jesus said: “Come to Me”.", "I will give you rest.", ["Jesus said: “Come to Me.", "I will give you rest”."]),
                                    ("en", "Jesus said: “Come to Me”.", "Will you?", ["Jesus said: “Come to Me.", "Will you?”"]),
                                    ("en", "Jesus said: “Will you come?”.", "I will give you rest.", ["Jesus said: “Will you come?", "I will give you rest”."]),
                                    ("ru", "Иисус сказал: «Придите ко Мне».", "Я успокою вас.", ["Иисус сказал: «Придите ко Мне.", "Я успокою вас»."]),
                                    ("fr", "Jésus dit : « Venez à moi. »", "Je vous donnerai du repos.", ["Jésus dit : « Venez à moi.", "Je vous donnerai du repos. »"])):
            with self.subTest(one):
                b = into(lang)
                b.says(one, two, lang=lang)
                self.assertEqual(b.tell({"digit": "1"}, doubt(-2)), ["quote", "doubt"])
                self.assertEqual(b.caps(), now)

    def test_his_own_words(self):
        for d in ({"digit": "2"}, None):
            b = self.box("I will tell you why.")
            b.tell(d)
            self.assertEqual((b.caps(), b.out()), (["Jesus said: “Come to Me.”", "I will tell you why."], None))

    def test_back_where_it_was_when_another_begins(self):
        """What leads to the next is in his own words, from the start of its sentence."""
        for new in ("saying: “Take My yoke.”", "He adds:"):
            b = self.box("And this is when")
            b.tell({"digit": "1"}, doubt(-2))
            self.assertEqual(b.caps(), ["Jesus said: “Come to Me.", "And this is when"])
            b.says(new)
            self.assertEqual((b.caps(), b.out()), (["Jesus said: “Come to Me.”", "And this is when", new], None))
            b = self.box("All you who are weary")                      # where that sentence goes on from the quoted one, before the next
            b.tell({"digit": "1"}, SURE)
            b.says(new)
            b.tell({"digit": "1"})
            self.assertEqual(b.caps(), ["Jesus said: “Come to Me,", "all you who are weary”", new])

    def test_where_the_words_stop(self):
        for stops in (lambda b: b.do("stop"), lambda b: b.rings(joins.NEXT_MS), lambda b: b.says("Iar noi credem.", lang="ro"),
                      lambda b: b.do("clear"), lambda b: b.do("clear_wall"), lambda b: b.do("fresh")):
            b = self.box("I will give you")
            b.tell({"digit": "1"}, doubt(-2))
            stops(b)
            self.assertEqual(b.caps()[:2], ["Jesus said: “Come to Me.", "I will give you”"])
            self.assertEqual(next(e[0]["joins"][-1]["did"] for e in reversed(b.of("row")) if e[0]["n"] == 2), ["mark on"])

    def test_never_longer_than_a_verse(self):
        b = self.box("I will give you")
        b.tell({"digit": "1"}, doubt(-2))
        for _ in range(6):
            b.says(" ".join(["word"] * 9))
        self.assertFalse([c for c in b.caps() if "”" in c])
        b.says(" ".join(["word"] * 9))
        self.assertEqual([i for i, c in enumerate(b.caps()) if "”" in c], [0])       # back where it was

    def test_a_full_stop_before_a_small_letter(self):
        """Without a question: "He said: “Come.” and they came." """
        b = self.box("and they came.")
        b.tell({"digit": "2"})
        self.assertEqual(b.caps(), ["Jesus said: “Come to Me,”", "and they came."])
        for lang, one, two, now in (("ro", "El a spus: „Veniți.”", "și au venit.", "El a spus: „Veniți”,"), ("pl", "Powiedział: „Przyjdźcie”.", "i przyszli.", "Powiedział: „Przyjdźcie”"),
                                    ("fr", "Il dit : « Venez. »", "et ils vinrent.", "Il dit : « Venez »,"), ("ru", "Он сказал: «Придёте ли?»", "и они пришли.", None),
                                    ("de", "Er sprach: „Kommt...“", "und sie kamen.", None)):
            with self.subTest(one):                                    # the comma stands inside it in English alone
                b = into(lang)
                b.says(one, two, lang=lang)
                b.tell({"digit": "2"})
                self.assertEqual(b.caps(), [now or one, two])


class EveryLanguage(unittest.TestCase):
    """The same in each language Soniox writes, with its own marks and letters."""

    def mended(self, lang, *captions, answers):
        b = into(lang)
        b.says(*captions, lang=lang)
        b.tell(*answers)
        self.assertIsNone(b.out(), captions)
        return b.caps()

    def test_a_stray_full_stop(self):
        yes = {"small": True}
        for lang, one, two, now, *more in (
                ("fr", "Il leur donna du pain.", "Afin que nul n’ait faim.", ["Il leur donna du pain,", "afin que nul n’ait faim."], yes),
                ("ru", "Он дал им хлеб.", "Чтобы никто не голодал.", ["Он дал им хлеб,", "чтобы никто не голодал."], yes),
                ("el", "Τους έδωσε ψωμί.", "Ώστε κανείς να μην πεινάσει.", ["Τους έδωσε ψωμί,", "ώστε κανείς να μην πεινάσει."], yes),
                ("tr", "Onlara ekmek verdi.", "Işık da verdi.", ["Onlara ekmek verdi,", "ışık da verdi."], yes),
                ("zh", "他给了他们饼。", "免得有人挨饿。", ["他给了他们饼，", "免得有人挨饿。"]),
                ("ja", "その名は。", "今も私たちの上にあります。", ["その名は、", "今も私たちの上にあります。"]),
                ("ko", "1절을 보면.", "사도는 이렇게 말합니다.", ["1절을 보면,", "사도는 이렇게 말합니다."]),
                ("hi", "उसने उन्हें रोटी दी।", "ताकि कोई भूखा न रहे।", ["उसने उन्हें रोटी दी,", "ताकि कोई भूखा न रहे।"]),
                ("he", "הוא נתן להם לחם.", "כדי שאיש לא ירעב.", ["הוא נתן להם לחם,", "כדי שאיש לא ירעב."]),
                ("ar", "أعطاهم خبزا.", "لكي لا يجوع أحد.", ["أعطاهم خبزا،", "لكي لا يجوع أحد."]),
                ("ur", "اس نے انہیں روٹی دی۔", "تاکہ کوئی بھوکا نہ رہے۔", ["اس نے انہیں روٹی دی،", "تاکہ کوئی بھوکا نہ رہے۔"])):
            with self.subTest(lang):
                self.assertEqual(self.mended(lang, one, two, answers=[SURE, {"digit": "1"}, *more]), now)

    def test_a_question(self):
        for lang, one, two, now, *more in (
                ("es", "¿Es este el pan?", "Que bajó del cielo.", ["¿Es este el pan", "que bajó del cielo?"], {"small": True}),
                ("el", "Είναι αυτός;", "Που κατέβηκε.", ["Είναι αυτός", "που κατέβηκε;"], {"small": True}),
                ("zh", "这是那位吗？", "从天上来的。", ["这是那位吗", "从天上来的？"]),
                ("fa", "آیا این اوست؟", "که پایین آمد.", ["آیا این اوست", "که پایین آمد؟"])):
            with self.subTest(lang):
                self.assertEqual(self.mended(lang, one, two, answers=[SURE, {"digit": "2"}, *more]), now)

    def test_a_quotation(self):
        for lang, one, two, now in (("de", "Jesus sprach: „Kommt zu mir.“", "Ich gebe euch Ruhe.", ["Jesus sprach: „Kommt zu mir.", "Ich gebe euch Ruhe.“"]),
                                    ("fr", "Jésus dit : «Venez à moi.»", "Je vous donnerai du repos.", ["Jésus dit : «Venez à moi.", "Je vous donnerai du repos.»"]),
                                    ("ja", "イエスは言われた。「わたしに来なさい。」", "休ませてあげよう。", ["イエスは言われた。「わたしに来なさい。", "休ませてあげよう。」"])):
            with self.subTest(lang):
                self.assertEqual(self.mended(lang, one, two, answers=[{"digit": "1"}, doubt(-2)][:1 if lang == "ja" else 2]), now)

    def test_a_sentence_closed_by_its_verb(self):
        """In Japanese and Korean it stays closed, whatever the speech does: the caption after it stands alone."""
        for lang, one, two in (("ja", "彼は彼らにパンを与えた。", "誰も飢えないように。"), ("ja", "神は私たちを召されました。", "その光のもとへ。"),
                               ("ko", "그가 그들에게 빵을 주었다.", "아무도 굶지 않도록."), ("ko", "우리를 부르셨습니다.", "그분의 빛으로요.")):
            b = into(lang)
            b.says(one, two, lang=lang)
            self.assertIsNone(b.out(), one)

    def test_a_doubt_weighs_more(self):
        """Where Luna is less sure of a stray full stop, a smaller doubt is enough to ask the judge."""
        for lang, asked in (("en", False), ("ro", False), ("es", True), ("ja", True)):
            b = into(lang)
            b.says("Les dio pan.", "Para que nadie pasara hambre.", lang=lang)
            b.tell(doubt((joins.DOUBT["en"] + joins.DOUBT_ELSE) / 2))
            self.assertEqual(b.out() is not None, asked, lang)

    def test_a_pause_leaves_a_mark(self):
        """In Japanese and Korean, where the judge would have none."""
        for lang, one, two, now in (("ja", "この人々が。", "守られています。", ["この人々が、", "守られています。"]),
                                    ("ko", "이 사람들이.", "지켜집니다.", ["이 사람들이,", "지켜집니다."]),
                                    ("zh", "他呼召我们。", "到他的光中。", ["他呼召我们", "到他的光中。"])):
            with self.subTest(lang):
                self.assertEqual(self.mended(lang, one, two, answers=[SURE, {"digit": "2"}]), now)

    def test_no_space_where_a_language_has_none(self):
        b = into("zh")
        b.says("他坐下。", "他给了他们饼。", lang="zh")
        b.tell(doubt(-2))
        b.says("免得有人挨饿。", lang="zh")
        q = b.out()[1]
        self.assertEqual((q["earlier"], q["on"], [text for _, text in q["ways"]]),
                         ("他坐下。", "他给了他们饼。", ["他给了他们饼。免得有人挨饿。", "他给了他们饼，免得有人挨饿。", "他给了他们饼免得有人挨饿。"]))
        self.assertEqual(q["on_src"], "[他给了他们饼。]")
        self.assertEqual([joins.marks(x).words(t) for x, t in (("zh", "免得有人挨饿。"), ("ko", "아무도 굶지 않도록."), ("en", "So that none went hungry."))], [3, 3, 5])

    def test_a_first_word_where_there_is_no_list(self):
        """It is printed small until this service has shown it with a capital inside a line (a name, or in
        German any noun), and Luna has the last word on one that was not shown small."""
        b = into("de")
        b.says("Er gab ihnen Brot.", "Damit niemand hungert.", lang="de")
        self.assertEqual([x for _, x in b.out()[1]["ways"]][1:], ["Er gab ihnen Brot, damit niemand hungert.", "Er gab ihnen Brot damit niemand hungert."])
        self.assertEqual(b.tell(SURE, {"digit": "1"}, {"small": True}), ["doubt", "stop", "spelling"])
        b.says("Brot vom Himmel.", lang="de")
        self.assertEqual([x for _, x in b.out()[1]["ways"]][1], "Er gab ihnen Brot, damit niemand hungert, Brot vom Himmel.")
        self.assertEqual(b.tell(SURE, {"digit": "1"}, {"small": False}), ["doubt", "stop", "spelling"])
        self.assertEqual(b.caps(), ["Er gab ihnen Brot,", "damit niemand hungert,", "Brot vom Himmel."])

    def test_the_capital_after_a_small_article(self):
        """An Afrikaans or Dutch sentence that begins with 'n or 's has it on the next word."""
        self.assertEqual(self.mended("af", "Hy gee ons vrede.", "'n Vrede wat alle begrip oortref.", answers=[SURE, {"digit": "1"}]),
                         ["Hy gee ons vrede,", "'n vrede wat alle begrip oortref."])
        self.assertEqual([joins.marks(x).small(t) for x, t in (("nl", "'s Avonds"), ("nl", "“'t Is"), ("af", "Hy"), ("en", "'n It"))],
                         ["'s avonds", "“'t is", "hy", "'n It"])

    def test_thai_is_left_as_it_is(self):
        """It is written without full stops, so none is stray, and nothing says where quoted words end."""
        b = into("th")
        b.says("พระเยซูตรัสว่า “จงมาหาเรา”", "เราจะให้ท่านหยุดพัก", "ท่านจะพบ.", "ความสงบ", lang="th")
        self.assertIsNone(b.out())

    def test_i_is_a_pronoun_in_english_alone(self):
        self.assertEqual([joins.marks(x).small("I discepoli") for x in ("en", "it", "pl")], ["I discepoli", "i discepoli", "i discepoli"])
        self.assertEqual([joins.marks(x).small("İsa geldi") for x in ("tr", "az")], ["isa geldi"] * 2)

    def test_the_words_for_god_are_the_ones_the_translators_are_told(self):
        import languages
        self.assertEqual(set(joins.DIVINE), set(languages.DIVINE_CAPS))
        for lang in ("pl", "ru", "uk"):
            self.assertLessEqual(set(languages.DIVINE_CAPS[lang][1].split()), joins.DIVINE[lang], lang)


class Elsewhere(unittest.TestCase):
    def test_only_noted(self):
        b = Room(join_judge="log")
        b.says("Jesus said: “Come to Me.”", "All who are weary.")
        b.tell({"digit": "1"}, SURE, {"digit": "1"})
        self.assertEqual((b.caps(), b.of("history_fix")), (["Jesus said: “Come to Me.”", "All who are weary."], []))
        self.assertEqual(b.notes(1), [{"quote": "1", "doubt": 1, "judge": "1", "would": ["goes on", "comma"], "ms": 0}])

    def test_cleared_it_is_forgotten(self):
        for clear in ("clear", "clear_wall"):
            b = Room()
            b.says("He gave them bread.", "So that none went hungry.")
            call, _ = b.out()
            b.do(clear)
            self.assertIn((call,), b.of("drop"))
            b.do("answer", call=call, data=SURE)
            b.says("Not even one.")
            self.assertIsNone(b.out())
            self.assertFalse([c for c in b.of("caption") if c[0] == "fix"])

    def test_what_was_at_the_router_as_the_wall_was_cleared(self):
        """It goes up, but no transcript has it any more, and it can't be changed: nor is the one after it."""
        for first, new in (("He gave them bread.", "So that none went hungry."), ("Jesus said: “Come to Me.”", "All you who are weary.")):
            b = Room()
            b.slow = True
            b.says(first)
            b.do("clear")
            b.do("answer", call=b.of("ask")[-1][0], data={"route": False})
            b.slow = False
            b.says(new)
            self.assertEqual((b.caps(), b.out()), ([first, new], None))
            b.says("Not even the children.")
            self.assertEqual(b.out()[1]["on"], new)

    def two(self, *captions):
        """The last two in one row, as when a language's captions change hands."""
        b = Room()
        b.says(captions[0])
        for text in captions[1:-1]:
            b.says(text)
            b.tell(SURE, {"digit": "2"})
        row = list(b.p.rows.values())[-1]
        b.do("open")
        b.p.show(captions[-1], row, [], "en", "soniox", src="[x]")
        b.fx += b.p._fx
        return b, row.j

    def test_two_captions_in_one_row(self):
        """The cell holds both, and each is mended in it."""
        b, j = self.two("He gave them bread.", "So that none went hungry.")
        b.tell(SURE, {"digit": "2"})
        self.assertEqual((j["tgt"], j["went_up"]), ("He gave them bread so that none went hungry.", "He gave them bread. So that none went hungry."))

    def test_the_later_of_two_equal_ones(self):
        b, j = self.two("Amen.", "Amen.")
        b.tell(doubt(-2))
        b.says("So be it.")
        b.tell(SURE, {"digit": "1"})
        self.assertEqual((b.caps(), j["tgt"], j["went_up"]), (["Amen.", "Amen,", "so be it."], "Amen. Amen,", "Amen. Amen."))

    def test_one_that_joins_a_mended_one(self):
        b, j = self.two("He gave them bread.", "So that none went hungry.", "Not even the children.")
        self.assertEqual((j["tgt"], j["went_up"]), ("so that none went hungry. Not even the children.", "So that none went hungry. Not even the children."))
        b.tell(SURE, {"digit": "1"})
        self.assertEqual((j["tgt"], j["went_up"]), ("so that none went hungry, not even the children.", "So that none went hungry. Not even the children."))

    def test_changed_while_it_was_asked_about(self):
        """The quotations' own repairs (quotes.py) change captions too."""
        b = Room()
        b.says("He gave them “bread.", "So that none went hungry.")
        b.tell(SURE)
        b.p.quotes._forget()
        b.tell({"digit": "2"})
        self.assertEqual([c.cap.text for c in b.p.joins._caps], ["He gave them bread.", "So that none went hungry."])
        self.assertTrue(b.notes(1)[0]["changed"])

    def test_a_fault_leaves_the_captions_as_they_are(self):
        b = Room()
        b.says("He gave them bread.", "So that none went hungry.")
        b.tell({"no": "score"})
        self.assertEqual((len(b.said("join: KeyError")), b.out()), (1, None))
        b.says("Not even the children.")
        self.assertEqual(b.out()[1]["ask"], "doubt")

    def test_each_language_has_its_own(self):
        b = Room(langs=["ro", "en", "hu"], heard=["ro", "en", "hu"])
        for lang in ("en", "hu"):
            b.do("lane_open", lang=lang, tap=None)

        def say(lang, ro, text):
            b.do("lane_soniox", lang=lang, msg={"tokens": src(ro) + xl(text, lang)}, audio=(b.now, 0))
        say("en", "Le-a dat pâine.", "He gave them bread.")
        say("hu", "Le-a dat pâine.", "Kenyeret adott nekik.")
        say("hu", "Ca nimeni să nu flămânzească.", "Hogy senki se éhezzen.")
        self.assertEqual((b.out()[1]["lang"], b.out()[1]["on"]), ("hu", "Kenyeret adott nekik."))
        b.tell(doubt(-2))
        say("en", "Ca nimeni să nu flămânzească.", "So that none went hungry.")
        self.assertEqual((b.out()[1]["lang"], b.out()[1]["src_lang"], b.out()[1]["on"]), ("en", "ro", "He gave them bread."))
        b.tell(SURE)
        b.do("set", langs=["ro", "hu", "de"])                          # English goes as its answer is on the way
        b.tell({"digit": "2"})
        self.assertEqual(b.caps(), ["He gave them bread", "Kenyeret adott nekik.", "Hogy senki se éhezzen.", "so that none went hungry."])

    def test_a_third_language(self):
        """Each has a stream of its own from here on: what is owed is put where the last caption of both ends."""
        b = Room()
        b.says("Jesus said: “Come to Me.”", "I will give you")
        b.tell({"digit": "1"}, doubt(-2))
        b.do("set", langs=["ro", "en", "hu"])
        self.assertEqual(b.caps(), ["Jesus said: “Come to Me.", "I will give you”"])
        b.do("set", langs=["ro", "en"])
        b.says("So that you may rest.")                                # others were up in between
        self.assertIsNone(b.out())

    def test_no_word_ever_changes(self):
        """Anything said, any answer, in any order, whatever the operator does: only marks move and first
        letters change, no closing mark is lost, and the record has what the wall has."""
        marks = ["", "", ",", ".", ".", "?", "!", ".”", "”.", "”", "...", "...”", ":"]
        for lang, seeds, starts, more, ends_ in (
                ("en", 200, "He gave|So that none|Which|And|and so|of whom|I|God|“Come|Wine|– But|Lord,|2", "bread|them all|who came|hungry away|them. He ate", marks),
                ("ru", 40, "Он дал|Чтобы|И|и так|Бог|«Придите|Вино|– Но|Господь,|2", "хлеб|им всем|голодных. Он ел", [m.replace("”", "»") for m in marks]),
                ("fr", 40, "Il donna|Afin que|Et|et ainsi|Dieu|« Venez|2", "du pain|à tous. Il mangea", [m.replace("”", " »") for m in marks]),
                ("af", 40, "Hy gee|'n Vrede|En|God|“Kom", "brood|vir almal. Hy eet", marks),
                ("el", 40, "Έδωσε|Ώστε|Και|και|Θεός|«Ελάτε", "ψωμί|σε όλους", [m.replace("”", "»").replace("?", ";") for m in marks]),
                ("zh", 40, "他给了|免得|而且|神|“来吧|酒|2", "饼|他们|众人。他吃了", ["", "", "，", "。", "。", "？", "！", "。”", "”。", "”", "......", "："]),
                ("ko", 40, "그가|아무도|그리고|하나님|“오라", "빵을 주었다|그들을|보면", marks),
                ("hi", 40, "उसने|ताकि|और|परमेश्वर|“आओ", "रोटी दी|सब को", [m.replace("...", "…").replace(".", "।") for m in marks]),
                ("ar", 40, "أعطاهم|لكي|والله|«تعالوا", "خبزا|جميعا", [m.replace("”", "»").replace(",", "،").replace("?", "؟") for m in marks]),
                ("th", 10, "เขาให้|เพื่อ|“มาเถิด", "ขนมปัง|พวกเขา", marks)):
            with self.subTest(lang):
                self.any_service(lang, seeds, starts.split("|"), more.split("|"), ends_)

    def any_service(self, lang, seeds, starts, more, ends_):
        opener, closer = joins.quotes.style(lang)
        for seed in range(seeds):
            r, b = random.Random(seed), into(lang)
            for _ in range(40):
                x = r.random()
                b.slow = r.random() < .1
                if x < .55:
                    b.says(f"{r.choice(starts)}{joins.marks(lang).gap}{r.choice(more)}{r.choice(ends_)}", lang=lang if r.random() >= .05 else "ro" if lang == "en" else "en")
                elif x < .87 and b.out():
                    ask = b.out()[1]["ask"]
                    b.tell(r.choice([None, doubt(r.choice([-1, 1]), r.random() / 2, r.random() / 2) if ask == "doubt" else {"small": r.random() < .5} if ask == "spelling"
                                     else {"digit": r.choice("123")}]))
                elif x < .9:
                    b.rings(r.choice([300, 9000]))
                elif x < .94:
                    b.wait(r.choice([100, 2000, 25000]))
                elif x < .96:
                    b.do(r.choice(["clear", "clear_wall"]))
                elif x < .98:
                    b.do("mic", mode="singing")
                    b.do("mic", mode="speaking")
                    b.do("open")
                else:
                    b.checked()
            b.slow = False
            b.do("stop")
            b.checked()
            before = {}
            for kind, cap, text, *_ in b.of("caption"):
                before.setdefault(cap, text)
            while b.out():
                b.tell(r.choice([None, {"digit": "1"}]) if b.out()[1]["ask"] in ("stop", "quote") else None)
            words = lambda t: re.sub(r"[^\w\s]", "", t).lower().split()          # noqa: E731
            self.assertEqual([words(t) for t in b.caps()], [words(t) for t in before.values()], seed)
            self.assertEqual("".join(b.caps()).count(closer), "".join(before.values()).count(closer), seed)
            self.assertFalse(b.of("error") + [x for x in b.of("log") if x[0] == "warn" and "check over" not in x[1]], seed)
            self.assertFalse(b.p.joins._owed or b.p.joins._asks or b.p.joins._gen or b.p.joins._line, seed)
            rows = [j for j in b.p.lines if j.get("tgt")]
            for text, first, j in zip(b.caps(), before.values(), rows, strict=True):
                bare = [re.sub(f"[“„{opener}] ?", "", t) for t in (text, text + ".", j["tgt"])]     # what quotes.py and seams.py take off is not taken out of it
                self.assertIn(bare[2], bare[:2], seed)
                self.assertEqual(j.get("went_up", j["tgt"]), first, seed)


ASK = {"lang": "en", "src_lang": "ro", "earlier": "They sat down.", "on": "He gave them bread.", "on_src": "Le-a dat pâine.",
       "new": "So that none went hungry.", "new_src": "Ca nimeni să nu flămânzească."}
WAYS = [["keep", "bread. So"], ["comma", "bread, so"], ["none", "bread so"]]


class Judge(unittest.TestCase):
    """What Luna and the judge are asked, and how their answers are read."""

    def ask(self, luna=None, digit="2", **q):
        self.seen = []

        def answers(text, qs, timeout, line):
            self.seen.append((text, qs, line))
            return {x["name"]: luna(x) for x in qs}

        def short_answer(model, told, said, timeout):
            self.seen.append((model, told, said))
            return digit, {"prompt": 1000, "cached": 0, "output": 100}
        with mock.patch.object(judge.router_gate, "answers", answers), mock.patch.object(judge.translate_openai, "short_answer", short_answer), \
                mock.patch.object(judge.costs, "llm") as self.cost:
            return judge.answer({**ASK, **q})

    def test_what_is_shown(self):
        self.ask(ask="stop")
        self.assertEqual(self.seen[0][2], "Earlier on the screen: They sat down.\n\nSENTENCE ON THE SCREEN (English): He gave them bread.\nas it was spoken (Romanian): Le-a dat pâine.\n\n"
                                          "NEW CAPTION (English): So that none went hungry.\nas it was spoken (Romanian): Ca nimeni să nu flămânzească.")
        self.ask(ask="quote", earlier="", src_lang="xx")
        self.assertTrue(self.seen[0][2].startswith("QUOTATION ON THE SCREEN (English): He gave them bread.\nas it was spoken (the other language): "))

    def test_both_orders_make_one_score(self):
        def first(x):                                                  # she likes whatever is printed first
            return {c["value"]: .6 if not i else .4 / (len(x["choices"]) - 1) for i, c in enumerate(x["choices"])}
        got = self.ask(first, ask="doubt", ways=WAYS)
        self.assertEqual((got["keep"], got["comma"], got["none"], got["tail"]), (.4, .2, .4, .5))
        self.assertAlmostEqual(got["s"], .203, 3)
        qs = self.seen[0][1]
        self.assertEqual([[c["description"] for c in q["choices"]] for q in qs[:2]], [["bread. So", "bread, so", "bread so"], ["bread so", "bread, so", "bread. So"]])
        self.assertEqual([[c["value"] for c in q["choices"]] for q in qs[2:]], [["own", "tail"], ["tail", "own"]])
        self.assertEqual(self.seen[0][2], "Punctuation")

    def test_the_likelier_letter(self):
        ways = [["keep", "a"], ["comma, small", "b"], ["none, small", "c"], ["comma, capital", "d"], ["none, capital", "e"]]
        for likes, small in (("b", True), ("e", False)):
            got = self.ask(lambda x: {c["value"]: .8 if c["description"] == likes else .05 for c in x["choices"]}, ask="spelling", ways=ways)    # noqa: B023
            self.assertEqual((got["small"], len(self.seen[0][1])), (small, 2))

    def test_refused(self):
        self.assertIsNone(self.ask(lambda x: None if x["name"] == "t2" else {c["value"]: .5 for c in x["choices"]}, ask="doubt", ways=WAYS))

    def test_the_marks_of_the_text_as_it_is_printed(self):
        """A translation may close a sentence where the speech runs on. English and Romanian are asked as
        they were measured."""
        for lang, told in (("en", False), ("ro", False), ("es", True), ("ja", True)):
            self.ask(ask="stop", lang=lang)
            self.assertEqual("each a whole sentence in" in self.seen[0][1], told, lang)
            self.ask(ask="quote", lang=lang)
            self.assertNotIn("each a whole sentence in", self.seen[0][1])

    def test_a_digit(self):
        self.assertEqual({k: v for k, v in self.ask(ask="stop", digit="1").items() if k != "ms"}, {"digit": "1"})
        self.assertEqual((self.seen[0][0], self.cost.call_args), ("gpt-6.2-sol", mock.call("gpt-6.2-sol", prompt=1000, cached=0, output=100, line="Punctuation")))
        for odd in ("", "I think 3", "4"):
            self.assertIsNone(self.ask(ask="quote", digit=odd))


@need_flask
class TheServer(unittest.TestCase):
    """aron/translate.py: the provider the engine asks, and the translator's context."""

    def test_asked_only_with_a_key_and_unless_turned_off(self):
        for key, setting, now in ((False, "on", "off"), (True, "", "on"), (True, " Log", "log"), (True, "0ff", "on"), (True, "off", "off")):
            s = load_server(CT_JOIN_JUDGE=setting)
            t, status = s.parts.translate, s.parts.status
            with mock.patch.object(t, "HAS_OPENAI_KEY", key), mock.patch.object(status, "HAS_OPENAI_KEY", key), \
                    mock.patch.object(t.join_judge, "answer", lambda data, timeout: {"digit": "1", "ms": 5}):
                caps = status._caps()
                self.assertEqual((caps["join_judge"], status._pipeline_env()["join_judge"]), (now, now), setting)
                self.assertEqual(t.join_check({**ASK, "ask": "stop"}), None if now == "off" else {"digit": "1", "ms": 5})
        self.assertEqual(caps["join_model"], "gpt-6.2-sol")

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
