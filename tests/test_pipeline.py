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
from aron.pipeline import cut, fillers, quotes, router, seams, stream     # noqa: E402
from aron.pipeline.core import BARE_WORDS, Pipeline                  # noqa: E402
from aron.pipeline.direction import Direction                        # noqa: E402
from aron.pipeline.gate import Gate                                  # noqa: E402
from aron.pipeline.model import Cap, Config, Row                     # noqa: E402
from aron.pipeline.words import Words, lang_stats                    # noqa: E402
from mic_page import MiniRacer                                       # noqa: E402
from pipe_page import PagePipe, PortPipe                             # noqa: E402

SCRIPTS = os.path.join(ROOT, "validation", "scripts")
need_js = unittest.skipUnless(MiniRacer, "needs mini-racer (pip install -r requirements-dev.txt)")
need_validation = unittest.skipUnless(os.path.isdir(SCRIPTS), "needs validation/")


def src(text, lang="ro", conf=.99, **kw):
    """Final words as Soniox sends them, one token a word."""
    return [{"text": " " + w, "is_final": True, "language": lang, "confidence": conf, **kw} for w in text.split()]


def xl(text, lang="en", final=True):
    return [{"text": " " + w, "is_final": final, "language": lang, "translation_status": "translation"} for w in text.split()]


class Box:
    """A pipeline listening, on a clock of its own."""

    def __init__(self, home="", start=True, **cfg):
        cfg = {"langs": ["en", "ro"], **cfg}
        self.p, self.now, self.fx = Pipeline(Config(**cfg), home), 1000, []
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
               "cut", "wet", "pump", "stream", "sxlane", "joins", "packets", "early"}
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


class WhereWordsStand(unittest.TestCase):
    """A place is ms of the page's audio, through every stream and socket (2026-12-15)."""

    def words(self):
        w = Words()
        for tx, at in (("Domnul", 400.0), (" este", 800.0), (" bun", 1200.0), (".", 1200.0), (" El", None), (" aude", 2000.0)):
            w.add(tx, {"text": tx}, None, at)
        return w

    def test_the_last_one_before_a_cut(self):
        w = self.words()
        self.assertEqual([w.place(len(x)) for x in ("", "Domnul", "Domnul este bun.", w.text)], [None, 400.0, 1200.0, 2000.0])

    def test_what_was_said_after_one_is_forgotten(self):
        for place, left in ((0.0, ""), (800.0, "Domnul este"), (1200.0, "Domnul este bun."), (9000.0, "Domnul este bun.")):   # one with no place ends it
            w = self.words()
            w.forget_after(place)
            self.assertEqual((w.text, w.end), (left, len(left)), place)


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
        # Two sentences of two that were said: he says it again, and it is a caption of its own (2026-12-30).
        twice = "The Lord is my shepherd, I shall not want. He leads me."
        for said, n in (("Domnul este păstorul meu, nu voi duce lipsă. El mă duce", 0), ("El mă duce.", 1), ("El mă duce", 1), ("他带领我。主是我的牧者。", 0), ("", 1)):
            self.assertEqual(c.drop_restated(twice, said)[1], n, said)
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
        self.show("word " * (quotes.MAX_WORDS - 3) + "two\u00a0words")
        self.assertEqual((a.text, self.q.open.words), ("He said, “Come", quotes.MAX_WORDS))
        self.show("one")
        self.assertEqual((a.text, self.q.open), ("He said, Come", None))
        self.assertEqual(self.logs, ["quote: took back an opening mark that was never closed"])
        b = self.show("“" + "word " * (quotes.MAX_WORDS + 1))               # too long by itself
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


