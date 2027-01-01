"""The beginning of a long caption goes up while its sentence is being said: aron/pipeline/early.py, and what a Model
is told of it, scripts/early_note.py. The page's side: tests/js/settings-notes.test.js."""
import heapq
import json
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "scripts"), os.path.dirname(os.path.abspath(__file__))]
import early_note as note                                            # noqa: E402
import test_service as services                                      # noqa: E402
from aron import js                                                  # noqa: E402
from aron.pipeline import early                                      # noqa: E402
from aron.pipeline.core import Pipeline                              # noqa: E402
from aron.pipeline.early import Onward, after, front, joined, repeats, same, settle      # noqa: E402
from aron.pipeline.model import Config                               # noqa: E402
from aron.settings import check, migrate                             # noqa: E402
from support import load_server, need_flask                          # noqa: E402

LONG = "Un om bogat avea un ispravnic care a fost pârât la el că îi risipește averea lui cu oameni care îl lingușeau."
FIRST = "Domnul este bun."                                           # a unit before it: the language is known by it
WALL = 1_700_000_000_000


class Speaking:
    """A pipeline on a clock of its own, at Lento. Someone speaks slowly, a word every `every` ms, each heard `HEARD` ms
    after it ends; a translator answers after `took` ms, word for word, unless `writes` or `drafts` says what: the
    text, or (the mark that belongs before it, the text)."""
    HEARD = 600

    def __init__(self, says=FIRST + " " + LONG, every=600, took=550, lang="ro", writes=None, drafts=None, at=None, end=9000, home="ro", before=None, then=None, **cfg):
        cfg = {"langs": ["en"], "model": "m", "pace": 3, "early": True, "targets_only": True, "min_chars": 20, **cfg}
        self.p, self.heap, self.n, self.timers, self.t = Pipeline(Config(**cfg), home), [], 0, {}, 0
        self.every, self.took, self.log = every, took, []
        self.writes, self.drafts = writes or (lambda text, up, to: text), drafts or (lambda text, up, to: after(text, len(early.units(up))))
        if before:
            before(self.p)
        self.put(0, "start"), self.put(1, "open", base=0.0), self.put(2, "tap", tap=1)
        self.toks, t = [], 1000
        for i, w in enumerate(says if isinstance(says, list) else [" " + w for w in says.split()]):
            self.toks.append({"text": w, "start_ms": t, "end_ms": t + every - 60, "language": lang if isinstance(lang, str) else lang(i), "confidence": .99})
            t += every
        for i, x in enumerate(self.toks):
            h = x["end_ms"] + self.HEARD
            self.put(h, "soniox", msg={"tokens": [{**y, "is_final": False} for y in self.toks[:i + 1]], "total_audio_proc_ms": h}, audio=(h, 0))
        for when, what, data in at or ():
            self.put(when, what, **data)
        if then:
            then(self)
        self.put(t + end, "stop")
        self.run()

    def put(self, t, what, **data):
        self.n += 1
        heapq.heappush(self.heap, (t, self.n, what, data))

    def run(self):
        while self.heap:
            self.t, k, what, data = heapq.heappop(self.heap)
            if what == "timer" and self.timers.get(data["name"]) != k:
                continue
            for e in self.p.handle(self.t, WALL + self.t, what, **data):
                self.log.append((self.t, *e))
                if e[0] == "error":
                    raise AssertionError(e)
                if e[0] == "timer":
                    self.put(self.t + e[2], "timer", name=e[1])
                    self.timers[e[1]] = self.n
                elif e[0] == "cancel":
                    self.timers.pop(e[1], None)
                elif e[0] == "ask":
                    self.ask(*e[1:4])

    def ask(self, call, what, body):
        now, up = body.get("early") or {}, (body.get("early") or {}).get("up", "")
        took = self.took(what, body["text"]) if callable(self.took) else self.took
        if what == "early":
            mark, got = self.marked(self.drafts(body["text"], up, body["target_lang"]))
            self.put(self.t + took, "answer", call=call, data=got if isinstance(got, dict) else {"text": got, **mark})
        elif what == "translate":
            mark, got = self.marked(self.writes(body["text"], up, body["target_lang"]))
            if isinstance(got, dict):
                self.put(self.t + took, "line", call=call, line=got)
            else:
                on = Onward(now["up"]) if now else None
                self.put(self.t + took, "line", call=call, line={"type": "final", "text": on.feed(got) + on.flush() if on else got, "seconds": .5, **mark})
            self.put(self.t + took + 1, "end", call=call)

    @staticmethod
    def marked(got):
        return ({} if got[0] is None else {"mark": got[0]}, got[1]) if isinstance(got, tuple) else ({}, got)

    def of(self, kind, to=None):
        return [(e[0], *e[2:]) for e in self.log if e[1] == kind and (to is None or kind != "caption" or e[5] == to)]

    def asked(self, what="early"):
        """[(when, body)]"""
        return [(e[0], e[4]) for e in self.log if e[1] == "ask" and e[3] == what]

    def up(self, to=None):
        """What came up early: [(when, caption, text)]."""
        return [(c[0], c[2], c[3]) for c in self.of("caption", to) if c[1] == "early"]

    def finals(self, to=None):
        return [(c[2], c[3]) for c in self.of("caption", to) if c[1] == "final"]

    def lag(self, i):
        """How long after word i was said it was up."""
        said, n = self.toks[i]["end_ms"], 0
        for t, _, kind, cap, text, *_ in [(e[0], *e[1:]) for e in self.log if e[1] == "caption"]:
            if " " + js.trim(self.toks[i]["text"]).strip(".,") in " " + text:
                return t - said
        return None


