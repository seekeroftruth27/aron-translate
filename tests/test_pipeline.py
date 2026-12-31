"""From Soniox's words to captions on the server: aron/pipeline, its rules, the porting traps
(docs/v3-plan.md, Appendix B), and beside the page's own code over the same input."""
import ast
import json
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aron import js                                                  # noqa: E402
from aron.pipeline import fillers, quotes, router, seams             # noqa: E402
from aron.pipeline.core import BARE_WORDS, Pipeline                  # noqa: E402
from aron.pipeline.direction import Direction                        # noqa: E402
from aron.pipeline.gate import Gate                                  # noqa: E402
from aron.pipeline.model import Cap, Config, Row                     # noqa: E402
from aron.pipeline.words import Words, lang_stats                    # noqa: E402
from mic_page import MiniRacer                                       # noqa: E402
from pipe_page import PagePipe, PortPipe                             # noqa: E402

SCRIPTS = os.path.join(ROOT, "validation", "scripts")
with open(os.path.join(ROOT, "app", "cut_models.json"), encoding="utf-8") as _f:
    MODELS = json.load(_f)
need_js = unittest.skipUnless(MiniRacer, "needs mini-racer (pip install -r requirements-dev.txt)")
need_validation = unittest.skipUnless(os.path.isdir(SCRIPTS), "needs validation/")


def src(text, lang="ro", conf=.99, **kw):
    """Final words as Soniox sends them, one token a word."""
    return [{"text": " " + w, "is_final": True, "language": lang, "confidence": conf, **kw} for w in text.split()]


def xl(text, lang="en", final=True):
    return [{"text": " " + w, "is_final": final, "language": lang, "translation_status": "translation"} for w in text.split()]


class Box:
    """A pipeline listening, on a clock of its own."""

    def __init__(self, home="", start=True, models=None, **cfg):
        cfg = {"langs": ["en", "ro"], **cfg}
        self.p, self.now, self.fx = Pipeline(Config(**cfg), home, models=models), 1000, []
        if start:
            self.do("start")
            self.do("open")
            self.do("tap", tap=7)

    def do(self, what, **data):
        got = self.p.handle(self.now, 1_700_000_000_000 + self.now, what, **data)
        self.fx += got
        return got

    def hear(self, *tokens, **msg):
        return self.do("soniox", msg={"tokens": [t for part in tokens for t in (part if isinstance(part, list) else [part])], **msg})

    def seg(self, ro, en, **kw):
        return self.hear(src(ro, **kw), xl(en))

    def wait(self, ms):
        self.now += ms

    def answer(self, data, call=None):
        return self.do("answer", call=call or max(e[1] for e in self.fx if e[0] == "ask"), data=data)

    def of(self, kind, fx=None):
        return [e[1:] for e in (self.fx if fx is None else fx) if e[0] == kind]

    def caps(self):
        """The wall as it stands: every caption with its fixes."""
        wall = {}
        for kind, cap, text, *_ in self.of("caption"):
            wall[cap] = text
        return list(wall.values())

    def said(self, part):
        return [t for _, t in self.of("log") if part in t]


class Text(unittest.TestCase):
    """Appendix B: text as JavaScript reads it."""

    def test_space(self):
        self.assertEqual(js.words("a﻿b c d"), ["a", "b", "c", "d"])
        self.assertEqual(js.words("a\u0085b\x1cc"), ["a\u0085b\x1cc"])     # space to Python alone
        self.assertEqual(js.trim("﻿ a  "), "a")
        self.assertEqual(js.trim("\u0085a"), "\u0085a")
        self.assertEqual([js.space(c) for c in (" ", "\ufeff", "\u0085", "\x1c", "")], [True, True, False, False, False])

    def test_letters_and_numbers(self):
        self.assertTrue(all(js.letnum(c) for c in "ș一ªⅣ½٣"))
        self.assertFalse(any(js.letnum(c) for c in "_-’́😀"))
        self.assertFalse(js.lower_letter("ª"))                             # lower case to Python's islower()
        self.assertEqual(seams.word_key("Pământul,"), "pământul")
        self.assertEqual(seams.word_key("—"), "—")

    def test_length_is_in_utf16_units(self):
        self.assertEqual((js.length("a😀"), js.clip("ab😀c", 4), js.clip("ab😀c", 3), js.clip("ab", 5)), (3, "ab😀", "ab", "ab"))

    def test_rounding(self):
        self.assertEqual([js.js_round(x) for x in (2.5, -2.5, .49999999999999994)], [3, -2, 0])
        self.assertEqual([js.to_fixed(x, 2) for x in (.125, .005, 1.005, 0)], ["0.13", "0.01", "1.00", "0.00"])
        self.assertEqual([js.num(x) for x in (200.0, .5, None, 3)], [200, .5, "null", 3])

    def test_a_mean_is_added_up_in_order(self):
        xs = [1e16, 1.0, -1e16]
        self.assertEqual(js.mean(xs), 0.0)                                 # Python's sum() would give 1/3
        self.assertEqual(js.mean([.1] * 10), .09999999999999999)


class Pure(unittest.TestCase):
    def test_the_pipeline_reaches_nothing(self):
        """No network, threads or clock, and nothing of the server's (V3-DESIGN.md §5)."""
        may = {"collections", "re", "", "gate", "words", "router", "quotes", "seams", "fillers", "model", "direction", "core",
               "cut", "wet", "pump"}
        here = os.path.join(ROOT, "aron", "pipeline")
        for name in sorted(os.listdir(here)):
            if name.endswith(".py"):
                with open(os.path.join(here, name), encoding="utf-8") as f:
                    tree = ast.parse(f.read())
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        self.assertLessEqual({a.name for a in node.names}, may, name)
                    elif isinstance(node, ast.ImportFrom):
                        self.assertIn(node.module or "", may, name)
                        if not node.module:
                            self.assertLessEqual({a.name for a in node.names}, may | {"js"}, name)
                        self.assertTrue(node.level, name)
                    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                        self.assertNotIn(node.func.id, {"open", "eval", "exec", "print", "input", "__import__"}, name)


class WordsTest(unittest.TestCase):
    def words(self, *tokens):
        w = Words()
        for text, *rest in tokens:
            s, e, conf, lang = (list(rest) + [None] * 4)[:4]
            w.add(text, {"start_ms": s, "end_ms": e, "confidence": conf, "language": lang}, None if e is None else e + 1000)
        return w

    def test_a_word_is_as_sure_as_its_least_sure_piece_and_as_late_as_its_last(self):
        w = self.words((" Dom", 10, 50, .9, "ro"), ("nul", 60, 90, .4, "ro"), (".", 400, 450, .1, "ro"), (" e", 500, 520, 1, "en"))
        n = len(w.text)
        self.assertEqual(w.conf(n), [.4, 1])                               # the mark's own does not count
        self.assertEqual(w.said(n), [1090, 1520])
        self.assertEqual(w.span(n, 7), {"tap": 7, "s": 10, "e": 520})
        self.assertEqual(w.word_langs(n), ["ro", "en"])
        self.assertEqual(w.lang_letters(n), [("ro", 6), ("en", 1)])

    def test_without_times_there_is_no_span(self):
        w = self.words((" a",), (" b",))
        self.assertEqual((w.span(4, 7), w.said(4), w.conf(4)), (None, [None, None], [None, None]))
        self.assertIsNone(self.words((" a", 1, 2)).span(2, None))          # nor without the stream's audio

    def test_what_is_taken_is_gone_and_what_is_left_keeps_its_evidence(self):
        w = self.words((" una", 1, 2, .5, "ro"), (" două", 3, 4, .6, "ro"), (" trei", 5, 6, .7, "ro"))
        self.assertEqual(w.take(w.cut(9)), " una două")
        self.assertEqual((w.text, w.sent, w.end, len(w.toks)), (" trei", 9, 14, 1))
        self.assertEqual(w.conf(5), [.7])
        self.assertEqual((w.cut(3), w.cut(99)), (0, 5))                    # behind the cursor; past the end

    def test_offsets_past_the_basic_plane(self):
        w = self.words((" 😀𝒜", 1, 2, .5, "ro"), (" doi", 3, 4, .6, "ro"))
        self.assertEqual(w.conf(len(w.text)), [.5, .6])
        self.assertEqual(w.take(w.cut(3)), " 😀𝒜")
        self.assertEqual(w.conf(len(w.text)), [.6])

    def test_the_language_most_are_and_the_first_of_a_tie(self):
        self.assertEqual(lang_stats(["en", "ro", None, "ro", "en"]), ("en", 2, 4, .5))
        self.assertEqual(lang_stats([]), (None, 0, 0, 0))

    def test_a_last_character_that_is_no_space_may_be_welded_to(self):
        w = Words()
        self.assertFalse(w.open_ended())
        for text, want in ((" a", True), ("", True), (" ", False), ("", False), ("\ufeff", False), (".", True)):
            w.add(text, {}, None)
            self.assertEqual(w.open_ended(), want, text)
        w.take(w.cut(99))
        self.assertTrue(w.open_ended())                                    # taken or not

    def test_every_word_once(self):
        r = random.Random(1)
        w, said, got = Words(), "", ""
        for _ in range(500):
            tx = r.choice([" a", "b", ".", " 😀", ""])
            w.add(tx, {}, None)
            said += tx
            if r.random() < .2:
                got += w.take(w.cut(r.randint(0, w.end + 3)))
        self.assertEqual(got + w.text, said)