class SeveralDirections(unittest.TestCase):
    """Three languages or more: each after the first has a band, and the spoken one's carries the first."""

    def setUp(self):
        self.cfg, self.d = Config(langs=["en", "hu", "ro", "de"]), Direction()
        self.d.reset(self.cfg)

    def test_the_bands_as_each_is_spoken(self):
        self.assertEqual(self.d.targets(self.cfg), ["hu", "ro", "de"])
        for spoken, bands in (("hu", ["en", "ro", "de"]), ("ro", ["hu", "en", "de"]), ("en", ["hu", "ro", "de"])):
            self.assertTrue(self.d.set_src(spoken, self.cfg, 0))
            self.assertEqual((self.d.src, self.d.targets(self.cfg), self.d.other(self.cfg)), (spoken, bands, bands[0]))

    def test_any_of_them_turns_it_and_no_other(self):
        self.assertEqual(self.d.consider("x" * 40, ["ro"] * 5, self.cfg, 99_999), (1, 5))
        self.assertIsNone(self.d.consider("x" * 40, ["es"] * 5, self.cfg, 99_999))
        self.assertEqual(self.d.consider("x" * 40, ["de"] * 5, self.cfg, 99_999), (1, 5))
        self.assertEqual(self.d.targets(self.cfg), ["hu", "ro", "en"])

    def test_by_hand_and_not_argued_with_at_once(self):
        self.assertFalse(self.d.set_src("en", self.cfg, 50_000))          # already spoken
        self.assertFalse(self.d.set_src("es", self.cfg, 50_000))          # not ticked
        self.assertTrue(self.d.set_src("ro", self.cfg, 50_000))
        self.assertIsNone(self.d.consider("x" * 40, ["hu"] * 5, self.cfg, 51_999))
        self.assertTrue(self.d.consider("x" * 40, ["hu"] * 5, self.cfg, 52_000))

    def test_swap_is_for_two(self):
        self.d.swap(self.cfg, 0)
        self.assertEqual(self.d.src, "en")

    def test_one_spoken_and_unticked_hands_over_to_the_first(self):
        self.d.set_src("ro", self.cfg, 0)
        before, self.cfg.langs = self.cfg.langs, ["en", "hu", "de"]
        self.d.set_langs(before, self.cfg)
        self.assertEqual((self.d.src, self.d.targets(self.cfg)), ("en", ["hu", "de"]))

    def test_one_unticked_is_still_of_the_room(self):
        """One language left, and whoever spoke the other speaks on: he was held as tongues until
        300 words had made his the room's (2026-12-15)."""
        b = Placed(home="hu")
        b.says(0)
        b.do("set", langs=["en"])
        b.socket()
        b.says(1)
        self.assertEqual((b.of("held"), b.p.gate.home), ([], "hu"))
        self.assertIn(("en", RO[1]), b.asks() + [(u.target, u.text) for u in b.p.pump.pending])

    def test_the_room_is_every_language_ticked(self):
        g, cfg = Gate(), Config(langs=["en", "hu", "ro"])
        self.assertEqual(g.room(cfg.langs), {"en", "hu", "ro"})
        held, _ = g.tongues([("es", 30)], [], cfg, 0)
        self.assertEqual(held["code"], "tongue")
        self.assertEqual(g.tongues([("hu", 30)], [], cfg, 0), (None, None))
        self.assertIsNone(g.same_language("x" * 60, ["en"] * 9, cfg))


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
        b.wait(dict(b.of("timer"))["call 2"])
        b.do("timer", name="call 2")
        self.assertEqual((b.caps(), b.of("light")), (["One"], [("held", "gpt-6-sol-fast ran past 3.4 s on the last line sent on; Soniox kept")]))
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
        self.assertEqual(b.p.router.tally, {"checks": 1, "slow": 0, "sent": 1, "why": {"misheard": 1}, "mtFail": 0, "again": 0, "backup": 0, "earAsk": 0, "earGot": 0})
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

    def test_a_sentence_goes_at_its_end_and_a_word_or_two_wait_for_the_next(self):
        """Or for a silence. Soniox puts a full stop at every breath, and "By night." by itself cannot be mended."""
        for pace in range(4):
            b = Translating(pace=pace)
            b.hear(src("Amin. Aleluia."))
            self.assertEqual(b.asked(), [])
            b.hear(src("Domnul este păstorul"), tent("meu."))         # not final yet: its full stop is
            self.assertEqual(b.asked(), ["Amin. Aleluia. Domnul este păstorul meu."])
            self.assertIn("Soniox unit [ro] (size, 40c, 4c wet, held 0ms) · Amin. Aleluia. Domnul este păstorul meu.", b.said("Soniox unit"))
            b = Translating(pace=pace)
            b.hear(src("Amin."))
            b.wait(cut.PACE[pace]["pause"])
            b.timer("idle")
            self.assertEqual(b.asked(), [])
            b.wait(1500)
            b.timer("idle")
            self.assertEqual(b.asked(), ["Amin."])

    def test_at_a_pause_any_mark_ends_a_unit_of_three_words(self):
        b = Translating(pace=2)                                       # whose comma takes seven
        b.hear(src("Noi am venit aici,"))
        self.assertEqual(b.asked(), [])
        b.wait(1300)
        b.timer("idle")
        self.assertEqual(b.asked(), ["Noi am venit aici,"])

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

    def units(self, text, pace=1, lang="ro", stop=False):
        """What it is cut into, the words coming one by one."""
        b = Translating(pace=pace)
        for w in timed(text, 0, lang=lang):
            b.hear([w])
        if stop:
            b.do("stop")
        return [j["src"] for j in b.p.lines if "src" in j]

    def test_a_comma_ends_a_unit_once_it_has_the_paces_words(self):
        said = "Noi am venit, frați, aici astăzi cu toții împreună, ca să ne rugăm pentru voi, dragii mei"
        self.assertEqual(self.units(said, 1), ["Noi am venit,", "frați, aici astăzi cu toții împreună,", "ca să ne rugăm pentru voi,"])
        self.assertEqual(self.units(said, 2), ["Noi am venit, frați, aici astăzi cu toții împreună,"])
        self.assertEqual(self.units(said, 3), ["Noi am venit, frați, aici astăzi cu toții împreună, ca să ne rugăm pentru voi,"])

    def test_a_mark_that_comes_after_its_word_was_sent_begins_no_unit(self):
        for late in (".", ". ", "\"", "\".", ")."):
            b = Translating(pace=1)
            b.hear(tent("Domnul este păstorul meu,"))               # sent at its comma
            b.final("The Lord is my shepherd,")
            b.hear(src("Domnul este păstorul meu"))                 # final without it, and then with another
            b.hear([{"text": late, "is_final": True, "language": "ro"}], src("Nu voi duce lipsă."))
            self.assertEqual(b.asked()[1:], ["Nu voi duce lipsă."], late)
        b = Translating(pace=1)
        b.hear(tent("Domnul este păstorul meu,"))
        b.hear(src("Domnul este păstorul meu"))
        b.final("The Lord is my shepherd,")
        b.hear([{"text": " \"", "is_final": True, "language": "ro"}, {"text": "Nu", "is_final": True, "language": "ro"}], src("voi duce lipsă."))
        self.assertEqual(b.asked()[1:], ['"Nu voi duce lipsă.'])     # this one opens the next

    def test_a_word_split_between_the_finals_and_the_tail_is_read_at_once(self):
        """It was held back until the next message, and its full stop with it."""
        b = Translating(pace=1)
        b.hear([{"text": " Domnul", "is_final": True, "language": "ro"}, {"text": " este", "is_final": True, "language": "ro"}, {"text": " păs", "is_final": True, "language": "ro"},
                {"text": "torul.", "is_final": False, "language": "ro"}])
        self.assertEqual(b.asked(), ["Domnul este păstorul."])

    def test_one_burst_can_close_several(self):
        b = Translating(pace=1)
        b.hear(timed(BURST, 0), total_audio_proc_ms=6000)
        self.assertEqual([j["src"] for j in b.p.lines if "src" in j], ["Și El a zis:", "veniți la Mine.", "Eu vă voi da odihnă."])

    def test_without_a_mark_it_ends_after_a_long_word_with_a_short_one_behind_it(self):
        """The last defence: so many words, and people have waited long enough."""
        said = ("sunt vrednici să meargă să-L urmeze pe Domnul Iisus Hristos în toate zilele vieții lor și în toate lucrurile pe care "
                "le vor face de acum înainte până la capătul drumului")
        for pace, most in ((1, 18), (2, 18), (3, 24)):
            (one, *_) = self.units(said, pace)
            self.assertLess(len(one.split()), most)
            self.assertGreaterEqual(len(one.split()), 3)
            nxt = said[len(one):].split()[0]
            self.assertGreater(len(one.split()[-1]), len(nxt), one)
        b = Translating(pace=1)
        b.hear(timed(said, 0))
        self.assertTrue(b.said("(size · 18 words, "))

    def test_and_rather_where_the_speaker_paused(self):
        said = "el le-a spus tuturor celor din casa aceea că va veni din nou la ei în zi de zi"
        def first(pause_after):
            b, words = Translating(pace=1), timed(said, 0)
            for w in words[pause_after:]:
                w["start_ms"] += 900
                w["end_ms"] += 900
            for w in words:
                b.hear([w])
            return [j["src"] for j in b.p.lines if "src" in j][0]
        self.assertEqual(first(len(said.split())), "el le-a spus tuturor")
        self.assertEqual(first(8), "el le-a spus tuturor celor din casa aceea")

    def test_where_small_words_come_behind_it_ends_before_a_long_one(self):
        """Hindi: "ने", "को", "में" belong to the word before them."""
        said = "परमेश्वर ने जगत से ऐसा प्रेम रखा कि उसने अपना एकलौता पुत्र दे दिया ताकि जो कोई उस पर विश्वास करे"
        (one, *_) = self.units(said, 1, "hi")
        self.assertLessEqual(js.letters(one.split()[-1]), js.letters(said[len(one):].split()[0]), one)

    def test_every_scripts_marks_end_a_unit(self):
        for lang, said, want in (
                ("ar", "وقال لهم يسوع، اتبعوني فأجعلكم صيادي الناس. فتركوا الشباك وتبعوه؟ نعم", ["وقال لهم يسوع،", "اتبعوني فأجعلكم صيادي الناس.", "فتركوا الشباك وتبعوه؟"]),
                ("hi", "यीशु ने उनसे कहा। मेरे पीछे चले आओ। तब", ["यीशु ने उनसे कहा।", "मेरे पीछे चले आओ।"]),
                ("ur", "یسوع نے ان سے کہا۔ میرے پیچھے آؤ، اور", ["یسوع نے ان سے کہا۔", "میرے پیچھے آؤ،"]),
                ("el", "Τι θέλετε να κάνω; Κύριε, να ανοίξουν", ["Τι θέλετε να κάνω;"])):
            self.assertEqual(self.units(said, 1, lang), want, lang)

    def test_where_there_are_no_spaces_soniox_s_own_pieces_are_the_words(self):
        """Chinese, Japanese, Thai: a unit used to end at a silence alone, however long the sermon."""
        def told(pieces, lang, gap=()):
            b, out, t = Translating(pace=1), [], 0
            for i, x in enumerate(pieces):
                t += 900 if i in gap else 0
                out.append({"text": x, "is_final": False, "language": lang, "start_ms": t, "end_ms": t + 250})
                t += 300
                b.hear(out, total_audio_proc_ms=t)       # tentative, all of it: sent whole each time
            b.hear([dict(x, is_final=True) for x in out], total_audio_proc_ms=t)
            b.do("stop")
            return [j["src"] for j in b.p.lines if "src" in j]
        zh = ["耶稣", "对", "他们", "说", "，", "来", "跟从", "我", "。", "他们", "就", "立刻", "舍了", "网"]
        self.assertEqual(told(zh, "zh"), ["耶稣对他们说，", "来跟从我。他们就立刻舍了网"])               # every word once; four letters are two words
        long = ["我们", "今天", "要", "一起", "思想", "神", "的", "话语", "并且", "在", "祂", "面前", "祷告", "和", "赞美", "祂", "的", "圣名", "因为", "祂", "爱", "我们", "每", "一个", "人"]
        got = told(long, "zh", gap=(8,))
        self.assertEqual((got[0], "".join(got)), ("我们今天要一起思想神的话语", "".join(long)))       # after 18 words' worth, where he paused

    def told(self, pieces, lang, pace=1):
        """What it is cut into, Soniox's pieces coming one by one, all of them tentative until the end."""
        b, out, t = Translating(pace=pace), [], 0
        for x in pieces:
            out.append({"text": x, "is_final": False, "language": lang, "start_ms": t, "end_ms": t + 150})
            t += 200
            b.hear(out, total_audio_proc_ms=t)
        b.hear([dict(x, is_final=True) for x in out], total_audio_proc_ms=t)
        b.do("stop")
        return [j["src"] for j in b.p.lines if "src" in j]

    def test_a_full_stop_that_ends_no_sentence(self):
        """As stt-rt-v6 wrote them when it was told these sentences (2026-12-30): each was cut after its "Dr."."""
        for said, want in (("Tonight we remember Dr. Martin Luther King, and what he said.", ["Tonight we remember Dr. Martin Luther King,", "and what he said."]),
                           ("C. S. Lewis once wrote that. Mr. and Mrs. Smith are from St. Paul, Minnesota.",
                            ["C. S. Lewis once wrote that.", "Mr. and Mrs. Smith are from St. Paul,"]),
                           ("The U.S. government said no. J. R. R. Tolkien was his friend.", ["The U.S. government said no.", "J. R. R. Tolkien was his friend."]),
                           ("It is for you and I. You could walk out.", ["It is for you and I.", "You could walk out."]),
                           ("It grew by 3.5. We were glad then.", ["It grew by 3.5.", "We were glad then."])):
            self.assertEqual(self.units(said, 1, "en"), want)
        self.assertEqual(self.units("Știe cum e. În armată nu vorbești.", 1), ["Știe cum e.", "În armată nu vorbești."])       # a word of one letter
        self.assertEqual(self.units("Am 5. Mai feiern wir. Es war 1998. Er kam", 1, "de"), ["Am 5. Mai feiern wir."])           # an ordinal
        self.assertEqual(self.units("Citim din Romani 8. Domnul este bun.", 1), ["Citim din Romani 8.", "Domnul este bun."])

    def test_a_number_is_not_waited_for_once_it_is_final(self):
        """"Romans 8.": 43 of 43 such numbers did not go on once they were final, and the next word came 1.4 s later,
        for one in ten 2.5 s (2026-12-30). While it is tentative it may ("8.", "8.5")."""
        b = Translating(pace=1)
        b.hear(src("Citim din Romani"), tent("8."))
        self.assertEqual(b.asked(), [])
        b.hear(src("8."))
        self.assertEqual(b.asked(), ["Citim din Romani 8."])

    def test_a_mark_that_comes_with_the_letter_after_it(self):
        self.assertEqual(self.told(["神", "的", "话", "语", "是", "光", "，因", "为", "耶", "稣", "对", "他", "说", "：", "\"", "来", "跟", "从", "我", "。\"", "他", "们", "来", "了", "。"], "zh"),
                         ["神的话语是光，", "因为耶稣对他说：", "\"来跟从我。\"他们来了。"])                    # and a quotation mark opens the next
        self.assertEqual(self.told(list("弟兄、姊妹、朋友们都来了。"), "zh"), ["弟兄、姊妹、朋友们都来了。"])       # a list's comma

    def test_a_space_is_thai_s_comma(self):
        """It has no other. But a space beside a number is none."""
        said = ["วัน", "นี้", "เ", "รา", "จะ", "มา", "ค", "ิด", "ถึง", "พระ", "ว", "จน", "ะ", " ", "เ", "พ", "ร", "าะ", "พระ", "ว", "จน", "ะ", "ในปี", " ", "1998", " ", "และ", "ตอน", "นี้", "มี", "คน"]
        self.assertEqual(self.told(said, "th"), ["วันนี้เรา" + "จะมาคิดถึงพระวจนะ", "เพราะพระวจนะในปี 1998 และตอนนี้มีคน"])

    def test_a_number_in_a_script_without_spaces_is_one(self):
        """"11.61": it was cut at its point, and the digit after it was lost."""
        def told(text):
            return self.told(text, "zh")
        self.assertEqual(told("总面积11.61平方公里，人口增加了25%，在YouTube上。"), ["总面积11.61平方公里，", "人口增加了25%，", "在YouTube上。"])
        self.assertEqual(told("他说（用中文）。我们来了。"), ["他说（用中文）。", "我们来了。"])             # nor do brackets come twice

    def test_a_number_alone_goes_with_what_follows(self):
        """Nothing without a letter is sent, and "150." was left out."""
        self.assertEqual(self.units("Câți au fost? 150. Apoi au plecat."), ["Câți au fost?", "150. Apoi au plecat."])

    def test_what_no_sentence_ends_on_is_a_breath(self):
        self.assertEqual(self.units("El a venit și. a plecat iar de aici", 1), [])
        self.assertEqual(self.units("El a venit la. Apoi a plecat", 1), ["El a venit la."])       # the next begins with a capital: it did end there
        self.assertEqual(self.units("Deschidem la versetul 120. spune așa", 1), ["Deschidem la versetul 120."])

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
        long = [f"Și El a zis că vom merge {n} împreună pe drumul acesta și nu vom obosi niciodată." for n in "una doua trei patru cinci șase".split()]
        b.hear(src(" ".join(long)))
        b.final("The Lord is my shepherd.")
        self.assertEqual(b.asked()[1:], [" ".join(long[:4])])
        self.assertTrue(b.said("batch split at size cap → en (4 unit(s), 2 held)"))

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
class Several(unittest.TestCase):
    """Three languages or more: each unit into every one but the spoken, each by its own
    translator (a lane), each in its band; the first band's is the row's caption."""

    def box(self, **cfg):
        return Translating(**{"langs": ["ro", "en", "hu"], **cfg})

    def asks(self, b):
        return [(a[0], a[2]["target_lang"], a[2]["text"]) for a in b.of("ask") if a[1] == "translate"]

    def finals(self, b):
        return [(c[3], c[1], c[2], c[-1]) for c in b.of("caption") if c[0] == "final"]

    def test_a_unit_goes_into_every_other_language_each_in_its_band(self):
        b = self.box()
        b.hear(src("Domnul este păstorul meu."))
        (en, *_), (hu, *_) = self.asks(b)
        self.assertEqual([t for _, t, _ in self.asks(b)], ["en", "hu"])
        self.assertNotIn("pair", b.of("ask")[0][2])
        b.final("Az Úr az én pásztorom.", call=hu)        # a lane answers when it answers
        b.final("The Lord is my shepherd.", call=en)
        self.assertEqual(self.finals(b), [("hu", "s2", "Az Úr az én pásztorom.", 1), ("en", "s1", "The Lord is my shepherd.", 0)])
        j = b.p.lines[0]
        self.assertEqual((j["tgt"], j["lang"], j["why"]), ("The Lord is my shepherd.", "en", "translator"))
        self.assertEqual({k: j["more"]["hu"][k] for k in ("tgt", "band", "why", "by")},
                         {"tgt": "Az Úr az én pásztorom.", "band": 1, "why": "translator", "by": "gpt-6-sol-fast"})
        self.assertNotIn("lang", j["more"]["hu"])

    def test_partials_drafts_and_failures_say_their_language_and_band(self):
        b = self.box()
        b.hear(src("Domnul este păstorul meu."))
        (en, *_), (hu, *_) = self.asks(b)
        b.line({"type": "delta", "text": "Az Úr az "}, call=hu)
        self.assertEqual(b.of("draft")[-1], (1, "Az Úr az ", "hu", 1))
        self.assertEqual([c for c in b.of("caption") if c[0] == "partial"][-1], ("partial", "s2", "Az Úr az ", "hu", None, None, 1, 1))
        b.do("answer", call=en, data={"error": "HTTP 500"})
        self.assertEqual(b.of("failed")[-1], (1, "⚠ HTTP 500 — resending…", "en", 0))
        b.timer(f"retry {en}")                            # its own lane sends it again
        self.assertEqual(self.asks(b)[-1][1:], ("en", "Domnul este păstorul meu."))

    def test_a_slow_language_holds_no_other_up(self):
        b = self.box()
        b.hear(src("Domnul este păstorul meu."))
        b.hear(src("Nu voi duce lipsă de nimic."))
        (en, *_), (hu, *_) = self.asks(b)
        self.assertEqual(b.p.waiting(), 1)
        b.final("The Lord is my shepherd.", call=en)
        self.assertEqual(self.asks(b)[2][1:], ("en", "Nu voi duce lipsă de nimic."))
        self.assertEqual(len(self.asks(b)), 3)            # Hungarian still has its first out
        b.final("Az Úr az én pásztorom.", call=hu)
        self.assertEqual(self.asks(b)[3][1:], ("hu", "Nu voi duce lipsă de nimic."))

    def test_the_language_spoken_turns_and_its_band_carries_the_first(self):
        b = self.box()
        b.hear(src("Domnul este păstorul meu."))
        b.wait(5000)
        b.hear(src("Isten szeret minket mindig.", lang="hu"))
        self.assertTrue(b.said("direction → hu → en, ro (whole packet"))
        self.assertEqual(b.of("direction"), [("hu",)])
        self.assertEqual(self.asks(b)[-1][1:], ("ro", "Isten szeret minket mindig."))
        (en, *_), (hu, *_), (ro, *_) = self.asks(b)
        b.final("The Lord is my shepherd.", call=en)
        b.final("Az Úr az én pásztorom.", call=hu)
        b.final("Dumnezeu ne iubește mereu.", call=ro)
        b.final("God loves us always.")
        self.assertEqual([(lang, band) for lang, _, _, band in self.finals(b)], [("en", 0), ("hu", 1), ("ro", 1), ("en", 0)])
        self.assertEqual((b.p.lines[1]["lang"], b.p.lines[1]["more"]["ro"]["band"]), ("en", 1))

    def test_by_hand_takes_it_off_auto(self):
        b = self.box()
        b.do("source", lang="hu")
        self.assertEqual((b.p.direction.src, b.of("auto_flip"), b.of("direction")), ("hu", [(False,)], [("hu",)]))
        self.assertTrue(b.said("direction set → hu → en, ro (auto-flip off until Auto is tapped)"))
        b.do("source", lang="es")
        b.do("swap")
        self.assertEqual(b.p.direction.src, "hu")
        b.hear(src("Domnul este păstorul meu mereu și mereu."))
        self.assertEqual(b.p.direction.src, "hu")       # Auto is off: Romanian is translated as heard, into the bands
        self.assertEqual([t for _, t, _ in self.asks(b)], ["en", "ro"])

    def test_the_main_stream_never_makes_the_captions(self):
        """Where Soniox writes them each language's own stream does (OwnStreams, OwnStreamsNoModel)."""
        for cfg, asked in (({}, ["en", "hu"]), ({"model": "none-fast"}, []), ({"router": True}, [])):
            b = self.box(**cfg)
            self.assertFalse(b.p.caption_mode())
            b.hear(src("Domnul este păstorul meu."), xl("The Lord is my shepherd."))
            self.assertEqual([t for _, t, _ in self.asks(b)], asked, cfg)
            self.assertFalse([c for c in b.of("caption") if c[0] == "final"])

    def test_each_language_has_its_own_seams_and_repeats_are_dropped_once(self):
        b = self.box()
        b.hear(src("Domnul este păstorul meu."))
        (en, *_), (hu, *_) = self.asks(b)
        b.final("The Lord is my shepherd.", call=en)
        b.final("Az Úr az én pásztorom.", call=hu)
        b.hear(src("Și nu voi duce lipsă de nimic."))
        b.final("and I shall not want.", call=self.asks(b)[2][0])
        self.assertEqual([c for c in b.of("caption") if c[0] == "fix"], [("fix", "s1", "The Lord is my shepherd", "en", None, None, 1, 0)])
        b.final("Semmiben sem szűkölködöm.", call=self.asks(b)[3][0])
        self.assertEqual(len([c for c in b.of("caption") if c[0] == "fix"]), 1)    # Hungarian's goes on from its own
        b.hear(src("Și nu voi duce lipsă de nimic."))
        self.assertTrue(b.said("unit dropped — identical text was already dispatched, same audio"))
        self.assertEqual(len(self.asks(b)), 4)

    def test_a_caption_in_any_band_is_edited_in_its_own_place(self):
        b = self.box()
        b.hear(src("Domnul este păstorul meu."))
        (en, *_), (hu, *_) = self.asks(b)
        b.final("The Lord is my shepherd.", call=en)
        b.final("Az Úr az én pásztorm.", call=hu)
        b.do("edit", cap="s2", text="Az Úr az én pásztorom.")
        self.assertEqual(b.of("caption")[-1], ("edit", "s2", "Az Úr az én pásztorom.", "hu", None, None, 1, 1))
        j = b.p.lines[0]
        self.assertEqual((j["tgt"], j["more"]["hu"]["tgt"], len(j["more"]["hu"]["edits"])),
                         ("The Lord is my shepherd.", "Az Úr az én pásztorom.", 1))
        self.assertNotIn("edits", j)

    def test_back_to_two_the_one_translator_goes_on(self):
        b = self.box()
        b.hear(src("Domnul este păstorul meu."))
        b.do("set", langs=["ro", "en"])
        b.hear(src("Nu voi duce lipsă de nimic."))
        self.assertEqual(self.asks(b)[-1][1:], ("en", "Nu voi duce lipsă de nimic."))
        self.assertEqual(b.of("ask")[-1][2]["pair"], ["ro", "en"])


