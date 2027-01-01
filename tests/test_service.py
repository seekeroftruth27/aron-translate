"""Live rules for any source, ordered targets, settings and wall measurements."""
import json
import tempfile
import unittest
from pathlib import Path

from aron import engine, hub
from aron.clock import FakeClock
from aron.metrics import Metrics
from aron.record import Record
from aron.service import MODELS, Service
from aron.settings import Settings, check
import test_transcript as transcript


def service(**override):
    heard = ["en", "ro", "es", "hu", "fr", "it"]
    caps = dict(anthropic=False, openai=True, gemini=False, gemini_audio=False, xai_models=[],
                soniox_model="stt-rt-v6", soniox_models=["stt-rt-v5", "stt-rt-v6"], heard_languages=heard,
                model_languages={"default": heard + ["hy", "cy"], "none-fast": heard},
                tts=True, tts_providers=[dict(id="soniox")], tts_provider="soniox", sx_tts_model="tts-rt-v2",
                sx_voice_mode="clauses", el_voice_mode="clips", voice_director="claude", voice_delay_s=12,
                voice_fit=dict(shorten=None, luna=True), voice_style_s=1, voiceprint=None, ears=[],
                publish=True, propresenter=False, router=True, record_on=True, record_autosave=False,
                projector_lines=3, projector_highlight=12, ear_wait_ms=700,
                quote_judge="off", join_judge="off", mark_models=("gpt-6-sol",), router_model="luna")
    return Service({**caps, **override}, lambda params, lang: lang != "hy")


