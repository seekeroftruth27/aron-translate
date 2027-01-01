"""Resolve operator choices against this installation. No provider calls or I/O here."""
from .pipeline.cut import PACE
from .pipeline.model import MAX_LANGS
from .settings import AT_ONCE, REMEMBER, WINDOWS

MODELS = {
    "anthropic": ("claude-haiku-4-5", "claude-haiku-5-5", "claude-sonnet-5-5"),
    "openai": ("gpt-6-sol-fast", "gpt-6-sol", "gpt-6.2-sol-fast", "gpt-6.2-sol", "gpt-6-luna", "gpt-6-luna-fast",
               "gpt-6.1-terra", "gpt-6.1-terra-fast"),
    "gemini": ("gemini-3.8-flash", "gemini-3.5-flash-lite"),
}
AUDIO_MODEL = "gemini-3.6-flash"
VOICE_LABELS = {"soniox": "Soniox v2", "eleven_v4": "ElevenLabs v4", "eleven_v4_turbo": "ElevenLabs v4 Turbo"}
PROVIDERS = {"anthropic": "Anthropic", "openai": "OpenAI", "gemini": "Google"}
# Who writes a line that the Model is late with, or fails: the first here that there is a key for and
# that writes the language, of another company than the Model's where there is one (its servers may be the trouble).
# All answer in half a second. Of 50 captions, read blind beside the others' (2026-12-28), right: Terra 49, Sol 48,
# Haiku and Grok 45, Flash-Lite 44; Soniox's own text 38. Not Luna (43): OpenAI's filter refused her one.
BACKUPS = ("claude-haiku-4-5", "gpt-6.1-terra-fast", "grok-4.20-non-reasoning", "gpt-6.2-sol-fast", "gemini-3.5-flash-lite")
# What the voice says to be heard before a service (Romans 1:7); another language hears the English.
SOUNDCHECK = {"en": "Grace and peace to you from God our Father.",
              "ro": "Har și pace vouă de la Dumnezeu, Tatăl nostru.",
              "es": "Gracia y paz a vosotros de parte de Dios nuestro Padre.",
              "ar": "نعمة لكم وسلام من الله أبينا.",
              "cs": "Milost vám a pokoj od Boha, Otce našeho.",
              "de": "Gnade sei mit euch und Friede von Gott, unserem Vater.",
              "fr": "Que la grâce et la paix vous soient données de la part de Dieu notre Père.",
              "hu": "Kegyelem néktek és békesség Istentől, a mi Atyánktól.",
              "it": "Grazia a voi e pace da Dio, nostro Padre.",
              "ja": "わたしたちの父なる神から、恵みと平安とが、あなたがたにあるように。",
              "ko": "하나님 우리 아버지로부터 은혜와 평강이 여러분에게 있기를 원합니다.",
              "nl": "Genade zij u en vrede van God, onze Vader.",
              "pl": "Łaska wam i pokój od Boga, Ojca naszego.",
              "pt": "Graça e paz a vós, da parte de Deus, nosso Pai.",
              "ru": "Благодать вам и мир от Бога, Отца нашего.",
              "uk": "Благодать вам та мир від Бога, Отця нашого.",
              "zh": "愿恩惠、平安从我们的父神归与你们。"}

# The page's own rules for its audio (player.js): the speed of a voice that is not cut into sentences, by
# how far behind it is, and the skip when too much is queued. When a sentence is said is aron/pace.py's.
PLAYBACK = dict(rate_steps=[[4, 1.1], [10, 1.25], [16, 1.4]], drop_at=25, drop_to=12, safety=45)


def whose(model):
    """The key a model is asked with."""
    return next((key for key, models in MODELS.items() if model in models), "gemini" if model == AUDIO_MODEL else "xai")


def turn(langs, spoken):
    """The language a projector, or an output of the voice, has now: the first of its languages that is not
    the one being spoken. Two take turns, so neither ever shows or says two at once; with one alone there is
    nothing while that one is spoken."""
    return next((x for x in langs if x != spoken), "")