class Lanes(unittest.TestCase):
    """Three languages or more, each Soniox writes with a stream of its own, translating into it
    (aron/pipeline/sxlane.py). The main stream's units are the rows; a language's caption sits beside
    the row its last word was said in."""

    def box(self, **cfg):
        return Translating(**{"langs": ["ro", "en", "hu"], "router": True, "heard": ["ro", "en", "hu", "de"],
                              "router_timeout_ms": 200, **cfg})

    def lane(self, b, lang, *tokens, open_=True):
        if open_ and not b.p.sx[lang].stream:
            b.do("lane_open", lang=lang, tap=None)
        return b.do("lane_soniox", lang=lang, msg={"tokens": [t for part in tokens for t in part]}, audio=(b.now, 0))

    def finals(self, b):
        return [(c[3], c[1], c[2], c[6], c[7:]) for c in b.of("caption") if c[0] == "final"]

    def routes(self, b):
        return [a for a in b.of("ask") if a[1] == "route"]


class OwnStreams(Lanes):
    """With the Router: each stream has one of its own."""

    def test_each_language_soniox_writes_has_one_and_no_translator_is_asked(self):
        b = self.box()
        self.assertEqual(b.p.sx_langs(), ["ro", "en", "hu"])
        b.hear(src("Domnul este păstorul meu."))
        self.assertEqual(b.asked(), [])                   # the languages' own streams make the captions
        self.lane(b, "en", src("Domnul este păstorul meu."), xl("The Lord is my shepherd."))
        (call, _, body), = self.routes(b)
        self.assertEqual((body["ro"], body["en"], body["lang"], body["src_lang"]), ("Domnul este păstorul meu.", "The Lord is my shepherd.", "en", "ro"))
        b.answer({"route": False}, call)
        self.assertEqual(self.finals(b), [("en", "s1", "The Lord is my shepherd.", 1, (0, "Soniox"))])
        self.assertEqual(b.of("say")[-1][:3], ("s1", "The Lord is my shepherd.", "en"))     # the first band is voiced
        j = b.p.lines[0]
        self.assertEqual((j["src"], j["tgt"], j["lang"], j["by"], j["route"]["sent"]), ("Domnul este păstorul meu.", "The Lord is my shepherd.", "en", "Soniox", False))
        self.assertTrue(b.said("[en] Soniox caption [24c] The Lord is my shepherd."))

    def test_its_band_is_its_languages_while_the_words_language_is_spoken(self):
        b = self.box()
        self.lane(b, "hu", src("Domnul este bun."), xl("Az Úr jó.", lang="hu"))
        self.lane(b, "ro", src("Isten jó.", lang="hu"), xl("Dumnezeu este bun.", lang="ro"))
        self.lane(b, "en", src("Isten jó.", lang="hu"), xl("God is good."))
        for call, *_ in self.routes(b):
            b.answer({"route": False}, call)
        self.assertEqual([(lang, extra) for lang, _, _, _, extra in self.finals(b)],
                         [("hu", (1, "Soniox")), ("ro", (1, "Soniox")), ("en", (0, "Soniox"))])
        self.assertEqual([x[2] for x in b.of("say")], ["en"])        # Hungarian and Romanian are not the room's voice now

    def test_words_already_in_its_language_are_not_kept(self):
        b = self.box()
        self.lane(b, "ro", src("Să ne rugăm.", translation_status="none"), src("Let us pray.", lang="en", translation_status="original"),
                  xl("Să ne rugăm.", lang="ro"))
        self.assertEqual(self.routes(b)[0][2]["ro"], "Let us pray.")

    def test_a_caption_sits_beside_the_row_its_last_word_was_said_in(self):
        b = self.box()
        b.do("soniox", msg={"tokens": timed("Domnul este păstorul meu.", 1000)}, audio=(b.now, 0))
        b.do("soniox", msg={"tokens": timed("Nu voi duce lipsă de nimic.", 4000)}, audio=(b.now, 0))
        b.do("stop")
        b.do("start")
        rows = [j["n"] for j in b.p.lines if j.get("src")]
        self.assertEqual(rows, [1, 2])
        self.lane(b, "hu", timed("Domnul este păstorul meu.", 1100), xl("Az Úr az én pásztorom.", lang="hu"))
        self.lane(b, "hu", timed("Nu voi duce lipsă de nimic.", 4100), xl("Nem szűkölködöm.", lang="hu"))
        for call, *_ in self.routes(b):
            b.answer({"route": False}, call)
        self.assertEqual([(x[0], x[3]) for x in self.finals(b)], [("hu", 1), ("hu", 2)])

    def test_two_in_one_row_are_joined_in_the_record(self):
        b = self.box()
        b.hear(src("Domnul este păstorul meu și nu voi duce lipsă de nimic."))
        self.lane(b, "hu", src("Domnul este păstorul meu"), xl("Az Úr az én pásztorom,", lang="hu"))
        self.lane(b, "hu", src("și nu voi duce lipsă de nimic."), xl("nem szűkölködöm.", lang="hu"))
        for call, *_ in self.routes(b):
            b.answer({"route": False}, call)
        more = b.p.lines[0]["more"]["hu"]
        self.assertEqual((more["tgt"], more["band"], more["by"]), ("Az Úr az én pásztorom, nem szűkölködöm.", 1, "Soniox"))

    def test_a_doubtful_one_goes_to_the_model_in_its_own_language(self):
        b = self.box()
        b.hear(src("Domnul este păstorul meu."))
        self.lane(b, "hu", src("Domnul este păstorul meu."), xl("Az Úr a pásztor.", lang="hu"))
        b.answer({"route": True, "why": "misheard"}, self.routes(b)[0][0])
        (call, _, body), = [a for a in b.of("ask") if a[1] == "translate"]
        self.assertEqual((body["target_lang"], body["text"], body["flagged"]["en"]), ("hu", "Domnul este păstorul meu.", "Az Úr a pásztor."))
        self.assertNotIn("pair", body)
        self.assertNotIn("readings", body)                # the ears hear the main stream's rows
        b.answer({"text": "Az Úr az én pásztorom."}, call)
        self.assertEqual(self.finals(b)[-1][:3], ("hu", "s1", "Az Úr az én pásztorom."))
        self.assertEqual(self.finals(b)[-1][4], (1, "gpt-6-sol-fast"))
        more = b.p.lines[0]["more"]["hu"]
        self.assertEqual((more["why"], more["soniox_en"], more["route"]["why"]), ("router-misheard", "Az Úr a pásztor.", "misheard"))
        self.assertNotIn("route", b.p.lines[0])
        self.assertEqual(b.p.router_tally()["sent"], 1)

    def test_a_language_soniox_does_not_write_keeps_its_translator(self):
        b = self.box(langs=["ro", "en", "hy"])
        self.assertEqual(b.p.sx_langs(), ["ro", "en"])
        b.hear(src("Domnul este păstorul meu."))
        self.assertEqual([(a[2]["target_lang"], a[2]["text"]) for a in b.of("ask") if a[1] == "translate"], [("hy", "Domnul este păstorul meu.")])

    def test_off_with_the_router_and_for_a_pair(self):
        for cfg in ({"router": False}, {"langs": ["ro", "en"]}):
            b = self.box(**cfg)
            self.assertEqual(b.p.sx_langs(), [], cfg)
        b = self.box()
        b.do("set", router=False)
        self.assertEqual(b.p.sx, {})
        b.hear(src("Domnul este păstorul meu."))
        self.assertEqual([a[2]["target_lang"] for a in b.of("ask") if a[1] == "translate"], ["en", "hu"])

    def test_tongues_and_its_own_language_make_nothing(self):
        b = self.box()
        self.lane(b, "en", src("Shalabadoo makarashi tolanda.", lang="es"), xl("Shalabadoo makarashi."))
        self.lane(b, "en", src("Well then.", lang="en"), xl("Well then."))
        self.assertEqual(self.routes(b), [])
        self.assertTrue(b.said("[en] held [tongue"))

    def test_a_few_words_over_and_over_are_asked_of_nobody_past_twice(self):
        b = self.box()
        for _ in range(5):
            self.lane(b, "en", src("Noapte bună."), xl("Good night."))
        self.assertEqual(len(self.routes(b)), 2)
        self.assertEqual(len(b.said("[en] held [repeat")), 3)

    def test_a_stream_lost_forgets_what_it_will_never_translate(self):
        b = self.box()
        self.lane(b, "en", src("Domnul este"))
        b.do("lane_lost", lang="en")
        self.lane(b, "en", src("bun."), xl("good."))
        self.assertEqual(self.routes(b)[0][2]["ro"], "bun.")

    def test_held_it_hears_nothing(self):
        b = self.box()
        b.do("lane_open", lang="en", tap=None)
        b.do("mic", mode="singing")
        self.lane(b, "en", src("Domnul este bun."), xl("The Lord is good."), open_=False)
        self.assertEqual(self.routes(b), [])

    def test_no_punctuation_finalizes_and_reopens_its_own_stream(self):
        b = self.box()
        self.lane(b, "en", src(" ".join(["cuvânt"] * 40)))
        self.assertEqual(b.of("lane_stream"), [("en", "finalize")])
        self.lane(b, "en", [{"text": "<fin>", "is_final": True}], open_=False)
        self.assertEqual(b.of("lane_stream"), [("en", "finalize"), ("en", "reopen")])

    def test_a_language_taken_away_shows_nothing_more(self):
        b = self.box()
        self.lane(b, "hu", src("Domnul este bun."), xl("Az Úr jó.", lang="hu"))
        b.do("set", langs=["ro", "en", "de"])
        self.assertEqual(sorted(b.p.sx), ["de", "en", "ro"])
        b.answer({"route": False}, self.routes(b)[0][0])
        self.assertEqual(self.finals(b), [])


