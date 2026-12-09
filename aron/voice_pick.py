"""Which voice a caption is spoken in (ElevenLabs or Soniox).

A voice picked on the page is used as it is. "Default" (none picked) is the voice used last,
or else the one .env names (CT_EL_VOICE, CT_SX_VOICE), or else the first one the account has.
A voice the provider says is not there (a capture deleted, a typo in .env) is left out from
then on, and the caption goes to the next voice instead of going unspoken: on 2026-12-06 the
room had no voice for 43 minutes because CT_EL_VOICE had a 1 where the voice's id has an l.

Pure: the voices on each account come in through `lists`, and the voice used last is kept in
the file at `path` so that it outlives a restart. Any thread may call it.
"""
import json
import os
import threading

PROVIDERS = ("elevenlabs", "soniox")
WHY = {"asked": "picked", "last": "used last", "env": "set in .env", "first": "the first on the account"}


def not_found(err):
    """Whether a provider's error says the voice itself is not there. ElevenLabs answers 404
    voice_not_found; Soniox 400 "Invalid voice '…' for model '…'" (both measured 2026-12-07)."""
    s = str(err or "").lower()
    return "voice_not_found" in s or "voice_does_not_exist" in s or "invalid voice" in s or \
        s.startswith("elevenlabs tts 404")


class VoicePick:
    def __init__(self, lists, path=None, env=None, log=print):
        """lists: {provider: fn() -> (voices [{voice_id, name}], error)}; env: {provider: voice id}."""
        self._lists, self._path, self._env, self._log = lists, path, dict(env or {}), log
        self._lock = threading.Lock()
        self._gone = {p: set() for p in PROVIDERS}
        self._last = self._load()

    def _load(self):
        try:
            with open(self._path, encoding="utf-8") as f:
                d = json.load(f)
            return {p: d[p] for p in PROVIDERS if isinstance(d.get(p), str) and d[p]}
        except (OSError, TypeError, ValueError):
            return {}

    def _voices(self, provider, whole=False):
        """The account's voices. whole: only a list that came back without an error, or [] -- one
        that failed in part (Soniox's built-ins, with its captures) says nothing about what is gone."""
        try:
            vs, err = self._lists[provider]()
        except Exception:                                    # noqa: BLE001 -- no list: nothing to check against
            vs, err = [], "failed"
        if whole and err:
            return []
        return [v for v in vs or () if isinstance(v, dict) and v.get("voice_id")]

    def pick(self, provider, wanted=None):
        """(voice id, why) for a caption: `wanted` unless it is gone, else Default. (None, why)
        when there is no voice at all. Only Default reads the account's list (cached)."""
        with self._lock:
            gone = set(self._gone.get(provider, ()))
            if wanted and wanted not in gone:
                return wanted, "asked"
            for why, vid in (("last", self._last.get(provider)), ("env", self._env.get(provider))):
                if vid and vid not in gone:
                    return vid, why
        for v in self._voices(provider):
            if v["voice_id"] not in gone:
                return v["voice_id"], "first"
        return None, "no voice"

    def default(self, provider):
        """What Default speaks with now, for the picker: {voice_id, name, why} or None. The list
        is checked here (it was just fetched): a .env voice not on the account is gone, when the
        whole list came back."""
        vs, whole = self._voices(provider), self._voices(provider, whole=True)
        env = self._env.get(provider)
        if whole and env and all(v["voice_id"] != env for v in whole):
            self.gone(provider, env, quiet=True)
        vid, why = self.pick(provider)
        if not vid:
            return None
        name = next((v.get("name") for v in vs if v["voice_id"] == vid), None) or vid
        return {"voice_id": vid, "name": name, "why": WHY.get(why, why)}

    def env_missing(self, provider):
        """The voice .env names, if the account does not have it (None if it does, or cannot say)."""
        env, vs = self._env.get(provider), self._voices(provider, whole=True)
        return env if env and vs and all(v["voice_id"] != env for v in vs) else None

    def name(self, provider, vid):
        return next((v.get("name") for v in self._voices(provider) if v["voice_id"] == vid), None) or vid

    def used(self, provider, vid):
        """A caption was spoken in `vid`: Default is that voice from now on."""
        if provider not in PROVIDERS or not vid:
            return
        with self._lock:
            if self._last.get(provider) == vid:
                return
            self._last[provider] = vid
            last = dict(self._last)
        self._save(last)

    def gone(self, provider, vid, quiet=False):
        """The provider said `vid` is not there: no caption asks for it again."""
        if provider not in PROVIDERS or not vid:
            return
        with self._lock:
            if vid in self._gone[provider]:
                return
            self._gone[provider].add(vid)
            forget = self._last.get(provider) == vid
            if forget:
                del self._last[provider]
            last = dict(self._last)
        if forget:
            self._save(last)
        if not quiet:
            self._log(f"[voice] {provider} voice {vid} is not there: left out from now on", flush=True)

    def _save(self, last):
        if not self._path:
            return
        try:
            os.makedirs(os.path.dirname(self._path) or ".", exist_ok=True)
            tmp = self._path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(last, f)
            os.replace(tmp, self._path)
        except OSError as exc:
            self._log(f"[voice] could not keep the voice used last: {exc}", flush=True)