class Service:
    def __init__(self, caps, can_say, attendant=False):
        c = self.c = caps
        self.can_say = can_say
        self._base_models = [m for k, models in MODELS.items() if c[k] for m in models]
        self._base_models.append("none-fast")
        if c["gemini"] and c["gemini_audio"]:
            self._base_models.append(AUDIO_MODEL)
        self.models = self._base_models + [m["id"] for m in c["xai_models"]]
        providers = {p["id"] for p in c["tts_providers"]}
        self.voices = (["soniox"] if "soniox" in providers else []) + (
            ["eleven_v4_turbo", "eleven_v4"] if "elevenlabs" in providers else [])
        default_voice = "soniox" if c["tts_provider"] == "soniox" else "eleven_v4_turbo"
        bright = c["projector_highlight"]
        self.defaults = dict(model=self.models[0], langs="en", sxModel=c["soniox_model"], pace=0, ears=[],
                             router=False, projectors={"0": ["en"]}, speakers={"en": ""}, webText=[], webSpeech=[],
                             webAsk=False, webAskAuto=False, webAsked=[], langsUsed=[], webstream=False,
                             wallWps=8, wallLines=c["projector_lines"], wallHighlight=bright if bright in (1, 2, 3) else 12, wallOwnLine=False,
                             autoMode=False, autoPrayer=False, musicGate="tight", keys=False, attendant=attendant,
                             rec=c["record_on"], recAuto=c["record_autosave"], tts=False,
                             ttsProv=default_voice if default_voice in self.voices else next(iter(self.voices), ""),
                             speed=100, voiceDelay=None, voiceFit="condense", voiceSteady=False,
                             exprTags=False, voiceprintMatch=False, sxVoice="", elVoice="", about="",
                             cloneAccent=False, cloneStrength="medium")

        self.targets = c.get("target_languages", c["model_languages"]["default"])
        self.menu = self._menu()

    def refresh_xai(self, models, selected):
        # A catalogue can retire an alias during a service. Do not switch the operator's model.
        old = self.c["xai_models"]
        if not old or not models:
            return False
        if selected not in {m["id"] for m in models}:
            models = models + [m for m in old if m["id"] == selected]
        if models == old:
            return False
        self.c = {**self.c, "xai_models": models}
        self.models = self._base_models + [m["id"] for m in models]
        self.menu = self._menu()
        return True

    def _allowed(self, model):
        table = self.c["model_languages"]
        return table.get(model, table["default"])

    def _menu(self):
        """Installation-wide choices. Include disabled translators so the picker can explain them."""
        models = [dict(id="none-fast", label="none, fast (Soniox only)", provider="Soniox")]
        for provider, ids in MODELS.items():
            for model in ids:
                label = model
                if provider == "openai":
                    label = model.removesuffix("-fast") + (" (fast tier)" if model.endswith("-fast") else " (standard tier)")
                models.append(dict(id=model, label=label, provider=PROVIDERS[provider]))
        if self.c["gemini_audio"]:
            models.append(dict(id=AUDIO_MODEL, label=AUDIO_MODEL + " + audio", provider="Google"))
        xai = self.c["xai_models"]
        cheapest = min((m["in_price"] for m in xai if m.get("in_price")), default=0)
        for m in xai:
            price = m.get("in_price") or 0
            cost = f" (~{price / cheapest:.1f}× cost)" if cheapest and price > cheapest else ""
            models.append(dict(id=m["id"], label=m["id"] + cost, provider="xAI"))
        voices = [dict(id=k, label=label, provider="soniox" if k == "soniox" else "elevenlabs")
                  for k, label in VOICE_LABELS.items() if k in self.voices]
        alternatives = {}
        for lang in self.targets:
            choices = [model for model in self.models if lang in self._allowed(model)]
            if len(choices) < len(self.models):
                alternatives[lang] = choices
        return dict(models=models, voices=voices, max_targets=MAX_LANGS, windows=WINDOWS, alternatives=alternatives)

    def operator(self, plan):
        """Only the decisions the controls display. Synthesis parameters stay in the engine."""
        langs, model, voice = plan["langs"], plan["model"], plan["voice"]
        params = voice["params"]
        c, provider = self.c, params["tts_provider"]
        speakable = [lang for lang in self.targets if c["tts"] and self.can_say(params, lang)]
        return dict(keys=self.keys(plan), native=plan["native"], router=plan["router"], router_available=plan["router_available"],
                    backup=next(iter(plan["backups"].values()), ""),
                    marks=plan["marks"] if c.get("join_judge") == "on" else None,          # None: .env has turned it off, whatever the Model
                    all_native=plan["all_native"], out=plan["out"], room=plan["room"], playback=plan["playback"],
                    targets=self._allowed(model), models=[m for m in self.models if all(x in self._allowed(m) for x in langs)],
                    model_only=[x for x in langs if x not in c["heard_languages"]], hears_audio=model == AUDIO_MODEL,
                    voice=dict(on=voice["on"], clauses=voice["clauses"], delay_s=voice["delay_s"],
                               styled=params["voice_tags"], fit=params["voice_fit"], languages=speakable,
                               match=params["voiceprint_match"],
                               expression=voice["clauses"] and c["voice_director"] != "off",
                               clone=provider in c.get("voice_clone_providers", ()),
                               accent=provider in c.get("voice_clone_accent", ())))

    def keys(self, plan):
        """Whose key does what in the service as it is set: {key: its parts}, for the chips at the top of the page. What
        asks only now and then (the Attendant, the voice's shorter lines) is there once it has asked: costs.used."""
        uses, voice = {}, plan["voice"]

        def use(key, part, when=True):
            if when:
                uses.setdefault(key, []).append(part)
        use("soniox", "stt")
        for ear in plan["ears"]:
            use(ear.split("-")[0], "ear")                # elevenlabs, openai-live, gemini-live
        use("openai", "router", plan["router"])
        use(whose(plan["model"]), "llm", not plan["native"])
        aloud = voice["on"] and any(self.can_say(voice["params"], x) for x in plan["room"]["speakers"])
        use(voice["params"]["tts_provider"], "tts", aloud or plan["out"]["speech"])
        return uses

    @staticmethod
    def soundcheck(plan, lang=None):
        """(language, sentence) for the voice to be heard with: in one of the service's languages, the first unless told."""
        lang = lang if lang in plan["langs"] else plan["langs"][0]
        if lang not in SOUNDCHECK:
            lang = "en"
        return lang, SOUNDCHECK[lang]

    def resolve(self, values, changes=None, was=""):
        """Loading an old file tolerates missing capabilities. Reject invalid explicit edits atomically.
        was: the languages before the change."""
        c, v = self.c, {**self.defaults, **values}
        for key in ("device", "gain", "ttsOut"):
            if changes and key in changes:
                raise ValueError(f"{key}: choose this on the listening device")
            v.pop(key, None)
        for k, choices in (("model", self.models), ("sxModel", c["soniox_models"]), ("ttsProv", self.voices or [""])):
            if v[k] not in choices:
                if changes and k in changes:
                    raise ValueError(f"{k}: unavailable here")
                v[k] = self.defaults[k]
        allowed = self._allowed(v["model"])
        targets = list(dict.fromkeys(x for x in v["langs"].split(",") if x in allowed))
        if changes and "langs" in changes and ",".join(targets) != v["langs"]:
            raise ValueError("choose distinct targets supported by the model")
        if changes and "model" in changes and not all(x in targets for x in v["langs"].split(",")):
            raise ValueError("this model cannot write the selected targets")
        v["langs"] = ",".join(targets) or "en"
        targets = v["langs"].split(",")
        before = was.split(",")
        for key in ("webText", "webSpeech"):
            on = v[key]
            if key not in (changes or ()) and any(x in on for x in before):      # a language added goes where the others do
                on = on + [x for x in targets if x not in before and x not in on]
            here = [x for x in targets if x in on]
            # and one taken away is remembered, so that put back it is as it was
            v[key] = here + [x for x in on if x not in targets][:MAX_LANGS - len(here)]
        asked, v["webAsked"] = v["webAsked"], [x for x in targets if x in v["webAsked"]]
        used = [x for x in v["langsUsed"] if x in targets or x not in asked]     # one a phone asked for came and went
        new = [x for x in targets if was and x not in before and x not in used and x not in v["webAsked"]]
        v["projectors"] = self._projectors(v["projectors"], targets, used, new, before, changes and "projectors" in changes)
        v["speakers"] = self._speakers(v["speakers"], targets, used, new, v["projectors"], changes and "speakers" in changes)
        v["langsUsed"] = [*targets, *(x for x in used if x not in targets)][:REMEMBER]
        available = {e["name"] for e in c["ears"]}
        v["ears"] = list(dict.fromkeys(x for x in v["ears"] if x in available))[:4]
        return v

    def _projectors(self, places, targets, used, new, before, chosen):
        """Each window's languages: those of the service in its order, two at most, then those that have left
        it, which find their place when they come back. chosen: the operator's own table. One that is `new`
        here goes on the first window while that has room; unless another is for the phones alone: so is it."""
        out = {}
        for k, langs in {"0": [], **places}.items():
            here, away = [x for x in targets if x in langs], [x for x in langs if x not in targets and x in used]
            if chosen and len(here) > AT_ONCE:
                raise ValueError(f"projectors: {AT_ONCE} languages at most on one")
            out[k] = (here[:AT_ONCE] + away)[:AT_ONCE]
        for x in () if chosen else new:
            here = [y for y in out["0"] if y in targets]
            phones = self.c["publish"] and any(y in before and not any(y in langs for langs in out.values()) for y in targets)
            if len(here) < AT_ONCE and not phones and x not in here:
                out["0"] = [y for y in targets if y in here or y == x]
        return out

    def _speakers(self, outs, targets, used, new, places, chosen):
        """The output each language is spoken on. One that is `new` on the first window takes turns with the
        language that is on it already, where that has an output to itself."""
        sharing = lambda name: [x for x in targets if out.get(x) == name]        # noqa: E731
        out = {x: name for x, name in outs.items() if x in targets or x in used}
        for x in reversed(targets):
            if x in out and len(sharing(out[x])) > AT_ONCE:
                if chosen:
                    raise ValueError(f"speakers: {AT_ONCE} languages at most on one output")
                del out[x]
        for x in () if chosen else new:
            beside = next((y for y in places["0"] if y != x and y in out and y in targets), None)
            if x in places["0"] and x not in out and beside and len(sharing(out[beside])) < AT_ONCE:
                out[x] = out[beside]
        return dict([*((x, out[x]) for x in targets if x in out), *((x, n) for x, n in out.items() if x not in targets)][:REMEMBER])

    @staticmethod
    def layout(langs, heard, rest=None, wide=False):
        """The targets that get a Soniox stream of their own, or [] for one stream translating a pair both
        ways. rest: the target being spoken, which needs none. wide: someone speaks a language not
        selected (or is about to change), so every heard target has one (Transcript._spoken)."""
        if wide:
            return list(heard)
        if len(langs) == 2 and len(heard) == 2:
            return []
        if rest in heard and len(heard) >= 3:
            return [x for x in heard if x != rest]
        return list(heard)

    def _backup(self, model, lang):
        """Who writes a line in this language that the Model is late with, or fails; "": nobody. .env may name one, or none."""
        want, kind = self.c.get("backup_model") or "", lambda m: m.removesuffix("-fast")       # its fast tier is the same model
        able = [m for m in (want, *BACKUPS) if m and self.c.get(whose(m)) and lang in self._allowed(m) and kind(m) != kind(model)]
        return "" if want == "off" else next((m for m in able if m == want or whose(m) != whose(model)), next(iter(able), ""))

    def plan(self, v, rest=None, wide=False):
        c, langs = self.c, v["langs"].split(",")
        heard = [x for x in langs if x in c["heard_languages"]]
        native = v["model"] == "none-fast"
        router = bool(c["router"] and v["router"] and heard and not native)
        every = bool(v["pace"] == 0 and heard and not native and not router)      # Soniox cuts, and the Model writes each piece
        # Where Áron cuts the captions a long one begins before its end, with a Model that can (aron/pipeline/early.py).
        early = not native and not ((router or every) and heard == langs) and v["model"] in c.get("early_models", ())
        sx = v["ttsProv"] == "soniox"
        clauses = c["sx_voice_mode" if sx else "el_voice_mode"] == "clauses"
        styled = clauses and v["exprTags"] and c["voice_director"] != "off"
        delay = v["voiceDelay"] if v["voiceDelay"] is not None else c["voice_delay_s"]
        fit, want = c["voice_fit"], v["voiceFit"]
        mode = ("condense" if want == "condense" and fit["shorten"] else
                "luna" if want != "late" and fit["luna"] else "late")
        params = dict(tts_provider="soniox" if sx else "elevenlabs", vs={}, el_voice=v["elVoice"],
                      el_model="eleven_v4_turbo" if sx else v["ttsProv"], voice_tags=styled, voice_fit=mode,
                      voiceprint_match=bool(v["voiceprintMatch"] and c["voiceprint"]),
                      sx={"speed": v["speed"] / 100}, sx_voice=v["sxVoice"], sx_model=c["sx_tts_model"])
        voice = dict(on=bool(c["tts"] and v["tts"]), clauses=clauses, params=params, steady=v["voiceSteady"],
                     delay_s=max(delay, 8) + c["voice_style_s"] if styled else delay)
        text = [x for x in langs if x in v["webText"]] if c["publish"] else []
        speech = [x for x in text if c["tts"] and x in v["webSpeech"] and self.can_say(params, x)]
        out = dict(web=bool(text), text=text, speech=speech)
        room = dict(screens={k: [x for x in langs if x in on] for k, on in v["projectors"].items()
                             if k != "pp" or c["propresenter"] and not c.get("propresenter_follow_mic")},
                    speakers={x: v["speakers"][x] for x in langs if x in v["speakers"]})
        translations = heard if native or router or every else []
        all_native = native or router and heard == langs
        # The rows of the Original where Soniox cuts every caption; else a unit for the languages it does not write.
        pace = 2 if all_native or every and heard == langs else v["pace"] or 1
        own = self.layout(langs, translations, rest, wide) if len(langs) > 1 else translations
        pair = translations if translations and not own else []
        marks = not native and c.get("join_judge") == "on" and v["model"] in c.get("mark_models", ())             # it sets the mark before its line
        backups = {x: m for x in langs if not native and (m := self._backup(v["model"], x))}
        return dict(langs=langs, targets_only=True, auto_flip=True, model=v["model"], router=router, every=every, marks=marks, backups=backups, about=v["about"],
                    router_available=bool(c["router"] and heard and not native),
                    streams=max(1, len(own)), soniox_targets=own, two_way=pair,
                    sx_targets=own if len(langs) > 1 else None,
                    hints=heard if len(heard) >= 2 else [],
                    shared_target=own[0] if own and len(langs) > 1 else None,
                    min_chars=PACE[pace]["min"], pace=pace, early=early, sx_model=v["sxModel"], ears=v["ears"],
                    voice=voice, out=out, room=room, playback=PLAYBACK, native=native, all_native=all_native)

    @staticmethod
    def recognition(plan, rate):
        # The first supported target supplies both the timestamped original and its translation.
        # A pair with nobody speaking a third language: one stream, translating both ways.
        # The languages selected are the hints, two or more: one alone would turn Soniox's language
        # identification off, and the speaker is followed by it.
        pair = plan.get("two_way") or []
        targets = plan["soniox_targets"] or pair
        into = targets[0] if targets else None
        return dict(sample_rate=rate, hints=list(plan.get("hints") or pair), pair=bool(pair), endpoint_ms=3000,
                    sx_model=plan["sx_model"], translate_to=into, ears=plan["ears"], about=plan["about"])

    def wall(self, v, plan):
        """What the projectors are told. The picture and the strip are .env's."""
        return dict(wps=v["wallWps"], highlight=v["wallHighlight"], lines=v["wallLines"],
                    font=115 if v["wallLines"] == 2 else 100, mark_waits=plan["marks"], own_line=v["wallOwnLine"],
                    wallpaper=self.c.get("projector_wallpaper") or "", strip=bool(self.c.get("projector_strip")))

    def describe(self, v, plan):
        """Stable field names for downloaded records and the history of settings."""
        c, voice, out, wall, room = self.c, plan["voice"], plan["out"], self.wall(v, plan), plan["room"]
        port, screens = c.get("port") or 5000, room["screens"]
        p = voice["params"]
        result = {"Source language": "Auto-detect", "Target languages": " + ".join(plan["langs"]),
                  "Gate music": v["autoMode"], "Talk over music": v["musicGate"],
                  "Gate prayer (experimental)": v["autoPrayer"], "Attendant": v["attendant"],
                  "Keyboard shortcuts": bool(v.get("keys")), "About this service": v["about"] or "nothing",
                  "Pace": "Soniox" if plan["all_native"] or plan["every"] else PACE[plan["pace"]]["name"],
                  "Early start": plan["early"], "Speech-to-text": "Soniox " + v["sxModel"],
                  "Soniox streams": plan["streams"], "Soniox translation": plan["native"] or plan["router"] or plan["every"],
                  "Decision Router": c["router_model"] if plan["router"] else "off",
                  "Quote judge": c["quote_judge"],
                  "Marks between captions": plan["model"] if plan["marks"] else "Soniox",
                  "Extra ears": ", ".join(plan["ears"]) or "none",
                  "Wait for ears": str(c["ear_wait_ms"]) + " ms", "Translator": plan["model"],
                  "Backup translator": ", ".join(dict.fromkeys(plan["backups"].values())) or "none",
                  "Translator hears the audio": plan["model"] == AUDIO_MODEL,
                  "Wall typing": v["wallWps"], "Wall bright": v["wallHighlight"], "Wall lines": v["wallLines"], "Wall line per language": v["wallOwnLine"],
                  "Projectors": "; ".join(f"{port + int(k)}: {' + '.join(langs)}" for k, langs in screens.items()
                                          if k != "pp" and langs) or "none",
                  "Wall wallpaper": "on" if wall["wallpaper"] else "off",
                  "Wall dark strip": wall["strip"],
                  "Website": ", ".join(out["text"]) or "off", "Phone speech": ", ".join(out["speech"]) or "off",
                  "Languages on request": ("off" if not (c["publish"] and v["webAsk"]) else
                                           "added by themselves" if v["webAskAuto"] else "the operator adds them"),
                  "Came on request": ", ".join(x for x in v["webAsked"] if x in plan["langs"]) or "none",
                  "ProPresenter": " + ".join(screens.get("pp") or ()) or "off", "Speak": voice["on"],
                  "Record speech": v["rec"], "Auto-save on exit": v["recAuto"]}
        if voice["on"]:
            sx = p["tts_provider"] == "soniox"
            result.update({"Speakers": "; ".join(f"{x}: {name or 'default output'}" for x, name in room["speakers"].items()) or "none", "Speech service": v["ttsProv"], "Voice": (v["sxVoice"] if sx else v["elVoice"]) or "Default",
                           "Voice model": p["sx_model"] if sx else p["el_model"], "Speed": v["speed"],
                           "Voice mode": c["sx_voice_mode" if sx else "el_voice_mode"],
                           "Voice delay": str(voice["delay_s"]) + " s", "Steady delay": v["voiceSteady"],
                           "When behind": p["voice_fit"], "Voice tags": p["voice_tags"],
                           "Voiceprint match": p["voiceprint_match"]})
        return result
