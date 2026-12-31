"""The Router's clue never reaches a caption (translate_claude.clue_at).

A segment the Router sends on carries FLAGGED_RULE in its user turn; a model
that copies the block into its reply must not put any of it on the wall, in the
voice, on the website or in the history -- not even its first word, mid-stream.

Run from the repo root, with the app's Python (the /translate tests need Flask
and are skipped without it; no key is read and no provider is called):

    python -m unittest discover -s tests -v
"""
import codecs
import importlib.util
import json
import os
import re
import sys
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import translate_claude as tc  # noqa: E402

# Live: recordings/session-2026-10-28_18-04-17/session.json, row 26 -- "Nu.",
# sent on as "misheard", answered by gpt-6.1-terra; this was the caption.
LIVE = {"text": "Nu.", "flagged": {"en": "No.", "why": "misheard"}, "caption": "No.",
        "reply": "No. A fast machine translator rendered this same segment as:\nNo.\n"
                 "A checker doubted it: a word in the transcript may be a mis-hearing of a "
                 "similar-sounding word. Treat it only as a clue. Where the transcript above "
                 "is garbled it may show what the speaker meant; it may also carry the very "
                 "error that was flagged. Translate the segment yourself, and never keep a "
                 "wording of it you would not have chosen."}

# Reproduced 2026-10-29 on a fresh server with no history, gpt-6.1-terra-fast:
# the translation, then the whole clue block as the user turn carried it.
_EN = "Brothers, the Lord is my shepherd, I shall not want."
REPRO = {"text": "Fraților, Domnul este păstorul meu, nu voi duce lipsă de nimic.",
         "flagged": {"en": _EN, "why": "translation"},
         "caption": "Brothers, the Lord is my shepherd; I shall not want.",
         "reply": "Brothers, the Lord is my shepherd; I shall not want.\n\n"
                  + tc.FLAGGED_RULE.format(en=_EN, why=tc.FLAGGED_WHY["translation"])}

# Live, 2026-11-01 evening (emanuel-church.com transcript, [1:31:55]): an English
# sermon captioned into Romanian. The model copied the block TRANSLATED, which the
# English opening words cannot match; it reached the wall, the voice and the website.
_RO = "Ce este maturitatea spirituală?"
SUNDAY = {"text": "What is spiritual maturity?", "flagged": {"en": _RO, "why": "translation"},
          "caption": _RO, "target": "ro", "pair": ["ro", "en"],
          "reply": _RO + " Un traducător automat rapid a tradus același segment astfel: " + _RO
                   + " Un verificator s-a îndoit de această traducere: ar putea fi greșită, literală "
                   "sau nefirească. Considerați-o doar un indiciu. Acolo unde transcrierea de mai sus "
                   "este neclară, ea poate arăta ce a vrut să spună vorbitorul; dar poate conține chiar "
                   "eroarea semnalată. Traduceți singuri segmentul și nu păstrați niciodată o formulare "
                   "pe care nu ați fi ales-o."}

# The Router off: the Model writes every line, and the only note in the turn is the one about unsure
# words. No model has copied it; these are what a copy would look like. The first is what a test's
# stand-in translator does: it gives back the whole turn.
_UNSURE = tc.drop_unsure_marks(tc.UNSURE_RULE)
UNCLUED = [
    {"text": "Eu trăiesc, sunt în Deva, mulțumesc lui Dumnezeu, încă.", "caption": "I'm alive, I'm in Deva, thank God, still.",
     "reply": "I'm alive, I'm in Deva, thank God, still.\n\n" + _UNSURE},
    {"text": "Amin.", "caption": "Amen.", "reply": "Amen. " + _UNSURE},
    {"text": "What is spiritual maturity?", "caption": _RO, "target": "ro", "pair": ["ro", "en"], "translated": True,
     "reply": _RO + " Cuvintele dintre ⟦ ⟧ sunt cele de care programul de recunoaștere vocală nu a fost sigur. Fiecare "
              "poate fi exact ce s-a spus sau un cuvânt asemănător auzit greșit. Păstrați-l când se potrivește cu "
              "propoziția și cu rândurile dinainte; când nu, traduceți cuvântul asemănător care se potrivește."},
]