class Texts(unittest.TestCase):
    """What two texts share, and how one goes on into the other."""

    def test_what_two_texts_have_in_common_whatever_their_marks(self):
        self.assertEqual(same("The Lord, our God is good", "The Lord our God was good"), 4)
        self.assertEqual(same("", "The Lord"), 0)
        self.assertEqual(same("神は愛です", "神は愛であり"), 4)

    def test_the_first_units_and_the_rest(self):
        self.assertEqual((front("The Lord  is good", 2), after("The Lord  is good", 2)), ("The Lord", "is good"))
        self.assertEqual((front("神は愛です。", 3), after("神は愛です。", 3)), ("神は愛", "です。"))
        self.assertEqual((front("One", 0), front("One", 9), after("One", 9)), ("", "One", ""))

    def test_it_never_ends_on_a_short_word_unless_a_mark_stands_there(self):
        for text, want in (("A rich man had a", "A rich"), ("He said that he", "He said that"), ("They went up to it.", "They went up to it."),
                           ("Era un om bogat,", "Era un om bogat,"), ("to a", ""), ("神は愛", "神は愛"), ("주님은 우리를", "주님은 우리를")):
            self.assertEqual(settle(text), want, text)

    def test_two_parts_of_a_text(self):
        for a, b, want in (("The Lord", "is good.", "The Lord is good."), ("The Lord,", ", is good.", "The Lord, is good."), ("The Lord.", ". He", "The Lord. He"),
                           ("The Lord,", ". He", "The Lord. He"), ("The Lord", ", is", "The Lord, is"), ("The Lord", "", "The Lord"), ("神は", "愛です。", "神は愛です。"),
                           ("He said", "”", "He said”")):
            self.assertEqual(joined(a, b), want)

    def test_a_reply_that_says_again_what_is_up(self):
        self.assertEqual(repeats("A rich man had", "A rich man had a steward"), 4)
        self.assertEqual(repeats("A rich man had", "man had a steward"), 2)
        self.assertEqual(repeats("A rich man had", "had a steward"), 0)            # one word alone can be the next one
        self.assertEqual(repeats("A rich man had", "a steward"), 0)
        self.assertIsNone(repeats("A rich man had", "A rich", final=False))        # not known yet


