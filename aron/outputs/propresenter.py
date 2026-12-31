"""ProPresenter's Message: the newest line. With the typewriter, its own thread paces it.
Following the Mic, the Message is the translation box itself: shown and hidden, never
written."""
from .worker import Output

import os
import threading
import time
from urllib.parse import quote

from synthesize import get_session as _get_http_session
from aron.config import _pp_int_env, LITE

# Optional ProPresenter projection: push each finalized caption to a ProPresenter
# "Message" over its local network API (Preferences -> Network), so ProPresenter
# overlays the live translation on the auditorium screen over whatever it is
# already showing. Server-to-server, like the website's relay (aron/outputs/web.py) -- the
# ProPresenter API sends no CORS headers, so a browser fetch to it would be
# blocked; the broker calls it instead. Configure the message once IN ProPresenter
# (a message with one text token), then point these at it:
#   CT_PROPRESENTER_URL      e.g. http://192.168.1.50:1025  (host:port from the API panel)
#   CT_PROPRESENTER_MESSAGE  the message's name, uuid, or index
#   CT_PROPRESENTER_TOKEN    the text token's name within that message (default "Caption")
CT_PROPRESENTER_URL = (os.environ.get("CT_PROPRESENTER_URL") or "").strip().rstrip("/")
# Tolerate a bare host:port (e.g. "192.168.1.50:1025"): requests needs a scheme or
# it raises "No connection adapters were found", so default the http:// the local
# ProPresenter API speaks when none was given.
if CT_PROPRESENTER_URL and "://" not in CT_PROPRESENTER_URL:
    CT_PROPRESENTER_URL = "http://" + CT_PROPRESENTER_URL
CT_PROPRESENTER_MESSAGE = (os.environ.get("CT_PROPRESENTER_MESSAGE") or "").strip()
CT_PROPRESENTER_TOKEN = (os.environ.get("CT_PROPRESENTER_TOKEN") or "Caption").strip()
PROJECT_CAPABLE = bool(CT_PROPRESENTER_URL and CT_PROPRESENTER_MESSAGE) and not LITE
# Follow the Mic: the Message is the translation box itself (e.g. a web object in
# the Message's theme carries the captions), so instead of caption text Aron only
# turns it on and off: triggered (with no token values) when the translation turns
# on -- Mic on while listening -- and cleared when it turns off: Muted (by the
# operator or Gate music) or Stop. Off by default: the Message carries the text.
CT_PROPRESENTER_FOLLOW_MIC = (os.environ.get("CT_PROPRESENTER_FOLLOW_MIC") or "").strip().lower() in ("1", "true", "yes", "on")
# ...only while one of these audience Looks is live (CT_PROPRESENTER_LOOK, names or
# uuids, semicolon-separated, e.g. "Speaking; Announcements"; matched without regard
# to case). Empty = any Look. With Looks set, the box comes on only when the
# translation is on AND one of them is live, and goes off when the operator switches
# to any other; the server asks for the live Look every few seconds while listening (Follow).
def _look_list(raw):
    """The Looks named in CT_PROPRESENTER_LOOK. Semicolons separate them, so a Look's
    name may hold a comma; a value with no semicolon is split on commas, as the
    setting was until 2026-11-21."""
    raw = raw or ""
    return [w.strip() for w in raw.split(";" if ";" in raw else ",") if w.strip()]


CT_PROPRESENTER_LOOK = _look_list(os.environ.get("CT_PROPRESENTER_LOOK"))


