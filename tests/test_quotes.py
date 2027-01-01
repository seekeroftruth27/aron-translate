"""Quotation marks across captions, and the Router's pronoun question.

  - the translator's marks follow the source line (aron/pipeline/quotes.py,
    follow_source), on the lines that went wrong on 2026-11-15;
  - the quotation judge's wall edit (close_back): the closing mark moves to the
    caption before, and the late one is dropped;
  - router_gate.quote_check and decide()'s "pronoun" reason;
  - the server's quotation judge and /caps without a key.

No key is read, no provider called.

    python -m unittest discover -s tests -v
"""
import json
import os
import sys
import unittest
from unittest import mock

from support import load_server, need_flask

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, ROOT)
import router_gate as rg  # noqa: E402
from aron import js  # noqa: E402
from aron.pipeline import quotes  # noqa: E402
from aron.pipeline.model import Cap, Row  # noqa: E402


class Shown:
    """A caption shown: the one before it, the quotation open as it came, whether it shut
    that, and whether the judge would be asked about it."""

    def __init__(self, cap, was, prev, shut, asked):
        self.cap, self.was, self.prev, self.shut, self.asked = cap, was, prev, shut, asked

    @property
    def text(self):
        return self.cap.text


class Wall:
    """Captions as the pipeline shows them: each fixed, then bound, and whether the judge
    would be asked about it (an open quotation still open after it, or shut by it)."""

    def __init__(self):
        self.logs, self.n, self.last = [], 0, None
        self.q = quotes.Quotes(self.edit, lambda level, text: self.logs.append(text))

    def edit(self, cap, fn):
        now = js.one_space(fn(cap.text))
        changed, cap.text = now != cap.text, now
        return changed

    def show(self, text, lang="en"):
        was, prev = self.q.open, self.last
        text = self.q.fix(text, lang)
        self.n += 1
        cap = self.last = Cap(self.n, Row(self.n, {}, 0), lang, text)
        self.q.bind(cap)
        return Shown(cap, was, prev, self.q.shut, bool(was and (self.q.open is was or self.q.shut)))

    def close_back(self, c, qin):
        self.q.close_back(c.was, c.prev, c.cap, c.shut, qin)


class FollowTheSource(unittest.TestCase):
    """A Router-sent line keeps only the quotation marks reaching past it that its
    source has; 2026-11-15's lines (session rows in the comments)."""

    def follow(self, tgt, src, lang="en"):
        return quotes.follow_source(tgt, src, lang)

    def test_an_opener_the_source_lacks_goes(self):            # 427
        self.assertEqual(self.follow("The blind man answered Him, “Rabboni,", "Rabunii i-a răspuns orbul:"),
                         "The blind man answered Him, Rabboni,")
        self.assertEqual(self.follow("și spune: „fără speranță", "and says without hope", "ro"),   # 527
                         "și spune: fără speranță")

    def test_a_closer_the_source_lacks_goes(self):             # 2242, 481
        self.assertEqual(self.follow("until he has settled the matter today.”",
                                     "până nu va sfârși lucrul chiar azi,"),
                         "until he has settled the matter today.")
        self.assertEqual(self.follow("împreună cu Hristos.”", "together with Christ.", "ro"), "împreună cu Hristos.")

    def test_the_sources_closer_comes_back(self):              # 487: a hymn verse left open for 60 words
        self.assertEqual(self.follow("for Him to soothe.", "să nu o aline.»"), "for Him to soothe.”")
        self.assertEqual(self.follow("for Him to soothe.", 'să nu o aline."'), "for Him to soothe.”")

    def test_its_own_quotation_inside_the_line_stays(self):
        for tgt, src in (("“My dear daughters,” Naomi says to them,", "Dragele mele fete, îi spune Naomi,"),   # 1859
                         ("“There is no God.”", 'că nu este Dumnezeu."'),                                   # 1527
                         ("you can also find “special donation”", "mai găsiți donație specială")):           # 2383
            self.assertEqual(self.follow(tgt, src), tgt)

    def test_marks_the_source_has_stay(self):
        self.assertEqual(self.follow("“If a wicked servant who says in his heart:",
                                     '"Dacă un rob rău care zice în inima lui:'),
                         "“If a wicked servant who says in his heart:")
        # a closer the source has at the start of its line is not moved
        self.assertEqual(self.follow("We see here, further on,", "» Vedem aici, mai departe,"),
                         "We see here, further on,")