class FillerCases:
    def test_what_is_left_keeps_the_case_the_text_began_with(self):
        for was, now in (("uh, to repent,", "to repent,"), ("umblă în lumină", "umblă în lumină"), ("ermetic închis", "ermetic închis"),
                         ("Uh, to repent,", "To repent,"), ("“Uh, come.”", "“Uh, come.”"), ("ăă, probabil", "probabil"), ("ĂĂ, probabil", "Probabil"),
                         ("1. uh, so", "1. so"), ("— Um, so", "— So")):
            self.assertEqual(self.drop(was), now, was)


class FillersOfTheServer(FillerCases, unittest.TestCase):
    drop = staticmethod(fillers.drop)


@need_js
class FillersOfThePage(FillerCases, unittest.TestCase):
    def setUp(self):
        self.page = PagePipe()
        self.addCleanup(self.page.close)

    def drop(self, text):
        return self.page.js.eval(f"defill({json.dumps(text)})")


class Fillers(unittest.TestCase):
    def test_hesitations_go(self):
        for was, now in (("Uh, he comes to see me.", "He comes to see me."), ("from Oxville, uh.", "from Oxville."), ("and, um, then", "and then"),
                         ("Um uh well", "Well"), ("Uh.", ""), ("He said, mm, yes", "He said yes"), ("ĂĂ, Domnul", "Domnul"), ("„Uh, da”", "„Uh, da”"),
                         ("the umbrella, huh", "the umbrella, huh"), ("the museum", "the museum"), ("", "")):
            self.assertEqual(fillers.drop(was), now, was)

    def test_a_caption_of_marks_alone_is_none(self):
        self.assertEqual([fillers.drop(x) for x in ("—", "“ ”", "...")], ["", "", ""])


class Seams(unittest.TestCase):
    def test_a_full_stop_the_next_caption_goes_on_from(self):
        self.assertEqual(seams.patch("set sail from Crete.", "so that"), "set sail from Crete")
        for before, after in (("Crete.", "So that"), ("Crete…", "so"), ("Crete...", "so"), ("Crete?", "so"), (".", "so"), ("Crete.", ""), ("Crete.", "“so"), ("Crete.", "ªo")):
            self.assertEqual(seams.patch(before, after), before)

    def test_a_restated_sentence_is_dropped_but_never_the_last(self):
        c = seams.Commits()
        c.note("The Lord is my shepherd and I shall not want.")
        self.assertEqual(c.drop_restated("The Lord is my shepherd, I shall not want. He leads me."), ("He leads me.", 1))
        self.assertEqual(c.drop_restated("The Lord is my shepherd, I shall not want."), ("The Lord is my shepherd, I shall not want.", 0))
        self.assertEqual(c.drop_restated("The Lord is my shepherd, I shall not fear nor want. He leads me.")[1], 1)        # 9 of 11 words
        self.assertEqual(c.drop_restated("The Lord was our shepherd. He leads me.")[1], 0)                                  # 3 of 5
        self.assertEqual(c.drop_restated("My shepherd. He leads me."), ("My shepherd. He leads me.", 0))      # too short to judge
        for text in "abc":
            c.note(text)
        self.assertEqual(c.drop_restated("The Lord is my shepherd, I shall not want. He leads me.")[1], 0)     # forgotten

    def test_a_sentence_end_is_followed_by_space_or_nothing(self):
        self.assertEqual([seams.terminal_end(t) for t in ("a.b c.", "a.”﻿b", "a.\u0085b", "3.5", "")], [6, 3, -1, -1, -1])

    def test_the_same_words_again_are_a_refrain_unless_the_same_audio(self):
        d = seams.Dispatched()
        self.assertEqual(d.repeated("Mai este har.", [100, 200]), (False, None))
        self.assertEqual(d.repeated("Mai este har.", [150, 300]), (True, None))
        self.assertEqual(d.repeated("Mai este har.", [200, 300]), (True, None))
        self.assertEqual(d.repeated("Mai este har.", [5000, 5100]), (False, 4.8))
        self.assertEqual(d.repeated("Mai este har.", []), (True, None))     # without times, words are all there is
        self.assertEqual(d.repeated("", [1]), (False, None))


class QuotesTest(unittest.TestCase):
    def setUp(self):
        self.wall, self.logs = {}, []
        self.q = quotes.Quotes(self.edit, lambda level, text: self.logs.append(text))
        self.n = 0

    def edit(self, cap, fn):
        now = js.one_space(fn(cap.text))
        changed, cap.text = now != cap.text, now
        return changed

    def show(self, text, lang="en"):
        text = self.q.fix(text, lang)
        self.n += 1
        cap = Cap(self.n, Row(self.n, {}, 0), lang, text)
        self.q.bind(cap)
        return cap

    def test_one_style_a_language(self):
        for lang, want in (("en", "“da” zise"), ("ro", "„da” zise"), ("de", "„da“ zise"), ("fr", "«da» zise"), ("ja", "「da」 zise")):
            for text in ("\"da\" zise", "“da” zise", "«da» zise"):
                self.assertEqual(self.q.fix(text, lang), want, (lang, text))

    def test_a_closer_with_nothing_open_goes(self):
        self.assertEqual(self.show("more like Christ.” Amen?").text, "more like Christ. Amen?")

    def test_it_stays_open_across_captions_until_it_closes(self):
        a, b = self.show("He said, “Come"), self.show("to me.” And then")
        self.assertEqual((a.text, b.text, self.q.open, self.q.shut), ("He said, “Come", "to me.” And then", None, True))
        self.show("“Come, and")
        self.show("“go,” he said, again.” Amen")                           # an opener came first
        self.assertEqual((self.q.open, self.q.shut), (None, False))

    def test_where_a_captions_marks_reach_past_it(self):
        for text, want in (("a “b", (2, -1)), ("a” b” c", (-1, 1)), ("“a” b", (-1, -1)), ("“a “b", (0, -1)), ("a \"b", (2, -1)), ("a\" b", (-1, 1)), ("", (-1, -1))):
            self.assertEqual(quotes.ends(text, False), want, text)
        self.assertEqual((quotes.ends("„a“ b", True), quotes.ends("„a “b", True), quotes.ends("„a “b", False)), ((-1, -1), (-1, -1), (0, -1)))

    def test_an_opener_never_closed_is_taken_back(self):
        a = self.show("He said, “Come")
        self.show("word " * 57 + "two\u00a0words")
        self.assertEqual((a.text, self.q.open.words), ("He said, “Come", 60))
        self.show("one")
        self.assertEqual((a.text, self.q.open), ("He said, Come", None))
        self.assertEqual(self.logs, ["quote: took back an opening mark that was never closed"])
        b = self.show("“" + "word " * 61)                                   # too long by itself
        self.assertEqual((b.text[:4], self.q.open), ("word", None))

    def test_so_is_one_another_follows_or_the_direction_leaves(self):
        a = self.show("“Come")
        b = self.show("and “go")
        self.assertEqual((a.text, b.text), ("Come", "and “go"))
        self.show("Du-te", "ro")
        self.assertEqual(b.text, "and go")

    def test_the_second_of_two_openers_is_the_one_taken_back(self):
        a = self.show("“yes” and “no")
        self.assertEqual((a.text, self.q.open.n, self.q.open.words), ("“yes” and “no", 1, 1))
        self.q.take_back(self.q.open)
        self.assertEqual(a.text, "“yes” and no")

    def test_a_translators_marks_follow_the_source(self):
        f = lambda t, s: quotes.follow_source(t, s, "en")                   # noqa: E731
        self.assertEqual(f("“He is the way", "El este calea"), "He is the way")
        self.assertEqual(f("He is the way”", "El este calea"), "He is the way")
        self.assertEqual(f("He is the way", "El este calea”"), "He is the way”")
        self.assertEqual(f("He is the “way”", "El este calea"), "He is the “way”")
        self.assertEqual(f("“He is the way", "„El este calea"), "“He is the way")
        self.assertEqual(f("He is the way.", "El este calea” și"), "He is the way.")    # not at the line's end
        self.assertEqual(f("", "x"), "")

    def test_the_mark_moves_to_the_caption_before(self):
        a, b = self.show("He said, “Come to me"), self.show("and then I went.”")
        self.q.open = None
        self.q.close_back(quotes.Open(a, 0, 3), a, b, True, .1)
        self.assertEqual((a.text, b.text), ("He said, “Come to me”", "and then I went."))

    def test_where_the_mark_is_already_it_stays_one(self):
        a, b = self.show("“Come to me.”"), self.show("and then")
        self.q.close_back(quotes.Open(a, 0, 3), a, b, False, .1)
        self.assertEqual(a.text, "“Come to me.”")

    def test_and_where_it_only_opened_there_the_opener_goes(self):
        a = self.show("He said, “")
        o = self.q.open
        self.q.close_back(o, a, self.show("and then"), False, .1)
        self.assertEqual((a.text, self.q.open), ("He said,", None))


