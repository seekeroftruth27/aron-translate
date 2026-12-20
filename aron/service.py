"""Resolve operator choices against this installation. No provider calls or I/O here."""
from .pipeline.cut import PACE
from .pipeline.model import MAX_LANGS

MODELS = {
    "anthropic": ("claude-haiku-4-5", "claude-haiku-5-5", "claude-sonnet-5-5"),
    "openai": ("gpt-6-sol-fast", "gpt-6-sol", "gpt-6-luna", "gpt-6-luna-fast", "gpt-6.1-terra", "gpt-6.1-terra-fast"),
    "gemini": ("gemini-3.8-flash", "gemini-3.5-flash-lite"),
}
AUDIO_MODEL = "gemini-3.6-flash"
VOICE_LABELS = {"soniox": "Soniox v2", "eleven_v4": "ElevenLabs v4", "eleven_v4_turbo": "ElevenLabs v4 Turbo"}
PROVIDERS = {"anthropic": "Anthropic", "openai": "OpenAI", "gemini": "Google"}
MODEL_HINTS = {
    "gpt-6-luna": "The same model as the fast tier at half the price, about 0.2 s slower a caption.",
    "gpt-6-luna-fast": "The quickest and cheapest of OpenAI’s. gpt-6-sol and gpt-6.1-terra translate better.",
    "gpt-6-sol": "The same model as the fast tier at half the price, about 0.2 s slower a caption (0.4 s at p90).",
    "gpt-6.1-terra": "The same model as the fast tier at the standard price, a little slower a caption.",
    "gpt-6.1-terra-fast": "Sol's quality at half the price, about 0.1 s slower to the first word than gpt-6-sol on the fast tier.",
    AUDIO_MODEL: "Also hears each line’s audio to catch misheard words. Falls back to gpt-6-sol on the text if slow.",
}
SOUNDCHECK = {"en": "Grace and peace to you from God our Father.",
              "ro": "Har și pace vouă de la Dumnezeu, Tatăl nostru.",
              "es": "Gracia y paz a vosotros de parte de Dios nuestro Padre."}

