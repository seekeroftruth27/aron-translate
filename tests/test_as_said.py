"""A reply that only repeats what was said, where a translation was asked for. The rule: aron/pipeline/seams.py. Neither the
wall nor the voice gets it: aron/translate.py. And another is asked: aron/pipeline/pump.py. (The Router's lines have
Soniox's translation to go by: router.untranslated, test_every_line.py.)

    python -m unittest discover -s tests -v
"""
import json
import os
import sys
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "scripts"), os.path.dirname(os.path.abspath(__file__))]
from support import load_server, need_flask                          # noqa: E402
from test_every_line import Cut, ONE, TWO                            # noqa: E402
from aron.pipeline.seams import as_said, so_far_as_said              # noqa: E402

ENGLISH = "that he had promised to our fathers long ago, and yet they went after other gods."
ROMANIAN = "pe care le făgăduise demult părinților noștri, și totuși ei au mers după alți dumnezei."


class TheRule(unittest.TestCase):
    def test_what_is_only_the_words_that_were_said(self):
        for text, said, left in (
                (ENGLISH, ENGLISH, True), (ENGLISH.upper().rstrip("."), ENGLISH, True), (ROMANIAN, ENGLISH, False),
                ("despre fratele meu,", "despre fratele meu,", True), ("about my brother,", "despre fratele meu,", False),
                ("am compus colinde cu argint și aur", "am compus cântări din alea cu argint și aur,", True),       # nor is one that words them otherwise
                ("Maria, Marta", "Maria, Marta", False), ("Amen.", "Amen.", False), ("", ONE, False), ("…", ONE, False),      # a name or two, an Amen
                ("Daniel 6, 10, 11.", "Daniel 6, 10, 11.", False), ("1, 2, 3, 4.", "1, 2, 3, 4.", False),                      # numbers are nobody's language
                ("Peter, James and John", "Petru, Iacov și Ioan", False),
                ("神は愛です、私たちは知っています。", "神は愛です、私たちは知っています。", True), ("God is love, and we know it.", "神は愛です、私たちは知っています。", False)):
            self.assertEqual(as_said(text, said), left, text)

    def test_and_so_far(self):
        for text, so_far in (("", True), ("“", True), ("th", True), ("That he", True), ("that he had promised", True), (ENGLISH, True), ("that they", False), ("pe care", False)):
            self.assertEqual(so_far_as_said(text, ENGLISH), so_far, text)
        self.assertEqual([so_far_as_said(x, ENGLISH, within=True) for x in ("promised to", "promised by", "")], [True, False, True])