class GateTest(unittest.TestCase):
    def setUp(self):
        self.cfg, self.g = Config(langs=["en", "ro"]), Gate()

    def tongues(self, letters, conf=(), now=0):
        return self.g.tongues(letters, conf, self.cfg, now)[0]

    def test_a_language_nobody_here_speaks(self):
        self.assertEqual(self.tongues([("sw", 10), ("ro", 4)]), {"code": "tongue", "note": "(not a language of this service)", "detail": "71% sw"})
        self.g = Gate()
        self.assertIsNone(self.tongues([("sw", 10), ("ro", 7)]))           # under 60%
        self.assertIsNone(self.tongues([("sw", 11)]))
        self.assertTrue(self.tongues([("sw", 12), ("ro", 8)]))
        self.g = Gate()
        self.assertIsNone(self.tongues([("he", 6)]))                       # a quoted word
        self.assertIsNone(self.tongues([(None, 50)]))

    def test_after_tongues_a_fragment_is_the_same_speech(self):
        self.assertTrue(self.tongues([("sw", 12)], now=1000))
        self.assertEqual(self.tongues([("sw", 2)], now=10_999)["detail"], "100% sw · after tongues")
        self.assertIsNone(self.tongues([("sw", 2)], now=20_999))

    def test_too_unclear_to_make_words_of(self):
        self.assertEqual(self.tongues([], [.07] * 5)["code"], "unclear")
        self.assertIsNone(self.tongues([], [.07] * 4))
        self.assertIsNone(self.tongues([], [.08] * 5))
        self.assertIsNone(self.tongues([], [.07] * 4 + [None]))

    def repeats(self, *said, step=400):
        """Which of these units are held, one starting every `step` ms."""
        return [bool(self.g.repeats(t, [i * step + 100, i * step + 300], 0)) for i, t in enumerate(said)]

    def test_a_few_words_over_and_over_are_shown_twice(self):
        self.assertEqual(self.repeats(*["Good night."] * 5), [False, False, True, True, True])
        self.assertEqual(self.g.repeats("Good night.", [2100, 2300], 0),
                         {"code": "repeat", "note": "(repeated — not translated)", "detail": "time 6"})

    def test_however_many_a_unit_holds_and_however_it_is_written(self):
        self.assertEqual(self.repeats("Good night.", "Good night. Good night.", "good night, Good night!", "Good night"),
                         [False, False, True, True])
        self.assertEqual(self.repeats("Holy, holy, holy!", "Amin."), [False, False])

    def test_something_else_said_or_a_pause_begins_the_count_again(self):
        self.assertEqual(self.repeats("Amin.", "Amin.", "Da.", "Amin.", "Amin.", "Amin."), [False, False, False, False, False, True])
        self.g = Gate()
        self.assertEqual(self.repeats(*["Amin."] * 4, step=2700), [False, False, True, True])      # 2.5 s after the last
        self.g = Gate()
        self.assertEqual(self.repeats(*["Amin."] * 4, step=2701), [False] * 4)

    def test_a_longer_line_is_a_refrain(self):
        self.assertEqual(self.repeats(*["What a mighty God."] * 3), [False, False, True])
        self.assertEqual(self.repeats(*["What a mighty God we."] * 4), [False] * 4)

    def test_without_times_when_it_came_stands_in(self):
        self.assertEqual([bool(self.g.repeats("Amin.", [None], at)) for at in (1000, 2000, 3000, 9000)], [False, False, True, False])

    def test_watching_and_off(self):
        self.cfg.tongue_gate = "watch"
        self.assertEqual(self.g.tongues([("sw", 50)], (), self.cfg, 0)[0], None)
        self.assertEqual(self.g.tongues([("sw", 50)], (), self.cfg, 0)[1]["code"], "tongue")
        self.cfg.tongue_gate = "off"
        self.assertEqual(self.g.tongues([("sw", 50)], (), self.cfg, 0), (None, None))

    def test_one_way_the_rooms_language_is_learned_and_only_replaced_on_far_more(self):
        self.cfg.langs = ["en"]
        self.assertIsNone(self.tongues([("sw", 50)]))                      # nothing to know the room by yet
        self.assertFalse(self.g.heard(["en"] * 100, self.cfg))             # the captions' own language teaches nothing
        self.assertFalse(self.g.heard(["ro"] * 29, self.cfg))
        self.assertTrue(self.g.heard(["ro"], self.cfg))
        self.assertTrue(self.tongues([("sw", 50)]))
        self.assertFalse(self.g.heard(["es"] * 269, self.cfg))
        self.assertTrue(self.g.heard(["es"], self.cfg))                    # 300 words, 90% of them
        self.assertEqual(self.g.home, "es")

    def test_a_stretch_of_tongues_never_becomes_the_room(self):
        self.cfg.langs = ["en"]
        self.g = Gate("ro")
        self.g.heard(["ro"] * 100, self.cfg)
        self.assertFalse(self.g.heard(["sw"] * 250, self.cfg))
        self.assertEqual(self.g.home, "ro")

    def test_already_in_the_captions_language(self):
        self.cfg.langs, self.cfg.names = ["en"], {"en": "English"}
        long, f = "x" * 40, lambda t, langs: self.g.same_language(t, langs, self.cfg)
        self.assertEqual(f(long, ["en"] * 4 + ["ro"]), {"code": "same-lang", "note": "(already in English)", "detail": "80% en"})
        self.assertIsNone(f(long, ["en"] * 3 + ["ro"]))
        self.assertEqual(f("x" * 30, ["en"] * 3)["detail"], "100% en · short")
        self.assertIsNone(f("x" * 30, ["en"] * 2))
        self.assertIsNone(f("x" * 24, ["en"] * 9))                         # under the Pace's shortest
        self.assertEqual(f("😀" * 20, ["en"] * 9)["detail"], "100% en")    # 40 units
        self.cfg.langs = ["en", "ro"]
        self.assertIsNone(f(long, ["en"] * 9))


class DirectionTest(unittest.TestCase):
    def setUp(self):
        self.cfg, self.d = Config(langs=["en", "ro"]), Direction()
        self.d.reset(self.cfg)

    def turn(self, text, langs, now=99_999):
        return self.d.consider(text, langs, self.cfg, now)

    def test_a_whole_unit_in_the_other_language_turns_it(self):
        self.assertEqual(self.turn("x" * 40, ["ro"] * 4 + ["en"]), (.8, 5))
        self.assertEqual((self.d.src, self.d.other(self.cfg)), ("ro", "en"))

    def test_a_mixed_or_third_language_or_short_one_does_not(self):
        for text, langs in (("x" * 40, ["ro"] * 3 + ["en"]), ("x" * 40, ["es"] * 9), ("x" * 39, ["ro"] * 4 + ["en"]), ("x" * 39, ["ro"] * 2), ("x" * 40, [])):
            self.assertIsNone(self.turn(text, langs), (text, langs))
        self.assertEqual(self.turn("x" * 39, ["ro"] * 3), (1, 3))

    def test_a_swap_is_not_argued_with_at_once(self):
        self.d.swap(self.cfg, 50_000)
        self.assertEqual(self.d.src, "ro")
        self.assertIsNone(self.turn("x" * 40, ["en"] * 5, 51_999))
        self.assertTrue(self.turn("x" * 40, ["en"] * 5, 52_000))

    def test_by_hand_only(self):
        self.cfg.auto_flip = False
        self.assertIsNone(self.turn("x" * 40, ["ro"] * 5))

    def test_a_side_put_back_is_spoken_as_before(self):
        self.d.swap(self.cfg, 0)
        for langs in (["en"], ["en", "ro"]):
            before, self.cfg.langs = self.cfg.langs, langs
            self.d.set_langs(before, self.cfg)
        self.assertEqual(self.d.src, "ro")

    def test_as_it_was_last_spoken_when_the_pair_went(self):
        self.d.swap(self.cfg, 0)
        for langs in (["en", "es"], ["en"], ["ro", "en"]):
            before, self.cfg.langs = self.cfg.langs, langs
            self.d.set_langs(before, self.cfg)
        self.assertEqual(self.d.src, "en")


