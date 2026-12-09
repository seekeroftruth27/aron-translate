"""What is wrong right now, anywhere in the pipe: the list behind the light at the top of the page.

    set(key, level, text, hint="", ttl_s=None)   level: "warn" (worth a look) or "error" (broken)
    clear(key) · clear_prefix(prefix)

`text` says what is wrong in the operator's words, `hint` what to do about it; ttl_s clears an
issue nobody clears (one that only happened). The page is told on the status topic, part
`health`: {"issues": [{key, level, text, hint, since}]}, errors first, then the oldest. Each
part of the pipe says what it knows -- the Mic the input, the transcript the stream and the
voice, the server its outputs, the instance watch the other Arons -- and nothing else decides.

Any thread may call it: what it is told goes to the engine's thread, which keeps the list.
"""

LEVELS = ("warn", "error")


class Health:
    def __init__(self, engine, tell):
        """tell(value): the list as the page should have it (the status part)."""
        self._e, self._tell = engine, tell
        self._issues = {}
        engine.on("health", self._apply)

    # ---- any thread ----------------------------------------------------------------------
    def set(self, key, level, text, hint="", ttl_s=None):
        if level not in LEVELS:
            raise ValueError("level")
        self._e.post("health", op="set", key=str(key), level=level, text=str(text)[:240], hint=str(hint or "")[:240],
                     ttl_s=ttl_s)

    def clear(self, key):
        self._e.post("health", op="clear", key=str(key))

    def clear_prefix(self, prefix):
        self._e.post("health", op="clear_prefix", key=str(prefix))

    # ---- the engine's thread ---------------------------------------------------------------
    def _apply(self, op, key, level=None, text="", hint="", ttl_s=None):
        was = dict(self._issues)
        if op == "set":
            old = self._issues.get(key)
            since = old["since"] if old and old["level"] == level else self._e.clock.wall_ms()
            self._issues[key] = {"key": key, "level": level, "text": text, "hint": hint, "since": since}
            if ttl_s:
                self._e.timer("health " + key, float(ttl_s), lambda: self._apply("clear", key))
            else:
                self._e.cancel("health " + key)
        elif op == "clear":
            self._issues.pop(key, None)
            self._e.cancel("health " + key)
        elif op == "clear_prefix":
            for k in [k for k in self._issues if k.startswith(key)]:
                del self._issues[k]
                self._e.cancel("health " + k)
        if self._issues != was:
            self._tell(self.value())

    def value(self):
        return {"issues": sorted(self._issues.values(), key=lambda i: (i["level"] != "error", i["since"], i["key"]))}

    def get(self, key):
        return self._issues.get(key)