@need_flask
class TheServer(unittest.TestCase):
    """translate_lines, with a stand-in for the model."""

    @classmethod
    def setUpClass(cls):
        cls.t = load_server().parts.translate

    def ask(self, reply, text=ENGLISH, **body):
        """(what was shown as it came, the final line, what the voice was given, what is kept as context)"""
        t, said = self.t, []
        t.HISTORY.clear()
        with mock.patch.multiple(t, TTS_CAPABLE=True, HAS_OPENAI_KEY=True, _voice_can=lambda *a: True, _stream_wanted=lambda *a: None, _clauses_wanted=lambda *a: None,
                                 _provider_for=lambda m: lambda text, **_: iter(reply), _safe_tts_chunk=lambda text, *a: (said.append(text.strip()), iter(()))[1]):
            lines = [json.loads(x) for x in t.translate_lines({"text": text, "target_lang": "ro", "pair": ["en", "ro"], "model": "gpt-6.1-terra", "tts": True, **body}, time.monotonic())]
        self.assertEqual([m["type"] for m in lines if m["type"] != "delta"], ["final"])
        return [m["text"] for m in lines if m["type"] == "delta"], lines[-1], said, [x[1:3] for x in t.HISTORY["en-ro"]]

    def test_nobody_sees_or_hears_it(self):
        """Nor is it kept, for the next would be shown how that is done."""
        two = "They tried it. " + ENGLISH                                        # a whole sentence goes to the voice as soon as it is there
        for reply, text in (([ENGLISH], ENGLISH), (list(ENGLISH), ENGLISH), (["They tried ", "it. ", *(w + " " for w in ENGLISH.split())], two)):
            shown, final, said, kept = self.ask(reply, text)
            self.assertEqual((shown, final["text"], final["as_said"], said, kept), ([], "".join(reply).strip(), True, [], []))

    def test_with_the_mark_that_belongs_before_it(self):
        shown, final, said, _ = self.ask([",", "⟫", *ENGLISH], flagged={"before": {"text": "Aceste lucruri.", "mark": ".", "quote": False}})
        self.assertEqual((shown, final["text"], final["as_said"], final["mark"], said), ([], ENGLISH, True, ",", []))

    def test_it_may_stay(self):
        """A second model leaves the words so as well, or they are in that language already."""
        shown, final, said, kept = self.ask([ENGLISH[:20], ENGLISH[20:]], may_stay=True)
        self.assertEqual((shown, final["text"], "as_said" in final, said, kept), ([ENGLISH[:20], ENGLISH[20:]], ENGLISH, False, [ENGLISH], [(ENGLISH, ENGLISH)]))

    def test_a_translation_is_shown_as_it_comes(self):
        words = [w + " " for w in ROMANIAN.split()]
        shown, final, said, kept = self.ask(words)
        self.assertEqual((shown[0], len(shown), final["text"], "as_said" in final, said, kept), (words[0], len(words), ROMANIAN, False, [ROMANIAN], [(ENGLISH, ROMANIAN)]))

    def test_also_one_that_begins_with_a_word_that_was_said(self):
        """A name: it waits for the word after it, and loses nothing."""
        shown, final, said, _ = self.ask(["Maria ", "Magdalena ", "a venit ", "la mormânt."], "Maria Magdalena came to the tomb.")
        self.assertEqual((shown, final["text"], said), (["Maria Magdalena a venit ", "la mormânt."], "Maria Magdalena a venit la mormânt.", ["Maria Magdalena a venit la mormânt."]))

    def test_a_name_alone_is_the_same_in_both(self):
        for text in ("Priscila?", "Maria, Marta.", "Daniel 6, 10."):
            shown, final, said, kept = self.ask([text], text)
            self.assertEqual((shown, final["text"], "as_said" in final, said, kept), ([text], text, False, [text], [(text, text)]))

    def test_one_that_was_begun(self):
        """What is up stays. The rest is what the model has written, and it is that which is looked at."""
        body = {"text": "A rich man had a steward who was accused before him.", "early": {"up": "Un om bogat avea", "whole": True}}
        shown, final, said, kept = self.ask([" a steward ", "who was ", "accused before him."], **body)
        self.assertEqual((shown, final["text"], final["as_said"], said, kept), ([], "Un om bogat avea a steward who was accused before him.", True, [], []))
        shown, final, _, _ = self.ask([" un ispravnic ", "care a fost pârât."], **body)
        self.assertEqual(("".join(shown), final["text"], "as_said" in final), ("Un om bogat avea un ispravnic care a fost pârât.",) * 2 + (False,))

    def test_a_draft(self):
        """It fails, so nothing of it goes up (early.py)."""
        with mock.patch.multiple(self.t, HAS_OPENAI_KEY=True, _provider_for=lambda m: lambda text, **_: iter([text])):
            body = {"text": "A rich man had a steward who was", "target_lang": "ro", "pair": ["en", "ro"], "model": "gpt-6.1-terra", "early": {"up": "", "newest": "accused"}}
            self.assertEqual(self.t.early_draft(body), {"error": "not translated"})