class Segments(unittest.TestCase):
    """"none, fast"."""

    def test_a_translation_goes_beside_the_words_finalised_before_it(self):
        b = Box()
        b.seg("Domnul este păstorul meu.", "The Lord is my shepherd.")
        b.hear(src("Nu voi duce"))
        self.assertEqual(b.caps(), ["The Lord is my shepherd."])
        b.hear(src("lipsă."), xl("I shall not want."), src("El mă"))
        self.assertEqual([(j.get("src"), j.get("tgt")) for j in b.p.lines],
                         [("Domnul este păstorul meu.", "The Lord is my shepherd."), ("Nu voi duce lipsă.", "I shall not want."), (None, None)])
        self.assertEqual(b.of("live")[-1], (3, " El mă", ""))

    def test_two_in_one_message_are_one_caption(self):
        b = Box()
        b.hear(src("Una"), xl("One"), src("două"), xl("two"))
        self.assertEqual([(j["src"], j["tgt"]) for j in b.p.lines], [("Una două", "One two")])

    def test_tentative_translation_is_never_shown(self):
        b = Box()
        b.hear(src("Domnul"), xl("The", final=False))
        self.assertEqual(b.caps(), [])
        b.hear(xl("The Lord"))
        self.assertEqual(b.caps(), ["The Lord"])

    def test_one_with_no_words_of_its_own_still_goes_up(self):
        b = Box()
        b.seg("Una", "One")
        b.hear(xl("And more"))
        self.assertEqual([(j.get("src"), j.get("tgt")) for j in b.p.lines], [("Una", "One"), ("", "And more")])
        self.assertEqual(b.of("caption")[-1], ("final", "s2", "And more", "en", "", None, 2))

    def test_only_a_hesitation_is_a_row_without_a_caption(self):
        b = Box()
        b.seg("Ăă.", "Uh.")
        self.assertEqual(([j["src"] for j in b.p.lines], b.caps()), (["Ăă."], []))

    def test_the_captions_language_is_sonioxs(self):
        b = Box()
        b.hear(src("The Lord", "en"), xl("Domnul", "ro"))
        self.assertEqual(b.of("caption")[0][3], "ro")
        self.assertEqual(b.p.lines[0]["src_lang"], "en")

    def test_when_a_word_was_said(self):
        b = Box()
        b.do("soniox", msg={"tokens": src("Domnul", start_ms=100, end_ms=400) + src("este", start_ms=420, end_ms=900) + xl("The Lord is")}, audio=(1000, 50))
        j = b.p.lines[0]
        self.assertEqual((j["spoke"] - 1_700_000_000_000, j["word_lag_ms"]), (b.now - 50 - 600, 150))
        self.assertEqual(b.of("lat")[-1], ("stt", 150))

    def test_the_lag_is_not_guessed(self):
        b = Box()
        for audio in (None, (1000, 1000)):
            b.do("soniox", msg={"tokens": src("Da", end_ms=10)}, audio=audio)
        self.assertEqual([x for x in b.of("lat") if x[0] == "stt"], [])

    def test_the_two_clocks(self):
        """Stamps are the wall's, durations the engine's own."""
        p = Pipeline(Config(langs=["en"]))
        p.handle(10.5, 5_000, "start")
        p.handle(11.5, 5_001, "soniox", msg={"tokens": src("Da")})
        fx = p.handle(261.5, 9_000, "soniox", msg={"tokens": xl("Yes")})
        j = p.lines[0]
        self.assertEqual((j["opened"], j["heard"], j["shown"]), (5_001, 9_000, 9_000))
        self.assertIn(("lat", "sxmt", 250.0), fx)

    def test_a_reopened_streams_first_word_is_not_welded_to_the_last(self):
        b = Box()
        b.hear(src("pentru noi?"))
        b.do("lost")
        b.do("open")
        b.hear({"text": "A", "is_final": False}, {"text": " venit", "is_final": False})
        self.assertEqual(b.of("live")[-1][2], " A venit")
        b.hear({"text": "A", "is_final": True}, {"text": "propo", "is_final": True}, xl("He came"))
        self.assertEqual(b.p.lines[0]["src"], "pentru noi? Apropo")

    def test_a_seam(self):
        b = Box()
        b.seg("Au plecat.", "They set sail from Crete.")
        b.seg("ca să", "so that you")
        self.assertEqual(b.caps(), ["They set sail from Crete", "so that you"])
        self.assertIn(("fix", "s1", "They set sail from Crete", "en", None, None, 1), b.of("caption"))
        b.do("clear_wall")
        b.seg("Au plecat.", "They left.")
        b.do("clear_wall")
        b.seg("și", "and so")
        self.assertEqual(b.caps()[2:], ["They left.", "and so"])           # what was wiped stays as it was

    def test_a_caption_of_nothing_takes_no_marks(self):
        b = Box()
        self.assertFalse(b.p._edit(Cap(1, Row(1, {"n": 1}, 0), "en", ""), lambda t: t + "”"))

    def test_a_row_cleared_while_its_caption_waits_is_told_so(self):
        b = Box(router=True, model="m")
        b.seg("Una", "One")
        b.do("clear")
        fx = b.answer({"route": False})
        self.assertEqual([here for _, here in b.of("row", fx)], [False])
        self.assertEqual(b.caps(), ["One"])                                # it was not on the wall yet
        b.do("fresh")
        self.assertEqual((b.p.lines, b.p.rows), ([], {}))

    def test_tongues_are_a_row_and_no_caption(self):
        b = Box()
        b.seg("Иа иа те ора маи", "I am alive", lang="sw")
        self.assertEqual((b.caps(), b.of("held")), ([], [(1, "(not a language of this service)")]))
        self.assertEqual(b.said("translator held"), ["translator held [tongue 100% sw] 16c · Иа иа те ора маи"])

    def test_words_nobody_said_over_and_over_are_rows_and_no_caption(self):
        """2026-12-27: Soniox wrote two words 23 rows running in the hush between two speakers."""
        for cfg in ({}, {"router": True, "model": "m"}):
            b = Box(**cfg)
            for _ in range(23):
                b.seg("Good night.", "Noapte bună.", lang="en")
                if cfg and b.p._calls:
                    b.answer({"route": False})
            b.seg("Dragi frați,", "Dear brothers,")
            if cfg:
                b.answer({"route": False})
            self.assertEqual(b.caps(), ["Noapte bună.", "Noapte bună.", "Dear brothers,"])
            self.assertEqual(len(b.of("say")), 3)
            self.assertEqual(b.of("held"), [(n, "(repeated — not translated)") for n in range(3, 24)])
            self.assertEqual([j["src"] for j in b.p.lines], ["Good night."] * 23 + ["Dragi frați,"])       # the record keeps them

    def test_the_rooms_language_is_told_once(self):
        b = Box(langs=["en"])
        for _ in range(40):
            b.seg("Domnul", "The Lord")
        self.assertEqual(b.of("home"), [("ro",)])


class HeldAtStop:
    """How long the last words waited, not the session."""

    def held(self, *messages):
        side = self.make()
        self.addCleanup(side.close)
        side.do(1000, "set", {"langs": ["en", "ro"]})
        side.do(1000, "start")
        side.do(1010, "open")
        for t, tokens in messages:
            side.do(t, "soniox", {"tokens": tokens}, 0, 0)
        return [e[2] for e in side.do(90_000, "stop") if e[:2] == ["lat", "accum"]]

    def test_since_the_caption_before(self):
        self.assertEqual(self.held((2000, src("Una") + xl("One")), (89_000, src("două"))), [1000])

    def test_or_since_they_were_left_over_by_it(self):
        self.assertEqual(self.held((2000, src("Una")), (80_000, xl("One") + src("două"))), [10_000])

    def test_or_since_the_first_word(self):
        self.assertEqual(self.held((2000, src("Una"))), [88_000])


class HeldAtStopOnTheServer(HeldAtStop, unittest.TestCase):
    make = PortPipe


@need_js
class HeldAtStopOnThePage(HeldAtStop, unittest.TestCase):
    make = PagePipe


class ClearedInMidSentence:
    """The words of a sentence in progress stay with its caption, in a row of their own."""

    def setUp(self):
        self.side = self.make()
        self.addCleanup(self.side.close)
        self.t = 1000
        self.do("set", {"langs": ["en", "ro"]})
        self.do("start")
        self.do("open")
        self.do("soniox", {"tokens": src("Domnul este")}, 0, 0)

    def do(self, call, *args):
        self.t += 10
        return self.side.do(self.t, call, *args)

    def rows(self):
        return [(j.get("src"), j.get("tgt")) for j in self.side.rows()]

    def check(self):
        self.do("soniox", {"tokens": src("păstorul meu.") + xl("The Lord is my shepherd.")}, 0, 0)
        self.assertEqual(self.rows()[-1], ("Domnul este păstorul meu.", "The Lord is my shepherd."))
        self.assertEqual([v[1:] for v in self.side.state()["view"]], [[["Domnul este păstorul meu."], "The Lord is my shepherd.", False]])

    def test_captions(self):
        self.do("clear")
        self.check()

    def test_start_fresh(self):
        self.do("fresh")
        self.check()

    def test_the_wall_alone(self):
        self.do("clear_wall")
        self.check()


class ClearedInMidSentenceOnTheServer(ClearedInMidSentence, unittest.TestCase):
    make = PortPipe


@need_js
class ClearedInMidSentenceOnThePage(ClearedInMidSentence, unittest.TestCase):
    make = PagePipe


class Stopping(unittest.TestCase):
    def test_what_was_heard_is_a_row(self):
        b = Box()
        b.hear(src("Domnul este"), {"text": " păst", "is_final": False})
        b.wait(400)
        b.do("stop")
        self.assertEqual([j.get("src") for j in b.p.lines], ["Domnul este"])
        self.assertEqual(b.said("Soniox unit"), ["Soniox unit [ro] (stop, 11c, held 400ms, 400ms of it waiting for the pause) · Domnul este"])
        self.assertEqual(b.said("stopped"), ["stopped · 1 segment(s)"])

    def test_it_may_turn_the_direction(self):
        b = Box()
        b.wait(2000)
        b.hear(src("Domnul este păstorul meu și nu voi duce lipsă de nimic"))
        b.wait(50)
        b.do("stop")
        self.assertEqual(b.of("direction"), [("ro",)])
        self.assertEqual(b.said("direction →"), ["direction → ro → en (whole packet, 100% of 11 tokens, after 2000ms pause · stop)"])
        self.assertIn("held 50ms, 50ms of it waiting for the pause", b.said("Soniox unit")[0])

    def test_one_way_what_is_already_in_the_captions_language_says_so(self):
        b = Box(langs=["en"])
        b.hear(src("The Lord is my shepherd and I shall not want", "en"))
        b.do("stop")
        self.assertEqual(b.of("held"), [(1, "(already in en)")])

    def test_segments_in_line_still_go_up(self):
        b = Box(router=True, model="gpt-6-sol-fast")
        b.seg("Domnul", "The Lord")
        b.do("stop")
        b.do("start")
        b.answer({"route": False})
        self.assertEqual(b.caps(), ["The Lord"])

    def test_a_new_session_knows_nothing_half_said(self):
        b = Box()
        b.hear(src("Domnul"))
        b.do("stop")
        b.do("start")
        b.hear(src("este"), xl("is"))
        self.assertEqual([j["src"] for j in b.p.lines], ["Domnul", "este"])


class Muted(unittest.TestCase):
    def test_the_stream_closes_and_what_was_half_said_is_gone(self):
        b = Box()
        b.hear(src("Domnul"))
        self.assertIn(("stream", "close"), b.do("mic", mode="singing", why="music 96%"))
        self.assertEqual(b.said("pipeline held"), ["pipeline held — Soniox socket closed (music 96%)"])
        b.wait(9000)
        self.assertIn(("stream", "open"), b.do("mic", mode="speaking", why="key"))
        self.assertEqual(b.p.spoke_at, b.now)                              # a held stretch is not silence
        b.do("open")
        b.hear(src("El vine"), xl("He comes"))
        self.assertEqual([j.get("src") for j in b.p.lines], [None, "El vine"])

    def test_another_reason_to_be_muted_is_no_second_mute(self):
        b = Box()
        b.do("mic", mode="singing")
        self.assertEqual(b.do("mic", mode="prayer"), [])

    def test_a_session_may_start_muted(self):
        b = Box(start=False)
        b.do("mic", mode="singing")
        self.assertEqual(b.of("stream", b.do("start")), [("close",)])
        self.assertEqual(b.of("stream", b.do("mic", mode="speaking")), [("open",)])

    def test_not_listening_there_is_nothing_to_close(self):
        self.assertEqual(Box(start=False).do("mic", mode="singing"), [])

    def test_what_was_said_before_is_no_context_after(self):
        b = Box(router=True, model="m")
        b.seg("Una", "One")
        b.do("mic", mode="singing")
        b.do("mic", mode="speaking")
        b.do("open")
        b.seg("Două", "Two")
        self.assertEqual(b.of("ask")[-1][2]["ctx"], [])