# Audio scheduling and emergency skips still run on the device, even while disconnected.
PLAYBACK = dict(rate_steps=[[4, 1.1], [10, 1.25], [16, 1.4]], drop_at=25, drop_to=12,
                soft=6, hard=10, cap=1.1, far=12, far2=18, maximum=1.2, step=.02,
                late=30, continuation=10, safety=45)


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
        dwell, bright = c["projector_dwell"], c["projector_highlight"]
        self.defaults = dict(model=self.models[0], langs="en", sxModel=c["soniox_model"], pace=2, ears=[],
                             router=False, webText=[], webSpeech=[], webAsk=False, webAskAuto=False, webAsked=[],
                             webstream=False, ppstream=False,
                             wallWps=8, wallDwell=0 if dwell <= 0 else 500 if dwell <= 750 else 1000,
                             wallLines=c["projector_lines"], wallHighlight=bright if bright in (1, 2, 3) else 12, wallBands=5, wallpaper="", wallStrip=False,
                             autoMode=False, autoPrayer=False, musicGate="tight", attendant=attendant,
                             rec=c["record_on"], recAuto=c["record_autosave"], tts=False,
                             ttsProv=default_voice if default_voice in self.voices else next(iter(self.voices), ""),
                             speed=100, voiceDelay=None, voiceFit="condense", voiceSteady=False,
                             exprTags=False, voiceprintMatch=False, sxVoice="", elVoice="",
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
        models = [dict(id="none-fast", label="none, fast — Soniox segments, final text only", provider="Soniox")]
        for provider, ids in MODELS.items():
            for model in ids:
                label = model
                if provider == "openai":
                    label = model.removesuffix("-fast") + (" (fast tier)" if model.endswith("-fast") else " (standard tier)")
                models.append(dict(id=model, label=label, provider=PROVIDERS[provider], hint=MODEL_HINTS.get(model, "")))
        if self.c["gemini_audio"]:
            models.append(dict(id=AUDIO_MODEL, label=AUDIO_MODEL + " + audio", provider="Google", hint=MODEL_HINTS[AUDIO_MODEL]))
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
        return dict(models=models, voices=voices, max_targets=MAX_LANGS, alternatives=alternatives)

    def operator(self, plan):
        """Only the decisions the controls display. Synthesis parameters stay in the engine."""
        langs, model, voice = plan["langs"], plan["model"], plan["voice"]
        params = voice["params"]
        c, provider = self.c, params["tts_provider"]
        speakable = [lang for lang in self.targets if c["tts"] and self.can_say(params, lang)]
        return dict(native=plan["native"], router=plan["router"], router_available=plan["router_available"],
                    all_native=plan["all_native"], out=plan["out"], playback=plan["playback"],
                    targets=self._allowed(model), models=[m for m in self.models if all(x in self._allowed(m) for x in langs)],
                    model_only=[x for x in langs if x not in c["heard_languages"]], hears_audio=model == AUDIO_MODEL,
                    voice=dict(on=voice["on"], clauses=voice["clauses"], delay_s=voice["delay_s"],
                               styled=params["voice_tags"], fit=params["voice_fit"], languages=speakable,
                               match=params["voiceprint_match"],
                               expression=voice["clauses"] and c["voice_director"] != "off",
                               clone=provider in c.get("voice_clone_providers", ()),
                               accent=provider in c.get("voice_clone_accent", ())))

    @staticmethod
    def soundcheck(plan):
        lang = plan["langs"][0]
        if lang not in SOUNDCHECK:
            lang = "en"
        return lang, SOUNDCHECK[lang]

    def resolve(self, values, changes=None):
        """Loading an old file tolerates missing capabilities. Reject invalid explicit edits atomically."""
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
        for key in ("webText", "webSpeech", "webAsked"):
            v[key] = [x for x in targets if x in v[key]]
        available = {e["name"] for e in c["ears"]}
        v["ears"] = list(dict.fromkeys(x for x in v["ears"] if x in available))[:4]
        return v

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

    def plan(self, v, rest=None, wide=False):
        c, langs = self.c, v["langs"].split(",")
        heard = [x for x in langs if x in c["heard_languages"]]
        native = v["model"] == "none-fast"
        router = bool(c["router"] and v["router"] and heard and not native)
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
        voice = dict(on=bool(c["tts"] and v["tts"]), clauses=clauses, params=params,
                     delay_s=max(delay, 8) + c["voice_style_s"] if styled else delay)
        text = v["webText"] if c["publish"] else []
        speech = [x for x in text if c["tts"] and x in v["webSpeech"] and self.can_say(params, x)]
        out = dict(web=bool(text), text=text, speech=speech, project=bool(c["propresenter"] and v["ppstream"]))
        translations = heard if native or router else []
        all_native = native or router and heard == langs
        pace = 2 if all_native else v["pace"]
        own = self.layout(langs, translations, rest, wide) if len(langs) > 1 else translations
        pair = translations if translations and not own else []
        return dict(langs=langs, targets_only=True, auto_flip=True, model=v["model"], router=router,
                    router_available=bool(c["router"] and heard and not native),
                    streams=max(1, len(own)), soniox_targets=own, two_way=pair,
                    sx_targets=own if len(langs) > 1 else None,
                    hints=heard if len(heard) >= 2 else [],
                    shared_target=own[0] if own and len(langs) > 1 else None,
                    min_chars=PACE[pace]["min"], pace=pace, sx_model=v["sxModel"], ears=v["ears"],
                    voice=voice, out=out, playback=PLAYBACK, native=native, all_native=all_native)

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
                    sx_model=plan["sx_model"], translate_to=into, ears=plan["ears"])

    @staticmethod
    def wall(v, count):
        return dict(wps=v["wallWps"], dwell=v["wallDwell"], highlight=v["wallHighlight"],
                    lines=v["wallLines"], font=115 if v["wallLines"] == 2 else 100,
                    bands=max(1, min(v["wallBands"], count)), wallpaper=v.get("wallpaper") or "",
                    strip=bool(v.get("wallStrip")))

    def describe(self, v, plan):
        """Stable field names for downloaded records and the history of settings."""
        c, voice, out = self.c, plan["voice"], plan["out"]
        p = voice["params"]
        result = {"Source language": "Auto-detect", "Target languages": " + ".join(plan["langs"]),
                  "Gate music": v["autoMode"], "Talk over music": v["musicGate"],
                  "Gate prayer (experimental)": v["autoPrayer"], "Attendant": v["attendant"],
                  "Pace": "Soniox segments" if plan["all_native"] else PACE[plan["pace"]]["name"], "Speech-to-text": "Soniox " + v["sxModel"],
                  "Soniox streams": plan["streams"], "Soniox translation": plan["native"] or plan["router"],
                  "Decision Router": c["router_model"] if plan["router"] else "off",
                  "Quote judge": c["quote_judge"], "Extra ears": ", ".join(plan["ears"]) or "none",
                  "Wait for ears": str(c["ear_wait_ms"]) + " ms", "Translator": plan["model"],
                  "Translator hears the audio": plan["model"] == AUDIO_MODEL,
                  "Wall typing": v["wallWps"], "Wall hold": v["wallDwell"], "Wall bright": v["wallHighlight"],
                  "Wall lines": v["wallLines"], "Wall bands": v["wallBands"],
                  "Wall wallpaper": "on" if v.get("wallpaper") else "off",
                  "Wall dark strip": bool(v.get("wallStrip")),
                  "Website": ", ".join(out["text"]) or "off", "Phone speech": ", ".join(out["speech"]) or "off",
                  "Languages on request": ("off" if not (c["publish"] and v["webAsk"]) else
                                           "added by themselves" if v["webAskAuto"] else "the operator adds them"),
                  "Came on request": ", ".join(x for x in v["webAsked"] if x in plan["langs"]) or "none",
                  "ProPresenter": out["project"], "Speak": voice["on"],
                  "Record speech": v["rec"], "Auto-save on exit": v["recAuto"]}
        if voice["on"]:
            sx = p["tts_provider"] == "soniox"
            result.update({"Speech service": v["ttsProv"], "Voice": (v["sxVoice"] if sx else v["elVoice"]) or "Default",
                           "Voice model": p["sx_model"] if sx else p["el_model"], "Speed": v["speed"],
                           "Voice mode": c["sx_voice_mode" if sx else "el_voice_mode"],
                           "Voice delay": str(voice["delay_s"]) + " s", "Steady delay": v["voiceSteady"],
                           "When behind": p["voice_fit"], "Voice tags": p["voice_tags"],
                           "Voiceprint match": p["voiceprint_match"]})
        return result