# Optional typewriter/rolling projection. Default "off" keeps the original
# behaviour: each finalized caption REPLACES the ProPresenter Message text in one
# shot (ProPresenter wraps it). Set CT_PROPRESENTER_TYPE=word to instead reveal
# the caption a few words at a time into a rolling, bottom-aligned lower third --
# ProPresenter has no typewriter of its own, so the broker re-sends the Message
# token as the text grows. In ProPresenter make the text box CT_PROPRESENTER_LINES
# lines tall, bottom-aligned, "shrink to fit" OFF, and the theme's transitions set
# to none (rapid re-triggers would otherwise re-run the build and flicker). The
# LINES/COLS knobs only apply in "word" mode; "off" never wraps or truncates.
CT_PROPRESENTER_TYPE = (os.environ.get("CT_PROPRESENTER_TYPE") or "off").strip().lower()
CT_PROPRESENTER_TYPE_MS = _pp_int_env("CT_PROPRESENTER_TYPE_MS", 120, 10, 5000)
# Follow the Mic: seconds without speech (Mic on) after which the box is cleared too;
# the next speech brings it back. 0 = the box stays up through any silence.
CT_PROPRESENTER_QUIET_S = _pp_int_env("CT_PROPRESENTER_QUIET_S", 10, 0, 3600)
CT_PROPRESENTER_TYPE_WORDS = _pp_int_env("CT_PROPRESENTER_TYPE_WORDS", 1, 1, 40)
CT_PROPRESENTER_LINES = _pp_int_env("CT_PROPRESENTER_LINES", 2, 1, 8)
CT_PROPRESENTER_COLS = _pp_int_env("CT_PROPRESENTER_COLS", 42, 10, 300)
# When a line rolls off the top, the caption is first re-sent one row TALLER (the
# departing line raised into an extra top row) and held this long, so it visibly
# scrolls up before disappearing, then settles back to CT_PROPRESENTER_LINES. For
# this the ProPresenter Message text box must be CT_PROPRESENTER_LINES + 1 rows
# tall (bottom-aligned). 0 disables the raise (instant drop, box may be just
# CT_PROPRESENTER_LINES tall).
CT_PROPRESENTER_SCROLL_MS = _pp_int_env("CT_PROPRESENTER_SCROLL_MS", 220, 0, 3000)
PROJECT_TYPING = PROJECT_CAPABLE and CT_PROPRESENTER_TYPE == "word"

# The ProPresenter word-stream sends at most one Message trigger this often, so a
# word-by-word reveal can never flood ProPresenter (which re-renders on every
# trigger). Reveal cadence stays CT_PROPRESENTER_TYPE_MS; only the network sends
# are coalesced to this floor.
_PP_MIN_SEND_S = 0.15


def _pp_send_text(text):
    """Set the ProPresenter Message token to `text`. Returns (ok, error-or-None).
    Best-effort: a failure is logged and reported, never raised, so neither the
    typewriter thread nor the request handler dies on a ProPresenter hiccup."""
    msg = quote(CT_PROPRESENTER_MESSAGE, safe="")
    body = [{"name": CT_PROPRESENTER_TOKEN, "text": {"text": text}}]
    try:
        r = _get_http_session().post(
            f"{CT_PROPRESENTER_URL}/v1/message/{msg}/trigger",
            json=body, headers={"Accept": "application/json"}, timeout=5)
        if r.status_code not in (200, 204):
            return False, f"ProPresenter HTTP {r.status_code}"
        return True, None
    except Exception as exc:
        print(f"[project] ERROR: {exc}", flush=True)
        return False, str(exc)[:120]


def _pp_show():
    """Show the ProPresenter Message without changing any token (follow-the-Mic
    mode: the Message's theme carries the box). Returns (ok, error-or-None)."""
    msg = quote(CT_PROPRESENTER_MESSAGE, safe="")
    try:
        r = _get_http_session().post(
            f"{CT_PROPRESENTER_URL}/v1/message/{msg}/trigger",
            json=[], headers={"Accept": "application/json"}, timeout=5)
        if r.status_code not in (200, 204):
            return False, f"ProPresenter HTTP {r.status_code}"
        return True, None
    except Exception as exc:
        print(f"[project] ERROR: {exc}", flush=True)
        return False, str(exc)[:120]


