"""Which words each caption is a translation of, and where a packet of the voice ends in it (aron/pipeline/packets.py):
what the operator's rows are made from (app/static/shared/pairs.js, tests/js/pairs.test.js)."""
import json
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "scripts"), os.path.dirname(os.path.abspath(__file__))):
    sys.path.insert(0, _p)
import languages                                                      # noqa: E402
import voice_clauses                                                  # noqa: E402
from aron import js, tts                                              # noqa: E402
from aron.pipeline import packets                                     # noqa: E402
from test_pipeline import EN, HU, RO, Placed, timed, xl               # noqa: E402

THREE = dict(langs=["ro", "en", "hu"], model="none-fast")


def cell(b, n, lang):
    j = b.p.lines[n - 1]
    return j if j.get("lang") == lang else j["more"][lang]


def reads(b, lang):
    """[(caption, where its words began, the ends of the voice's packets in it)] of a language."""
    out = []
    for j in b.p.lines:
        h = j if j.get("lang") == lang else (j.get("more") or {}).get(lang) or {}
        at = 0
        for p in h.get("packets", ()):
            out.append((h["tgt"][at:at + p["len"]], p["of"], p.get("ends", [])))
            at += p["len"] + 1
    return out


class TheRule(unittest.TestCase):
    TEXTS = ["Joy.", "He is good. And then he", "“Come after me.” And he asks:", "Yes. Amen. So", "at 3.5 of them", "Dr. Smith said",
             "Dit-il : « Viens. » Puis", "क्या है। और", "no end", "", "Who? “You…", "他来了。", "He said “no.”"]

    def test_the_marks_are_the_voices(self):
        self.assertEqual(packets.ENDS, languages.SENTENCE_ENDS)
        self.assertTrue(all(packets._CLAUSE.search("x" + m) for m in languages.CLAUSE_ENDS))

    def test_a_caption_is_divided_where_it_is_handed_to_the_voice(self):
        for text in self.TEXTS:
            whole, _ = tts._split_complete_sentences(text)
            self.assertEqual(packets.sentences(text), len(whole), text)
            self.assertEqual(bool(whole) and len(whole) == len(text), bool(voice_clauses.SENT_END.search(text)), text)

    def test_where_the_sentence_ended_in_what_was_said(self):
        self.assertEqual(packets.across("He is good. And then", [11], "Este bun. Și apoi", [0, 1, 2, 3]), [[11, 1]])
        self.assertEqual(packets.across("Yes. No. And", [4, 8], "Da. Nu. Și", [0, 1, 2]), [[4, 0], [8, 1]])
        # A comma, where the other language has a full stop near there; nothing, where nothing shows it.
        self.assertEqual(packets.across("in prayer. Then he went", [10], "în rugăciune, apoi s-a dus", [0, 1, 2, 3, 4]), [[10, 1]])
        self.assertEqual(packets.across("that. Then we have it", [5], "aceea apoi avem dovada", [0, 1, 2, 3]), [])
        self.assertEqual(packets.across("Yes. It is good and right.", [4], "Este bun și drept. Da", [0, 1, 2, 3, 4]), [])
        self.assertEqual(packets.across("God loves. He gave", [10], "神爱世人。他赐给", [0, 0, 1, 1, 1, 2, 3, 4]), [[10, 1]])
        self.assertEqual(packets.across("One. Two", [4], "Una. Două", [0]), [])          # places of other words