class EachLanguagesMarks(unittest.TestCase):
    """fix writes each language's own quotation marks, whichever the writer typed, and
    keeps tracking them across captions."""

    def setUp(self):
        self.w = Wall()

    def fix(self, text, lang):
        return self.w.q.fix(text, lang)

    def test_one_style_per_language(self):
        for lang, want in (("en", "He said: “Lord, have mercy!”"), ("ro", "He said: „Lord, have mercy!”"),
                           ("de", "He said: „Lord, have mercy!“"), ("fr", "He said: «Lord, have mercy!»"),
                           ("ja", "He said: 「Lord, have mercy!」"), ("pt", "He said: “Lord, have mercy!”"),
                           ("be", "He said: «Lord, have mercy!»"), ("fa", "He said: «Lord, have mercy!»")):
            for typed in ('He said: "Lord, have mercy!"', "He said: “Lord, have mercy!”",
                          "He said: «Lord, have mercy!»", "He said: „Lord, have mercy!“"):
                self.assertEqual(self.fix(typed, lang), want, (lang, typed))

    def test_slovenian_has_them_the_other_way_round(self):
        self.assertEqual(self.fix("Rekel je: »Pridite k meni.«", "sl"), "Rekel je: “Pridite k meni.”")
        self.assertEqual(self.w.show("Rekel je: »Pridite", "sl").text, "Rekel je: “Pridite")
        self.assertEqual(self.w.show("k meni.«", "sl").text, "k meni.”")
        self.assertEqual(quotes.follow_source("»Pridite k meni", "Veniți la mine", "sl"), "Pridite k meni")

    def test_french_spacing_is_kept(self):
        self.assertEqual(self.fix("Il dit : « Seigneur, aie pitié ! »", "fr"), "Il dit : « Seigneur, aie pitié ! »")

    def test_a_german_quotation_across_captions(self):
        self.assertEqual(self.w.show("Er sagt: „Herr, erbarme dich", "de").text, "Er sagt: „Herr, erbarme dich")
        c = self.w.show("über mich.“ Und dann", "de")
        self.assertEqual((c.text, c.asked, c.shut), ("über mich.“ Und dann", True, True))
        self.assertIsNone(self.w.q.open)
        # and a closer with nothing open is still dropped
        self.assertEqual(self.fix("über mich.“", "de"), "über mich.")



class JudgeClosesBack(unittest.TestCase):
    """What the pipeline does with the judge's "close": the caption before gets the
    closing mark, and the newest loses the late one."""

    def setUp(self):
        self.w = Wall()

    def test_commentary_after_a_question(self):
        # 10:07:24: Mark 10:51, then four lines of his own inside the quotation
        show = self.w.show
        show("Further on, the Lord Jesus tells him:")
        b = show("“What do you want me to do to you?")
        c = show("Do you think the Lord Jesus did not know the trouble")
        self.assertTrue(c.asked)
        self.w.close_back(c, 0.22)
        self.assertEqual(b.text, "“What do you want me to do to you?”")
        self.assertEqual(c.text, "Do you think the Lord Jesus did not know the trouble")
        self.assertIsNone(self.w.q.open)
        # the recogniser's closer, three captions on, now has nothing to close
        self.assertEqual(show("and problem of everyone this morning.”").text, "and problem of everyone this morning.")
        self.assertFalse(show("A verse from a hymn says:").asked)

    def test_the_late_closer_moves_back(self):
        # 2026-11-15 morning, Ruth 1:15: the closer landed after his comment
        show = self.w.show
        show("but Naomi said to Ruth:")
        b = show("“Look, your sister-in-law has come back.")
        c = show("Once again, Naomi tests Ruth's faithfulness.”")
        self.assertTrue(c.asked)
        self.assertTrue(c.shut)
        self.w.close_back(c, 0.01)
        self.assertEqual(b.text, "“Look, your sister-in-law has come back.”")
        self.assertEqual(c.text, "Once again, Naomi tests Ruth's faithfulness.")

    def test_in_french_too(self):
        b = self.w.show("Il dit : « Seigneur, aie pitié de moi", "fr")
        c = self.w.show("Et puis il ajoute »", "fr")
        self.assertTrue(c.asked)
        self.w.close_back(c, 0.1)
        self.assertEqual(b.text, "Il dit : « Seigneur, aie pitié de moi»")
        self.assertEqual(c.text, "Et puis il ajoute")

    def test_an_opener_with_nothing_after_it_is_taken_back(self):
        b = self.w.show("and he says: “")
        c = self.w.show("we will go through a few passages")
        self.w.close_back(c, 0.1)
        self.assertEqual(b.text, "and he says:")

    def test_not_asked_without_an_open_quotation(self):
        self.w.show("“Blessed be the Lord!”")
        self.assertFalse(self.w.show("Amen.").asked)
        # a caption that opens a new quotation takes the old one back instead
        self.w.show("“They arrived in Jericho")
        self.assertFalse(self.w.show("“Jesus, son of David, have mercy on me!”").asked)