def _pp_current_look():
    """The live audience Look: (name, uuid, error-or-None). GET /v1/look/current
    (ProPresenter 7.9+). The published example nests name/uuid under "id" while the
    schema puts them at the top level, so both are read."""
    try:
        r = _get_http_session().get(
            f"{CT_PROPRESENTER_URL}/v1/look/current",
            headers={"Accept": "application/json"}, timeout=3)
        if r.status_code != 200:
            return "", "", f"ProPresenter HTTP {r.status_code}"
        d = r.json()
        if not isinstance(d, dict):
            return "", "", "ProPresenter: unexpected look reply"
        ident = d.get("id") if isinstance(d.get("id"), dict) else d
        return str(ident.get("name") or ""), str(ident.get("uuid") or ""), None
    except Exception as exc:
        return "", "", str(exc)[:120]


def _pp_look_state():
    """(active, look name, error-or-None) for the CT_PROPRESENTER_LOOK gate. With no
    Look configured the gate is always open. On an error `active` is None: unknown."""
    if not CT_PROPRESENTER_LOOK:
        return True, "", None
    name, uuid, err = _pp_current_look()
    if err:
        return None, "", err
    def norm(w):   # case and runs of spaces don't matter: "Sunday  speaking" is "Sunday Speaking"
        return " ".join(w.split()).casefold()
    wanted = {norm(w) for w in CT_PROPRESENTER_LOOK}
    return (norm(name) in wanted or norm(uuid) in wanted), name, None


def _pp_clear():
    """Hide the ProPresenter Message. Returns (ok, error-or-None)."""
    msg = quote(CT_PROPRESENTER_MESSAGE, safe="")
    try:
        r = _get_http_session().get(
            f"{CT_PROPRESENTER_URL}/v1/message/{msg}/clear",
            headers={"Accept": "application/json"}, timeout=5)
        if r.status_code not in (200, 204):
            return False, f"ProPresenter HTTP {r.status_code}"
        return True, None
    except Exception as exc:
        print(f"[project] ERROR: {exc}", flush=True)
        return False, str(exc)[:120]


def _wrap_words(words, cols):
    """Greedy word-wrap a list of words into lines of at most `cols` characters.
    A single word longer than `cols` gets its own (over-long) line."""
    lines, cur = [], ""
    for w in words:
        if not cur:
            cur = w
        elif len(cur) + 1 + len(w) <= cols:
            cur += " " + w
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


