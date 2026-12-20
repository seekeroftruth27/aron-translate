"""Languages on request: a reader of the website asks for a language the service does not have
(web/captions/ask.php), and the operator sees the request beside the tags.

Pure. The poller (aron/outputs/web.py WebAsks) tells the website what is on offer and brings back
how many phones read or ask for each language; this says what is offered, shows the operator what
is asked, and turns an answer into settings. Everything is the engine thread's, but `menu`, which
is replaced whole for the poller to read.

Settings: webAsk (take requests), webAskAuto (add them without asking), webAsked (the languages
that are in the service because a phone asked).
"""
from .pipeline.model import MAX_LANGS


class Asks:
    IDLE_S = 600.0      # added without asking: it leaves when no phone has read it for this long
    GAP_S = 15.0        # between two answers from the website, at most this much counts as unread

    def __init__(self, engine, settings, tell, names=None, say=None):
        """tell(value): the page's status part. names: {code: its name}. say(level, text): the log."""
        self._e, self._s, self._tell, self._names, self._say = engine, settings, tell, names or {}, say
        self.menu = None                        # what the website is told, or None: no requests taken
        self._want, self._heard_at, self._old = {}, None, False
        self._no = set()                        # asked for and turned down, until the transcript is cleared
        self._idle = {}                         # a language that came on request -> seconds unread
        self._named = set()                     # the requests the log has named
        engine.command("asks.accept", lambda args: self._accept(self._lang(args)))
        engine.command("asks.dismiss", lambda args: self._dismiss(self._lang(args)))
        engine.also("transcript.clear", self._cleared)
        settings.watchers.append(lambda values: self.configure())
        self.configure()

    @staticmethod
    def _lang(args):
        lang = args.get("lang") if isinstance(args, dict) else None
        if not isinstance(lang, str) or not lang:
            raise ValueError("which language?")
        return lang

    def _name(self, lang):
        return self._names.get(lang) or lang

    # ---- what is on offer ---------------------------------------------------------------
    def _offer(self):
        """The languages a phone may ask for, or None while no requests are taken: those of the
        service the website does not have, then, while there is room for another, every language
        the Model writes."""
        s = self._s
        if not (s.values.get("webAsk") and s.service.c["publish"]):
            return None
        langs, live = s.plan["langs"], s.plan["out"]["text"]
        more = s.snapshot()["plan"]["targets"] if len(langs) < MAX_LANGS else []
        return [x for x in [x for x in langs if x not in live] + [x for x in more if x not in langs]
                if x not in self._no]

    def configure(self):
        offer, out = self._offer(), self._s.plan["out"]
        self.menu = None if offer is None else {
            "on": list(out["text"]), "speech": list(out["speech"]), "offer": offer,
            "names": {x: self._names[x] for x in [*out["text"], *offer] if x in self._names}}
        asked = self._s.values.get("webAsked") or []
        self._idle = {x: s for x, s in self._idle.items() if x in asked}
        self._publish()

    def _cleared(self, args):
        """A new service: what was turned down may be asked for again."""
        if not (isinstance(args, dict) and args.get("wall")) and self._no:
            self._no = set()
            self.configure()

    # ---- what the phones want -----------------------------------------------------------
    def heard(self, want):
        """The website's answer: {language: phones reading or asking for it}. None: its files
        are from before requests."""
        now = self._e.clock.mono()
        gap = min(self.GAP_S, now - self._heard_at) if self._heard_at is not None else 0.0
        self._heard_at, self._old = now, want is None
        self._want = {k: n for k, n in (want or {}).items()
                      if isinstance(k, str) and isinstance(n, int) and not isinstance(n, bool) and n > 0}
        if self.menu is not None and self._s.values.get("webAskAuto"):
            for lang in sorted(self._asks(), key=lambda x: -self._want[x]):
                if lang in (self._offer() or ()):          # the one before may have taken the last place
                    try:
                        self._accept(lang, by_itself=True)
                    except ValueError as exc:              # the settings refuse it: not asked again
                        self._no.add(lang)
                        self._log("warn", f"website: {self._name(lang)} could not be added ({exc})")
                        self.configure()
            self._leave(gap)
        self._publish()

    def _asks(self):
        return [x for x in (self.menu or {}).get("offer", ()) if x in self._want]

    def _leave(self, gap):
        """Added without asking, and nobody reads it any more: it goes as it came."""
        langs = self._s.plan["langs"]
        for lang in list(self._s.values.get("webAsked") or []):
            if lang in self._want:
                self._idle[lang] = 0.0
                continue
            self._idle[lang] = self._idle.get(lang, 0.0) + gap
            if self._idle[lang] >= self.IDLE_S and lang in langs[1:]:      # never the room's own, the first
                langs = [x for x in langs if x != lang]
                self._s.set({"langs": ",".join(langs)})
                self._log("info", f"website: {self._name(lang)} left the service: no phone has read it for "
                                  f"{round(self.IDLE_S / 60)} minutes")

    # ---- the operator's answer -------------------------------------------------------------
    def _accept(self, lang, by_itself=False):
        if self.menu is None or lang not in self.menu["offer"]:
            raise ValueError("not asked for any more")
        s, v = self._s, self._s.values
        langs, changes = s.plan["langs"], {}
        if lang not in langs:
            changes["langs"] = ",".join([*langs, lang])
            changes["webAsked"] = [x for x in v.get("webAsked") or [] if x in langs] + [lang]
        changes["webText"] = [x for x in v["webText"] if x != lang] + [lang]
        # Its speech as the others have theirs: a service that gives phones none gives it none.
        if s.plan["out"]["speech"] and lang in s.snapshot()["plan"]["voice"]["languages"]:
            changes["webSpeech"] = [x for x in v["webSpeech"] if x != lang] + [lang]
        s.set(changes)
        self._log("info", f"website: {self._name(lang)} added on request" + (", by itself" if by_itself else ""))

    def _dismiss(self, lang):
        if self.menu is None or lang not in self.menu["offer"]:
            return
        self._no.add(lang)
        self._log("info", f"website: {self._name(lang)} not in this service; it is not offered again until Clear")
        self.configure()

    def _log(self, level, text):
        if self._say:
            self._say(level, text)

    # ---- the page -----------------------------------------------------------------------
    def _publish(self):
        on = self.menu is not None
        asks = [{"lang": x, "n": self._want[x]} for x in sorted(self._asks(), key=lambda x: -self._want[x])] if on else []
        for a in asks:
            if a["lang"] not in self._named:
                n = a["n"]
                self._log("info", f"website: {n} phone{'' if n == 1 else 's'} ask{'s' if n == 1 else ''} for {self._name(a['lang'])}")
        self._named = {a["lang"] for a in asks}
        live = self._s.plan["out"]["text"] if on else []
        self._tell({"on": on, "old": on and self._old, "asks": asks,
                    "reading": {x: self._want[x] for x in live if x in self._want}})