class Resolve(unittest.TestCase):
    def setUp(self):
        self.clock, self.saved = FakeClock(), []
        self.e = engine.Engine(self.clock, lambda snap: hub.Hub(self.clock, snap))
        self.s = Settings(self.e, {"settings": {"model": "retired", "autoFlip": False, "wallBands": "4",
                                                "langs": "en,ro"}}, self.saved.append, service())

    def test_startup_and_noop_have_no_side_effects(self):
        self.assertEqual(self.s.plan["model"], "gpt-6-sol-fast")
        self.assertTrue(self.s.plan["auto_flip"])
        self.assertNotIn("autoFlip", self.s.values)
        self.assertEqual((self.s.values["projectors"], self.s.values["speakers"], self.s.values["langsUsed"]),
                         ({"0": ["en", "ro"]}, {"en": "", "ro": ""}, ["en", "ro"]))
        self.s.set({"langs": "en,ro"})
        self.assertFalse(self.saved)
        with self.assertRaises(ValueError):
            check({"autoFlip": False})

    def test_every_model_in_the_menu_has_its_price(self):
        prices = json.loads((Path(__file__).parent.parent / "config/prices.json").read_text(encoding="utf-8"))["llm"]
        self.assertEqual([m for models in MODELS.values() for m in models if m not in prices], [])

    def test_operator_choices_and_applied_routes_come_from_the_same_plan(self):
        menu = self.s.snapshot()["menu"]
        self.assertEqual(menu["max_targets"], 5)
        self.assertEqual([v["id"] for v in menu["voices"]], ["soniox"])
        self.assertIn("claude-haiku-4-5", [m["id"] for m in menu["models"]])
        self.assertNotIn("claude-haiku-4-5", self.s.snapshot()["plan"]["models"])
        self.s.set(dict(langs="en,hy", webText=["en", "hy"], webSpeech=["en", "hy"], exprTags=True))
        plan = self.s.snapshot()["plan"]
        self.assertNotIn("none-fast", plan["models"])
        self.assertEqual(plan["model_only"], ["hy"])
        self.assertNotIn("hy", plan["voice"]["languages"])
        self.assertEqual(plan["out"]["speech"], ["en"])
        self.assertNotIn("params", plan["voice"])
        self.assertTrue(plan["voice"]["styled"])
        self.assertEqual(plan["voice"]["fit"], "luna")
        self.assertNotIn("none-fast", menu["alternatives"]["hy"])
        self.s.set(dict(langs="ro", model="none-fast"))
        plan = self.s.snapshot()["plan"]
        self.assertEqual(plan["out"], dict(web=True, text=["ro"], speech=["ro"]))     # the website goes on with it
        self.assertNotIn("hy", plan["targets"])
        self.assertFalse(plan["router_available"])

    def test_whose_key_does_what(self):
        """The chips at the top of the page."""
        def keys(caps={}, **v):
            s = service(**{**dict(anthropic=True, gemini=True, xai_models=[dict(id="grok-4.3", in_price=1.0)],
                                  tts_providers=[dict(id="soniox"), dict(id="elevenlabs")],
                                  ears=[dict(name="gemini-live"), dict(name="openai-live"), dict(name="elevenlabs")]), **caps})
            v = s.resolve({"langs": "en,ro", "model": "none-fast", "speakers": {"en": ""}, **v})
            return s.operator(s.plan(v))["keys"]
        self.assertEqual(keys(), {"soniox": ["stt"]})
        self.assertEqual(keys(tts=True, ttsProv="soniox"), {"soniox": ["stt", "tts"]})
        self.assertEqual(keys(model="gpt-6.1-terra-fast", router=True, tts=True, ttsProv="eleven_v4_turbo"),
                         {"soniox": ["stt"], "openai": ["router", "llm"], "elevenlabs": ["tts"]})
        self.assertEqual(keys(model="claude-haiku-5-5", router=True), {"soniox": ["stt"], "openai": ["router"], "anthropic": ["llm"]})
        self.assertEqual(keys(model="claude-haiku-5-5"), {"soniox": ["stt"], "anthropic": ["llm"]})
        self.assertEqual(keys(model="gemini-3.8-flash"), {"soniox": ["stt"], "gemini": ["llm"]})
        self.assertEqual(keys(dict(gemini_audio=True), model="gemini-3.6-flash"), {"soniox": ["stt"], "gemini": ["llm"]})
        self.assertEqual(keys(model="grok-4.3"), {"soniox": ["stt"], "xai": ["llm"]})
        self.assertEqual(keys(ears=["gemini-live", "openai-live", "elevenlabs"]),
                         {"soniox": ["stt"], "gemini": ["ear"], "openai": ["ear"], "elevenlabs": ["ear"]})
        # The voice's key is in use where a language is spoken: on an output, or on the phones, with Speak off too.
        eleven = dict(ttsProv="eleven_v4")
        self.assertNotIn("elevenlabs", keys(tts=True, speakers={}, **eleven))
        self.assertNotIn("elevenlabs", keys(webText=["en"], **eleven))
        self.assertIn("elevenlabs", keys(webText=["en"], webSpeech=["en"], **eleven))
        self.assertNotIn("elevenlabs", keys(model="claude-haiku-5-5", langs="hy", tts=True, speakers={"hy": ""}, **eleven))     # it cannot say it

    def test_a_language_added_goes_where_the_others_do(self):
        out = lambda: (self.s.plan["out"]["text"], self.s.plan["out"]["speech"])       # noqa: E731
        self.s.set(dict(langs="en,ro,es"))
        self.assertEqual(out(), ([], []))                              # none of them is on the website
        self.s.set(dict(webText=["en"]))
        self.s.set(dict(langs="en,ro,es,hu"))
        self.assertEqual(out(), (["en", "hu"], []))                    # nor has any its speech there
        self.s.set(dict(webSpeech=["en"]))
        self.s.set(dict(langs="en,ro,es,hu,fr"))
        self.assertEqual(out(), (["en", "hu", "fr"], ["en", "fr"]))
        self.s.set(dict(webText=["ro"], langs="en,ro,es"))             # told both at once: as told
        self.assertEqual(out()[0], ["ro"])

    def test_a_language_put_back_is_as_it_was(self):
        self.s.set(dict(langs="en,ro,es", webText=["es"], webSpeech=["es"]))       # the one language on the website
        self.s.set(dict(langs="en,ro"))
        self.assertFalse(self.s.plan["out"]["web"])
        again = Settings(self.e, self.saved[-1], self.saved.append, service())     # also after Áron was closed
        for s in (self.s, again):
            s.set(dict(langs="en,ro,es"))
            self.assertEqual((s.plan["out"]["text"], s.plan["out"]["speech"]), (["es"], ["es"]))
        self.s.set(dict(langs="en,ro,es,hu,fr"))                       # five on: no room to remember a sixth
        self.s.set(dict(langs="hu,fr,it,en,ro"))
        self.assertEqual(self.s.plan["out"]["text"], ["hu", "fr", "it"])
        self.assertEqual(self.s.values["webText"], ["hu", "fr", "it", "es"])
        self.assertEqual(check({"webText": self.s.values["webText"]}), {"webText": self.s.values["webText"]})    # a page may send it back

    def test_late_catalogue_expands_the_picker_without_reconfiguring_the_service(self):
        svc = service(xai_models=[dict(id="grok-saved", fallback=True), dict(id="grok-old", fallback=True)])
        s = Settings(self.e, {"settings": {"model": "grok-saved"}}, self.saved.append, svc)
        original = s.snapshot()
        calls = []
        s.watchers.append(calls.append)
        s.refresh_xai([dict(id="grok-new", in_price=10)])
        self.assertEqual(s.plan["model"], "grok-saved")
        self.assertIn("grok-new", s.snapshot()["plan"]["models"])
        self.assertNotIn("grok-old", s.snapshot()["plan"]["models"])
        self.assertNotIn("grok-new", original["plan"]["models"])
        self.assertFalse(self.saved or calls)
        s.set(check({"model": "grok-new"}))
        self.assertEqual(s.plan["model"], "grok-new")

    def test_refused_edits_are_atomic(self):
        before = self.s.snapshot()
        for change in (dict(langs="en,en"), dict(langs="en,zz"), dict(model="none-fast", langs="hy"),
                       dict(sxModel="missing"), dict(model="made-up"), dict(ttsProv="unavailable")):
            with self.assertRaises(ValueError):
                self.s.set(check({**change, "rec": False}))
            self.assertEqual(self.s.snapshot(), before)

    def test_who_sets_the_marks_between_captions(self):
        """The Model, at every Pace, if it does it well enough; else they stay as they come. The page and the record say so."""
        for judge, model, router, pace, theirs in (("on", "gpt-6-sol", True, 2, True), ("on", "gpt-6-sol", False, 0, True), ("on", "gpt-6-sol", False, 2, True),
                                                   ("on", "gpt-6-luna", True, 0, False), ("on", "gpt-6-luna", False, 0, False), ("on", "gpt-6-luna", False, 2, False),
                                                   ("on", "none-fast", False, 0, False)):
            self.s.service = service(join_judge=judge)
            self.s.set(dict(router=router, model=model, pace=pace))
            plan = self.s.service.plan(self.s.values)
            self.assertEqual((plan["marks"], self.s.service.operator(plan)["marks"], self.s.service.wall(self.s.values, plan)["mark_waits"]), (theirs,) * 3)
            self.assertEqual(self.s.service.describe(self.s.values, plan)["Marks between captions"], model if theirs else "Soniox")
        self.s.service = service(join_judge="off")
        self.s.set(dict(router=True, model="gpt-6-sol"))
        plan = self.s.service.plan(self.s.values)
        self.assertEqual((plan["marks"], self.s.service.operator(plan)["marks"]), (False, None))                 # no other Model would help

    def test_router_with_mixed_or_model_only_targets(self):
        self.s.set(dict(langs="en,hy", router=True, webText=["en","hy"], webSpeech=["en","hy"]))
        self.assertTrue(self.s.plan["router"])
        self.assertEqual(self.s.plan["out"], dict(web=True, text=["en","hy"], speech=["en"]))
        self.assertEqual(self.s.plan["streams"], 1)
        self.assertEqual(self.s.plan["shared_target"], "en")
        self.s.set(dict(langs="hy,es,en"))
        self.assertEqual(self.s.plan["streams"], 2)
        self.assertEqual(self.s.plan["shared_target"], "es")
        self.assertEqual(Service.recognition(self.s.plan, 48000)["translate_to"], "es")
        self.s.set(dict(langs="hy,cy"))
        self.assertFalse(self.s.plan["router"])
        self.assertEqual(self.s.plan["streams"], 1)
        self.assertIsNone(self.s.plan["shared_target"])
        self.assertIsNone(Service.recognition(self.s.plan, 48000)["translate_to"])
        self.assertEqual(self.s.plan["out"]["text"], ["hy", "cy"])
        self.assertEqual(self.s.plan["langs"], ["hy", "cy"])

    def test_auto_recognition_is_independent_of_targets_and_pace(self):
        self.s.set(dict(pace=3))
        self.assertEqual((self.s.plan["pace"], self.s.plan["min_chars"]), (3,40))
        self.assertIsNone(Service.recognition(self.s.plan,48000)["translate_to"])
        self.s.set(dict(model="none-fast"))
        self.assertEqual((self.s.plan["pace"], self.s.plan["min_chars"]), (2,25))
        for langs, hints, streams, shared in (("en", [], 1, None), ("en,es", ["en", "es"], 1, None),
                                              ("en,es,fr,hu,it", ["en", "es", "fr", "hu", "it"], 5, "en")):
            self.s.set(dict(langs=langs))
            sx = Service.recognition(self.s.plan,48000)
            self.assertEqual(sx["hints"], hints)
            self.assertEqual(sx["translate_to"], "en")
            self.assertEqual(self.s.plan["streams"], streams)
            self.assertEqual(self.s.plan["shared_target"], shared)

    def test_soniox_streams_only_for_targets_someone_needs(self):
        svc, v = service(), dict(model="none-fast")
        plan = lambda langs, **kw: svc.plan(svc.resolve(dict(v, langs=langs)), **kw)   # noqa: E731
        # A pair: one stream translating both ways, whichever of the two is spoken.
        for rest in (None, "en", "ro"):
            p = plan("en,ro", rest=rest)
            self.assertEqual((p["two_way"], p["soniox_targets"], p["streams"], p["shared_target"]), (["en", "ro"], [], 1, None))
        # Someone speaks a third language: a stream into each.
        p = plan("en,ro", wide=True)
        self.assertEqual((p["two_way"], p["soniox_targets"], p["shared_target"]), ([], ["en", "ro"], "en"))
        sx = Service.recognition(p, 16000)
        self.assertEqual((sx["hints"], sx["pair"], sx["translate_to"]), (["en", "ro"], False, "en"))
        # Three or more: none for the one being spoken, all while nobody is known yet.
        self.assertEqual(plan("en,ro,es")["soniox_targets"], ["en", "ro", "es"])
        p = plan("en,ro,es", rest="en")
        self.assertEqual((p["soniox_targets"], p["streams"], p["shared_target"]), (["ro", "es"], 2, "ro"))
        self.assertEqual(plan("en,ro,es", rest="en", wide=True)["soniox_targets"], ["en", "ro", "es"])
        # A language Soniox does not write has no stream and changes nothing.
        p = plan("en,cy", rest="en")
        self.assertEqual((p["two_way"], p["soniox_targets"]), ([], ["en"]))
        # A translator writes every caption: at Soniox's pieces, the same streams; at a Pace of ours one, only hearing.
        p = svc.plan(svc.resolve(dict(model="gpt-6-sol", langs="en,ro")), rest="en")
        self.assertEqual((p["two_way"], p["soniox_targets"], Service.recognition(p, 16000)["pair"]), (["en", "ro"], [], True))
        p = svc.plan(svc.resolve(dict(model="gpt-6-sol", langs="en,ro", pace=2)), rest="en")
        self.assertEqual((p["two_way"], p["soniox_targets"], Service.recognition(p, 16000)["translate_to"]), ([], [], None))

    def test_pace_on_soniox(self):
        """The Model writes every caption at the pieces Soniox translates in. A language that it does not write is cut for the
        Model alone, as at Pronto; and under the Router, or with no Model, Pace says nothing."""
        svc = service()
        plan = lambda **v: svc.plan(svc.resolve(dict(dict(model="gpt-6-sol", langs="en,ro"), **v)))   # noqa: E731
        says = lambda **v: svc.describe(svc.resolve(dict(dict(model="gpt-6-sol", langs="en,ro"), **v)), plan(**v))["Pace"]      # noqa: E731
        self.assertEqual(svc.defaults["pace"], 0)
        for v, every, router, pace, name in ((dict(), True, False, 2, "Soniox"), (dict(pace=1), False, False, 1, "Pronto"), (dict(router=True), False, True, 2, "Soniox"),
                                             (dict(model="none-fast"), False, False, 2, "Soniox"), (dict(langs="en,hy"), True, False, 1, "Soniox"),
                                             (dict(langs="hy,cy"), False, False, 1, "Pronto"), (dict(langs="en,hy", router=True), False, True, 1, "Pronto"),
                                             (dict(langs="en,hy", router=True, pace=3), False, True, 3, "Lento")):
            with self.subTest(**v):
                p = plan(**v)
                self.assertEqual((p["every"], p["router"], p["pace"], says(**v)), (every, router, pace, name))
                self.assertEqual(p["all_native"], v.get("model") == "none-fast" or v == dict(router=True))       # the page greys Pace out
        self.assertEqual(plan(langs="en,ro,es")["soniox_targets"], ["en", "ro", "es"])

    def test_who_writes_a_line_that_the_model_is_late_with(self):
        """Another company's model where there is a key for one, else another of the same; never the same on another tier."""
        def backup(model, lang="en", v={}, **caps):
            svc = service(**{**dict(anthropic=False, openai=False, xai=False), **{k: True for k in caps.pop("keys", ())}, **caps})
            return svc.plan(svc.resolve(dict(dict(model=model, langs=lang), **v)))["backups"].get(lang, "")
        every = ("anthropic", "openai", "xai", "gemini")
        self.assertEqual(backup("gpt-6.1-terra-fast", keys=every), "claude-haiku-4-5")
        self.assertEqual(backup("gpt-6.1-terra-fast", keys=("openai", "xai", "gemini")), "grok-4.20-non-reasoning")
        self.assertEqual(backup("gpt-6.1-terra-fast", keys=("openai", "gemini")), "gemini-3.5-flash-lite")
        self.assertEqual(backup("gpt-6.1-terra-fast", keys=("openai",)), "gpt-6.2-sol-fast")
        self.assertEqual(backup("gpt-6.1-terra", keys=("openai",)), "gpt-6.2-sol-fast")
        self.assertEqual(backup("gpt-6.2-sol", keys=("openai",)), "gpt-6.1-terra-fast")
        self.assertEqual(backup("claude-haiku-4-5", keys=every), "gpt-6.1-terra-fast")
        self.assertEqual(backup("claude-sonnet-5-5", keys=("anthropic",)), "claude-haiku-4-5")
        self.assertEqual(backup("claude-haiku-4-5", keys=("anthropic",)), "")                 # it is asked again all the same
        # Whoever cuts, with the Router and without; and none where no Model is asked.
        for v in (dict(pace=0), dict(pace=2), dict(pace=3, router=True)):
            self.assertEqual(backup("gpt-6.1-terra", keys=every, v=v), "claude-haiku-4-5", v)
        self.assertEqual(backup("none-fast", keys=every), "")
        # One that Soniox does not write is the Model's alone, and has one too.
        self.assertEqual(backup("gpt-6.1-terra", "ro", keys=every, heard_languages=["en"]), "claude-haiku-4-5")
        # Only one that writes the language; and .env has the last word.
        table = {"default": ["en", "ro"], "none-fast": ["en", "ro"], "claude-haiku-4-5": ["en"]}
        self.assertEqual([backup("gpt-6.1-terra", lang, keys=every, model_languages=table) for lang in ("en", "ro")], ["claude-haiku-4-5", "grok-4.20-non-reasoning"])
        self.assertEqual(backup("gpt-6.1-terra", keys=every, backup_model="off"), "")
        self.assertEqual(backup("gpt-6.1-terra", keys=every, backup_model="gpt-6.2-sol"), "gpt-6.2-sol")
        self.assertEqual(backup("gpt-6.1-terra", keys=("openai",), backup_model="claude-haiku-4-5"), "gpt-6.2-sol-fast")      # no key for it
        svc = service(anthropic=True)
        v = svc.resolve(dict(model="gpt-6-sol", langs="en,ro"))
        self.assertEqual((svc.operator(svc.plan(v))["backup"], svc.describe(v, svc.plan(v))["Backup translator"]), ("claude-haiku-4-5",) * 2)
        v = svc.resolve(dict(model="none-fast", langs="en,ro"))
        self.assertEqual((svc.operator(svc.plan(v))["backup"], svc.describe(v, svc.plan(v))["Backup translator"]), ("", "none"))

    def test_voice_wait_and_fallbacks(self):
        self.s.set(dict(tts=True, voiceDelay=6, exprTags=True, voiceprintMatch=True))
        voice = self.s.plan["voice"]
        self.assertEqual(voice["delay_s"], 9)
        self.assertFalse(voice["params"]["voiceprint_match"])
        self.assertEqual(voice["params"]["voice_fit"], "luna")
        for shorten, luna, want, result in (("claude", False, "condense", "condense"),
                                            ("openai", True, "luna", "luna"), (None, False, "condense", "late"),
                                            ("claude", False, "luna", "late"), ("claude", True, "late", "late")):
            svc = service(voice_fit=dict(shorten=shorten,luna=luna))
            self.assertEqual(svc.plan(svc.resolve(dict(voiceFit=want)))["voice"]["params"]["voice_fit"], result)

    def test_returning_page_reconciles_late_translation_and_appends_rows_once(self):
        sid = "session-2026-12-16_11-11-11"
        for disk in (True, False):
            r = Record(self.e)
            if disk:
                r.replace(dict(id=sid, closed=1, rows=[dict(n=1, src="Salut", _rev=1)]))
            self.e.by = "A"
            rows = [dict(n=1, seq=4, src="Salut", tgt="Hello", _rev=2), dict(n=2, seq=5, src="Pace")]
            data = dict(id=sid, started=1, offset=0, rows=rows)
            r.recover(data)
            r.recover(data)
            r.recover(dict(data, rows=[dict(n=1, src="old", _rev=1)]))
            self.assertEqual(r.get(sid)["rows"], rows)
            self.assertEqual(r.begin(sid, "A", self.s)["seq"], 5)
            with self.assertRaises(ValueError):
                r.recover(data)
            r.mark(sid, closed=1)
            r._coming(None, {"client": "B"})
            self.assertIn("closed", r.get(sid))
            r._coming(None, {"client": "A"})
            self.assertNotIn("closed", r.get(sid))

    def test_server_record_survives_a_restart_and_cannot_be_replaced_by_a_tab(self):
        r = Record(self.e)
        sid = r.begin(None, "A", self.s)["id"]
        r.row(sid, 0, {"n":1, "src":"Salut"}, "A")
        self.s.set({"langs":"es"})
        r.configure(self.s)
        self.e.by = "B"
        with self.assertRaises(ValueError):
            r.browser({"id":sid, "events":[{}]})
        with self.assertRaises(ValueError):
            r.put(dict(id=sid,new=True,head={"config_now":{}}))
        rec = r.get(sid)
        self.assertEqual(rec["config_start"]["Target languages"], "en + ro")
        self.assertEqual(rec["config_now"]["Target languages"], "es")
        self.assertEqual(rec["events"][0]["kind"], "set")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / sid
            root.mkdir()
            (root / "session.json").write_text(json.dumps(rec))
            restored = Record(self.e)
            restored.restore(directory)
            self.assertEqual(restored.begin(sid, "C", self.s)["id"], sid)
            self.assertEqual(restored.get(sid)["rows"], rec["rows"])
            self.assertNotEqual(restored.begin(None, "D", self.s)["id"],sid)