class Checked(unittest.TestCase):
    """The Router."""

    def box(self, **cfg):
        return Box(**{"router": True, "model": "gpt-6-sol-fast", "router_timeout_ms": 200, **cfg})

    def test_the_check_names_what_it_is_asked_of(self):
        b = self.box()
        b.seg("Una", "One", conf=.5)
        b.seg("Două", "Two")
        self.assertEqual(b.of("ask"), [
            (1, "route", {"ro": "Una", "en": "One", "ctx": [], "lang": "en", "src_lang": "ro", "conf": [.5]}),
            (2, "route", {"ro": "Două", "en": "Two", "ctx": [{"ro": "Una", "en": "One"}], "lang": "en", "src_lang": "ro", "conf": [.99]})])
        self.assertEqual(b.of("timer"), [("call 1", 200), ("call 2", 200)])

    def test_captions_keep_their_order(self):
        b = self.box()
        b.seg("Una", "One")
        b.seg("Două", "Two")
        b.answer({"route": False}, 2)
        self.assertEqual(b.caps(), [])
        b.answer({"route": False}, 1)
        self.assertEqual(b.caps(), ["One", "Two"])

    def test_a_doubtful_one_is_translated_again_and_holds_those_behind(self):
        b = self.box()
        b.seg("Una", "One")
        b.seg("Două", "Two")
        b.answer({"route": True, "why": "misheard", "bad": .9, "ms": 120}, 1)
        b.answer({"route": False}, 2)
        self.assertEqual(b.of("ask")[-1], (3, "translate", {"text": "Una", "target_lang": "en", "model": "gpt-6-sol-fast", "tts": False,
                                                            "flagged": {"en": "One", "why": "misheard"}, "pair": ["en", "ro"], "conf": [.99]}))
        b.wait(700)
        b.answer({"text": " A one ", "cache": None}, 3)
        self.assertEqual(b.caps(), ["A one", "Two"])
        j = b.p.lines[0]
        self.assertEqual((j["by"], j["why"], j["soniox_en"], j["hold_ms"], j["route"]),
                         ("gpt-6-sol-fast", "router-misheard", "One", 700, {"bad": .9, "ms": 120, "sent": True, "why": "misheard"}))
        b.seg("Trei", "Three")
        self.assertEqual(b.of("ask")[-1][2]["ctx"], [{"ro": "Una", "en": "A one"}, {"ro": "Două", "en": "Two"}])

    def test_kept_captions_are_context_for_the_translator(self):
        b = self.box()
        b.seg("Una", "One")
        b.answer({"route": False})
        self.assertEqual(b.of("history"), [({"src": "Una", "tgt": "One", "target_lang": "en", "pair": ["en", "ro"]},)])

    def test_no_check_in_time(self):
        b = self.box()
        b.seg("Una", "One")
        b.wait(200)
        fx = b.do("timer", name="call 1")
        self.assertEqual((b.caps(), b.of("drop", fx), b.p.lines[0]["route"]), (["One"], [(1,)], {"timeout": True}))
        self.assertEqual(b.said("check over"), ["Router: check over 200 ms, Soniox kept"])
        self.assertEqual(b.answer({"route": True, "why": "x"}, 1), [])      # too late to matter
        self.assertEqual(b.p.router.tally["slow"], 1)

    def test_0_is_the_default_deadline(self):
        b = self.box(router_timeout_ms=0)
        b.seg("Una", "One")
        self.assertEqual(b.of("timer"), [("call 1", 1200)])

    def test_then_a_word_soniox_was_unsure_of_stands_in(self):
        b = self.box(router_unsure=.3)
        b.seg("Una", "One", conf=.29)
        b.answer(None)
        self.assertEqual(b.of("ask")[-1][2]["flagged"], {"en": "One", "why": "misheard"})
        b.answer({"text": "A one"})
        self.assertEqual(b.p.lines[0]["route"], {"timeout": True, "low": .29, "sent": True, "why": "misheard"})
        b.seg("Două", "Two", conf=.3)
        b.answer(None)
        self.assertEqual(b.caps(), ["A one", "Two"])

    def test_an_empty_answer_is_an_answer(self):
        """{} is true in JavaScript: no word stands in for it."""
        b = self.box(router_unsure=.9)
        b.seg("Una", "One", conf=.1)
        b.answer({})
        self.assertEqual((b.caps(), b.p.lines[0]["route"]), (["One"], {"sent": False, "why": ""}))

    def test_a_translator_that_fails_is_slow_or_says_nothing(self):
        for data, light in (({"error": "HTTP 500"}, ("error", "gpt-6-sol-fast: HTTP 500")), ({"error": ""}, ("error", "gpt-6-sol-fast: failed")),
                            ({"text": "  "}, ("live", "gpt-6-sol-fast answered the last line sent on")), (None, None)):
            b = self.box()
            b.seg("Una", "One")
            b.answer({"route": True, "why": "translation"})
            b.answer(data)
            self.assertEqual((b.caps(), b.p.lines[0]["route"]["kept"]), (["One"], "translator failed or slow"))
            self.assertEqual(b.of("light"), [light] if light else [])
        b = self.box()
        b.seg("Una", "One")
        b.answer({"route": True, "why": "translation"})
        b.do("timer", name="call 2")
        self.assertEqual((b.caps(), b.of("light")), (["One"], [("held", "gpt-6-sol-fast ran past 4 s on the last line sent on; Soniox kept")]))
        self.assertEqual(b.answer({"text": "late"}, 2), [])

    def test_the_ears_are_waited_for_only_on_a_mishear(self):
        for why, wait in (("misheard", 700), ("translation", None)):
            b = self.box(ears=["gemini"], ear_labels={"gemini": "Gemini Live"})
            b.hear(src("Una", start_ms=10, end_ms=90), xl("One"))
            self.assertEqual(b.of("packet"), [(1, "Una", "")])
            b.answer({"route": True, "why": why})
            body = b.of("ask")[-1][2]
            self.assertEqual((body["readings"], body["ears"], body["packets"], body["audio"], body.get("ear_wait_ms"), "hear" in body),
                             (True, ["gemini"], [1], {"tap": 7, "s": 10, "e": 90}, wait, False))
            b.answer({"text": "A one", "ears": {"gemini": "Una, una"}})
            b.do("ear", seq=1, name="gemini", text="late")                  # it keeps what was sent
            self.assertEqual((b.p.lines[0]["ears_sent"], b.p.lines[0].get("ears")), ({"Gemini Live": "Una, una"}, None))

    def test_the_wait_is_bounded(self):
        b = self.box(ears=["gemini"], ear_wait_ms=9000)
        b.seg("Una", "One")
        b.answer({"route": True, "why": "misheard"})
        self.assertEqual(b.of("ask")[-1][2]["ear_wait_ms"], 1500)

    def test_an_ears_first_reading_stands(self):
        b = self.box(ears=["gemini"])
        b.seg("Una", "One")
        b.do("ear", seq=1, name="gemini", text="Una")
        b.do("ear", seq=1, name="gemini", text="Uma")
        b.do("ear", seq=9, name="gemini", text="x")
        self.assertEqual(b.p.lines[0]["ears"], {"gemini": "Una"})

    def test_the_hearing_translator_gets_the_audio(self):
        b = self.box(model=router.HEAR_MODEL)
        b.hear(src("Una", start_ms=10, end_ms=90), xl("One"))
        b.answer({"route": True, "why": "misheard"})
        body = b.of("ask")[-1][2]
        self.assertEqual((body["hear"], body["audio"], "readings" in body), (True, {"tap": 7, "s": 10, "e": 90}, False))

    def test_a_segment_with_no_words_is_not_checked_and_keeps_its_place(self):
        b = self.box()
        b.seg("Una", "One")
        b.hear(xl("more"))
        self.assertEqual((len(b.of("ask")), b.caps()), (1, []))
        b.answer({"route": False})
        self.assertEqual(b.caps(), ["One", "more"])

    def test_an_answer_of_no_known_shape_shows_sonioxs(self):
        b = self.box()
        b.seg("Una", "One")
        b.answer({"route": False, "bad": "high"})
        self.assertEqual((b.caps(), list(b.p.lines[0]["route"])), (["One"], ["error"]))
        b.seg("Două", "Two")
        b.answer([1, 2])
        self.assertEqual(b.caps(), ["One", "Two"])

    def test_the_tally_starts_again_with_a_clear(self):
        b = self.box()
        b.seg("Una", "One")
        b.answer({"route": True, "why": "misheard"})
        self.assertEqual(b.p.router.tally, {"checks": 1, "slow": 0, "sent": 1, "why": {"misheard": 1}, "mtFail": 0, "earAsk": 0, "earGot": 0})
        b.do("clear_wall")
        self.assertEqual(b.p.router.tally["checks"], 0)

    def test_the_context_is_the_newest_twelve(self):
        b = self.box()
        for i in range(14):
            b.seg(f"u{i}", f"o{i}")
        self.assertEqual([c["ro"] for c in b.of("ask")[-1][2]["ctx"]], [f"u{i}" for i in range(1, 13)])