class _ProjectorTyper:
    """Streams the caption to ProPresenter a word at a time into a bottom-aligned
    rolling window that stays FULL, so the Message reads like a live lower third
    rather than one sentence flashing up and vanishing.

    Fed by commit(text): a finalized caption, whose words join the permanent
    stream. The visible text is the last CT_PROPRESENTER_LINES lines of it,
    revealed CT_PROPRESENTER_TYPE_WORDS word every CT_PROPRESENTER_TYPE_MS ms. Once
    enough words have flowed the lines stay full; a short sentence no longer clears
    the box, it just adds to the stream.

    The box is CT_PROPRESENTER_LINES rows tall, BOTTOM-ALIGNED: as a new line fills
    at the bottom the previous line moves up a row on its own, and the oldest drops
    off the top -- a plain rolling window, no extra frames. Message triggers are
    coalesced to at most one every _PP_MIN_SEND_S so the word-by-word reveal cannot
    flood ProPresenter (which re-renders on each trigger).

    A single daemon thread does the timing; it reveals more per tick (or snaps) when
    a backlog builds, so the caption never trails the room."""

    def __init__(self):
        self._lock = threading.Lock()
        self._committed = []      # finalized words -- the permanent rolling stream
        self._shown = 0           # words of it already typed out
        self._last_sent = None
        self._last_send_at = 0.0  # monotonic time of the last ProPresenter trigger
        self._wake = threading.Event()
        self._thread = None

    def _screenful(self):
        # Rough word capacity of the visible window (~6 chars/word average).
        return max(1, CT_PROPRESENTER_LINES * max(1, CT_PROPRESENTER_COLS // 6))

    def _ensure_thread(self):
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def commit(self, text):
        """A finalized caption: lock its words into the permanent stream. Memory is
        bounded to the last few windows -- the display
        never needs more, and _shown is shifted to stay pointing at the same word."""
        with self._lock:
            self._committed.extend(text.split())
            cap = self._screenful() * 4
            if len(self._committed) > cap:
                drop = len(self._committed) - cap
                self._committed = self._committed[drop:]
                self._shown = max(0, self._shown - drop)
            self._ensure_thread()
        self._wake.set()

    def clear(self):
        with self._lock:
            self._committed = []
            self._shown = 0
            self._last_sent = None
            self._last_send_at = 0.0
        self._wake.set()

    def _run(self):
        while True:
            self._wake.wait()
            while True:
                time.sleep(CT_PROPRESENTER_TYPE_MS / 1000.0)
                caught_up = False
                with self._lock:
                    target = self._committed
                    behind = len(target) - self._shown
                    if behind <= 0:                       # caught up -- wait for more words
                        self._wake.clear()
                        caught_up = True
                    else:
                        screen = self._screenful()
                        # One word per tick normally; reveal more (or snap) when a
                        # backlog builds, so the caption never trails the speaker.
                        step = CT_PROPRESENTER_TYPE_WORDS
                        if behind > 2 * screen:
                            step = behind - screen        # snap: leave ~one screen queued
                        elif behind > screen:
                            step = max(step, CT_PROPRESENTER_TYPE_WORDS * 3)
                        self._shown = min(len(target), self._shown + step)
                    wrapped = _wrap_words(target[:self._shown], CT_PROPRESENTER_COLS)
                    text = "\n".join(wrapped[-CT_PROPRESENTER_LINES:])
                # One trigger per change, coalesced to at most one every _PP_MIN_SEND_S,
                # so a word-by-word stream never floods ProPresenter. No separate
                # "scroll" frame: a bottom-aligned window moves the previous line up on
                # its own as a new line fills below it. `caught_up` flushes the final
                # state at once, so the last words are never left unsent. Sent outside
                # the lock -- the network call must not block feeds.
                if text != self._last_sent and (
                        caught_up or time.monotonic() - self._last_send_at >= _PP_MIN_SEND_S):
                    self._last_sent = text
                    self._last_send_at = time.monotonic()
                    _pp_send_text(text)
                if caught_up:
                    break


_projector_typer = _ProjectorTyper() if PROJECT_TYPING else None


SHOW = object()
RETRY_S = 3600.0                   # a box that should be up or down is asked for until something newer is


class ProPresenter:
    """send(text), hide() and show() do the network; typer is None or the typewriter."""

    def __init__(self, send, hide, typer=None, follow_mic=False, log=print, show=None):
        self._send, self._hide, self._typer, self._follow, self._show = send, hide, typer, follow_mic, show
        self._last = None
        self.out = Output("propresenter", self._do, latest=True, log=log, retry_s=RETRY_S if follow_mic else 0.0)

    def caption(self, c, a):
        if self._follow or c["kind"] in ("fix", "early") or "pp" not in (c.get("on") or ()):
            return                                       # following the Mic, it takes no text; and it only ever takes whole lines
        if (c["cap"], c["text"]) == self._last:
            return                                       # the same line, sent again
        self._last = (c["cap"], c["text"])
        if self._typer is not None:
            self._typer.commit(c["text"][:1000])
        else:
            self.out.put(c["text"][:1000])

    def clear(self):
        if self._follow:
            return                                       # the captions in the box are the wall's
        self._last = None
        if self._typer is not None:
            self._typer.clear()
        self.out.put(None)

    def _do(self, item):
        if item is SHOW:
            return self._show()
        ok = bool((self._hide() if item is None else self._send(item))[0])
        return True if ok else None if self._follow else False


class Follow:
    """The box, with the Mic: up while the translation runs (listening, the Mic on), down
    while it does not. Down too after `quiet_s` without speech, until the next word; and up
    only while a chosen Look is live. Each is asked for once, when it changes."""

    LOOK_S, TICK_S = 2.0, 1.0

    def __init__(self, engine, out, show, look=None, quiet_s=0.0, moved=lambda kind, **data: None):
        """out: the ProPresenter's Output. show() -> (ok, error). look() -> (live, its name,
        error), or None: any Look will do."""
        self._engine, self._out, self._show, self._look = engine, out, show, look
        self._quiet_s, self._moved = quiet_s, moved
        self.listening = self.on = self.quiet = False
        self.look_ok, self.state = True, None            # state: what was last asked for; None: nothing yet
        self._spoke, self._said = 0.0, None
        self._looks = Output("propresenter look", self._ask_look, latest=True)
        engine.on("speech", self.speech)
        engine.on("pp", self._heard)

    # ---- the engine's thread ---------------------------------------------------------
    def mic(self, s, gone=False):
        """The Mic changed. gone: its page went away, and the box stays as that left it."""
        was = self.listening
        self.listening = s["page"] is not None
        on = self.listening and s["mode"] == "speaking"
        if on and not self.on:
            self._spoke = self._engine.clock.mono()      # a held stretch is not silence
        started, self.on = self.listening and s["page"] != self._said, on
        self._said = s["page"]
        if not self.listening:
            for t in ("pp tick", "pp look"):
                self._engine.cancel(t)
            self.quiet = False
            if gone:
                self.state = None
            elif was:
                self._apply()
            return
        if started:
            self.state, self.look_ok = None, True        # the Look is asked for anew
            self._engine.timer("pp tick", self.TICK_S, self._tick)
            if self._look is not None:
                self._engine.timer("pp look", self.LOOK_S, self._look_again)
        self._apply()

    def speech(self):
        self._spoke = self._engine.clock.mono()

    def _tick(self):
        self._engine.timer("pp tick", self.TICK_S, self._tick)
        quiet = self._quiet_s > 0 and self.on and self._engine.clock.mono() - self._spoke > self._quiet_s
        if quiet != self.quiet:
            self.quiet = quiet
            self._apply()

    def _look_again(self):
        self._engine.timer("pp look", self.LOOK_S, self._look_again)
        self._looks.put(1)

    def _apply(self):
        state = "on" if self.on and not self.quiet and self.look_ok else "off"
        if state == self.state:
            return
        self.state = state
        why = "mic on" if state == "on" else "mic off" if not self.on else "another look" if not self.look_ok else "silence"
        self._moved("box", on=state == "on", why=why)
        self._out.put(SHOW if state == "on" else None)
        if state == "off":
            self._say("info", f"ProPresenter box off ({why})")

    def _heard(self, what, look="", live=None, err=""):
        """What ProPresenter answered."""
        if what == "failed":
            if err != self._failing:
                self._failing = err
                self._say("warn", "ProPresenter: " + err)
            return
        self._failing = ""
        if what == "shown":
            self._say("info", "ProPresenter box on (mic on)")
        elif what == "held":                             # shown on no other Look
            self.look_ok, self.state = False, "off"
            self._moved("box", on=False, why="another look")
            self._say("info", f'ProPresenter box held: look {_named(look)}is not the translation look')
        elif what == "look" and self.listening and live != self.look_ok:
            self.look_ok = live
            self._say("info", f"ProPresenter look {_named(look)}" + ("is live: the box may show" if live else "is not the translation look"))
            self._apply()

    _failing = ""

    def _say(self, level, msg):
        self._engine.hub.publish("log", "log", {"level": level, "msg": msg})

    # ---- the workers' threads ------------------------------------------------------------
    def show(self):
        """True: up, or held by the Look. None: no answer, so ask again."""
        if self._look is not None:
            live, name, err = self._look()
            if err:
                self._engine.post("pp", what="failed", err=err)
                return None
            if not live:
                self._engine.post("pp", what="held", look=name)
                return True
        ok, err = self._show()
        self._engine.post("pp", what="shown" if ok else "failed", err=err or "")
        return True if ok else None

    def _ask_look(self, _):
        live, name, err = self._look()
        if not err:
            self._engine.post("pp", what="look", look=name, live=live)
        return True


def _named(look):
    return f'"{look}" ' if look else ""