class Targets(transcript.Streamed):
    def listen(self, *langs):
        self.open(model="gpt-6-sol", langs=list(langs), targets_only=True,
                  voice={"on":True, "params":{}, "clauses":False})
        self.stream()

    def test_an_outside_language_goes_to_all_five_without_a_pair_or_a_hint(self):
        self.listen("en", "es", "fr", "hu", "it")
        self.say(transcript.src("Domnul este păstorul meu și nu voi duce lipsă de nimic."))
        self.assertEqual(self.t.state()["direction"],"ro")
        self.assertEqual(len(self.runs),5)
        for _ in range(5):
            self.answer({"type":"final", "text":"Translated."})
        self.assertEqual([b["target_lang"] for b in self.bodies],["en","es","fr","hu","it"])
        self.assertTrue(all("pair" not in b for b in self.bodies))
        self.assertEqual([b["tts"] for b in self.bodies],[True,False,False,False,False])
        self.assertEqual([a["on"] for a in self.wall.put_],[["0"],[],[],[],[]])

    def test_the_voice_follows_the_detected_source(self):
        self.listen("en", "es")
        self.say(transcript.src("Domnul este păstorul meu."))
        self.t.settings = Settings(self.e, {"settings": {"langs": "en,es", "tts": True}}, lambda data: None, service())
        state = self.t.state()
        self.assertEqual(state["voices"], ["en"])
        self.t.pipe.direction.src = "en"
        self.assertEqual(self.t.state()["voices"], ["es"])
        self.t._can_say = lambda params, lang: False
        self.assertEqual(self.t.state()["voices"], [])

    def test_a_turn_to_a_target_moves_the_voice_and_omits_the_original(self):
        self.listen("en","es")
        self.say(transcript.src("Domnul este păstorul meu."))
        self.assertEqual(len(self.runs),2)
        for _ in range(2):
            self.answer({"type":"final","text":"Translated."})
        self.say([{**w,"language":"en","start_ms":500,"end_ms":900}
                  for w in transcript.src("We are glad to be here together.")])
        self.assertEqual(self.t.state()["bands"],["es"])
        self.assertEqual(len(self.runs),1)
        self.answer({"type":"final","text":"Bienvenidos."})
        self.assertTrue(self.bodies[-1]["tts"])
        self.assertEqual(self.bodies[-1]["target_lang"], "es")
        self.assertEqual((self.wall.put_[-1]["band"], self.wall.put_[-1]["on"]), (0, ["0"]))

    def test_already_in_the_only_target(self):
        self.listen("ro")
        self.say(transcript.src("Domnul este păstorul meu."))
        self.assertFalse(self.runs)
        self.assertEqual(self.t.state()["direction"],"ro")
        self.assertEqual(self.t.state()["bands"],[])