class Judged(unittest.TestCase):
    """The quotation judge."""

    def box(self, mode="on"):
        b = Box(quote_judge=mode)
        b.seg("Înainte.", "Before.")
        b.seg("Iisus spune: „Veniți", "Jesus says, “Come")
        b.seg("la Mine.", "to me.")
        return b

    def test_it_is_asked_of_each_caption_still_inside(self):
        b = self.box()
        self.assertEqual(b.of("ask"), [(1, "quote", {"lines": [{"ro": "Înainte.", "en": "Before."}, {"ro": "Iisus spune: „Veniți", "en": "Jesus says, “Come"},
                                                               {"ro": "la Mine.", "en": "to me."}], "at": 1})])
        self.assertIn(("call 1", 3000), b.of("timer"))

    def test_closed_back(self):
        b = self.box()
        b.seg("Și eu cred.", "And I believe.”")
        b.answer({"qin": .123, "act": "close", "ms": 90}, 2)
        self.assertEqual(b.caps(), ["Before.", "Jesus says, “Come", "to me.”", "And I believe."])
        self.assertEqual(b.of("caption")[-2:], [("fix", "s3", "to me.”", None, None, None, 3), ("fix", "s4", "And I believe.", None, None, None, 4)])
        self.assertEqual(b.p.lines[3]["quote"], {"qin": .12, "act": "close", "ms": 90, "done": True})

    def test_not_once_a_newer_caption_is_up(self):
        b = self.box()
        b.seg("Amin.", "Amen.")
        b.answer({"qin": .1, "act": "close"}, 1)
        self.assertEqual((b.p.lines[2]["quote"], b.caps()[2]), ({"qin": .1, "act": "close", "late": True}, "to me."))

    def test_the_mode_counts_as_it_was_when_asked(self):
        b = self.box()
        b.do("set", quote_judge="log")
        b.answer({"qin": .1, "act": "close"}, 1)
        self.assertEqual(b.caps()[1], "Jesus says, “Come”")

    def test_watching_it_only_writes_it_down(self):
        b = self.box("log")
        b.answer({"qin": .1, "act": "close"}, 1)
        self.assertEqual((b.caps()[1], len(b.said("quote judge (log only)"))), ("Jesus says, “Come", 1))

    def test_off(self):
        self.assertEqual(self.box("off").of("ask"), [])

    def test_no_answer_changes_nothing(self):
        for data in (None, {"act": ""}, {"qin": "x", "act": "close"}, {"qin": True, "act": "close"}):
            b = self.box()
            b.answer(data, 1)
            self.assertNotIn("quote", b.p.lines[2])
        b = self.box()
        self.assertEqual(b.of("drop", b.do("timer", name="call 1")), [(1,)])


class Droughts(unittest.TestCase):
    """A stream that has stopped punctuating."""

    def dry(self):
        b = Box()
        b.hear(src("vorbă " * (BARE_WORDS - 1)))
        self.assertEqual(b.of("stream"), [("open",)])
        b.hear(src("încă"))
        self.assertEqual(b.of("stream")[-1], ("finalize",))
        return b

    def test_it_is_finalized_and_opened_anew_once_that_is_answered(self):
        b = self.dry()
        b.wait(500)
        b.hear(src("una"), {"text": "<fin>", "is_final": True}, src("două"))
        self.assertEqual(b.of("stream")[-1], ("reopen",))
        self.assertTrue(b.p.words.text.endswith(" una"))                   # the next stream hears the rest
        self.assertEqual(b.said("re-opened"), ["Soniox re-opened — punctuation had stopped (finalized after 500 ms)"])

    def test_or_anyway(self):
        b = self.dry()
        b.wait(2999)
        b.hear(src("una"))
        self.assertEqual(b.of("stream")[-1], ("finalize",))
        b.wait(1)
        b.hear()
        self.assertEqual(b.of("stream")[-1], ("reopen",))
        self.assertEqual(len(b.said("no <fin> after 3000 ms")), 1)

    def test_a_mark_ends_the_run_but_not_one_already_seen(self):
        b = Box()
        b.hear(src("vorbă " * 39 + "gata. " + "vorbă " * 39))
        self.assertEqual(b.of("stream"), [("open",)])
        b.hear(src("vorbă " + "gata."))
        self.assertEqual(b.of("stream")[-1], ("finalize",))

    def test_pieces_of_a_word_are_one(self):
        b = Box()
        b.hear([{"text": t, "is_final": True} for _ in range(39) for t in (" vor", "bă", "")])
        self.assertEqual(b.of("stream"), [("open",)])


class Robust(unittest.TestCase):
    def test_a_bad_message_is_dropped_and_said(self):
        b = Box()
        for msg in ({"tokens": 5}, {"tokens": [5]}, {"tokens": [{"text": 5}]}, {"tokens": [{"text": " a", "is_final": True, "end_ms": "x"}]}):
            self.assertEqual(b.of("error", b.do("soniox", msg=msg))[0][0][:7], "soniox:", msg)
        b = Box()
        b.hear()
        b.hear(**{"tokens": None})
        self.assertEqual(b.of("error"), [])

    def test_a_stray_answer_or_timer_is_nothing(self):
        b = Box()
        self.assertEqual((b.answer({"route": True}, 99), b.do("timer", name="call 99")), ([], []))

    def test_an_unknown_setting_is_refused(self):
        b = Box()
        self.assertEqual(b.of("error", b.do("set", colour="red")), [("set: ValueError: colour",)])

    def test_noise_never_stops_it(self):
        r, b = random.Random(5), Box(router=True, model="m", quote_judge="on", ears=["e"])
        junk = [None, True, 0, -1, 1e999, "", "x", [], {}, "😀" * 40, {"a": 1}, float("nan")]
        for _ in range(3000):
            what = r.choice(["soniox", "answer", "ear", "timer", "mic", "set", "start", "stop", "open", "lost", "tap", "swap", "clear", "clear_wall", "fresh"])
            b.wait(r.randint(0, 300))
            b.do(what, **{"soniox": {"msg": r.choice([{"tokens": [{k: r.choice(junk) for k in r.sample(["text", "is_final", "end_ms", "confidence", "language",
                                                                                                     "translation_status"], 4)}]}, {"tokens": src("Da") + xl("Yes")}, *junk[:8]])},
                          "answer": {"call": r.randint(0, 40), "data": r.choice([*junk, {"route": r.choice(junk), "ms": r.choice(junk)}, {"text": "t", "ears": r.choice(junk)}])},
                          "ear": {"seq": r.choice([1, 2, 99]), "name": r.choice(["e", "f"]), "text": r.choice(["", "x"])}, "timer": {"name": f"call {r.randint(0, 40)}"},
                          "mic": {"mode": r.choice(["speaking", "singing"])}, "set": r.choice([{"langs": ["en"]}, {"langs": ["ro", "en"]}, {"router": r.random() < .5}]),
                          "tap": {"tap": 1}}.get(what, {}))
        for _ in range(60):                                                # and it still works
            b.do("answer", call=b.p._call - _, data=None)
        b.do("set", langs=["en", "ro"], router=False, model="none-fast")
        b.do("stop")
        b.do("start")
        b.do("mic", mode="speaking")
        b.do("open")
        b.seg("Domnul este.", "The Lord is.")
        self.assertEqual(b.caps()[-1], "The Lord is.")


# ---- a translator's path (Phase 9a) ----------------------------------------------------------
BURST = "Și El a zis: veniți la Mine. Eu vă voi da odihnă. Și ei au venit"    # two pieces for the classifier at Pronto


def tent(text, lang="ro"):
    """Tentative words: Soniox sends them again, whole, in every message until they are final."""
    return [{"text": " " + w, "is_final": False, "language": lang} for w in text.split()]


def timed(text, at, step=300, lang="ro"):
    """Final words said from `at` ms into the stream, one every `step`."""
    return [{"text": " " + w, "is_final": True, "language": lang, "start_ms": at + k * step, "end_ms": at + k * step + step - 50}
            for k, w in enumerate(text.split())]


class Translating(Box):
    """A translator writes the captions, at Soniox's stop of the Pace bar unless told."""

    def __init__(self, **cfg):
        super().__init__(**{"langs": ["en"], "model": "gpt-6-sol-fast", "router": False, "pace": 0, "min_chars": 20, **cfg})

    def asked(self):
        return [a[2]["text"] for a in self.of("ask") if a[1] == "translate"]

    def call(self):
        return max(e[1] for e in self.fx if e[0] == "ask")

    def line(self, line, call=None):
        return self.do("line", call=call or self.call(), line=line)

    def final(self, text, call=None, **kw):
        return self.line({"type": "final", "text": text, **kw}, call)

    def timer(self, name):
        return self.do("timer", name=name)