class OwnStreamsNoModel(Lanes):
    """"none, fast" (2026-12-15): the same streams, and nothing checks or translates what they say."""

    def none(self, **cfg):
        return self.box(model="none-fast", router=False, **cfg)

    def test_a_segment_is_its_caption_and_no_one_is_asked(self):
        b = self.none()
        self.assertEqual((b.p.sx_langs(), b.p.caption_mode(), b.p.wet_on()), (["ro", "en", "hu"], False, True))
        b.hear(src("Domnul este păstorul meu."))           # the main stream's: the row
        b.wait(400)
        self.lane(b, "en", src("Domnul este păstorul meu."))
        b.wait(150)
        self.lane(b, "en", xl("The Lord is my shepherd."))
        self.lane(b, "hu", src("Domnul este păstorul meu."), xl("Az Úr az én pásztorom.", lang="hu"))
        self.assertEqual(b.of("ask"), [])
        self.assertEqual(self.finals(b), [("en", "s1", "The Lord is my shepherd.", 1, (0, "Soniox")),
                                          ("hu", "s2", "Az Úr az én pásztorom.", 1, (1, "Soniox"))])
        self.assertEqual([x[:3] for x in b.of("say")], [("s1", "The Lord is my shepherd.", "en")])     # the first band's is the room's
        j = b.p.lines[0]
        self.assertEqual((j["src"], j["tgt"], j["by"], j["why"], j["more"]["hu"]["tgt"], j["more"]["hu"]["why"]),
                         ("Domnul este păstorul meu.", "The Lord is my shepherd.", "Soniox", "soniox", "Az Úr az én pásztorom.", "soniox"))
        self.assertFalse("route" in j or "route" in j["more"]["hu"])
        self.assertIn(("sxmt", 150), b.of("lat"))          # its last word final to its translation

    def test_what_the_originals_stream_translates_is_read_by_nobody(self):
        """It translates into a language that is not ticked, so as to hear what the languages' own
        streams hear (listen.js sonioxInto). The rows are cut as where it only hears."""
        def run(aside):
            b = self.none()
            for said, es in (("Domnul este păstorul meu.", "El Señor es mi pastor."), ("Da.", "Sí."), ("Să cântăm cu bucurie,", "Cantemos con alegría,")):
                b.hear(src(said, translation_status="original") if aside else src(said))
                b.wait(120)
                b.hear(*([xl(es, lang="es")] if aside else []))
                b.wait(400)
            b.hear({"text": "<end>", "is_final": True})
            b.do("stop")
            return b.fx, [j["src"] for j in b.p.lines], b.p.caption_mode()
        self.assertEqual(run(True), run(False))
        self.assertEqual(" ".join(run(True)[1]), "Domnul este păstorul meu. Da. Să cântăm cu bucurie,")

    def test_the_first_ticked_is_captioned_while_another_is_spoken(self):
        b = self.none(auto_flip=False)
        b.wait(10_000)                                     # past a swap's guard: this clock starts at 1 s
        said = "Good evening everyone and welcome to the service tonight."
        b.hear(src(said, lang="en"))
        self.assertEqual((b.p.direction.src, b.of("direction")), ("en", [("en",)]))
        self.lane(b, "en", src(said, lang="en", translation_status="none"))
        self.lane(b, "ro", src(said, lang="en"), xl("Bună seara tuturor.", lang="ro"))
        self.lane(b, "hu", src(said, lang="en"), xl("Jó estét mindenkinek.", lang="hu"))
        self.assertEqual([(lang, text, extra) for lang, _, text, _, extra in self.finals(b)],
                         [("ro", "Bună seara tuturor.", (0, "Soniox")), ("hu", "Jó estét mindenkinek.", (1, "Soniox"))])
        self.assertEqual([x[2] for x in b.of("say")], ["ro"])

    def test_a_language_soniox_does_not_write_asks_no_translator(self):
        b = self.none(langs=["ro", "en", "hy"])            # the page does not offer it
        b.hear(src("Domnul este păstorul meu."))
        b.do("stop")
        self.assertEqual((b.p.sx_langs(), b.of("ask")), (["ro", "en"], []))

    def test_the_model_menu_moved_while_listening(self):
        """A Model's lanes, then none, fast, and back: what is heard after is the new one's."""
        b = self.box(router=False)
        b.hear(src("Domnul este păstorul meu."))
        self.assertEqual([a[2]["target_lang"] for a in b.of("ask") if a[1] == "translate"], ["en", "hu"])
        b.do("set", model="none-fast")
        self.assertEqual(sorted(b.p.sx), ["en", "hu", "ro"])
        asked = len(b.of("ask"))
        b.hear(src("Nu voi duce lipsă de nimic niciodată."))
        self.lane(b, "en", src("Nu voi duce lipsă de nimic niciodată."), xl("I shall not want."))
        self.assertEqual((len(b.of("ask")), self.finals(b)[-1][2]), (asked, "I shall not want."))
        b.do("set", model="gpt-6-sol-fast")
        self.assertEqual(b.p.sx, {})

    def test_two_languages_have_the_one_stream(self):
        b = self.none()
        b.do("set", langs=["ro", "en"])
        self.assertEqual((b.p.sx, b.p.caption_mode()), ({}, True))
        b.hear(src("Domnul este păstorul meu."), xl("The Lord is my shepherd."))
        self.assertEqual((b.caps(), b.of("ask")), (["The Lord is my shepherd."], []))


class Placed(Translating):
    """A service whose streams say where in the page's audio they begin (aron/soniox.py). What the
    preacher says is said once, at its own time; each stream hears what came after its beginning."""
    SAID = (("Domnul este păstorul meu.", "The Lord is my shepherd.", "Az Úr az én pásztorom.", 1000),
            ("Nu voi duce lipsă de nimic.", "I shall not want.", "Nem szűkölködöm.", 4000),
            ("El îmi dă odihnă deplină.", "He gives me full rest.", "Nyugalmat ad nekem.", 7000))

    def __init__(self, **cfg):
        super().__init__(**{"langs": ["ro", "en"], "heard": ["ro", "en", "hu", "de"], "start": False, **cfg})
        self.base = {}
        self.do("start")
        self.opens(0.0)

    def opens(self, base=None):
        """The main stream, and each language's own, as the Source opens them: where the engine stands."""
        base = self.p.taken if base is None else base
        self.base = {None: base, **{x: max(base, lane.taken) for x, lane in self.p.sx.items()}}
        self.do("open", base=base)
        for x in self.p.sx:
            self.do("lane_open", lang=x, tap=None, base=self.base[x])

    def socket(self):
        """The page's socket goes, with every stream, and its next one's open."""
        self.do("lost", every=True)
        self.opens()

    def says(self, k, words=None, done=True, lane=None):
        """Sentence k, or its first words, as a stream hears it; done: with its translation."""
        ro, en, hu, at = self.SAID[k]
        base, said = self.base[lane], ro.split()[:words]
        toks = [t for t in timed(" ".join(said), at) if t["end_ms"] > base]
        for t in toks:
            t["start_ms"], t["end_ms"] = t["start_ms"] - base, t["end_ms"] - base
        to = lane or "en"
        if toks and done and words is None and to != "ro" and (lane or self.p.caption_mode()):
            toks += xl(hu if to == "hu" else en, lang=to)
        self.now += 1000
        msg = {"msg": {"tokens": toks}, "audio": (at + 2000 - base, 0)}
        return self.do("lane_soniox", lang=lane, **msg) if lane else self.do("soniox", **msg)

    def finals(self):
        return [(c[1], c[2]) for c in self.of("caption") if c[0] == "final"]

    def shown(self, lang=None):
        """The captions up, of a language."""
        return [c[2] for c in self.of("caption") if c[0] == "final" and lang in (None, c[3])]

    def asks(self):
        return [(a[2].get("target_lang"), a[2]["text"]) for a in self.of("ask") if a[1] == "translate"]

    def original(self):
        return [j["src"] for j in self.p.lines if j.get("src")]


RO, EN, HU = ([x[k] for x in Placed.SAID] for k in range(3))
TERRA = "gpt-6.1-terra"


class HeardAgain(unittest.TestCase):
    """A stream that goes takes what was half said with it. The next begins after the last word
    captioned: no word is lost, and none is said twice (2026-12-15)."""

    def test_by_a_model(self):
        for gone in ("lost", "socket"):
            b = Placed()
            b.says(0)
            b.says(1, words=3)                             # "Nu voi duce", and the stream goes
            self.assertEqual(b.p.taken, 2150.0)
            b.do("lost") if gone == "lost" else b.socket()
            self.assertEqual(b.p.words.text, "", gone)
            if gone == "lost":
                b.opens()
            b.says(1)
            self.assertEqual(b.original(), RO[:2], gone)
            b.final(EN[0])
            self.assertEqual(b.asks(), [("en", RO[0]), ("en", RO[1])], gone)

    def test_by_soniox_itself(self):
        for cfg in ({"model": "none-fast"}, {"router": True}):
            b = Placed(**cfg)
            b.says(0)
            b.says(1, done=False)                          # final, and never translated
            b.do("lost")
            b.opens()
            b.says(1)
            for call, what, _ in b.of("ask"):
                b.answer({"route": False}, call)
            self.assertEqual((b.shown(), b.original()), (EN[:2], RO[:2]), cfg)

    def test_by_a_languages_own_stream(self):
        b = Placed(langs=["ro", "en", "hu"], model="none-fast")
        b.says(0)
        for x in ("en", "hu"):
            b.says(0, lane=x)
        b.says(1, done=False, lane="hu")
        b.do("lane_lost", lang="hu")
        self.assertEqual((b.p.sx["hu"].taken, b.p.sx["hu"].words.text), (3700.0, ""))      # just before its first word not captioned
        b.base["hu"] = b.p.sx["hu"].taken
        b.do("lane_open", lang="hu", tap=None, base=b.base["hu"])
        b.says(1)
        for x in ("en", "hu"):
            b.says(1, lane=x)
        self.assertEqual((b.shown("en"), b.shown("hu"), b.original()), (EN[:2], HU[:2], RO[:2]))

    def test_one_reopened_for_want_of_punctuation_counts_anew(self):
        """What it heard without a mark is heard again: those same words do not open it again."""
        b = Placed()
        b.p.bare_words = 5
        b.do("soniox", msg={"tokens": timed("unu doi trei patru cinci", 1000)}, audio=(3000, 0))
        self.assertEqual(b.of("stream")[-1], ("finalize",))
        b.do("soniox", msg={"tokens": [{"text": "<fin>", "is_final": True}]}, audio=(3000, 0))
        self.assertEqual(b.of("stream")[-1], ("reopen",))
        b.do("open", base=b.p.taken)
        b.do("soniox", msg={"tokens": timed("unu doi trei patru cinci", 1000)}, audio=(3000, 0))
        self.assertEqual((b.of("stream")[-1], b.p.words.text.split()), (("reopen",), "unu doi trei patru cinci".split()))
        b.do("soniox", msg={"tokens": timed("șase șapte opt nouă zece", 3000)}, audio=(5000, 0))
        self.assertEqual(b.of("stream")[-1], ("finalize",))