class TheRest(unittest.TestCase):
    """The reply that goes on from what is up, as it comes in, made the whole caption's text."""

    def through(self, up, reply):
        """The same whatever pieces it comes in; and what was given out is never taken back."""
        want = None
        for size in (1, 3, 7, 200):
            on, out = Onward(up), ""
            for i in range(0, len(reply), size):
                out += on.feed(reply[i:i + size])
            out += on.flush()
            self.assertEqual(out.strip(), want if want is not None else out.strip(), size)
            self.assertTrue(out.startswith(up), out)
            want = out.strip()
        return want

    def test_it_goes_on(self):
        self.assertEqual(self.through("A rich man had", "a steward who was accused."), "A rich man had a steward who was accused.")
        self.assertEqual(self.through("神は", "愛です。"), "神は愛です。")

    def test_what_it_says_again_is_not_said_twice(self):
        self.assertEqual(self.through("A rich man had", "A rich man had a steward."), "A rich man had a steward.")
        self.assertEqual(self.through("A rich man had", "man had a steward."), "A rich man had a steward.")

    def test_nothing_was_missing(self):
        self.assertEqual(self.through("The Lord is good.", "0"), "The Lord is good.")
        self.assertEqual(self.through("The Lord is good", "."), "The Lord is good.")
        self.assertEqual(self.through("The Lord is good", ""), "The Lord is good")

    def test_the_mark_between_them_is_the_replys(self):
        self.assertEqual(self.through("In that day", ", the Lord will come."), "In that day, the Lord will come.")
        self.assertEqual(self.through("In that day he came", ". The Lord is good."), "In that day he came. The Lord is good.")
        self.assertEqual(self.through("In that day", "the Lord will come."), "In that day the Lord will come.")


class ALongSentence(unittest.TestCase):
    """While it is being said its beginning goes up, and when it has ended the rest."""

    @classmethod
    def setUpClass(cls):
        cls.s = Speaking()

    def test_its_first_words_do_not_wait_for_its_end(self):
        off = Speaking(early=False)
        self.assertEqual((off.asked(), off.up()), ([], []))
        waits = [max(s.lag(i) for i in range(3, 25)) for s in (off, self.s)]
        self.assertGreater(waits[0], 13_000)
        self.assertLessEqual(waits[1], early.LONG_MS + 550)

    def test_what_is_up_is_never_changed(self):
        ups = self.s.up()
        self.assertGreater(len(ups), 1)
        for (_, cap, a), (_, cap2, b) in zip(ups, ups[1:]):
            self.assertEqual(cap, cap2)
            self.assertTrue(b.startswith(a), (a, b))
        self.assertEqual(self.s.finals(), [("s1", FIRST), (ups[0][1], LONG)])

    def test_all_of_a_draft_goes_up_but_its_last_word(self):
        """That is the one the next words change most often. One question is one step."""
        s = Speaking(drafts=lambda text, up, to: " ".join(after(text, len(up.split())).split()[:-1] + ["guessed"]))
        self.assertEqual([x for _, _, x in s.up()], [settle(front(b["text"], len(b["text"].split()) - 1)) for _, b in s.asked()][:len(s.up())])
        self.assertGreater(len(s.up()), 1)
        self.assertLessEqual(len(s.asked()) - len(s.up()), 1)                        # the sentence ended before the last came
        self.assertNotIn("guessed", " ".join(x[2] for x in s.up()) + s.finals()[-1][1])

    def test_only_once_people_have_waited_long(self):
        """For the oldest word that is not up. A sentence that ends before that is none of its business."""
        for t, body in self.s.asked():
            self.assertEqual(t, self.s.toks[3 + len(body["early"]["up"].split())]["end_ms"] + early.LONG_MS)
        self.assertEqual(Speaking(every=200).asked(), [])

    def test_it_never_ends_on_a_short_word(self):
        for _, _, text in self.s.up():
            self.assertGreater(js.letters(text.split()[-1]), early.SHORT, text)

    def test_it_stays_one_caption_one_row_and_one_number(self):
        s = self.s
        rows = [j for j in s.p.lines if j.get("src")]
        self.assertEqual([(j["src"], j["tgt"]) for j in rows], [(FIRST, FIRST), (LONG, LONG)])
        self.assertEqual({x[1] for x in s.up()}, {"s2"})
        self.assertEqual(s.of("draft")[0][1], rows[1]["n"])

    def test_the_translator_gets_it_whole_with_what_is_up(self):
        (_, first), (_, second) = self.s.asked("translate")
        self.assertNotIn("early", first)
        self.assertEqual((second["text"], second["early"]), (LONG, {"up": self.s.up()[-1][2], "whole": True}))

    def test_it_is_told_what_is_up_and_the_word_still_being_said(self):
        (_, a), (_, b), *_ = self.s.asked()
        self.assertEqual((a["early"], a["model"], a["target_lang"]), ({"up": "", "newest": "fost"}, "m", "en"))
        self.assertEqual(b["early"], {"up": self.s.up()[0][2], "newest": LONG.split()[len(b["text"].split())]})

    def test_the_record_says_when_how_much_was_up(self):
        j = next(j for j in self.s.p.lines if j.get("early"))
        self.assertEqual(j["early"], [[WALL + t, len(x.split())] for t, _, x in self.s.up()])
        self.assertLess(j["word_lag_ms"], j["shown"] - j["spoke"] - 2000)         # counted from when half of it was up

    def test_a_short_one_never_begins_early(self):
        s = Speaking("Domnul este bun. El ne iubește mult. Noi Îl iubim pe El.")
        self.assertEqual((s.asked(), s.up()), ([], []))
        self.assertEqual(len(s.finals()), 3)