class Cutting(unittest.TestCase):
    """Where what is heard is cut for a translator."""

    def test_a_sentence_goes_at_its_end_and_a_short_one_waits_for_the_next(self):
        b = Translating()
        b.hear(src("Amin."))
        self.assertEqual(b.asked(), [])
        b.hear(src("Domnul este păstorul meu."))
        self.assertEqual(b.asked(), ["Amin. Domnul este păstorul meu."])
        self.assertIn("Soniox unit [ro] (size, 31c, held 0ms) · Amin. Domnul este păstorul meu.", b.said("Soniox unit"))

    def test_a_silence_sends_what_is_whole_then_a_longer_one_the_rest(self):
        b = Translating()
        b.hear(src("Domnul este bun și"))
        b.wait(1300)
        b.timer("idle")
        self.assertEqual(b.asked(), [])                  # a pause in mid-sentence is not its end
        b.wait(1500)
        b.timer("idle")
        self.assertEqual(b.asked(), ["Domnul este bun și"])
        self.assertEqual(b.of("reason")[-1], ("hardidle",))

    def test_a_run_on_goes_at_the_clause_mark_the_speaker_paused_after(self):
        b = Translating(pace=2, min_chars=25)            # Moderato, on punctuation alone (no weights)
        words = timed("Noi am venit aici astăzi, cu toții împreună, ca să ne rugăm pentru", 0)
        for w in words[8:]:                              # a breath after "împreună,"
            w["start_ms"] += 1000
            w["end_ms"] += 1000
        b.hear(words, total_audio_proc_ms=6000)
        self.assertEqual(b.asked(), ["Noi am venit aici astăzi, cu toții împreună,"])

    def test_the_classifier_takes_a_second_look_when_one_burst_closes_two_pieces(self):
        b = Translating(pace=1, min_chars=20, models=MODELS)
        b.hear(timed(BURST, 0), total_audio_proc_ms=6000)
        self.assertEqual([u.split(" · ")[-1] for u in b.said("Soniox unit")], ["Și El a zis: veniți la Mine.", "Eu vă voi da odihnă."])

    def test_the_classifier_cuts_within_the_stops_word_range(self):
        b = Translating(pace=1, min_chars=20, models=MODELS)    # Pronto: clf0, 3 to 18 words
        self.assertEqual(b.p.cutter.algo(), "clf0")
        b.hear(timed("Și El a zis: veniți la Mine toți cei trudiți și împovărați, și Eu vă voi da odihnă.", 0), total_audio_proc_ms=9000)
        self.assertTrue(b.asked())
        self.assertTrue(all(b.said(" · rule clf0")))

    def test_stop_sends_everything_heard_the_tentative_words_too(self):
        b = Translating()
        b.hear(src("Domnul este"), tent("bun cu noi"))
        b.do("stop")
        self.assertEqual(b.asked(), ["Domnul este bun cu noi"])
        self.assertIn("stopped · 1 segment(s)", b.said("stopped"))

    def test_muted_what_was_half_said_is_gone(self):
        b = Translating()
        b.hear(src("Domnul este"), tent("bun"))
        b.do("mic", mode="singing")
        b.do("mic", mode="speaking")
        b.do("open")
        b.hear(src("Pacea fie cu voi toți."))
        self.assertEqual(b.asked(), ["Pacea fie cu voi toți."])


class WetInk(unittest.TestCase):
    """Cut before Soniox has finalised: the cursor still moves over finals only."""

    def test_a_sentence_heard_goes_before_its_finals_and_they_pay_for_it(self):
        b = Translating()
        b.hear(tent("Domnul este păstorul meu."))
        self.assertEqual(b.asked(), ["Domnul este păstorul meu."])
        self.assertTrue(b.said("25c wet"))
        b.hear(src("Domnul este păstorul meu."), tent("Nu voi"))
        self.assertEqual(b.asked(), ["Domnul este păstorul meu."])     # paid: nothing goes twice
        self.assertEqual((b.p.wet.debt, b.p.words.text), (0, ""))

    def test_a_word_finalised_otherwise_is_said_and_the_transcripts_line_corrected(self):
        b = Translating()
        b.hear(tent("Vorbesc foarte sincer acum."))
        b.hear(src("Vorbesc foarte sincere acum."))
        self.assertEqual(b.said("wet ink: sent"), ["wet ink: sent “Vorbesc foarte sincer acum.” — Soniox finalised “Vorbesc foarte sincere acum.” (1 of 1 wet cuts revised)"])
        self.assertEqual(b.of("revised"), [(1, "Vorbesc foarte sincere acum.")])
        self.assertEqual(b.p.lines[0]["src"], "Vorbesc foarte sincer acum.")    # the record keeps what was sent

    def test_a_lost_streams_debt_is_written_off_when_other_words_come_first(self):
        b = Translating()
        b.hear(tent("Aceasta este o propoziție lungă."))
        b.do("lost")
        self.assertFalse(b.said("written off"))         # the next stream may hear them again (issue 202)
        b.do("open")
        b.hear(src("Bine ați venit la biserică."))
        self.assertTrue(b.said("socket lost with 27 letters still owed — written off"))
        b.final("This is a long sentence.")
        self.assertEqual(b.asked(), ["Aceasta este o propoziție lungă.", "Bine ați venit la biserică."])


class Aligned(unittest.TestCase):
    """Which words of the last message each word of this one is: it keeps the time it was heard."""

    def test_a_free_prefix_and_suffix_and_the_longest_run_in_the_middle(self):
        from aron.pipeline import wet
        self.assertEqual(wet.align(list("abcdef"), ["a", "x", "c", "d", "e2", "f"]), [0, -1, 2, 3, -1, 5])
        self.assertEqual(wet.align(list("ab"), list("xyab")), [-1, -1, 0, 1])

    @need_js
    def test_as_the_page_does(self):
        from aron.pipeline import wet
        from mic_page import cut, page_source
        js_ = MiniRacer()
        self.addCleanup(js_.close)
        js_.eval(cut(page_source(), "function wetAlign(oldK,newK){", "// A cut that is blocked only by the hold"))
        r = random.Random(9)
        for _ in range(300):
            old = [r.choice("abcde") for _ in range(r.randint(0, 30))]
            new = [r.choice("abcdef") for _ in range(r.randint(0, 30))]
            self.assertEqual(wet.align(old, new), json.loads(js_.eval(f"JSON.stringify(wetAlign({json.dumps(old)},{json.dumps(new)}))")))


class LostWhileOwed:
    """A stream lost while words sent from the tentative tail are still owed (issue 202). The next
    one first hears what this one never finalised: those words, which must not go twice."""

    def play(self, *heard_next):
        side = self.make()
        self.addCleanup(side.close)
        say = lambda text, at, final: [{"text": " " + w, "is_final": final, "language": "ro", "start_ms": at + 300 * k,   # noqa: E731
                                        "end_ms": at + 300 * k + 250} for k, w in enumerate(text.split())]
        sent = []

        def do(t, call, *a):                             # the units cut for the translator
            sent.extend(e[2].split(" · ")[-1] for e in side.do(t, call, *a) if e[0] == "log" and e[2].startswith("Soniox unit"))
        do(1000, "set", {"langs": ["en"], "model": "gpt-6-sol-fast", "router": False, "pace": 0, "min_chars": 20})
        do(1001, "start")
        self.open(side, 1002)
        do(3000, "soniox", {"tokens": say("Aceasta este o propoziție lungă.", 0, False)}, 1700, 2900)
        do(3200, "lost")
        self.open(side, 4200, again=True)
        for k, (text, more) in enumerate(heard_next):
            do(5000 + 600 * k, "soniox", {"tokens": say(text, 0, True) + say(more, 1500, False)}, 2400, 4900 + 600 * k)
        return sent

    def test_the_words_heard_again_pay_for_themselves(self):
        self.assertEqual(self.play(("Aceasta este o propoziție lungă, și apoi plecăm acasă.", "")),
                         ["Aceasta este o propoziție lungă.", "și apoi plecăm acasă."])

    def test_other_words_heard_first_are_not_eaten(self):
        self.assertEqual(self.play(("Bine ați venit la biserică.", "")),
                         ["Aceasta este o propoziție lungă.", "Bine ați venit la biserică."])


class LostWhileOwedOnTheServer(LostWhileOwed, unittest.TestCase):
    make = PortPipe

    def open(self, side, t, again=False):
        side.do(t, "open")


@need_js
class LostWhileOwedOnThePage(LostWhileOwed, unittest.TestCase):
    make = PagePipe

    def open(self, side, t, again=False):
        if again:
            side.reconnect(t)
        side.js.eval("PIPE.open();undefined")