class QuoteCheck(unittest.TestCase):
    LINES = [{"ro": "Mai departe, Domnul Iisus îi spune:", "en": "Further on, the Lord Jesus tells him:"},
             {"ro": "«Ce vrei să-ți fac?", "en": "“What do you want me to do to you?"},
             {"ro": "Crezi că Domnul Iisus nu a știut necazul", "en": "Do you think the Lord Jesus did not know"}]

    def check(self, answers):
        seen = []

        def ask(text, qs, timeout, line):
            self.assertEqual(line, "Quotations")             # in the costs, and on whose key it is
            seen.append((text, [q["name"] for q in qs]))
            if isinstance(answers, Exception):
                raise answers
            return answers
        with mock.patch.object(rg, "_ask", ask):
            return rg.quote_check(self.LINES, 1), seen

    def test_the_preachers_own_words_close_it(self):
        out, seen = self.check({"qin": 0.22})
        self.assertEqual((out["act"], out["qin"]), ("close", 0.22))
        text, names = seen[0]
        self.assertEqual(names, ["qin"])
        self.assertEqual([l.split("]")[0] for l in text.splitlines()], ["[earlier", "[QUOTE OPENS", "[NEWEST"])

    def test_still_quoted_or_no_answer_leaves_it(self):
        self.assertEqual(self.check({"qin": 0.9})[0]["act"], "")
        self.assertEqual(self.check({})[0]["act"], "")
        out = self.check(TimeoutError())[0]
        self.assertEqual((out["act"], out["qin"]), ("", None))