class WhereWordsStand(unittest.TestCase):
    def test_a_row_has_where_its_words_began_and_a_caption_where_its_own_did(self):
        """A caption of two halves of rows: kept with the row its last word is in, it says that it began in the one before."""
        b = Placed(**THREE, pace=2)                                           # whose comma, after six words, ends no unit
        b.do("soniox", msg={"tokens": timed("Nu voi duce lipsă de nimic, niciodată.", 1000) + timed("Apoi", 5000)}, audio=(6000, 0))
        b.do("lane_soniox", lang="en", msg={"tokens": timed("Nu voi duce lipsă", 1000) + xl("I shall not want")}, audio=(6000, 0))
        b.do("lane_soniox", lang="en", msg={"tokens": timed("de nimic, niciodată. Apoi", 2200) + xl("for anything, ever. Then")}, audio=(6000, 0))
        b.do("timer", name="idle"); b.do("timer", name="idle")
        self.assertEqual(b.p.lines[0]["at"][:7], [1000, 1300, 1600, 1900, 2200, 2500, 2800])
        self.assertEqual(reads(b, "en"), [("I shall not want", [1000, 1900], []), ("for anything, ever. Then", [2200, 3100], [19])])
        self.assertEqual([len(cell(b, n, "en")["packets"]) for n in (1, 2)], [1, 1])
        self.assertEqual(cell(b, 2, "en")["packets"][0]["mid"], [[19, 2800]])       # "niciodată." began there

    def test_whoever_makes_the_captions(self):
        one = Placed(model="none-fast")                                       # a pair's one stream: its segments are the rows
        one.says(0)
        one.says(1)
        self.assertEqual(reads(one, "en"), [(EN[0], [1000, 1900], [len(EN[0])]), (EN[1], [4000, 5500], [len(EN[1])])])
        self.assertEqual([p["at"] for p in one.p.lines], [[1000, 1300, 1600, 1900], [4000, 4300, 4600, 4900, 5200, 5500]])
        b = Placed()                                                          # a Model: the second caption is of two rows
        b.says(0)
        b.says(1)
        b.says(2)
        b.final(EN[0])
        b.final(" ".join(EN[1:]))
        self.assertEqual(reads(b, "en"), [(EN[0], [1000, 1900], [len(EN[0])]), (" ".join(EN[1:]), [4000, 8200], [len(" ".join(EN[1:]))])])
        self.assertEqual(b.p.lines[2]["joined"], 2)

    def test_the_router_names_who_and_the_words_are_the_same(self):
        b = Placed(router=True)
        b.says(0)
        b.answer({"route": True, "why": "misheard"})
        b.answer({"text": "The Lord is my Shepherd."})
        self.assertEqual({k: v for k, v in b.p.lines[0]["packets"][0].items()},
                         {"cap": "s1", "of": [1000, 1900], "len": 24, "by": "gpt-6-sol-fast", "ends": [24]})

    def test_the_words_being_heard_where_a_caption_may_have_some_already(self):
        b = Placed(**THREE)
        b.do("soniox", msg={"tokens": timed("Domnul este", 1000)}, audio=(2000, 0))
        self.assertEqual(b.of("live")[-1], (1, " Domnul este", "", {"at": [1000, 1300]}))
        one = Placed(model="none-fast")                                       # there, never
        one.do("soniox", msg={"tokens": timed("Domnul este", 1000)}, audio=(2000, 0))
        self.assertEqual(one.of("live")[-1], (1, " Domnul este", ""))

    def test_they_go_on_through_every_start(self):
        """In the page's audio they begin anew: a caption of the second part went beside words of the first."""
        b = Placed(model="none-fast")
        b.says(1)
        b.do("stop")
        b.do("start")
        b.opens(0.0)
        b.says(0)
        first, second = b.p.lines[0]["at"], b.p.lines[1]["at"]
        self.assertEqual(second[0] - first[-1], 60_000 + 1000)
        self.assertEqual(b.p.lines[1]["packets"][0]["of"], [second[0], second[-1]])

    def test_a_translation_on_its_way_as_stop_and_start_are_pressed(self):
        """Its words were said before the Start. Told by the clock of after it, they stood a minute and more further on,
        and once the service came there the words said then went beside this caption."""
        b = Placed()
        b.says(0)
        b.do("stop")
        b.do("start")
        b.opens(0.0)
        b.final(EN[0])
        self.assertEqual((b.p.lines[0]["at"], b.p.lines[0]["packets"][0]["of"]), ([1000, 1300, 1600, 1900], [1000, 1900]))

    def test_heard_again_they_are_where_they_are_heard_now(self):
        b = Placed(**THREE)
        b.says(0)
        b.do("set", langs=["en"], model="none-fast")
        b.do("lost")
        b.do("open", base=0.0)
        b.do("soniox", msg={"tokens": timed(RO[0], 1200) + xl(EN[0])}, audio=(4000, 0))
        self.assertEqual([(j["at"], j["packets"][0]["of"]) for j in b.p.lines if j.get("tgt")], [([1200, 1500, 1800, 2100], [1200, 2100])])

    def test_a_script_without_spaces_has_its_characters(self):
        b = Placed(langs=["en"], model="none-fast", heard=["zh", "en"])
        toks = [{"text": x, "is_final": True, "language": "zh", "start_ms": 1000 + 200 * k, "end_ms": 1150 + 200 * k} for k, x in enumerate(["神爱", "世人", "。"])]
        b.do("soniox", msg={"tokens": toks + xl("God loves the world.")}, audio=(3000, 0))
        j = b.p.lines[0]
        self.assertEqual((j["src"], j["at"], j["upto"]), ("神爱世人。", [1000, 1000, 1200, 1200, 1200], [1, 2, 3, 4, 5]))

    def test_nothing_where_the_streams_do_not_say(self):
        b = Placed(model="none-fast")
        b.p.placed = False
        b.p.keep(b.p.lines and b.p.lines[0] or {}, None, "en", "One", "s1", [1])
        self.assertEqual(len(b.p.packets._of), 0)

    def test_set_right_or_corrected_it_ends_where_it_did(self):
        b = Placed()
        b.says(0)
        b.final("The Lord is good. He is my")
        self.assertEqual(reads(b, "en")[0][2], [17])
        b.do("edit", cap="s1", text="The Lord is very good. He is my")
        self.assertEqual(reads(b, "en"), [("The Lord is very good. He is my", [1000, 1900], [22])])