class Readings(unittest.TestCase):
    def test_cache_history_and_warnings_belong_to_the_engine(self):
        m = Metrics(FakeClock())
        miss = dict(state="off", prompt=100)
        self.assertIsNone(m.cache.observe(miss, "gpt-a"))
        self.assertIsNone(m.cache.observe(miss, "gpt-b"))
        self.assertIsNone(m.cache.observe(miss, "gpt-b"))                # its first line, and the first with a mark before it
        self.assertIn("consecutive", m.cache.observe(miss, "gpt-b"))
        self.assertIn("claude-", m.cache.observe(miss, "claude-a"))
        for _ in range(30):
            m.cache.observe(dict(state="hit", prompt=100, read=80), "gpt-a")
        m.cache.observe(None, "gpt-a")
        sample = m.read()["cache"]
        self.assertEqual((sample["hits"], sample["reported"], sample["n"]), (29, 29, 36))
        self.assertIsNone(sample["last"])
        self.assertEqual(sample, m.read()["cache"])
        m.clear()
        self.assertEqual(m.read()["cache"]["n"], 0)


    def test_early_duplicate_and_missing_receipts(self):
        clock = FakeClock()
        m, now = Metrics(clock), clock.wall_ms()
        m.reveal(now, [["s1",0]])
        m.caption(dict(kind="final",cap="s1",text="hello there",said=[now-500,now-400]))
        m.arrived(dict(cap="s1",at=now+10))
        m.arrived(dict(cap="s1",at=now+20))
        m.reveal(now+30, [["s1",0],["s1",1]])
        m.caption(dict(kind="final",cap="s2",text="later",said=[now-300]))
        m.caption(dict(kind="final",cap="s3",band=1,text="ignored",said=[now-200]))
        clock.advance(91)
        d=m.read()
        self.assertEqual(d["missing"],1)
        self.assertEqual(d["words"]["w_ready"]["all"]["n"],3)
        self.assertEqual(d["words"]["w_cap"]["recent"]["avg"],460)
        self.assertEqual(d["words"]["w_wall"]["recent"]["avg"],465)
        clock.advance(31)
        self.assertIsNone(m.read()["words"]["w_wall"]["recent"])

    def test_the_words_of_a_beginning_were_ready_with_it(self):
        """A long caption that begins while its sentence is being said (aron/pipeline/early.py)."""
        clock = FakeClock()
        m, now = Metrics(clock), clock.wall_ms()
        m.caption(dict(kind="early", cap="s1", text="A rich"))
        m.reveal(now, [["s1", 0], ["s1", 1]])
        clock.advance(2)
        m.caption(dict(kind="early", cap="s1", text="A rich man"))
        clock.advance(3)
        m.caption(dict(kind="final", cap="s1", text="A rich man had", said=[now-400, now-300, now-200, now-100]))
        m.arrived(dict(cap="s1", at=now+5010))
        w = m.read()["words"]
        self.assertEqual(sorted(m.words["w_ready"].values), [300, 400, 2200, 5100])
        self.assertEqual(sorted(m.words["w_cap"].values), [300, 400, 2200, 5110])
        self.assertEqual((w["w_wall"]["all"]["n"], w["w_wall"]["all"]["avg"]), (2, 350))
        m.caption(dict(kind="early", cap="s2", band=1, text="ignored"))
        self.assertNotIn("s2", m.pending)

    def test_a_second_languages_words_drawn_by_a_clock_that_is_ahead(self):
        # Two projectors: only the first language's captions have times. 2026-12-25: the figures stood still from then on.
        clock = FakeClock()
        m, now = Metrics(clock), clock.wall_ms()
        m.reveal(now, [["es1", 0]])
        clock.advance(91)
        m.reveal(clock.wall_ms() + 40, [["es9", 0]])
        self.assertEqual((m.read()["missing"], list(m.pending)), (0, ["es9"]))
        for delay in [float("nan"),-1,None,*range(31)]:
            m.stage("stt",delay)
        self.assertEqual(m.read()["stages"]["stt"],dict(n=31,last=30,avg=15.5,median_ms=16))
        m.clear()
        self.assertFalse(m.read()["words"])