class Pumped(unittest.TestCase):
    """The translator: one call at a time, in spoken order."""

    def test_one_call_at_a_time_and_the_next_takes_what_waited(self):
        b = Translating()
        b.hear(src("Domnul este păstorul meu."))
        b.hear(src("Nu voi duce lipsă de nimic."))
        b.hear(src("El mă paște în pășuni verzi."))
        self.assertEqual(b.asked(), ["Domnul este păstorul meu."])
        b.final("The Lord is my shepherd.")
        self.assertEqual(b.asked()[1:], ["Nu voi duce lipsă de nimic. El mă paște în pășuni verzi."])
        b.final("I shall not want. He makes me lie down in green pastures.")
        self.assertEqual(b.p.lines[2]["joined"], 2)      # the third row's words went with the batch, on the second's

    def test_400_characters_go_as_one_and_401_do_not(self):
        def unit(n, word):
            text = " ".join([word] * (n // (len(word) + 1) + 1))
            return (text[:n - 1].rstrip() + "x" * (n - 1 - len(text[:n - 1].rstrip())) + ".")[-n:]
        for second, together in ((200, True), (201, False)):
            with self.subTest(second=second):
                b = Translating()
                b.hear(src("Domnul este păstorul meu."))
                a, c = unit(199, "Domnul"), unit(second, "Isus")
                self.assertEqual((js.length(a), js.length(c)), (199, second))
                b.hear(src(a))
                b.hear(src(c))
                b.final("The Lord is my shepherd.")
                self.assertEqual(b.asked()[1:], [a + " " + c] if together else [a])

    def test_no_batch_is_longer_than_400_characters_but_the_first_unit_always_goes(self):
        b = Translating()
        b.hear(src("Domnul este păstorul meu."))
        long = " ".join(["Și El a zis că vom merge împreună."] * 6)
        b.hear(src(long))
        b.hear(src(long.replace("Și", "Iar")))
        b.final("The Lord is my shepherd.")
        self.assertEqual(b.asked()[1:], [long])
        self.assertTrue(b.said("batch split at size cap → en (1 unit(s), 1 held)"))

    def test_the_answer_comes_to_the_wall_in_whole_words(self):
        b = Translating()
        b.hear(src("Domnul este păstorul meu."))
        b.line({"type": "delta", "text": "The Lord is my shep"})
        self.assertEqual(b.of("caption")[-1][:3], ("partial", "s1", "The Lord is my "))
        self.assertEqual(b.of("draft")[-1], (1, "The Lord is my shep"))
        b.final("The Lord is my shepherd.", seconds=0.8, cache={"read": 10})
        self.assertEqual(b.of("caption")[-1], ("final", "s1", "The Lord is my shepherd.", "en", "Domnul este păstorul meu.", None, 1))
        j = b.p.lines[0]
        self.assertEqual((j["tgt"], j["by"], j["why"], j["lang"], j["mt_s"], j["cache"]),
                         ("The Lord is my shepherd.", "gpt-6-sol-fast", "translator", "en", 0.8, {"read": 10}))
        self.assertIn("MT [en] gpt-6-sol-fast 0.8s ×1", b.said("MT ["))

    def test_silent_for_4_seconds_it_is_sent_once_more_then_dropped(self):
        b = Translating()
        b.hear(src("Domnul este păstorul meu."))
        b.wait(4000)
        b.timer("stall 1")
        self.assertEqual(b.of("drop"), [(1,)])
        self.assertTrue(b.said("MT [en] translator stalled (4.0s) — resending once"))
        self.assertEqual(b.of("failed")[-1], (1, "⚠ translator stalled (4.0s) — resending…"))
        b.wait(250)
        b.timer("retry 1")
        self.assertEqual(b.asked(), ["Domnul este păstorul meu."] * 2)
        b.wait(4000)
        b.timer("stall 2")
        self.assertTrue(b.said("MT [en] translator stalled (4.0s) — dropped 1 unit(s), the next goes now"))
        self.assertEqual((b.p.lines[0]["error"], b.p.pump.translating), ("translator stalled (4.0s)", False))

    def test_still_streaming_at_15_seconds_it_is_dropped_at_once(self):
        b = Translating()
        b.hear(src("Domnul este păstorul meu."))
        b.wait(15000)
        b.timer("cap 1")
        self.assertTrue(b.said("MT [en] translator too slow (15.0s) — dropped 1 unit(s), the next goes now"))

    def test_after_its_final_a_failure_costs_the_voice_alone(self):
        b = Translating()
        b.hear(src("Domnul este păstorul meu."))
        b.final("The Lord is my shepherd.")
        b.do("answer", call=1, data=None)
        self.assertTrue(b.said("MT [en] caption kept, audio stopped: network"))
        self.assertEqual(b.asked(), ["Domnul este păstorul meu."])

    def test_the_gate_goes_to_the_next_call_at_a_final(self):
        b = Translating()
        b.hear(src("Domnul este păstorul meu."))
        b.hear(src("Nu voi duce lipsă de nimic."))
        b.final("The Lord is my shepherd.")
        b.do("end", call=1)                              # its voice is over, and the next call still holds the gate
        self.assertEqual((len(b.asked()), b.p.pump.translating), (2, True))

    def test_the_same_words_from_the_same_audio_go_once(self):
        b = Translating()
        b.hear(src("Mărit să fie numele Domnului."))
        b.hear(src("Mărit să fie numele Domnului."))
        self.assertTrue(b.said("unit dropped — identical text was already dispatched, same audio (29c)"))
        b.final("Blessed be the name of the Lord.")
        self.assertEqual(b.asked(), ["Mărit să fie numele Domnului."])

    def test_a_restated_sentence_and_a_seam(self):
        b = Translating()
        b.hear(src("Domnul este păstorul meu."))
        b.final("The Lord is my shepherd.")
        b.hear(src("Și nu voi duce lipsă de nimic acum."))
        b.final("The Lord is my shepherd. and I shall not want now.")
        self.assertTrue(b.said("caption de-duplicated — dropped 1 leading sentence(s) already on screen"))
        self.assertEqual(b.caps(), ["The Lord is my shepherd", "and I shall not want now."])

    def test_a_new_session_does_not_send_the_last_ones_units(self):
        b = Translating()
        b.hear(src("Domnul este păstorul meu."))
        b.hear(src("Nu voi duce lipsă de nimic."))
        b.do("stop")
        b.do("start")
        b.final("The Lord is my shepherd.", call=1)
        self.assertEqual(b.asked(), ["Domnul este păstorul meu."])


class Edited(unittest.TestCase):
    def test_what_follows_goes_on_from_the_words_as_edited(self):
        b = Translating()
        b.hear(src("Domnul este bun cu noi toți."))
        b.final("The Lord is goood.")
        b.do("edit", cap="s1", text="The Lord is good.")
        b.hear(src("Și El ne iubește pe toți."))
        b.final("and He loves us all.")
        self.assertEqual(b.caps(), ["The Lord is good", "and He loves us all."])

    def test_a_translators_caption_everywhere_it_shows_and_in_the_record(self):
        b = Translating()
        b.hear(src("Domnul este păstorul meu."))
        b.final("The Lord is my sheperd.")
        b.do("edit", cap="s1", text=" The Lord is my shepherd. ")
        self.assertEqual(b.of("caption")[-1], ("edit", "s1", "The Lord is my shepherd.", "en", None, None, 1))
        j = b.p.lines[0]
        self.assertEqual((j["tgt"], j["edits"][0]["from"], j["edits"][0]["to"]), ("The Lord is my shepherd.", "The Lord is my sheperd.", "The Lord is my shepherd."))
        self.assertTrue(b.said("translation edited — projector + export updated"))

    def test_not_the_same_words_nor_nothing_nor_once_cleared(self):
        b = Translating()
        b.hear(src("Domnul este păstorul meu."))
        b.final("The Lord is my shepherd.")
        for text in ("The Lord is my shepherd.", "  "):
            b.do("edit", cap="s1", text=text)
        b.do("clear")
        b.do("edit", cap="s1", text="Another.")
        self.assertFalse([c for c in b.of("caption") if c[0] == "edit"])

    def test_not_sonioxs_own(self):
        b = Box(model="none-fast")
        b.seg("Domnul este.", "The Lord is.")
        b.do("edit", cap="s1", text="Another.")
        self.assertFalse([c for c in b.of("caption") if c[0] == "edit"])


@need_validation
class Goldens(unittest.TestCase):
    """What v2 made of the recorded streams (validation/golden/v2), to the millisecond."""

    def test_the_port(self):
        sys.path.insert(0, SCRIPTS)
        self.addCleanup(sys.path.remove, SCRIPTS)
        import golden
        self.assertEqual(golden.port_differences()[:3], [])


@need_js
@need_validation
class BesideThePage(unittest.TestCase):
    """The page's own code and the port over the same input, event by event."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, SCRIPTS)
        try:
            import pipeline_replay
        finally:
            sys.path.remove(SCRIPTS)
        cls.r = pipeline_replay

    def same(self, trace, seed, home=""):
        try:
            return self.r.both(None, trace, seed, home)
        except self.r.Differ as e:
            self.fail(str(e))

    def test_a_recorded_service_through_the_router(self):
        path = os.path.join(ROOT, "validation", "captures", "lxx-interview-en-293-600-xl-ro.jsonl")
        _, shown = self.same(self.r.recorded(path, {**self.r.MODES["router"], "langs": ["en", "ro"]}), 0)
        self.assertEqual(shown, 133)

    def test_invented_speech_and_a_busy_operator(self):
        for seed in range(14):
            with self.subTest(seed=seed):
                self.same(self.r.invented(seed, 220), seed, ["", "ro"][seed % 2])

    def test_a_recorded_service_through_a_translator(self):
        path = os.path.join(ROOT, "validation", "captures", "psalm50-hurry3.jsonl")
        for mode in ("translator", "translator, Soniox's stop"):
            with self.subTest(mode=mode):
                _, shown = self.same(self.r.recorded(path, {**self.r.MODES[mode], "langs": ["en", "ro"]}), 1)
                self.assertGreater(shown, 2)

    def test_one_burst_that_closes_two_pieces(self):
        words = [{"text": " " + w, "is_final": True, "language": "ro", "start_ms": 300 * k, "end_ms": 300 * k + 250} for k, w in enumerate(BURST.split())]
        trace = [(1000, "set", ({**self.r.MODES["translator"], "pace": 1, "min_chars": 20, "langs": ["en"]},)), (1001, "start", ()),
                 (1500, "soniox", ({"tokens": words, "total_audio_proc_ms": 6000}, 6000, 1490)), (9000, "stop", ())]
        self.same(trace, 4)

    def test_lengths_and_digits_as_the_page_counts_them(self):
        """Appendix B: offsets past the Basic Plane, and \\d that is ASCII."""
        msg = lambda t, *words: (t, "soniox", ({"tokens": [{"text": w, "is_final": True, "start_ms": 100 * k, "end_ms": 100 * k + 60}   # noqa: E731
                                                          for k, w in enumerate(words)], "total_audio_proc_ms": 9000}, 9000, t - 10))
        trace = [(1000, "set", ({**self.r.MODES["translator, Soniox's stop"], "langs": ["en"]},)), (1001, "start", ()),
                 msg(1500, "𝒜𝒜𝒜𝒜𝒜𝒜𝒜𝒜", " 𝒜𝒜𝒜𝒜𝒜𝒜𝒜𝒜𝒜𝒜,", " și", " mai", " departe", " mergem", " noi", " toți", " acum"),
                 msg(2000, " Am", " numărat", " ١٢٠."), msg(2500, " Și", " apoi", " plecăm."), (9000, "stop", ())]
        self.same(trace, 3)


if __name__ == "__main__":
    unittest.main()