class WhenItEnds(unittest.TestCase):
    BARE = ("un om bogat avea un ispravnic credincios care a fost pârât la stăpânul lui de oameni răi și pe care acesta l-a chemat "
            "la el ca să îi ceară socoteala de tot ce a făcut cu averea lui")

    def rows(self, says, **kw):
        s = Speaking(FIRST + " " + says, **kw)
        return s, [(j["src"], j["tgt"], j.get("early") or []) for j in s.p.lines if j.get("src")]

    def test_it_ends_where_its_sentence_does(self):
        """When it is read changes, and nothing else."""
        short = LONG.replace("fost pârât la el", "fost").replace(" cu", ". Cu")        # 13 words and 7: no limit is reached
        for pace in (1, 2, 3):
            (on, a), (_, b) = (self.rows(short, pace=pace, early=x) for x in (True, False))
            self.assertTrue(on.up())
            self.assertEqual([x[:2] for x in a], [x[:2] for x in b])

    def test_never_before_the_words_its_beginning_was_written_from(self):
        """Not at the limit, and not at a comma that Soniox puts only once more was heard."""
        for pace in (1, 2, 3):
            _, rows = self.rows(self.BARE, pace=pace)
            self.assertEqual(" ".join(x for x, _, _ in rows), FIRST + " " + self.BARE)
            self.assertGreater(sum(bool(up) for _, _, up in rows), 1)
            for src, tgt, up in rows:
                self.assertEqual(tgt, src)
                self.assertGreater(len(src.split()), max([n for _, n in up], default=0))

        def late(s):
            heard = [{**y, "is_final": False, "text": y["text"] + ("," if i == 6 else "")} for i, y in enumerate(s.toks[:15])]
            s.put(s.toks[14]["end_ms"] + s.HEARD + 1, "soniox", msg={"tokens": heard, "total_audio_proc_ms": 11_000}, audio=(11_000, 0))
        for on in (False, True):
            s, rows = self.rows(self.BARE, pace=1, early=on, then=late)
            self.assertEqual(bool(s.up()), on)
            self.assertEqual(rows[1][0] == "un om bogat avea,", not on)

    def test_one_or_two_words_are_no_beginning(self):
        """There is nothing to read in them yet, and they bind the rest ("What", where "which" was meant)."""
        s = Speaking(drafts=lambda text, up, to: "Oameni bogați aveau")
        self.assertEqual(s.up(), [])
        self.assertGreater(len(s.asked()), 1)            # more is known with the next word
        self.assertEqual(Speaking(drafts=lambda text, up, to: "Oameni bogați aveau demult").up()[0][2], "Oameni bogați aveau")

    def test_drafts_that_fail_hold_nothing_up(self):
        for bad in ({"error": "HTTP 500"}, {}, {"text": ""}, {"text": "0"}):
            s = Speaking(drafts=lambda *a: bad)
            self.assertEqual(s.up(), [], bad)
            self.assertEqual(" ".join(t for _, t in s.finals()), FIRST + " " + LONG)
            if "text" not in bad:
                self.assertEqual(len(s.asked()), early.FAILS)

    def test_a_draft_that_never_comes_is_not_waited_for(self):
        s = Speaking(took=60_000, writes=lambda *a: {"type": "error", "error": "x"})
        self.assertEqual((s.up(), len(s.asked())), ([], early.FAILS))

    def test_nobody_writes_the_rest(self):
        """What is up stays, and the next caption goes on."""
        s = Speaking(FIRST + " " + LONG + " El este bun.", writes=lambda text, up, to: {"type": "error", "error": "HTTP 500"} if up else text)
        self.assertEqual(s.finals(), [("s1", FIRST), ("s2", s.up()[-1][2]), ("s3", "El este bun.")])
        self.assertIn("it ends where it was begun", " ".join(x[2] for x in s.of("log")))

    def test_who_is_asked_again_is_told_too(self):
        """The Model a second time, and its backup, when it is late with the rest."""
        s = Speaking(took=lambda what, text: 3000 if what == "translate" else 550, backups={"en": "other"})
        asked = [b for _, b in s.asked("translate") if b["text"] == LONG]
        self.assertEqual({b["model"] for b in asked}, {"m", "other"})
        self.assertEqual({str(b["early"]) for b in asked}, {str(asked[0]["early"])})
        self.assertEqual(s.finals()[-1], (s.up()[0][1], LONG))

    def test_stop_in_the_middle_of_it(self):
        s = Speaking(at=[(11_000, "stop", {})])
        cap, up = s.up()[-1][1:]
        self.assertEqual(up, "Un om bogat avea un ispravnic care")
        self.assertEqual(dict(s.finals())[cap], "Un om bogat avea un ispravnic care a fost pârât la el")

    def test_the_caption_before_is_still_being_written(self):
        """How the screen ends is not known, so nothing is begun after it."""
        with mock.patch.object(early, "LONG_MS", 3000):
            s = Speaking(took=lambda what, text: 3900 if text == FIRST else 550)
            done = next(c[0] for c in s.of("caption") if c[1] == "final")
            self.assertGreaterEqual(s.asked()[0][0], done)
            self.assertGreater(done, Speaking().asked()[0][0] + 500)