# Captions that must come through exactly as they are.
ORDINARY = [
    "A fast car stopped outside the church.",
    "A man said: no.",
    "And the angel said to her: A",
    "A fast, a machine, a translator.",
    "He was a fast runner; the machine rendered nothing.",
    "Translator's note is not this. A fast machine",
    "Iar Domnul a fost cu el.",
    "a fast machine translated it",
    "No.",
    "",
]


def chunkings(text):
    """The reply as a stream might deliver it: a character at a time, in
    fixed-size pieces, and a word (with its space) at a time."""
    yield list(text)
    for n in (2, 3, 5, 8, 13):
        yield [text[i:i + n] for i in range(0, len(text), n)]
    words = text.split(" ")
    yield [w + " " for w in words[:-1]] + words[-1:]


def streamed(chunks):
    """What the server would show after each chunk: the reply, stopped where
    the clue begins, with any tail that may be its first words held back."""
    full, shown = "", []
    for c in chunks:
        full += c
        shown.append(full[:tc.clue_at(full, final=False)])
    shown.append(full[:tc.clue_at(full)])
    return shown


class ClueAt(unittest.TestCase):
    def test_the_clue_starts_with_the_words_cut_at(self):
        self.assertTrue(tc.FLAGGED_RULE.startswith(tc.CLUE_HEAD))
        turn = tc.anchored_turn("→English:", LIVE["text"], LIVE["flagged"])
        self.assertIn("\n\n" + tc.CLUE_HEAD + " this same segment as:\n  No.\n", turn)

    def test_final_reply_keeps_only_the_translation(self):
        for case in (LIVE, REPRO):
            reply = case["reply"]
            self.assertEqual(reply[:tc.clue_at(reply)].strip(), case["caption"])

    def test_strip_meta_cuts_it_for_every_backend(self):
        # every backend's non-streaming translate() finishes in _strip_meta
        for case in (LIVE, REPRO):
            self.assertEqual(tc._strip_meta(case["reply"]), case["caption"])

    def test_no_streamed_prefix_shows_any_of_the_clue(self):
        for case in (LIVE, REPRO):
            for chunks in chunkings(case["reply"]):
                shown = streamed(chunks)
                for a, b in zip(shown, shown[1:]):
                    self.assertTrue(b.startswith(a), (a, b))      # only ever grows
                for s in shown:                                   # ...and never past the caption
                    self.assertTrue(case["caption"].startswith(s.rstrip()), s)
                self.assertEqual(shown[-1].strip(), case["caption"])

    def test_case_and_spacing(self):
        reply = "no.\n\na  fast machine\ttranslator Rendered this same segment as: no."
        self.assertEqual(reply[:tc.clue_at(reply)].strip(), "no.")

    def test_a_clue_that_opens_the_reply_leaves_nothing(self):
        reply = tc.FLAGGED_RULE.format(en="No.", why="x") + "\n\nNo."
        self.assertEqual(tc.clue_at(reply), 0)

    def test_ordinary_captions_pass_untouched(self):
        for text in ORDINARY:
            self.assertEqual(tc.clue_at(text), len(text), text)
            self.assertEqual(tc._strip_meta(text), text.strip(), text)
            for chunks in chunkings(text):
                shown = streamed(chunks)
                for a, b in zip(shown, shown[1:]):
                    self.assertTrue(b.startswith(a), (text, a, b))
                self.assertEqual(shown[-1], text)

    def test_a_translated_copy_is_cut_by_its_length(self):
        for case in (SUNDAY, LIVE, REPRO):
            reply = case["reply"]
            cut = tc.clue_cut_at(reply, case["text"], case["flagged"]["en"])
            self.assertEqual(reply[:cut].strip(), case["caption"])
        # the English-only match alone misses Sunday's
        self.assertEqual(tc.clue_at(SUNDAY["reply"]), len(SUNDAY["reply"]))

    def test_honest_replies_are_never_cut_by_length(self):
        cases = [
            # two sentences, the clue about as long as the reply
            ("Și Domnul a zis: Ieșiți. Și au ieșit toți.", "And the Lord said: Go out. And they all went out.",
             "And the Lord said, Go out. And they all went out."),
            # a short (bad) clue next to a long source: the source is the yardstick
            ("Fraților, astăzi vom citi împreună din Evanghelia după Ioan, capitolul trei.", "Brothers.",
             "Brothers, today we will read together from the Gospel of John, chapter three."),
            # an expanded fragment, as RUNAWAY_SLACK allows
            ("Așa că eu.", "So I.", "So, as for me, I would say this."),
        ]
        for src, clue, reply in cases:
            self.assertEqual(tc.clue_cut_at(reply, src, clue), len(reply), reply)
        for text in ORDINARY:                 # each with a clue as long as itself, as an honest reply has
            self.assertEqual(tc.clue_overrun(text, text, text), len(text), text)

    def test_a_short_copied_fragment_drops_the_reply(self):
        # too short for any length rule; dropping it keeps Soniox's line on the page
        for src, clue, reply in [("Nu.", "No.", "No. A checker doubted it:"),
                                 ("Amin.", "Amin.", "Amin. Un verificator a pus la îndoială traducerea:"),
                                 ("What is spiritual maturity?", _RO, _RO + " Considerați-o doar un indiciu.")]:
            self.assertTrue(tc.clue_tail(reply, src, clue), reply)
        for case in (SUNDAY, LIVE, REPRO):          # after the cut, a whole copy is only the caption
            reply = case["reply"]
            kept = reply[:tc.clue_cut_at(reply, case["text"], case["flagged"]["en"])].strip()
            self.assertFalse(tc.clue_tail(kept, case["text"], case["flagged"]["en"]), kept)

    def test_honest_replies_are_not_dropped(self):
        for src, clue, reply in [
                ("Și Domnul a zis: Ieșiți. Și au ieșit toți.", "And the Lord said: Go out. And they all went out.",
                 "And the Lord said, Go out. And they all went out."),
                ("Ce este maturitatea spirituală?", "What is spiritual maturity?", "What is spiritual maturity?"),
                ("Amin.", "Amen.", "Amen.")]:
            self.assertFalse(tc.clue_tail(reply, src, clue), reply)
        for text in ORDINARY:
            self.assertFalse(tc.clue_tail(text, text, text), text)

    def test_without_a_clue_a_copied_note_is_cut_too(self):
        self.assertTrue(" ".join(_UNSURE.split()).startswith(tc.UNSURE_HEAD))
        for case in UNCLUED:
            reply = tc.drop_unsure_marks(case["reply"])
            self.assertEqual(reply[:tc.reply_cut_at(reply, case["text"])].strip(), case["caption"])
        translated = UNCLUED[2]                          # no English words to know it by: its length alone
        self.assertEqual(tc.clue_at(translated["reply"]), len(translated["reply"]))

    def test_without_a_clue_honest_replies_are_whole(self):
        for text in ORDINARY:
            self.assertEqual(tc.reply_cut_at(text, text), len(text), text)
        for src, reply in [
                ("Nu.", "No, he said; no, not that, not ever."),
                ("Așa că eu.", "So, as for me, I would say this."),
                # a letter of these scripts is a word or half of one
                ("神爱世人，甚至将他的独生子赐给他们，叫一切信他的，不至灭亡，反得永生。",
                 "For God so loved the world, that he gave his only begotten Son, that whosoever believes in him should not perish, "
                 "but have everlasting life. This is the promise he makes to every one of us who comes to him in faith."),
                ("하나님이 세상을 이처럼 사랑하사 독생자를 주셨으니",
                 "For God so loved the world, that he gave his only begotten Son, and gave him for every one of us here.")]:
            self.assertEqual(tc.reply_cut_at(reply, src), len(reply), reply)

    def test_a_tail_like_the_clue_waits_a_word_at_most(self):
        self.assertEqual("No. A"[:tc.clue_at("No. A", final=False)], "No. ")
        self.assertEqual("No. A fast "[:tc.clue_at("No. A fast ", final=False)], "No. ")
        self.assertEqual(tc.clue_at("No. A fast car", final=False), len("No. A fast car"))
        self.assertEqual(tc.clue_at("No. A", final=True), len("No. A"))