class AnotherLanguage(unittest.TestCase):
    """Words Soniox does not translate (a pair's third language; one way, the captions' own) come
    marked "none". They used to wait at the front of the next sentence (2026-12-15)."""
    FOREIGN = "Minden szépen és jó renddel történjék."

    def say(self, b, text, at, to=None, lang="ro", pause=False):
        """A sentence: `to`, its translation, or None where Soniox does not translate it."""
        toks = timed(text, at, lang=lang)
        for t in toks:
            t["translation_status"] = "original" if to else "none"
        b.now += 2000
        b.do("soniox", msg={"tokens": toks + (xl(to) if to else []) + ([{"text": "<end>", "is_final": True}] if pause else [])}, audio=(at + 5000, 0))

    def test_they_are_a_row_of_their_own(self):
        for pause in (True, False):                        # closed by the pause, or by the next sentence's first word
            b = Placed(model="none-fast")
            self.say(b, RO[0], 1000, EN[0])
            self.say(b, self.FOREIGN, 4000, lang="hu", pause=pause)
            self.assertEqual(len(b.of("held")), int(pause))
            self.say(b, RO[1], 8000, EN[1])
            self.assertEqual((b.shown(), b.original()), (EN[:2], [RO[0], self.FOREIGN, RO[1]]), pause)
            self.assertEqual(b.of("held"), [(2, "(not a language of this service)")], pause)
            self.assertEqual([j.get("src_lang") for j in b.p.lines], ["ro", "hu", "ro"])

    def test_the_router_is_asked_of_the_sentence_alone(self):
        b = Placed(router=True)
        self.say(b, self.FOREIGN, 1000, lang="hu")
        self.say(b, RO[0], 5000, EN[0])
        (call, what, body), = b.of("ask")
        self.assertEqual((what, body["ro"], body["en"]), ("route", RO[0], EN[0]))

    def test_one_language_and_words_already_in_it(self):
        b = Placed(langs=["en"], model="none-fast")
        self.say(b, "Good evening and welcome everyone to the service.", 1000, lang="en")
        self.say(b, RO[0], 5000, EN[0])
        self.assertEqual((b.shown(), b.original()[1], b.of("held")), (EN[:1], RO[0], [(1, "(already in en)")]))

    def test_a_word_or_two_stay_with_their_sentence(self):
        b = Placed(model="none-fast")
        self.say(b, "Amen.", 1000, lang="hu", pause=True)
        self.say(b, RO[0], 3000, EN[0])
        self.assertEqual((b.shown(), b.original(), b.of("held")), (EN[:1], ["Amen. " + RO[0]], []))

    def test_they_are_not_heard_again(self):
        b = Placed(model="none-fast")
        self.say(b, self.FOREIGN, 1000, lang="hu")
        self.assertEqual(b.p.taken, 2750.0)
        b.socket()
        self.assertEqual(b.base[None], 2750.0)
        b.says(1)
        self.assertEqual((b.shown(), b.original()), (EN[1:2], [self.FOREIGN, RO[1]]))


class HandedOver(unittest.TestCase):
    """A setting that changes who makes a language's captions, in mid-sentence (2026-12-15): what
    the last one took stays its to finish, and the next begins with the first word after."""

    def test_from_soniox_to_a_model(self):
        b = Placed(model="none-fast")
        b.says(0)
        b.says(1, done=False)                              # final, its translation not here yet
        b.do("set", model=TERRA)                           # the page opens another socket for it
        b.socket()
        b.says(1)
        b.final(EN[1])
        self.assertEqual((b.asks(), b.shown(), b.original()), ([("en", RO[1])], EN[:2], RO[:2]))

    def test_from_a_model_to_soniox(self):
        """One sentence is out, the next waits its turn: the first stays the Model's, the second is
        heard again by Soniox, in the row it had."""
        b = Placed()
        b.says(0)
        b.says(1)
        self.assertEqual((len(b.p.pump.calls), b.p.waiting()), (1, 1))
        b.line({"type": "delta", "text": "The Lord "})     # it has begun
        b.do("set", model="none-fast")
        self.assertEqual((b.p.waiting(), b.p.taken), (0, 3700.0))      # just before its first word
        b.socket()
        b.says(1)
        b.final(EN[0])
        self.assertEqual((sorted(b.shown()), b.original(), b.asks()), (sorted(EN[:2]), RO[:2], [("en", RO[0])]))
        self.assertEqual([j["tgt"] for j in b.p.lines], EN[:2])

    def test_one_the_model_has_not_begun_to_answer_is_heard_again(self):
        """Two seconds after it was asked; one asked for just now is the Model's, its answer about to come."""
        for waited, heard_again in ((2000, True), (1900, False)):
            b = Placed()
            b.says(0)
            call = b.call()
            b.wait(waited)
            b.do("set", model="none-fast")
            self.assertEqual((call,) in b.of("drop"), heard_again)
            b.socket()
            b.says(0)
            b.final(EN[0], call=call)                      # it answers all the same
            self.assertEqual((b.shown(), b.original()), (EN[:1], RO[:1]), waited)

    def test_a_slow_answer_outlives_a_second_change(self):
        """Asked for just before the Router went on, it stayed the Model's, so nobody heard its words again. Then a
        language was added, and the answer, by now a slow one, was given up: a line missing in Hungarian (2026-12-26)."""
        b = Placed(langs=["ro", "en", "hu"])
        b.says(0)
        hu = next(a[0] for a in b.of("ask") if a[2]["target_lang"] == "hu")
        b.wait(1000)
        b.do("set", router=True)
        b.wait(2500)
        b.do("set", langs=["ro", "en", "hu", "de"])
        self.assertNotIn((hu,), b.of("drop"))
        b.final(HU[0], call=hu)
        self.assertEqual(b.shown("hu"), HU[:1])

    def test_three_languages_from_a_model_to_soniox_and_back(self):
        b = Placed(langs=["ro", "en", "hu"])
        b.says(0)
        en, hu = (a[0] for a in b.of("ask"))
        b.final(EN[0], call=en)
        b.line({"type": "delta", "text": "Az Úr "}, call=hu)
        b.do("set", model="none-fast")                     # the same socket: a stream for each language
        self.assertEqual({x: lane.taken for x, lane in b.p.sx.items()}, {"ro": 2150.0, "en": 2150.0, "hu": 2150.0})
        for x in b.p.sx:
            b.base[x] = b.p.sx[x].taken
            b.do("lane_open", lang=x, tap=None, base=b.base[x])
        b.final(HU[0], call=hu)                            # what it had begun is its own to finish
        b.says(1)
        b.says(1, lane="en")                               # English has the second; Hungarian not yet
        b.do("set", model=TERRA)
        self.assertEqual(b.asks()[2:], [("hu", RO[1])])    # only what its stream had not shown
        b.final(HU[1])
        b.says(2)
        self.assertEqual(b.asks()[3:], [("en", RO[2]), ("hu", RO[2])])
        self.assertEqual((b.shown("en"), b.shown("hu"), b.original()), (EN[:2], HU[:2], RO))

    def test_a_mark_standing_alone_is_no_word_to_be_made_up_for(self):
        """Soniox writes a dash as a word of its own, and a "?" that came late; only a word of letters has
        a place. A sentence said 98 s before was captioned again as a Model was picked (2026-12-15)."""
        for text in ("Domnul este – păstorul meu.", "? Domnul este păstorul meu."):
            b = Placed(langs=["ro", "en", "hu"], model="none-fast")
            b.SAID = ((text, *Placed.SAID[0][1:]), *Placed.SAID[1:])
            for x in (None, "en", "hu"):
                b.says(0, lane=x)
            b.says(1)
            b.says(1, lane="en")
            b.do("set", model=TERRA)
            self.assertEqual(b.asks(), [("hu", RO[1])], text)

    def test_two_languages_become_three_and_two_again(self):
        """What waits for the one translator goes to its language's own, and back."""
        b = Placed()
        b.says(0)
        b.says(1)
        b.do("set", langs=["ro", "en", "hu"])
        self.assertEqual((b.p.pump.pending, [u.text for u in b.p.lane("en").pump.pending]), ([], [RO[1]]))
        b.final(EN[0])
        self.assertEqual(b.asks()[-1], ("en", RO[1]))
        b.says(2)
        b.do("set", langs=["ro", "en"])
        self.assertEqual([u.text for u in b.p.pump.pending], [RO[2]])
        b.final(EN[1], call=[a[0] for a in b.of("ask") if a[2]["text"] == RO[1]][0])
        self.assertEqual(b.asks()[-1], ("en", RO[2]))
        b.final(EN[2])
        self.assertEqual(b.shown("en"), EN)

    def test_one_language_at_a_time_holds_its_gate(self):
        """Two calls out for a language after a hand-over: the next waits for both."""
        b = Placed()
        b.says(0)
        b.do("set", langs=["ro", "en", "hu"])
        self.assertTrue(b.p.lane("en").pump.translating)
        b.says(1)
        self.assertEqual([x for x in b.asks() if x[0] == "en"], [("en", RO[0])])
        b.final(EN[0], call=b.of("ask")[0][0])
        self.assertEqual([x for x in b.asks() if x[0] == "en"], [("en", RO[0]), ("en", RO[1])])

    def test_a_language_unticked_is_heard_of_no_more(self):
        for model, router in ((TERRA, False), (TERRA, True), ("none-fast", False)):
            b = Placed(langs=["ro", "en", "hu"], model=model, router=router)
            for x in (None, *b.p.sx):
                b.says(0, lane=x)
            b.says(1)
            b.do("set", langs=["ro", "en"])
            n = len(b.shown("hu"))
            for call, what, _ in b.of("ask"):
                b.answer({"route": False}, call) if what == "route" else b.final(HU[0], call=call)
            self.assertEqual((len(b.shown("hu")), b.p.lane("hu").pump.pending), (n, []), (model, router))
            self.assertEqual([x for x in b.of("draft") if "hu" in x[2:]], [])

    def test_a_request_sent_again_goes_where_its_language_is_now(self):
        """Out as a language before its own was unticked, and not answered: the caption of the second
        request went to the band after the last, which no projector shows."""
        b = Placed(langs=["en", "ro", "es", "hu"], model=TERRA)
        b.says(0)
        call = next(a[0] for a in b.of("ask") if a[2]["target_lang"] == "hu")
        b.do("set", langs=["en", "ro", "hu"])
        b.wait(4000)
        b.timer(f"stall {call}")
        b.wait(250)
        b.timer(f"retry {call}")
        self.assertEqual(b.of("ask")[-1][2]["target_lang"], "hu")
        b.final(HU[0])
        self.assertEqual([(c[3], c[7]) for c in b.of("caption") if c[0] == "final"], [("hu", 1)])

    def test_a_line_begun_ends_where_it_began_or_where_its_language_is_now(self):
        """Romanian is spoken; German, Hungarian and English have a band each, and half their lines up."""
        for gone, want in (("hu", {"en": 0, "de": 1}),       # German's is the first band now: it ends in the second
                           ("de", {"en": 0, "hu": 1})):      # Hungarian's was the third, and there are two
            b = Placed(langs=["hu", "en", "de", "ro"], model=TERRA)
            b.says(0)
            out = {a[2]["target_lang"]: a[0] for a in b.of("ask")}
            for lang, call in out.items():
                b.line({"type": "delta", "text": f"{lang} one "}, call=call)
            self.assertEqual({c[3]: c[7] for c in b.of("caption") if c[0] == "partial"}, {"en": 0, "de": 1, "hu": 2})
            b.do("set", langs=[x for x in ("hu", "en", "de", "ro") if x != gone])
            for lang in want:
                b.final(f"{lang} one two.", call=out[lang])
            self.assertEqual({c[3]: c[7] for c in b.of("caption") if c[0] == "final"}, want, gone)

    def test_one_ticked_begins_with_the_sentence_being_said(self):
        b = Placed(model="none-fast")
        b.says(0)
        b.says(1, words=3, done=False)
        b.do("set", langs=["ro", "en", "hu"])              # another socket, and a stream for each
        self.assertEqual({x: lane.taken for x, lane in b.p.sx.items()}, {"ro": 3700.0, "en": 3700.0, "hu": 3700.0})
        b.socket()
        for x in (None, "en", "hu"):
            b.says(1, lane=x)
        self.assertEqual((b.shown("en"), b.shown("hu"), b.original()), (EN[:2], HU[1:2], RO[:2]))

    def test_one_put_back_at_once_has_no_sentence_twice(self):
        """Its own stream was ahead of the rows: put back, it went on from the rows."""
        b = Placed(langs=["ro", "en", "hu"], model="none-fast")
        b.says(0, lane="hu")
        for langs in (["ro", "en"], ["ro", "en", "hu"]):
            b.do("set", langs=langs)
            b.socket()
        for k in (0, 1):
            for x in (None, "en", "hu"):
                b.says(k, lane=x)
        self.assertEqual((b.shown("hu"), b.shown("en"), b.original()), (HU[:2], EN[:2], RO[:2]))

    def test_the_router_switched_off_lets_what_is_in_line_go(self):
        b = Placed(router=True)
        b.says(0)
        self.assertEqual(b.shown(), [])                    # it is being asked about
        b.do("set", router=False, model="none-fast")
        self.assertEqual(b.shown(), EN[:1])
        b.answer({"route": True}, b.of("ask")[0][0])       # too late to matter
        self.assertEqual((b.shown(), b.asks()), (EN[:1], []))

    def test_what_waits_keeps_the_model_it_was_cut_for(self):
        """"none, fast" picked while a sentence waits after Stop: its translation is still the Model's."""
        b = Placed()
        b.says(0)
        b.says(1)
        b.do("stop")
        b.do("set", model="none-fast")
        b.final(EN[0])
        asks = [a[2] for a in b.of("ask")]
        self.assertEqual([(a["text"], a["model"]) for a in asks], [(RO[0], "gpt-6-sol-fast"), (RO[1], "gpt-6-sol-fast")])

    def test_a_start_is_not_held_up_by_the_last_sessions_call(self):
        b = Placed()
        b.says(0)
        old = b.call()
        b.do("stop")
        b.do("start")
        self.assertEqual((b.p.taken, b.p.pump.translating), (0.0, False))
        b.opens(0.0)
        b.says(1)
        self.assertEqual(b.asks(), [("en", RO[0]), ("en", RO[1])])
        b.do("answer", call=old, data={"error": "HTTP 500"})      # nor sent again into this one
        self.assertEqual(len(b.asks()), 2)

    def test_a_mute_is_not_time_spent_waiting(self):
        """The header's latency: a sentence broken off by a mute, and 10 s later the next."""
        b = Placed()
        b.says(0, words=2)
        b.do("mic", mode="singing")
        b.wait(10_000)
        b.do("mic", mode="speaking")
        b.opens()
        b.says(1)
        self.assertEqual([ms for key, ms in b.of("lat") if key == "accum"], [0])

    def test_muted_in_between_nothing_held_is_made_up_for(self):
        """Muted for a song: what was sung is no one's, whatever is switched meanwhile."""
        b = Placed(langs=["ro", "en", "hu"])
        b.says(0)
        b.do("mic", mode="singing")
        b.do("set", model="none-fast")
        b.do("set", model=TERRA)
        b.do("mic", mode="speaking")
        self.assertEqual((b.p.waiting(), [x for x in b.asks() if x[1] != RO[0]]), (0, []))