class WhoIsHeard(unittest.TestCase):
    def test_not_where_the_verb_comes_last_nor_where_the_language_is_new(self):
        self.assertEqual(Speaking(lang="de").up(), [])
        s = Speaking(FIRST + " A rich man had a steward who was accused before him that he was wasting all of his goods.", lang=lambda i: "ro" if i < 3 else "en",
                     langs=["en", "ro"])
        self.assertEqual(s.up(), [])                     # another speaker may have begun: what is meant for whom is not known yet

    def test_nor_what_is_in_the_captions_own_language(self):
        self.assertEqual(Speaking(langs=["ro"]).asked(), [])

    def test_each_language_has_its_own(self):
        s = Speaking(langs=["ro", "en", "es"], heard=["ro", "en", "es"], home="ro")
        for to in ("en", "es"):
            self.assertTrue(s.up(to), to)
            self.assertTrue(dict(s.finals(to))[s.up(to)[-1][1]].startswith(s.up(to)[-1][2]))
        self.assertNotEqual({x[1] for x in s.up("en")}, {x[1] for x in s.up("es")})
        rows = [j for j in s.p.lines if j.get("src")]
        self.assertEqual("".join(j["src"] + " " for j in rows).split(), (FIRST + " " + LONG).split())

    def test_a_script_without_spaces(self):
        said = list("神爱世上所有的人") + ["。"] + list("有一个财主有一个管家有人告诉他说这个管家浪费他主人的财物和一切所有的东西") + ["。"]
        s = Speaking(said, every=260, lang="zh", home="zh")
        self.assertTrue(s.up())
        self.assertEqual("".join(j["src"] for j in s.p.lines if j.get("src")), "".join(said))
        for (_, a, x), (_, b, y) in zip(s.up(), s.up()[1:]):
            self.assertTrue(a != b or y.startswith(x), (x, y))