class TheVoicesPackets(unittest.TestCase):
    """The voice says where it cut (aron/tts.py on_clip), and the rows end there."""

    def two(self, *texts):
        q, into = packets.Packets(), {}
        for k, t in enumerate(texts):
            q.add(into, f"row{k}", f"s{k}", t, "en", [100 * k, 100 * k + 50], "Una două")
        return q, [p for p in into["packets"]]

    def test_at_a_comma_and_on_through_a_full_stop(self):
        q, (a, b, c) = self.two("If you love someone,", "you show it. Not", "with words.")
        self.assertEqual([p.get("ends") for p in (a, b, c)], [None, [12], [11]])
        self.assertEqual(q.clip([["s0", 0, 20]]), ["row0"])                      # the long sentence was due: cut at its comma
        self.assertEqual(q.clip([["s1", 0, 12]]), [])                            # as was thought
        self.assertEqual(q.clip([["s1", 13, 3], ["s2", 0, 11]]), [])
        self.assertEqual([p.get("ends") for p in (a, b, c)], [[20], [12], [11]])

    def test_a_clip_told_before_the_caption_is_there(self):
        """A translator's voice begins with its first sentence; the caption is told at its last word."""
        q, into = packets.Packets(), {}
        self.assertEqual(q.clip([["s1", 0, 5]]), [])
        q.clip([["s1", 6, 5]])
        q.add(into, "row", "s1", "Amen. Amen. A first", "en", [0, 100, 200], "Amin. Amin. Un")
        self.assertEqual((into["packets"][0]["ends"], into["packets"][0]["mid"]), ([5, 11], [[5, 0], [11, 100]]))

    def test_a_row_nobody_says_ends_somewhere_too(self):
        """At a clause once it is long. Of a language that the voice says, that is the voice's to decide."""
        eight = "one two three four five six seven eight,"
        for said in (False, True):
            q, into = packets.Packets(), {}
            for k in range(6):
                q.add(into, k, f"s{k}", eight, "en")
                if said and k == 0:
                    q.clip([["s0", 0, len(eight)]])
            self.assertEqual([p.get("ends", []) != [] for p in into["packets"]], [True] + [False] * 5 if said else [False] * 4 + [True, False])

    def test_the_voice_tells_each_clip_it_cuts(self):
        told, clock = [], [0.0]
        v = voice_clauses.ClauseVoice(clock=lambda: clock[0], ticker=False, on_cut=told.append)
        push = lambda text, of, **kw: v.push(text, ("v", "m", "en"), 0, of=of, **kw)      # noqa: E731
        push("If you love someone,", ("s1", 0), due=9)
        push("you show it.", ("s2", 0), due=11)
        push("Not with", ("s2", 13), due=11)
        clock[0] = 20
        v.flush_idle()
        self.assertEqual(told, [[("s1", 0, 20), ("s2", 0, 12)], [("s2", 13, 8)]])
        push("And who", None)                                                 # from nobody's caption: nothing to tell
        clock[0] = 40
        v.flush_idle()
        self.assertEqual(len(told), 2)

    def test_a_caption_goes_to_it_in_its_parts_and_each_clip_says_where_it_begins(self):
        cut = []
        with mock.patch.object(tts, "on_clip", cut.append), mock.patch.object(tts, "_voice_can", lambda *a: True), \
                mock.patch.object(tts, "synthesize_stream", lambda text, **kw: iter([b"x", b"y"])), \
                mock.patch.object(tts, "_fit", lambda part, clip, lang, mode: (clip, {}, None)), \
                mock.patch.object(tts, "_OUT_VOICES", {}), mock.patch.object(tts.VOICE_PICK, "pick", lambda p, v: (v or "a", "asked")), \
                mock.patch.object(tts.VOICE_PICK, "used", lambda *a: None), mock.patch.object(tts, "_clauses_wanted", lambda d, o: 0.0):
            pushed = tts._speak_push({"text": "He is good.  And then he went", "seg": "s7", "target_lang": "en", "tts_provider": "soniox"}, 0)
            tts.out_voice("").clauses._cut("pause")
            lines = [json.loads(x) for x in tts._speak_lines(pushed)]
        self.assertEqual(cut, [[("s7", 0, 11)], [("s7", 13, 16)]])
        first = [x for x in lines if x.get("text")]
        self.assertEqual([(x["text"], x["from"]) for x in first], [("He is good.", 0), ("And then he went", 13)])
        self.assertEqual(js.length("He is good.  "), 13)
        with mock.patch.object(tts, "on_clip", mock.Mock(side_effect=RuntimeError("no"))), mock.patch("builtins.print"):
            tts._clip_cut([("s1", 0, 3)])                                     # the clip is said all the same


if __name__ == "__main__":
    unittest.main()