class PlanSrc(transcript.LaneSrc):
    """A page's source as the server makes it (app/server.py _engine_stream): what Soniox is told comes
    from the plan, so a change of streams tunes it."""

    def __init__(self):
        super().__init__()
        self.key, self.tape = None, type("Tape", (), {"end": 0.0})()

    def configure(self, plan):
        sx = Service.recognition(plan, 16000)
        return (sx["pair"], sx["translate_to"], plan["shared_target"]), None, None, None

    def tune(self, key, *rest):
        self.key = key
        self.did.append(("tune", key))


def words(text, lang, at, status="original"):
    """Final original words, 300 ms each from `at` ms on."""
    return [dict(t, language=lang, translation_status=status, start_ms=at+i*300, end_ms=at+i*300+250)
            for i, t in enumerate(transcript.src(text))]


class FollowTheSpeaker(transcript.Base):
    """The Soniox streams follow who speaks (Transcript._spoken, Service.layout)."""
    HEARD = ["en", "ro", "es", "hu", "fr", "it"]

    def setUp(self):
        super().setUp()
        self.src = PlanSrc()
        self.t._env = lambda: {"quote_judge": "off", "heard": self.HEARD}
        self.lconn = {}

    def listen(self, langs):
        self.t.settings = Settings(self.e, {"settings": {"langs": langs, "model": "none-fast"}}, lambda d: None, service())
        self.e.post("audio", ev="open", src=self.src, hello={"client": "A", "sample_rate": 16000})
        self.drain()
        self.stream(base=0)

    def tunes(self):
        return [d[1] for d in self.src.did if d[0] == "tune"]

    def lane(self, lang, ev, **d):
        if ev == "open":
            self.lconn[lang] = 100 + len(self.lconn)
        self.e.post("heard", src=self.src.lanes[lang], conn=self.lconn[lang], ev=ev, **d)
        self.drain()

    def test_a_pair_shares_one_stream_until_a_guest_speaks_a_third_language(self):
        self.listen("en,es")
        self.assertEqual(self.tunes(), [(True, "en", None)])        # one stream, both ways
        self.assertTrue(self.t.pipe.cfg.two_way())
        self.assertEqual(self.src.lanes, {})
        self.say(words("We are glad to see you all here tonight.", "en", 0), transcript.said_in("Nos alegra veros.", "es"),
                 [dict(text="<end>", is_final=True)])
        self.assertEqual([(a["lang"], a["text"]) for a in self.wall.put_], [("es", "Nos alegra veros.")])
        # Spanish, then English again: the same stream translates it, nothing opens.
        self.say(words("Gracias hermanos por la invitación.", "es", 3000), transcript.said_in("Thank you, brothers.", "en"),
                 [dict(text="<end>", is_final=True)])
        self.assertEqual(len(self.tunes()), 1)
        # A guest in Romanian, which the pair's stream writes down and translates into neither.
        guest = words("Dragi frați vă salutăm din biserica noastră.", "ro", 6000, status="none")
        self.say(guest)
        self.assertEqual(self.tunes()[-1], (False, "en", "en"))               # a stream into each, from the guest's first word
        self.assertEqual(list(self.src.lanes), ["es"])
        self.assertEqual(self.t.pipe.cfg.sx_targets, ["en", "es"])
        self.assertLessEqual(self.src.lanes["es"].since, 6000)
        self.assertLessEqual(self.src.since, 6000)
        # The new streams hear the guest from the start, and both languages get the greeting.
        at = self.src.since
        self.assertEqual(self.src.lanes["es"].since, at)
        self.stream(base=at)
        self.lane("es", "open", base=at)
        again = [dict(t, translation_status="original", start_ms=t["start_ms"]-at, end_ms=t["end_ms"]-at) for t in guest]
        self.say(again, transcript.said_in("Dear brothers, we greet you from our church.", "en"), [dict(text="<end>", is_final=True)])
        self.lane("es", "msg", msg={"tokens": again + transcript.said_in("Queridos hermanos, os saludamos.", "es")},
                  audio=(1000.0, 20.0))
        self.drain()
        got = [(a["lang"], a["text"]) for a in self.wall.put_ if a["kind"] == "final"][2:]
        self.assertCountEqual(got, [("en", "Dear brothers, we greet you from our church."), ("es", "Queridos hermanos, os saludamos.")])
        rows = self.rec.get(self.t.sid)["rows"]
        self.assertEqual(rows[-1]["src"], "Dragi frați vă salutăm din biserica noastră.")
        # English again for a minute: back to the one stream.
        self.say(words("Thank you so much for your kind greeting.", "en", 9000, status="none"))
        self.assertEqual(self.tunes()[-1], (False, "en", "en"))
        self.clock.advance(61)
        self.drain()
        self.assertEqual(self.tunes()[-1], (True, "en", None))
        self.assertTrue(self.t.pipe.cfg.two_way())
        self.assertEqual(self.src.lanes, {})

    def test_a_guest_is_followed_before_soniox_finalises_a_word(self):
        # Words a pair's stream does not translate come final late: the tentative ones say it first.
        self.listen("en,es")
        guest = [dict(t, is_final=False) for t in words("Dragi frați vă salutăm din biserica noastră.", "ro", 2000, status="none")]
        self.say(guest)
        self.assertEqual(self.tunes()[-1], (False, "en", "en"))
        self.assertTrue(1500 <= self.src.since <= 2000, self.src.since)      # from the guest's first word

    def test_a_quoted_word_or_two_opens_nothing(self):
        self.listen("en,es")
        self.say(words("In the Greek the word is", "en", 0), words("agape", "el", 1800, status="none"),
                 words("which means love that gives", "en", 2100))
        self.assertEqual(len(self.tunes()), 1)
        self.clock.advance(61)                                             # a minute of English changes nothing
        self.drain()
        self.assertEqual(len(self.tunes()), 1)
        self.assertFalse([m for m in self.events("log") if "Soniox streams" in m.get("msg", "")])

    def test_three_targets_rest_the_one_being_spoken(self):
        self.listen("en,es,hu")
        self.assertEqual(self.tunes(), [(False, "en", "en")])                 # nobody heard yet: one each
        self.assertEqual(list(self.src.lanes), ["es", "hu"])
        self.say(words("We are glad to see you all here tonight.", "en", 0, status="none"))
        self.clock.advance(61)
        self.drain()
        self.clock.advance(31)                                             # at the latest, NARROW_WAIT_S after
        self.drain()
        self.assertEqual(self.tunes()[-1], (False, "es", "es"))               # English needs no English stream
        self.assertEqual(list(self.src.lanes), ["hu"])
        self.assertEqual(self.t.pipe.cfg.own_streams(), ["es", "hu"])
        # A Spanish speaker: English needs its stream back at once.
        self.stream(base=self.src.since)
        self.say(words("Gracias hermanos por la invitación.", "es", 5000, status="none"))
        self.assertEqual(self.tunes()[-1], (False, "en", "en"))
        self.assertEqual(list(self.src.lanes), ["es", "hu"])