class WhenThingsHappen(unittest.TestCase):
    """The operator, and the network, while half a sentence is up."""
    MID = 11_000                                         # its first words are up, and it is not over

    def test_the_middle_is_the_middle(self):
        s = Speaking()
        self.assertLess(s.up()[0][0], self.MID)
        self.assertGreater(s.asked("translate")[1][0], self.MID)

    def test_a_changed_setting_ends_it_with_those_who_began_it(self):
        s = Speaking(at=[(self.MID, "set", {"model": "other"})])
        cap = s.up()[0][1]
        (_, body) = next(x for x in s.asked("translate") if x[1].get("early"))
        self.assertEqual(body["model"], "m")
        self.assertTrue(dict(s.finals())[cap].startswith(body["early"]["up"]))
        self.assertEqual("".join(j["src"] + " " for j in s.p.lines if j.get("src")).split(), (FIRST + " " + LONG).split())

    def test_the_wall_is_cleared(self):
        """What was up is off it. What comes next is a caption of its own, whole."""
        for how in ("clear_wall", "clear"):
            s = Speaking(at=[(self.MID, how, {})])
            old = s.up()[0][1]
            self.assertNotIn(old, dict(s.finals()), how)
            self.assertEqual([x for x in s.log if x[0] > self.MID and x[1] == "caption" and x[3] == old], [], how)
            self.assertIn(LONG, dict(s.finals()).values(), how)

    def test_the_mic_is_muted(self):
        """What is up stays, whole as far as it was heard, and nothing more of it is begun."""
        s = Speaking(at=[(self.MID, "mic", {"mode": "singing", "why": "music"})])
        cap, up = s.up()[-1][1:]
        self.assertTrue(dict(s.finals())[cap].startswith(up))
        self.assertEqual([x for x in s.asked() if x[0] > self.MID], [])

    def test_a_gate_holds_the_unit_after_all(self):
        """Its beginning cannot be taken back: it is a caption, and the row says why the rest is not there."""
        gate = lambda pipe: setattr(pipe.gate, "repeats", lambda text, said, wall: {"code": "repeat", "note": "(held)", "detail": "x"} if text == LONG else None)    # noqa: E731
        s = Speaking(before=gate)
        self.assertEqual(dict(s.finals()), {"s1": FIRST, "s2": s.up()[-1][2]})
        self.assertEqual(len(s.asked("translate")), 1)
        row = next(j for j in s.p.lines if j.get("src") == LONG)
        self.assertEqual((row["tgt"], len(row["early"])), (s.up()[-1][2], len(s.up())))

    def test_the_stream_is_lost(self):
        s = Speaking(at=[(self.MID, "lost", {"every": True}), (self.MID + 400, "open", {"base": 0.0})])
        cap, up = s.up()[0][1], [x[2] for x in s.up() if x[1] == s.up()[0][1]][-1]
        self.assertTrue(dict(s.finals())[cap].startswith(up))


UP = {"up": "A rich man had", "newest": "fost"}


class TheNote(unittest.TestCase):
    """What goes with the question: how the screen ends, and what is asked."""

    def test_how_the_screen_ends(self):
        """From where its last sentence began: that is what the next words go on from."""
        before = ["The Lord is my shepherd.", "I shall not want. He makes me lie down", "in green pastures,"]
        self.assertEqual(note.screen(before), "He makes me lie down in green pastures,")
        self.assertEqual(note.screen(before, "beside still"), "He makes me lie down in green pastures, beside still")
        self.assertEqual(note.screen(["He is good.", "The Lord is my shepherd.", "Amen."], "A rich"), "The Lord is my shepherd. Amen. A rich")
        self.assertEqual((note.screen([]), note.screen([], "A rich man")), ("", "A rich man"))
        self.assertEqual(len(note.screen([" ".join(["on"] * 90)]).split()), note.SCREEN_WORDS)
        self.assertEqual(note.screen(["神は愛です。主は", "私の羊飼い"]), "主は 私の羊飼い")

    def test_still_speaking_and_whole(self):
        still = note.note({"screen": "He said. A rich man had", **UP})
        for part in ("STILL SPEAKING", "“He said. A rich man had”", "Its last words, “A rich man had”", "so far as “fost”"):
            self.assertIn(part, still)
        first = note.note({"screen": "He said.", "up": "", "newest": ""})
        self.assertIn("Nothing of the next message is on it yet", first)
        self.assertNotIn("One more word", first)
        self.assertTrue(note.note({"screen": "A rich man had", "up": "A rich man had", "whole": True}).startswith("WHOLE."))
        self.assertIn("(it is empty)", note.note({}))

    def test_of_a_draft_that_is_none(self):
        for x in ("", None, {}, {"early": None}, {"en": "x"}):
            self.assertIsNone(note.of(x))