class FilledAnew(unittest.TestCase):
    """A row whose words are heard again by the next stream: they may be others, and split otherwise.
    What the first hearing left on it is not theirs (2026-12-15)."""

    def test_an_ears_reading_is_of_the_words_in_the_row(self):
        b = Placed(ear_labels={"elevenlabs": "ElevenLabs"})
        b.says(0)
        b.says(1)                                          # waits behind the first
        b.do("ear", seq=2, name="elevenlabs", text="Nu voi duce")
        self.assertEqual(b.p.lines[1]["ears"], {"ElevenLabs": "Nu voi duce"})
        b.do("set", model="none-fast")
        self.assertNotIn("ears", b.p.lines[1])
        self.assertEqual(b.p.lines[1]["src"], RO[1])       # on the page until the next stream has it
        b.socket()
        b.says(0)
        b.says(1)
        b.do("ear", seq=2, name="elevenlabs", text="Nu voi duce lipsă de nimic")
        self.assertEqual((b.p.lines[1]["src"], b.p.lines[1]["ears"]), (RO[1], {"ElevenLabs": "Nu voi duce lipsă de nimic"}))

    def test_two_heard_again_as_one_are_in_one_row(self):
        """The second's row kept its first hearing's words, and the Original said them twice."""
        b = Placed()
        b.says(0)                                          # its request is out, nothing of it is here
        b.says(1)
        b.do("soniox", msg={"tokens": [dict(t, is_final=False) for t in timed("El îmi dă", 7000)]}, audio=(9000, 0))
        self.assertEqual((b.original(), b.of("live")[-1]), (RO[:2], (3, "", " El îmi dă")))
        b.wait(1000)                                       # two seconds after it was asked for
        b.do("set", model="none-fast")
        self.assertEqual((b.original(), b.of("live")[-1]), (RO[:2], (3, "", "")))      # what was being heard is, again, the first row's to show
        b.socket()
        b.do("soniox", msg={"tokens": timed(RO[0], 1000) + timed(RO[1], 4000) + xl(" ".join(EN[:2]))}, audio=(6000, 0))
        self.assertEqual((b.original(), b.of("live")[-1]), ([" ".join(RO[:2])], (2, "", "")))
        b.says(2)
        self.assertEqual([(j["n"], j.get("src"), j.get("tgt")) for j in b.p.lines], [(1, " ".join(RO[:2]), " ".join(EN[:2])), (2, RO[2], EN[2]), (3, None, None)])

    def test_muted_in_mid_sentence_the_next_words_take_its_row(self):
        """They are the same ones, or it was never captioned: the page showed it for good, and the record had none of it."""
        b = Placed()
        b.says(0, words=3)
        b.do("mic", mode="singing")
        b.do("mic", mode="speaking")
        b.opens()
        b.says(0)
        self.assertEqual([(j["n"], j["src"]) for j in b.p.lines], [(1, RO[0])])

    def test_nor_why_it_was_held(self):
        b = Placed(pace=2)
        b.says(0)                                          # its request is out
        b.hear([dict(t, language="de") for t in timed("Der Herr ist mein Hirte, mir wird nichts mangeln.", 4000)])
        self.assertEqual(b.of("held"), [(2, "(not a language of this service)")])
        b.wait(2000)
        b.do("set", model="none-fast")
        self.assertEqual(b.of("held")[1:], [(1, ""), (2, "")])


class KeptInItsRow(unittest.TestCase):
    """A row keeps every caption made of it, each under its language, whoever made it. Until
    2026-12-15 the one made after a hand-over took the place of the one before it: the wall had
    shown both, the page's transcript after a reload and the record had one."""

    def half(self, **cfg):
        """Three languages, each with a stream of its own; half a sentence said and captioned."""
        b = Placed(langs=["ro", "en", "hu"], model="none-fast", pace=2, **cfg)
        b.do("soniox", msg={"tokens": timed("Nu voi duce,", 1000)}, audio=(3000, 0))
        for x, half in (("en", "I shall not"), ("hu", "Nem fogok")):
            b.do("lane_soniox", lang=x, msg={"tokens": timed("Nu voi duce,", 1000) + xl(half, lang=x)}, audio=(3000, 0))
        self.assertEqual([j.get("tgt") for j in b.p.lines], ["I shall not"])
        return b

    def rest(self, b, text="lipsă de nimic."):
        b.do("soniox", msg={"tokens": timed(" " + text, 2000)}, audio=(5000, 0))

    def test_the_rest_of_a_sentence_follows_its_first_half(self):
        b = self.half()
        b.do("set", model=TERRA)
        self.rest(b)
        self.assertEqual(b.asks(), [("en", "lipsă de nimic."), ("hu", "lipsă de nimic.")])
        for (call, what, body), text in zip(b.of("ask"), ("want.", "szűkölködni.")):
            b.final(text, call=call)
        (j,) = b.p.lines
        self.assertEqual((j["src"], j["tgt"], j["lang"], j["more"]["hu"]["tgt"]),
                         ("Nu voi duce, lipsă de nimic.", "I shall not want.", "en", "Nem fogok szűkölködni."))
        self.assertEqual((b.shown("en"), b.shown("hu")), (["I shall not", "want."], ["Nem fogok", "szűkölködni."]))
        self.assertEqual(b.p.editable, {})                # a click would put both halves in the second's place

    def test_a_caption_sits_beside_its_own_words(self):
        """By where they are in the page's audio. By when they were said one went beside the next
        sentence, wherever a stream heard kept audio again: all of it seems said just now; and one
        that came before the main stream's words went beside the last (2026-12-15)."""
        b = Placed(langs=["ro", "en", "hu"], model="none-fast")
        b.says(0)
        b.says(1)
        b.now += 5000
        b.do("lane_soniox", lang="hu", msg={"tokens": timed(RO[0], 1000) + xl(HU[0], lang="hu")}, audio=(2200, 0))
        b.says(2, lane="en")                               # the main stream has not heard it yet
        b.says(2)
        b.says(1, lane="hu")
        self.assertEqual([(j["src"], j.get("tgt"), (j.get("more") or {}).get("hu", {}).get("tgt")) for j in b.p.lines],
                         [(RO[0], None, HU[0]), (RO[1], None, HU[1]), (RO[2], EN[2], None)])

    def test_a_row_is_cut_no_shorter_than_its_captions(self):
        """They came before the main stream's words: cut at the sentence's end, the row had the next one's half too."""
        b = Placed(langs=["ro", "en", "hu"], model="none-fast")
        for text, at, to in ((RO[0], 1000, EN[0]), ("Nu voi duce,", 4000, "I shall not")):
            b.do("lane_soniox", lang="en", msg={"tokens": timed(text, at) + xl(to)}, audio=(6000, 0))
        b.do("soniox", msg={"tokens": timed(RO[0], 1000) + timed("Nu voi duce, lipsă", 4000)}, audio=(6000, 0))
        self.assertEqual([(j["src"], j["tgt"]) for j in b.p.lines if j.get("src")], [(RO[0] + " Nu voi duce,", EN[0] + " I shall not")])
        self.assertEqual(b.p.words.text, " lipsă")

    def test_nor_before_its_captions_words_are_heard(self):
        """The main stream was behind a language's own: cut at the first sentence's end, the row had the
        captions of two, and the second's words stood alone in the next."""
        b = Placed(langs=["ro", "en", "hu"], model="none-fast")
        b.do("lane_soniox", lang="en", msg={"tokens": timed(RO[0], 1000) + timed(RO[1], 2200) + xl(" ".join(EN[:2]))}, audio=(4500, 0))
        b.do("soniox", msg={"tokens": timed(RO[0], 1000)}, audio=(4500, 0))
        self.assertEqual(b.original(), [])
        b.do("soniox", msg={"tokens": timed(RO[1], 2200)}, audio=(4500, 0))
        self.assertEqual([(j["src"], j["tgt"]) for j in b.p.lines if j.get("src")], [(" ".join(RO[:2]), " ".join(EN[:2]))])

    def test_but_not_for_those_far_behind(self):
        """Each caption that came put the row's end off again: 18 s in a trial, and a language ticked then
        began as far back."""
        b = Placed(langs=["ro", "en", "hu"], model="none-fast")
        b.do("lane_soniox", lang="en", msg={"tokens": timed(RO[0], 1000) + timed(RO[1], 4000) + xl(" ".join(EN[:2]))}, audio=(6000, 0))
        b.do("lane_soniox", lang="en", msg={"tokens": timed(RO[2], 7000) + xl(EN[2])}, audio=(9000, 0))
        b.do("soniox", msg={"tokens": timed(RO[0], 1000)}, audio=(9000, 0))
        self.assertEqual((b.original(), b.p.taken), (RO[:1], 2150.0))

    def test_one_being_checked_as_the_transcript_is_cleared_has_its_original(self):
        for what, d in (("clear", {}), ("mic", {"mode": "singing"})):
            b = Placed(langs=["ro", "en", "hu"], router=True)
            b.do("soniox", msg={"tokens": timed("Nu voi duce,", 1000)}, audio=(3000, 0))
            b.do("lane_soniox", lang="en", msg={"tokens": timed("Nu voi duce,", 1000) + xl("I shall not")}, audio=(3000, 0))
            b.do(what, **d)
            b.answer({"route": False})
            self.assertEqual([(j.get("src"), j.get("tgt")) for j in b.p.lines], [("Nu voi duce,", "I shall not")], what)

    def test_one_that_waited_as_the_transcript_was_cleared(self):
        """Its translation came as a row of its own, with no Original."""
        for langs, clears in ((["ro", "en"], 1), (["ro", "en", "hu"], 1), (["ro", "en"], 2)):
            b = Placed(langs=langs)
            b.says(0)
            b.says(1)                                      # waits behind the first
            for _ in range(clears):                        # once more, in another window too
                b.do("clear")
            b.final(EN[0], call=b.of("ask")[0][0])
            self.assertEqual(b.asks()[-1], ("en", RO[1]))
            b.final(EN[1])
            self.assertEqual([(j["src"], j["tgt"]) for j in b.p.lines], list(zip(RO, EN))[:2], langs)
            self.assertEqual(b.of("row")[-1][1], False)    # on the wall, and not in the transcript that was cleared

    def test_after_a_clear_too_in_the_record(self):
        b = Placed(langs=["ro", "en", "hu"], model="none-fast")
        b.says(0)
        b.do("clear")
        b.says(0, lane="en")
        b.says(1)
        b.says(1, lane="en")
        self.assertEqual([(j["src"], j.get("tgt")) for j in b.p.lines], list(zip(RO, EN))[:2])
        self.assertEqual([here for j, here in b.of("row") if j["n"] == 1][-1], False)     # cleared: not on the page

    def test_muted_or_cleared_in_mid_sentence_a_caption_has_its_original(self):
        """With the language's own streams captions come before the row is cut: muted there, the
        record had two captions and not of what (2026-12-15)."""
        for what, d, held in (("mic", {"mode": "singing"}, 1), ("clear", {}, 0)):
            b = self.half()
            b.do("soniox", msg={"tokens": timed(" lipsă", 2000)}, audio=(3500, 0))
            b.do(what, **d)
            (j,) = b.p.lines
            self.assertEqual((j.get("src"), j["tgt"], j["more"]["hu"]["tgt"]), ("Nu voi duce, lipsă", "I shall not", "Nem fogok"), what)
            self.assertEqual((b.asks(), len(b.of("held"))), ([], held), what)
            self.assertEqual(b.of("row")[-1], (j, what != "clear"), what)      # cleared, the page has emptied its transcript

    def test_one_in_another_language_keeps_its_own_place(self):
        """The first band's caption is the row's own; here that is the English of before."""
        b = self.half()
        b.do("set", langs=["ro", "hu"], model=TERRA)
        b.socket()
        b.do("soniox", msg={"tokens": timed("Nu voi duce, lipsă de nimic.", 1000)}, audio=(5000, 0))
        b.final("szűkölködni.")
        j = b.p.lines[0]
        self.assertEqual((j["tgt"], j["lang"], j["more"]["hu"]["tgt"]), ("I shall not", "en", "Nem fogok szűkölködni."))

    def test_and_so_does_an_edit(self):
        b = Placed(langs=["ro", "en", "hu"])
        b.says(0)
        for (call, what, body), text in zip(b.of("ask"), (EN[0], HU[0])):
            b.final(text, call=call)
        b.do("edit", cap="s2", text="Az Úr a pásztorom.")
        j = b.p.lines[0]
        self.assertEqual((j["tgt"], j.get("edits"), j["more"]["hu"]["tgt"], len(j["more"]["hu"]["edits"])), (EN[0], None, "Az Úr a pásztorom.", 1))

    def test_one_still_being_checked_as_a_third_is_ticked_goes_in_its_own_band(self):
        """It went up with no band, and every screen puts that in the first: another language's now."""
        b = Placed(router=True)
        b.says(0)
        b.do("set", langs=["hu", "ro", "en"])             # Romanian is spoken: Hungarian in the first band, English in the second
        (c,) = [c for c in b.of("caption") if c[0] == "final"]
        self.assertEqual((c[2], c[3], c[-2:], b.of("say")), (EN[0], "en", (1, "Soniox"), []))
        self.assertEqual((b.p.lines[0].get("tgt"), b.p.lines[0]["more"]["en"]["tgt"]), (None, EN[0]))

    def test_a_row_of_the_last_start_is_not_filled_anew(self):
        """A Start's audio begins at 0 again. A sentence heard again went into a row of the Start
        before, whose place was a later one: what that row said was gone (2026-12-15)."""
        b = Placed(pace=2)
        b.do("soniox", msg={"tokens": timed("Der Herr ist mein Hirte, mir wird nichts mangeln.", 9000, lang="de")}, audio=(13000, 0))
        self.assertEqual((len(b.p.lines), b.asks()), (1, []))  # held: nothing is made of it
        b.do("stop")
        b.do("start")
        b.opens(0.0)
        b.says(0)
        b.wait(2000)
        b.do("set", model="none-fast")                    # its call has not begun to answer: heard again
        b.socket()
        b.says(0)
        self.assertEqual((b.original(), b.shown()), (["Der Herr ist mein Hirte, mir wird nichts mangeln.", RO[0]], EN[:1]))


    def test_a_row_of_words_never_translated_is_not_filled_anew(self):
        """Its place was where its words ended: the sentence after it, heard again, took its row."""
        german = "Der Herr ist mein Hirte, mir wird nichts mangeln."
        b = Placed(model="none-fast")
        b.do("soniox", msg={"tokens": [{**t, "translation_status": "none"} for t in timed(german, 100, lang="de")] + [{"text": "<end>", "is_final": True}]},
             audio=(3500, 0))
        b.do("set", model=TERRA)
        b.socket()
        b.says(1)
        b.wait(2000)
        b.do("set", model="none-fast")                    # its call has not begun to answer: heard again
        b.socket()
        b.says(1)
        self.assertEqual((b.original(), b.shown()), ([german, RO[1]], EN[1:2]))