class AnotherIsAsked(unittest.TestCase):
    """At Pronto, Moderato and Lento, and for a language that Soniox does not write."""

    def left(self, b, call=None, text=ONE):
        """The server says of an answer that it only repeats what was said."""
        call = call or b.asked()[-1][0]
        b.do("line", call=call, line={"type": "final", "text": text, "as_said": True})
        b.do("end", call=call)

    def begun(self, **cfg):
        b = Cut(**cfg).settled()
        b.says(ONE)
        b.pass_(300)
        return b

    def test_the_backup_at_once(self):
        b = self.begun()
        first = b.asked()[0][0]
        self.left(b)
        self.assertEqual((b.whom(), [x[2].get("may_stay") for x in b.asked()], b.caps(), b.of("drop")), (["m", "b"], [None, True], [], [(first,)]))
        b.pass_(400)
        b.word("The Lord ")
        b.final("The Lord is my shepherd.")
        j = b.row()
        self.assertEqual((b.caps(), j["by"], j["late"]), (["The Lord is my shepherd."], "b", {"of": "m", "why": "not translated", "backup": 300}))
        b.pass_(20000)
        self.assertEqual((b.of("trouble"), b.of("failed"), b.due, b.p.pump.translating), ([], [], {}, False))      # it answered, and in time: the Model is well

    def test_two_of_one_mind_have_a_name_before_them(self):
        b = self.begun()
        self.left(b, text="Alexandru Ioan Cuza")
        b.final("Alexandru Ioan Cuza")                                           # the server was told that it may stay, and says nothing of it
        self.assertEqual((b.caps(), b.row()["by"], b.whom()), (["Alexandru Ioan Cuza"], "b", ["m", "b"]))

    def test_without_a_backup_the_model_once_more(self):
        b = self.begun(backups={})
        self.left(b)
        b.pass_(300)
        self.assertEqual((b.whom(), b.asked()[1][2]["may_stay"], b.caps()), (["m", "m"], True, []))
        b.final("The Lord is my shepherd.")
        self.assertEqual((b.caps(), b.row()["by"], b.row()["late"]), (["The Lord is my shepherd."], "m", {"of": "m", "why": "not translated", "again": 550}))

    def test_the_backup_fails_and_the_model_is_asked_once_more(self):
        """Its key was withdrawn, say (2026-12-31, on the day this was written)."""
        b = self.begun()
        self.left(b)
        b.pass_(200)
        b.do("line", call=b.asked()[-1][0], line={"type": "error", "error": "HTTP 401: invalid x-api-key"})
        b.pass_(300)
        self.assertEqual((b.whom(), [x[2].get("may_stay") for x in b.asked()], b.caps()), (["m", "b", "m"], [None, True, True], []))
        b.final("The Lord is my shepherd.")
        self.assertEqual((b.caps(), b.row()["by"], b.row()["late"]["why"]), (["The Lord is my shepherd."], "m", "not translated"))

    def test_one_that_is_out_already_is_waited_for(self):
        b = self.begun()
        b.pass_(800)                                                             # late, so it was asked for again
        first, again = (x[0] for x in b.asked())
        self.left(b, first)
        self.assertEqual((b.whom(), b.caps()), (["m", "m", "b"], []))
        b.final("The Lord is my shepherd.", again)
        self.assertEqual((b.caps(), b.row()["by"], len(b.of("drop"))), (["The Lord is my shepherd."], "m", 2))

    def test_the_next_is_the_models_again(self):
        b = self.begun()
        self.left(b)
        b.final("The Lord is my shepherd.")
        b.says(TWO)
        self.assertEqual((b.whom(), b.asked()[-1][2].get("may_stay")), (["m", "b", "m"], None))

    def test_words_that_are_in_the_language_already_may_stay(self):
        """The speaker went over to it in this moment."""
        for spoken, may in (("en", True), ("ro", None)):
            b = Cut().settled()
            row = b.p.live_row()
            row.j["src_lang"] = spoken
            b.p.pump.queue("The Lord is my shepherd.", row.seq, [], [], None, target="en")
            b.do("timer", name="nothing")                                        # what it asked for comes with the next thing that happens
            self.assertEqual([(x[2]["text"], x[2].get("may_stay")) for x in b.asked()], [("The Lord is my shepherd.", may)])

    def test_one_from_before_the_last_start_is_left_out(self):
        """It is not asked for again. Better a gap than words that nobody has translated."""
        b = self.begun()
        call = b.asked()[0][0]
        b.do("stop")
        b.do("start")
        b.do("open", base=0.0)
        self.left(b, call)
        self.assertEqual((b.whom(), b.caps()), (["m"], []))
        self.assertIn("not translated", b.of("failed")[-1][1])


if __name__ == "__main__":
    unittest.main()