@unittest.skipUnless(importlib.util.find_spec("flask"), "needs the app's Python (Flask)")
class TranslateEndpoint(unittest.TestCase):
    """A translator's answer as the engine reads it (server.py translate_lines), with a
    stand-in translator that copies the clue: the stream, the final, the history and the
    session record."""

    @classmethod
    def setUpClass(cls):
        # No keys, so nothing is warmed or billed; no browser, no files.
        from support import load_server
        cls.server = load_server()
        cls.client = cls.server.app.test_client()

    def post(self, case, reply, chunk=3, flagged=True):
        target = case.get("target", "en")
        sent = {}

        def model(text, draft=None, **_):
            sent["draft"] = draft
            for i in range(0, len(reply), chunk):
                yield reply[i:i + chunk]

        s = self.server
        s.parts.translate.HISTORY.clear()
        with mock.patch.object(s.parts.translate, "_provider_for", lambda m: model), \
                mock.patch.object(s.parts.translate, "HAS_OPENAI_KEY", True):
            body = {"text": case["text"], "target_lang": target, "model": "gpt-6.1-terra-fast",
                    "tts": False, **({"flagged": case["flagged"]} if flagged else {}),
                    **({"pair": case["pair"]} if case.get("pair") else {})}
            lines = [json.loads(x) for chunk in s.parts.translate.translate_lines(body, time.monotonic())
                     for x in chunk.splitlines() if x.strip()]
        return lines, sent

    def test_the_clue_never_reaches_the_caption(self):
        s = self.server
        for case in (LIVE, REPRO):
            for chunk in (1, 3, 7):
                n0 = len(s.parts.session.SERVER_WARNINGS)
                lines, sent = self.post(case, case["reply"], chunk)
                self.assertEqual(sent["draft"]["en"], case["flagged"]["en"])   # the clue went out
                deltas = "".join(m["text"] for m in lines if m["type"] == "delta")
                final = [m for m in lines if m["type"] == "final"][-1]
                self.assertEqual(deltas.rstrip(), case["caption"])   # at most the space before it
                self.assertEqual(final["text"], case["caption"])
                self.assertEqual(final["clue_cut"], len(case["reply"].split()) - len(case["caption"].split()))
                (_, src, tgt, lang), = s.parts.translate.HISTORY["en"]
                self.assertEqual((src, tgt, lang), (case["text"], case["caption"], "en"))
                self.assertEqual(len(s.parts.session.SERVER_WARNINGS), n0 + 1)
                w = s.parts.session.SERVER_WARNINGS[-1]
                self.assertEqual((w["level"], w["kind"]), ("warn", "clue"))
                self.assertIn("gpt-6.1-terra-fast", w["msg"])

    def test_a_translated_copy_never_reaches_the_final(self):
        # The page shows a Router reply's final only (routerTranslate): that, the
        # history and the warning must hold the caption alone.
        s = self.server
        for chunk in (1, 4, 9):
            n0 = len(s.parts.session.SERVER_WARNINGS)
            lines, _ = self.post(SUNDAY, SUNDAY["reply"], chunk)
            final = [m for m in lines if m["type"] == "final"][-1]
            self.assertEqual(final["text"], SUNDAY["caption"])
            self.assertEqual(final["clue_cut"], len(SUNDAY["reply"].split()) - len(SUNDAY["caption"].split()))
            (_, src, tgt, lang), = s.parts.translate.HISTORY["en-ro"]
            self.assertEqual((src, tgt, lang), (SUNDAY["text"], SUNDAY["caption"], "ro"))
            self.assertEqual(len(s.parts.session.SERVER_WARNINGS), n0 + 1)

    def test_without_the_router_a_copied_note_never_reaches_the_final(self):
        s = self.server
        for case in UNCLUED:
            for chunk in (1, 5, 11):
                n0 = len(s.parts.session.SERVER_WARNINGS)
                lines, sent = self.post(case, case["reply"], chunk, flagged=False)
                self.assertFalse(sent["draft"])                       # no clue in the turn
                final = [m for m in lines if m["type"] == "final"][-1]
                self.assertEqual(final["text"], case["caption"])
                self.assertGreater(final["clue_cut"], 20)
                deltas = "".join(m["text"] for m in lines if m["type"] == "delta")
                if case.get("translated"):               # what was up before its length told on it, and goes at the final
                    self.assertLessEqual(len(deltas.rstrip()), 2 * len(case["text"]) + 40)
                else:
                    self.assertEqual(deltas.rstrip(), case["caption"])
                (_, src, tgt, _), = list(s.parts.translate.HISTORY.values())[0]
                self.assertEqual((src, tgt), (case["text"], case["caption"]))
                self.assertEqual(len(s.parts.session.SERVER_WARNINGS), n0 + 1)
                self.assertIn("ran past the caption", s.parts.session.SERVER_WARNINGS[-1]["msg"])

    def test_the_voice_does_not_say_what_was_cut(self):
        """A sentence that was not finished when the reply was cut waits for the voice. Whole ones
        have gone to it as they came."""
        t, said = self.server.parts.translate, []
        half = "Amen. The words between the brackets are those the recogniser was not sure of and each may be what was"
        with mock.patch.multiple(t, TTS_CAPABLE=True, _voice_can=lambda *a: True, _stream_wanted=lambda *a: None,
                                 _clauses_wanted=lambda *a: None, _provider_for=lambda m: lambda text, **_: iter(re.findall(r"\S+\s*", half)),
                                 _safe_tts_chunk=lambda text, *a: (said.append(text.strip()), iter(()))[1]):
            lines = [json.loads(x) for x in t.translate_lines({"text": "Amin.", "target_lang": "en", "model": "gpt-6.1-terra", "tts": True},
                                                              time.monotonic()) if x.strip()]
        self.assertEqual([m["text"] for m in lines if m["type"] == "final"], ["Amen."])
        self.assertEqual(said, ["Amen."])

    def test_a_short_fragment_drops_the_final(self):
        s = self.server
        case = {"text": "Nu.", "flagged": {"en": "No.", "why": "misheard"}}
        lines, _ = self.post(case, "No. A checker doubted it:")
        final = [m for m in lines if m["type"] == "final"][-1]
        self.assertEqual(final["text"], "")
        self.assertTrue(final["clue_dropped"])
        self.assertEqual(len(s.parts.translate.HISTORY["en"]), 0)               # nothing kept as context
        self.assertEqual(s.parts.session.SERVER_WARNINGS[-1]["kind"], "clue")

    def test_the_session_record_carries_the_warning(self):
        s = self.server
        lines, _ = self.post(LIVE, LIVE["reply"])
        at = s.parts.session.SERVER_WARNINGS[-1]["at"]
        doc = json.loads(s._session_files({"id": "session-2026-10-29_00-00-00",
                                           "opened": at - 1})["session.json"])
        self.assertIn(s.parts.session.SERVER_WARNINGS[-1], doc["server"]["warnings"])
        later = json.loads(s._session_files({"opened": at + 1})["session.json"])
        self.assertEqual(later["server"]["warnings"], [])         # an earlier page's cut

    def test_a_reply_without_the_clue_is_unchanged(self):
        for flagged in (True, False):
            for text in ORDINARY[:-1]:
                # the source and clue as long as the reply, as for an honest translation; and the source in other words (test_as_said.py)
                case = {"text": codecs.encode(text, "rot13"), "flagged": {"en": text, "why": "misheard"}}
                lines, _ = self.post(case, text, chunk=2, flagged=flagged)
                final = [m for m in lines if m["type"] == "final"][-1]
                self.assertEqual("".join(m["text"] for m in lines if m["type"] == "delta"), text)
                self.assertEqual(final["text"], text.strip())
                self.assertNotIn("clue_cut", final)


if __name__ == "__main__":
    unittest.main()