class WhereTheNextBegins(unittest.TestCase):
    """Soniox works through 2.6 s of replayed audio at once, and through more hardly faster than it was
    said. So a stream begins just before the first word not captioned, one a setting needs is opened in
    the gap after a sentence, and one that has fallen behind is opened anew there (2026-12-15)."""

    def hear(self, b, tokens, heard, sent):
        """One message: the stream has worked through `heard` ms of the `sent` ms it was sent."""
        return b.do("soniox", msg={"tokens": tokens, "total_audio_proc_ms": heard}, audio=(sent, 0))

    def again(self, b, kind="stream"):
        """The streams it had opened anew."""
        return [e for e in b.of(kind) if e[-1] == "reopen"]

    def test_just_before_the_first_word_not_captioned(self):
        b = Placed(model="none-fast")
        self.hear(b, timed(RO[0], 1000) + xl(EN[0]), 2500, 3000)
        self.assertEqual((b.p.taken, b.p.begins()), (2150.0, 2150.0))
        self.hear(b, [], 5000, 5500)                       # a pause: it is not heard again but for its last two seconds
        self.assertEqual(b.p.begins(), 3000)
        self.hear(b, [dict(t, is_final=False) for t in timed("Nu voi", 6000)], 6600, 7000)
        self.assertEqual(b.p.begins(), 5700)
        self.hear(b, timed(RO[1], 6000), 8000, 8500)       # final, its translation not here
        b.do("lost")
        self.assertEqual((b.p.taken, b.p.words.text), (5700, ""))

    def test_and_so_does_a_languages_own(self):
        b = Placed(langs=["ro", "en", "hu"], model="none-fast")
        en = b.p.sx["en"]

        def hear(tokens, heard):
            b.do("lane_soniox", lang="en", msg={"tokens": tokens, "total_audio_proc_ms": heard}, audio=(heard + 500, 0))
        hear(timed(RO[0], 1000) + xl(EN[0]), 2500)
        self.assertEqual(en.begins(), 2150.0)
        hear([], 5000)
        self.assertEqual(en.begins(), 3000)
        hear([dict(t, is_final=False, translation_status="original") for t in timed("Nu voi", 6000)], 6600)
        self.assertEqual(en.begins(), 5700)
        ro = b.p.sx["ro"]                                  # it makes nothing of what is said in Romanian: it stands after it, final or not
        for final in (True, False):                        # (two seconds back, as in a pause, another's words were captioned again)
            b.do("lane_soniox", lang="ro", msg={"tokens": [dict(t, is_final=final, translation_status="none") for t in timed("Nu voi duce", 6000 + 1000 * (not final))],
                                                "total_audio_proc_ms": 8200}, audio=(8500, 0))
            self.assertEqual(ro.begins(), 7200 if final else 7850)

    def test_one_slower_than_the_rows_does_not_hold_the_others_back(self):
        """English was spoken, and its own stream had not told the last word yet: the next, of a pair now,
        began before that word, and it was captioned once more."""
        b = Placed(langs=["ro", "en", "hu"], model="none-fast")
        ro = b.p.sx["ro"]
        b.do("lane_soniox", lang="ro", msg={"tokens": [dict(t, translation_status="none") for t in timed("Domnul este păstorul", 1000)], "total_audio_proc_ms": 1900}, audio=(2600, 0))
        b.do("lane_soniox", lang="en", msg={"tokens": timed(RO[0], 1000) + xl(EN[0]), "total_audio_proc_ms": 2600}, audio=(2600, 0))
        self.assertEqual(ro.begins(), 1850)
        b.says(0)
        self.assertEqual((b.original(), b.p.taken, ro.begins()), (RO[:1], 2150.0, 2150.0))     # the row says so
        b.do("lost", every=True)
        b.do("set", langs=["ro", "en"])
        self.assertEqual((b.p.taken, b.p.got), (2150.0, {"ro": 2150.0, "en": 2150.0}))

    def test_a_setting_may_open_streams_in_the_gap_after_a_sentence(self):
        b = Placed(model="none-fast")
        three = b.p.cfg.but(langs=["ro", "en", "hu"])
        self.assertTrue(b.p.due(2000, three))              # nothing was said yet
        self.hear(b, timed(RO[1], 4000), 5800, 6000)       # final, its translation not here: from 3700
        self.assertEqual([b.p.due(x, three) for x in (6200, 6300)], [True, False])
        self.hear(b, xl(EN[1]), 6500, 6600)
        self.assertFalse(b.p.due(6600, three))             # its last word ended at 5750: is another being said?
        self.hear(b, [], 7200, 7300)
        self.assertTrue(b.p.due(7300, three))              # no
        self.hear(b, [dict(t, is_final=False) for t in timed("El îmi dă odihnă deplină, și", 7500)], 10_000, 10_100)
        self.assertFalse(b.p.due(10_100, three))           # in mid-sentence

    def test_a_little_after_the_last_word_where_there_is_room(self):
        """Begun where Soniox has the last word end, the next stream heard it out and made a word of that:
        "… to the very end." "End." (2026-12-16)."""
        for first, heard, told, want, why in (
                (None, 2000, 0, 1000, "it may be in the next word already"), (None, 2150, 0, 1150, "by then it would have said so"),
                (None, 2900, 0, 1600, "a pause"), (None, 2900, 1400, 1000, "a word was told, and left out of the newest message"),
                (None, 5000, 0, 3000, "a long one"), (1060, 1900, 1200, 1000, "the next follows at once"),
                (1240, 1900, 1400, 1120, "soon"), (1800, 2500, 2000, 1600, "a while later"), (2000, 2700, 2200, 1700, "long after")):
            self.assertEqual(stream.begins(1000, first, heard, told=told), want, why)
        self.assertEqual(stream.begins(1000, None, 4000, finalized=True), 4000)

    def test_a_setting_waits_until_it_is_known_whether_a_word_follows(self):
        """Two seconds at most: no more audio may be coming."""
        for first, heard, told, since, want in ((None, 1500, 1000, 100, True), (None, 2400, 1000, 900, False), (None, 1500, 1000, 2000, False),
                                                (1500, 1600, 1700, 100, False), (None, 1500, 1400, 100, False), (None, 1500, 0, 100, False)):
            self.assertEqual(stream.unsure(1000, first, heard, told, since), want, (first, heard, told, since))

    def test_a_word_left_out_of_the_newest_message_is_not_passed_over(self):
        """The message that makes a segment final may have none of the words told after it."""
        b = Placed(langs=["ro", "en", "hu"], model="none-fast")
        tentative = [dict(t, is_final=False, translation_status="original") for t in timed(RO[0] + " Nu", 1000)]
        for msg in ({"tokens": tentative, "total_audio_proc_ms": 3400}, {"tokens": timed(RO[0], 1000) + xl(EN[0]), "total_audio_proc_ms": 3500}):
            b.do("lane_soniox", lang="en", msg=msg, audio=(3700, 0))
        self.assertEqual((b.shown("en"), b.p.sx["en"].begins()), (EN[:1], 2150.0))     # "Nu" began at 2200

    def test_where_soniox_takes_over_from_a_model_in_a_pause(self):
        """Each language's first stream began at the last word before it, and heard the whole pause again:
        eight seconds behind from the start."""
        b = Placed(langs=["ro", "en", "hu"], model=TERRA)
        self.hear(b, timed(RO[0], 1000) + [{"text": "<end>", "is_final": True}], 3000, 3200)
        for a in b.of("ask"):
            b.final({"en": EN, "hu": HU}[a[2]["target_lang"]][0], call=a[0])
        self.hear(b, [], 10_000, 10_200)
        self.assertTrue(b.p.due(10_200, b.p.cfg.but(model="none-fast")))
        b.do("set", model="none-fast")                     # the main stream, which makes the rows, goes on
        self.assertEqual({x: lane.taken for x, lane in b.p.sx.items()}, {"ro": 8000, "en": 8000, "hu": 8000})

    def test_not_while_a_models_caption_is_on_its_way_where_soniox_goes_on(self):
        b = Placed()
        b.says(0)
        self.hear(b, [], 3600, 3700)
        soniox, other = b.p.cfg.but(model="none-fast"), b.p.cfg.but(langs=["ro", "en", "hu"])
        self.assertEqual((b.p.due(3700, soniox), b.p.due(3700, other)), (False, True))
        b.final(EN[0])
        self.assertTrue(b.p.due(3700, soniox))

    def test_at_once_where_someone_speaks_a_language_it_ticks(self):
        b = Placed(model="none-fast", langs=["ro", "en"])
        three = b.p.cfg.but(langs=["ro", "en", "hu"])
        self.hear(b, timed("Az Úr az én pásztorom, és nem", 1000, lang="hu"), 6000, 6200)
        self.assertEqual((b.p.due(6200, three), b.p.due(6200, b.p.cfg.but(langs=["ro", "en", "de"]))), (True, False))

    def test_one_that_has_fallen_behind_is_opened_anew_after_a_sentence(self):
        b = Placed(model="none-fast")
        self.hear(b, timed("Domnul este", 1000), 1600, 6000)
        self.assertEqual(self.again(b), [])                # in mid-sentence, and nothing of it captioned
        self.hear(b, timed("păstorul meu.", 1600) + xl(EN[0]), 2300, 6500)
        self.assertEqual(self.again(b), [])                # nor while the next word may have begun
        self.hear(b, [], 3600, 7900)
        self.assertEqual((self.again(b), b.p.taken, b.p.stream), ([("reopen",)], 2600.0, False))
        self.assertEqual(b.said("catching up"), ["Soniox re-opened — catching up"])

    def test_three_times_at_most_until_it_has_caught_up(self):
        b = Placed(model="none-fast")

        def sentence(k, behind):
            at = 3000 * k
            b.opens()
            self.hear(b, [], 0, 100)                       # a stream's first answer, however far behind it begins
            base = b.base[None]
            toks = [dict(t, start_ms=t["start_ms"] - base, end_ms=t["end_ms"] - base) for t in timed(RO[0], at + 1000)]
            for said, heard in ((toks + xl(EN[0]), at + 2300 - base), ([], at + 3600 - base)):
                self.hear(b, said, heard, heard + behind)
        for k in range(5):
            sentence(k, 4000)
        self.assertEqual(len(self.again(b)), 3)
        sentence(5, 500)                                   # it has caught up: counted anew
        for k in range(6, 11):
            sentence(k, 4000)
        self.assertEqual(len(self.again(b)), 6)
        self.assertEqual(len(b.original()), 11)            # each once

    def test_and_a_languages_own(self):
        b = Placed(langs=["ro", "en", "hu"], model="none-fast")
        for said, heard in ((timed(RO[0], 1000) + xl(EN[0]), 2300), ([], 3600)):
            b.do("lane_soniox", lang="en", msg={"tokens": said, "total_audio_proc_ms": heard}, audio=(heard + 4200, 0))
        self.assertEqual((self.again(b, "lane_stream"), self.again(b), b.p.sx["en"].taken), ([("en", "reopen")], [], 2600.0))
        for k in range(1, 6):
            b.opens()
            at, base = 3000 * k, b.base["en"]
            toks = [dict(t, start_ms=t["start_ms"] - base, end_ms=t["end_ms"] - base) for t in timed(RO[0], at + 1000)]
            for said, heard, sent in (([], 0, 100), (toks + xl(EN[0]), at + 2300 - base, at + 6300 - base), ([], at + 3600 - base, at + 7600 - base)):
                b.do("lane_soniox", lang="en", msg={"tokens": said, "total_audio_proc_ms": heard}, audio=(sent, 0))
        self.assertEqual(len(self.again(b, "lane_stream")), 3)

    def test_a_message_without_its_count_says_nothing_of_it(self):
        b = Placed(model="none-fast")
        b.do("soniox", msg={"tokens": timed(RO[0], 1000) + xl(EN[0])}, audio=(9000, 0))
        self.assertEqual(self.again(b), [])

    def test_a_start_forgets_where_the_last_stream_began(self):
        """Languages changed right after Start, its stream not open yet: the next began where the
        session before had ended, and what was said until then was heard by none."""
        b = Placed(model="none-fast")
        b.says(0)
        b.says(1)
        b.socket()
        self.assertGreater(b.p.base, 5000)
        b.do("stop")
        b.do("start")
        b.do("set", langs=["ro", "en", "hu"])
        self.assertEqual((b.p.base, b.p.taken, [x.taken for x in b.p.sx.values()]), (0.0, 0.0, [0.0] * 3))