@need_flask
class TheServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import translate_claude
        cls.tc, cls.server = translate_claude, load_server()

    def test_every_translator_is_told(self):
        """The rule at the end of the system prompt, where it is kept with it; the note with the question. And without one,
        the prompt is what it was."""
        import translate_gemini as tg
        import translate_openai as to
        import translate_xai as tx
        draft = {"early": {"screen": "A rich man had", **UP}}
        bodies = {"openai": lambda d: to._build_payload("y", [], "gpt-6.1-terra", "en", True, d), "xai": lambda d: tx._build_payload("y", [], "grok", "en", True, .2, d),
                  "gemini": lambda d: tg._build_payload("y", [], tg.GEMINI_MODELS[0], "en", .2, d)}
        with mock.patch.object(self.tc, "_get_client", lambda: None):
            for model in ("claude-haiku-4-5", "claude-sonnet-5-5"):
                bodies[model] = lambda d, model=model: self.tc._build_request("y", [], model, .2, "en", d)[1]
            for name, body in bodies.items():
                told, plain = (json.dumps(body(d), ensure_ascii=False) for d in (draft, None))
                self.assertEqual([(told.count(x), plain.count(x)) for x in ("A CAPTION THAT GROWS", "STILL SPEAKING. The screen ends")], [(1, 0), (1, 0)], name)
        system = self.tc.system_prompt_for(("en", "ro"))
        self.assertEqual(self.tc.system_prompt_for(("en", "ro"), early=True), system + "\n\n" + note.RULE)

    def ask(self, reply, body, fn="translate_lines"):
        t, seen = self.server.parts.translate, []

        def stream(text, **kw):
            seen.append({"text": text, **kw})
            yield from reply if isinstance(reply, list) else [reply]
        with mock.patch.object(t, "HAS_OPENAI_KEY", True), mock.patch.object(t, "_provider_for", lambda model: stream), \
                mock.patch.object(t, "openai_translate_stream", stream), mock.patch.object(t, "openai_cache_stats", lambda: {"read": 1, "write": 0, "input": 9, "output": 3}), \
                mock.patch.object(t.costs, "llm") as paid:
            body = {"target_lang": "en", "pair": ["en", "ro"], "model": "gpt-6.1-terra-fast", "about": "A vigil", **body}
            if fn == "early_draft":
                return t.early_draft(body), seen[0] if seen else None, paid
            return [json.loads(x) for x in t.translate_lines(body, 0)], seen[0], paid

    def setUp(self):
        self.server.parts.translate.HISTORY.clear()
        self.server.parts.translate.history_add({"src": "Una.", "tgt": "One thing.", "target_lang": "en", "pair": ["en", "ro"]})

    def test_a_draft_is_asked_with_the_context_and_kept_out_of_it(self):
        got, seen, paid = self.ask([" a steward", " who was"], {"text": "Un om bogat avea un ispravnic care", "early": UP}, "early_draft")
        self.assertEqual(got, {"text": "a steward who was"})
        self.assertEqual(seen["draft"], {"early": {"screen": "One thing. A rich man had", **UP}})
        self.assertEqual((seen["history"], seen["about"], seen["pair"]), ([("Una.", "One thing.", "en")], "A vigil", ("en", "ro")))
        self.assertEqual((paid.call_args.args[0], paid.call_args.kwargs["line"]), ("gpt-6.1-terra-fast", "Early start"))
        self.assertEqual(len(self.server.parts.translate.HISTORY["en-ro"]), 1)

    def test_a_draft_says_which_mark_belongs_before_it(self):
        before = {"text": "One thing.", "mark": ".", "quote": False}
        for reply, got in (([",", "⟫ a steward"], {"text": "a steward", "mark": ","}), (["⟫ a steward"], {"text": "a steward", "mark": ""}), (["a steward"], {"text": "a steward"})):
            text, seen, _ = self.ask(reply, {"text": "Un om", "early": {"up": "", "newest": ""}, "flagged": {"before": before}}, "early_draft")
            self.assertEqual((text, seen["draft"]["before"]), (got, before))

    def test_a_draft_that_is_none(self):
        self.assertIn("error", self.ask("x", {"text": " ", "early": UP}, "early_draft")[0])
        self.assertIn("error", self.ask("x", {"text": "x", "target_lang": "??", "early": UP}, "early_draft")[0])
        meta = "I'm sorry, but I need the full text of the message to translate it. Please provide the complete sentence."
        self.assertEqual(self.ask(meta, {"text": "x", "early": UP}, "early_draft")[0], {"text": ""})
        t = self.server.parts.translate

        def fails(*a, **kw):
            raise RuntimeError("HTTP 500")
            yield
        with mock.patch.object(t, "HAS_OPENAI_KEY", True), mock.patch.object(t, "_provider_for", lambda model: fails):
            self.assertEqual(t.early_draft({"text": "x", "target_lang": "en", "model": "gpt-6.1-terra"}), {"error": "HTTP 500"})

    def test_the_rest_makes_one_text_with_what_is_up(self):
        """That is what is shown, said and kept; the note, and not the check for captions given before, is what it is told."""
        body = {"text": "Un om bogat avea un ispravnic.", "early": {"up": "A rich man had", "whole": True}}
        for reply in (["a stew", "ard."], ["A rich man", " had a steward."], ["man had a", " steward."]):
            self.setUp()
            got, seen, _ = self.ask(reply, body)
            self.assertEqual((got[-1]["type"], got[-1]["text"]), ("final", "A rich man had a steward."), reply)
            self.assertEqual("".join(m["text"] for m in got if m["type"] == "delta"), "A rich man had a steward.")
            self.assertEqual(seen["draft"], {"early": {"screen": "One thing. A rich man had", "up": "A rich man had", "whole": True}})
            self.assertEqual(self.server.parts.translate.HISTORY["en-ro"][1][1:3], (body["text"], "A rich man had a steward."))
        got, _, _ = self.ask("0", {**body, "early": {**body["early"], "up": "A rich man had a steward."}})
        self.assertEqual(got[-1]["text"], "A rich man had a steward.")

    def test_what_is_up_may_be_what_was_said_a_moment_ago(self):
        """He says it again. Nothing of it is dropped as a caption repeated: it is on the wall."""
        got, _, _ = self.ask("again.", {"text": "Una încă o dată.", "early": {"up": "One thing.", "whole": True}})
        self.assertEqual(got[-1]["text"], "One thing. again.")