class Pronoun(unittest.TestCase):
    PASS = {"v": 0.1, "sens": 0.0, "sl": 0.1}

    def decide(self, en, answers, div=0.5, ro="ca să-și reverse harul peste noi toți", src="ro", tgt="en"):
        seen = []

        def ask(text, qs, timeout):
            seen.append(([q["name"] for q in qs], qs, text))
            return answers
        with mock.patch.object(rg, "_ask", ask):
            return rg.decide(ro, en, [], timeout=1.0, th=0.3, div=div, src=src, tgt=tgt), seen

    def names(self, seen):
        return [n for names, _, _ in seen for n in names]

    def test_a_lower_case_pronoun_for_god_goes_on(self):
        out, seen = self.decide("that he may pour out his grace on all of us", dict(self.PASS, div=0.87))
        self.assertEqual((out["route"], out["why"], out["div"]), (True, "pronoun", 0.87))
        self.assertIn(["v", "sens", "div"], [names for names, _, _ in seen])

    def test_under_the_bar_or_already_capitalised_stays(self):
        self.assertFalse(self.decide("that he may pour out his grace", dict(self.PASS, div=0.4))[0]["route"])
        # no lower-case pronoun to fix, whatever the score
        self.assertFalse(self.decide("that He may pour out His grace", dict(self.PASS, div=0.9))[0]["route"])
        # "lui" before a name is the genitive article, not a pronoun
        ro = dict(src="en", tgt="ro", ro="For the love of Christ compels us")
        self.assertFalse(self.decide("„Căci iubirea lui Hristos ne stăpânește", dict(self.PASS, div=0.9),
                                     **ro)[0]["route"])
        self.assertTrue(self.decide("Glorificat fie numele lui.", dict(self.PASS, div=0.9), **ro)[0]["route"])
        # each language's own forms: Polish
        self.assertTrue(self.decide("dziękujemy ci za twoją łaskę", dict(self.PASS, div=0.9), tgt="pl")[0]["route"])

    def test_a_doubt_above_it_names_the_reason(self):
        out = self.decide("that he may pour out his grace", {"v": 0.1, "sens": 0.0, "sl": 0.8, "div": 0.9})[0]
        self.assertEqual(out["why"], "misheard")

    def test_not_asked_where_captions_keep_lower_case(self):
        for tgt in ("fr", "de", "es", None):
            out, seen = self.decide("il a répandu sa grâce", dict(self.PASS, div=0.9), tgt=tgt)
            self.assertNotIn("div", self.names(seen), tgt)
            self.assertFalse(out["route"], tgt)

    def test_a_church_can_change_the_list(self):
        rg.questions.cache_clear()
        try:
            with mock.patch.dict(os.environ, {"CT_DIVINE_CAPS": "en,es"}):
                out, seen = self.decide("él derramó su gracia", dict(self.PASS, div=0.9), tgt="es")
                self.assertIn("div", self.names(seen))
                self.assertTrue(out["route"])          # no forms listed for Spanish: Luna's word alone
                self.assertNotIn("div", self.names(self.decide("him", dict(self.PASS, div=0.9), tgt="ro")[1]))
        finally:
            rg.questions.cache_clear()

    def test_off_does_not_ask(self):
        out, seen = self.decide("that he may pour out his grace", dict(self.PASS, div=0.9), div=0.0)
        self.assertEqual((out["route"], "div" in out), (False, False))
        self.assertNotIn("div", self.names(seen))

    def test_the_questions_name_the_languages(self):
        _, seen = self.decide("Que Dios derrame su gracia", self.PASS, src="en", tgt="es",
                              ro="May God pour out his grace")
        text = " ".join(q["instructions"] + json.dumps(q.get("choices", "")) + t
                        for _, qs, t in seen for q in qs)
        self.assertIn("English sermon", text)
        self.assertIn("into Spanish", text)
        self.assertIn("Newest segment, Spanish: Que Dios", text)
        self.assertNotIn("Romanian sermon", text)
        _, seen = self.decide("x", self.PASS, src=None, tgt=None)
        self.assertIn("source-language sermon", seen[0][1][0]["instructions"])


class DivineNote(unittest.TestCase):
    """The translator's prompt names each language that capitalises God's pronouns."""

    def note(self, env=None):
        import translate_claude as tc
        with mock.patch.dict(os.environ, {} if env is None else {"CT_DIVINE_CAPS": env}):
            return tc.divine_note()

    def test_the_list(self):
        n = self.note()
        for name in ("English (He, Him", "Romanian (El, Îl", "Polish (On", "Russian (Он", "Indonesian (Dia"):
            self.assertIn(name, n)
        self.assertIn("Every other language writes them in lower case, always", n)
        self.assertNotIn("Spanish", n)

    def test_a_church_can_change_it(self):
        self.assertIn("Spanish and Romanian (El", self.note("es,ro"))
        self.assertIn("lower case in every language", self.note("none"))


@need_flask
class Endpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = load_server()
        cls.c = cls.server.app.test_client()

    def test_route_passes_both_languages(self):
        got = []
        srv = self.server

        def decide(ro, en, ctx, **kw):
            got.append((kw["div"], kw["src"], kw["tgt"]))
            return {"route": False, "why": "", "ms": 0}
        with mock.patch.object(srv.parts.translate, "HAS_OPENAI_KEY", True), \
                mock.patch.object(srv.parts.translate.router_gate, "decide", decide):
            srv.parts.translate.route_check({"ro": "x", "en": "y", "ctx": [], "lang": "es", "src_lang": "en"})    # as the engine asks it
            srv.parts.translate.route_check({"ro": "x", "en": "y", "ctx": []})
        self.assertEqual(got, [(0.5, "en", "es"), (0.5, None, None)])

    def test_without_a_key_the_judge_is_off(self):
        caps = self.c.get("/caps").get_json()
        self.assertEqual((caps["quote_judge"], caps["router_pronoun"]), ("off", 0.5))
        self.assertEqual(self.server.parts.translate.quote_check({"lines": QuoteCheck.LINES, "at": 1}), {"act": ""})


if __name__ == "__main__":
    unittest.main()