class OneSpeakerAUnit(unittest.TestCase):
    """A unit holds one speaker's: a preacher's last short sentence went with his interpreter's
    first, and one of the two languages' readers got neither (2026-12-15)."""
    AMEN, NAME = "Amin. Ocupați locurile, vă rog.", "My name is Samuel, and I like to sing."

    def test_another_begins_one_of_his_own(self):
        b = Placed(langs=["ro", "en", "hu"], pace=3)
        b.wait(5000)
        b.hear(src(self.AMEN) + src(" " + self.NAME, "en"))
        self.assertEqual([(j["src"], j["src_lang"]) for j in b.p.lines], [(self.AMEN, "ro"), (self.NAME, "en")])
        self.assertEqual([(a[2]["target_lang"], a[2]["text"]) for a in b.of("ask")], [("en", self.AMEN), ("hu", self.AMEN), ("ro", self.NAME)])
        self.assertEqual(b.p.direction.src, "en")          # and the next are his

    def test_a_phrase_quoted_is_no_speaker(self):
        said = [src("Ați auzit poate chiar expresia"), src(" to get a second opinion", "en"), src(" când mergi la un doctor.")]
        for langs in (["ro", "en", "hu"], ["ro", "hu", "de"], ["ro", "en"]):
            b = Placed(langs=langs, pace=3)
            b.hear(*said)
            b.do("stop")
            self.assertEqual(len(b.p.lines), 1, langs)

    def test_with_two_languages_each_goes_to_the_other(self):
        b = Placed(langs=["ro", "en"], pace=3)
        b.wait(5000)
        b.hear(src(self.AMEN) + src(" " + self.NAME, "en"))
        self.assertEqual([(a[2]["target_lang"], a[2]["text"]) for a in b.of("ask")], [("en", self.AMEN)])
        b.final("Amen. Please take your seats.")
        self.assertEqual([(a[2]["target_lang"], a[2]["text"]) for a in b.of("ask")][1:], [("ro", self.NAME)])

    def test_a_short_sentence_is_not_held_with_a_stranger_after_it(self):
        """A word or two wait for company: that was someone in a third language."""
        b = Placed(langs=["ro", "en"], pace=2, min_chars=25)
        b.hear(src("Rugați-vă neîncetat.") + src(" Der Herr ist mein Hirte, mir wird nichts mangeln.", "de"))
        self.assertEqual([x[1] for x in b.asks()], ["Rugați-vă neîncetat."])
        self.assertEqual(len(b.of("held")), 1)

    def test_it_does_not_wait_for_the_next_speakers_to_end(self):
        """Too short to go alone, it waited for company, and that was a whole sentence of another's:
        held 8 s in a test, with captions of the other's beside it (2026-12-15)."""
        b = Placed(langs=["ro", "en", "hu"], pace=2, min_chars=25)
        b.hear(src("Rugați-vă neîncetat."))
        self.assertEqual(b.asks(), [])
        b.hear(src(" The Lord", "en"))                     # 7 letters: a word or two may be a name
        self.assertEqual(b.asks(), [])
        b.hear(src(" is our", "en"))
        self.assertEqual(b.asks(), [("en", "Rugați-vă neîncetat."), ("hu", "Rugați-vă neîncetat.")])
        self.assertEqual((b.p.words.text, b.p.lines[0]["src"]), (" The Lord is our", "Rugați-vă neîncetat."))

    def test_the_end_of_his_sentence_is_his_however_short(self):
        """Cut at a comma, what is left of it waits for company, and that was his interpreter's: in the
        services recorded "ca Stăpân. Receive Him with obedience as Master." was one caption."""
        b = Placed(langs=["ro", "en"], pace=2, min_chars=25)
        b.wait(5000)
        b.hear(src("Primiți-L cu ascultare și cu credință."))
        b.final("Receive Him with obedience and with faith.")
        b.hear(src(" ca Stăpân.") + src(" Receive Him with obedience as Master.", "en"))
        b.final("as Master.")
        self.assertEqual([(a[2]["target_lang"], a[2]["text"]) for a in b.of("ask")][1:],
                         [("en", "ca Stăpân."), ("ro", "Receive Him with obedience as Master.")])
        b = Placed(langs=["ro", "en"], pace=2, min_chars=25)                # the first thing said: who says it is not known
        b.hear(src("Amin.") + src(" Receive Him with obedience as Master.", "en"))
        self.assertEqual([x[1] for x in b.asks()], ["Amin. Receive Him with obedience as Master."])

    def test_enough_of_each_and_a_sentence_between(self):
        for text, letters, at in (("Amin. God bless you all.", (("ro", 4), ("en", 3), ("en", 5), ("en", 3), ("en", 3)), 0),    # an Amen
                                  ("Ocupați locurile. Amen.", (("ro", 7), ("ro", 8), ("en", 4)), 0),
                                  ("Ocupați locurile God bless you all.", (("ro", 7), ("ro", 8), ("en", 3), ("en", 5), ("en", 3), ("en", 3)), 0),
                                  ("Ocupați locurile. God bless you all.", (("ro", 7), ("ro", 8), ("en", 3), ("en", 5), ("en", 3), ("en", 3)), 17),
                                  ("Ocupați locurile.” God 4 you all now.", (("ro", 7), ("ro", 8), ("en", 3), (None, 0), ("en", 3), ("en", 3), ("en", 3)), 18)):
            self.assertEqual(cut.turn(text, letters), at, text)


class FollowsTheSpeaker(unittest.TestCase):
    """The language spoken follows the speaker, whoever makes the captions (2026-12-14: under
    Soniox's own segments it stayed on the first language ticked, and the tag "spoken" and the
    Original's header with it, through a whole English podcast)."""
    EN = "Good evening everyone and welcome to the service tonight."
    RO = "Bună seara tuturor și bine ați venit la slujba din seara aceasta."

    def test_under_soniox_segments_none_fast_or_the_router(self):
        for cfg in ({"model": "none-fast"}, {"model": "gpt-6-sol-fast", "router": True}):
            b = Box(langs=["ro", "en"], **cfg)
            self.assertEqual(b.p.direction.src, "ro", cfg)
            b.wait(10_000)                               # past a swap's guard: this clock starts at 1 s
            b.hear(src(self.EN, lang="en"), xl(self.RO, lang="ro"))
            if cfg.get("router"):
                b.answer({"route": False})
            self.assertEqual((b.p.direction.src, b.of("direction"), b.caps()), ("en", [("en",)], [self.RO]), cfg)
            self.assertTrue(b.said("direction → en → ro (whole packet"), cfg)

    def test_with_three_or_more_and_their_own_streams(self):
        b = Translating(langs=["ro", "en", "hu"], router=True, heard=["ro", "en", "hu"])
        b.wait(10_000)
        b.hear(src(self.EN, lang="en"))
        self.assertEqual((b.p.direction.src, b.of("direction")), ("en", [("en",)]))

    def test_with_auto_off_too_where_soniox_writes_the_captions(self):
        """Each caption goes by its words' language there: a source held by hand would only mislabel
        them (2026-12-14: Auto off, an English podcast, and the tags said Romanian)."""
        b = Box(langs=["ro", "en"], model="none-fast", auto_flip=False)
        b.wait(10_000)
        b.hear(src(self.EN, lang="en"), xl(self.RO, lang="ro"))
        self.assertEqual((b.p.direction.src, b.of("direction"), b.caps()), ("en", [("en",)], [self.RO]))
        b = Translating(langs=["ro", "en", "hu"], router=True, heard=["ro", "en", "hu"], auto_flip=False)
        b.wait(10_000)
        b.hear(src(self.EN, lang="en"))
        self.assertEqual((b.p.direction.src, b.of("direction")), ("en", [("en",)]))

    def test_a_model_without_the_router_keeps_to_auto(self):
        """There the language spoken says what the Model translates from: Auto off holds it."""
        for auto, want in ((True, "en"), (False, "ro")):
            b = Translating(langs=["ro", "en"], auto_flip=auto)
            b.wait(10_000)
            b.hear(src(self.EN, lang="en"))
            self.assertEqual(b.p.direction.src, want, auto)


class SpokenNever(unittest.TestCase):
    """A language Soniox does not hear is captioned, never spoken."""

    def test_the_first_it_hears_is_spoken_and_never_the_other(self):
        cfg, d = Config(langs=["hy", "ro", "en"], heard=["ro", "en"]), Direction()
        d.reset(cfg)
        self.assertEqual((d.src, d.targets(cfg)), ("ro", ["hy", "en"]))
        self.assertFalse(d.set_src("hy", cfg, 0))
        self.assertIsNone(d.consider("x" * 40, ["hy"] * 5, cfg, 99_999))

    def test_a_pair_with_one_does_not_swap(self):
        cfg, d = Config(langs=["en", "hy"], heard=["ro", "en"]), Direction()
        d.reset(cfg)
        d.swap(cfg, 0)
        self.assertEqual((d.src, d.other(cfg)), ("en", "hy"))

    def test_one_spoken_and_unticked_hands_over_to_one_it_hears(self):
        cfg, d = Config(langs=["ro", "hy", "en"], heard=["ro", "en"]), Direction()
        d.reset(cfg)
        before, cfg.langs = cfg.langs, ["hy", "en"]
        d.set_langs(before, cfg)
        self.assertEqual(d.src, "en")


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