class WhereItRuns(unittest.TestCase):
    """There is no switch for it but the one in .env."""
    TERRA = "gpt-6.1-terra-fast"

    def test_where_aron_cuts_the_captions_and_with_a_model_that_can(self):
        """claude-haiku-5-5 put remarks of its own on the wall."""
        s = services.service(anthropic=True, early_models=[self.TERRA])
        for v, on in (({"pace": 1, "model": self.TERRA}, True), ({"pace": 3, "model": self.TERRA}, True), ({"pace": 0, "model": self.TERRA}, False),
                      ({"pace": 1, "model": self.TERRA, "router": True}, False), ({"pace": 1, "model": "none-fast"}, False), ({"pace": 1, "model": "claude-haiku-5-5"}, False)):
            v = s.resolve(v)
            self.assertIs(s.plan(v)["early"], on, v)
            self.assertIs(s.describe(v, s.plan(v))["Early start"], on)

    def test_nor_is_one_that_cannot_asked_as_the_backup_of_one_that_can(self):
        slow = lambda what, text: 3000 if what == "translate" else 550                # noqa: E731
        for models, asked in ((["m"], {"m"}), (["m", "other"], {"m", "other"}), (None, {"m", "other"})):
            got = Speaking(took=slow, backups={"en": "other"}, early_models=models)
            self.assertEqual({b["model"] for _, b in got.asked("translate") if b["text"] == LONG}, asked)
            self.assertEqual(got.finals()[-1], (got.up()[0][1], LONG))

    def test_what_was_chosen_while_there_was_a_switch_counts_no_more(self):
        self.assertNotIn("early", migrate({"pace": 1, "paceV": 2, "early": False}))
        self.assertRaises(ValueError, check, {"early": False})


@need_flask
class TheConfigurationFile(unittest.TestCase):
    def test_it_can_turn_it_off(self):
        for setting, models in (("", note.MODELS), ("on", note.MODELS), ("off", ()), (" 0 ", ())):
            status = load_server(CT_EARLY_START=setting).parts.status
            self.assertEqual((status._caps()["early_models"], status._pipeline_env()["early_models"]), (models, list(models)), setting)
        s = services.service(early_models=())
        self.assertIs(s.plan(s.resolve({"pace": 1, "model": "gpt-6.1-terra-fast"}))["early"], False)


if __name__ == "__main__":
    unittest.main()
