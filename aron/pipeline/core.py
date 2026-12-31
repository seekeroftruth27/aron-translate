"""From what Soniox says to captions (V3-DESIGN.md §5). Ported from the page that decided
(validation/v2/index.html).

Soniox translates in segments: a segment's final words, then their translation in one message,
then the next segment's words. So each translation belongs to exactly the words finalised before
it. Under "none, fast" that is a caption, committed beside its words at once. With the Router it is
checked first, and with Pace on Soniox the Model writes each anew (router.py). Nothing tentative
is ever shown, so no word on the wall changes.

With another Pace, what is heard is cut into units (cut.py), from the finals and the tentative
tail (wet.py), and the units go to the translator one call at a time (pump.py). With three
languages or more, each unit goes to every language but the spoken one, each by a translator of
its own (pump.Lane), each into a band of its own (direction.py).

With multiple targets where Soniox cuts the captions, each supported target has one Soniox
stream (sxlane.py). The first also supplies the original words, cut into rows as with a translator.

A setting may change at any word. Where each stream stands in the page's audio is known
(`taken`), so whoever makes a language's captions next goes on from the last word the one before
took: nothing is lost, and nothing said twice (_give_over, 2026-12-15).

handle(now, wall, input, ...) takes one input and the time (ms, the engine's clock; epoch
ms), and gives back what is to be done, in order:

    ("row", j, here) ("live", seq, text, tail, ats?) ("held", seq, note)
                                                                 here: not cleared from the transcript;
                                                                 note "": its words are heard again; ats: where
                                                                 each word ends, as a row has it (packets.py)
    ("caption", "final" or "fix" or "partial" or "edit" or "early", cap, text, lang, src, t, n)
                                                                 the wall and every output; n: whose row
    ("caption", ..., n, band)                                    three languages or more: its band, and
                                                                 its language always
    ("draft", n, text) ("failed", n, text)                       a translation coming in; what went wrong
    ("caption", "final", cap, text, lang, src, t, n, band, by)   a language's own stream (sxlane.py): who made it
    ("draft", n, text, lang, band) ("failed", n, text, lang, band)   three or more: which language and band
    ("revised", seq, text)                                       a row's words as Soniox finalised them
    ("say", cap, text, lang, t) ("shown", cap, said)             the voice; when its words were said
    ("ask", call, what, body) ("drop", call)                     what: route, translate, quote; drop: not waited for
    ("trouble", model, why, backup)                              it is late or fails time and again, and who writes its
                                                                 lines meanwhile ("": nobody); why "": it is well again
    ("timer", name, ms) ("cancel", name)
    ("history", body) ("history_fix", body)                      the translator's context; a line of it set right
    ("packet", seq, text, prev)                                  the ears
    ("stream", "open" or "close" or "finalize" or "reopen")       the main stream, and open and close every language's
    ("lane_stream", lang, "finalize" or "reopen")                 a language's own stream (sxlane.py)
    ("spoken", lang, place)                                      who speaks now, and where they began
    ("log", level, text) ("lat", key, ms) ("reason", why) ("light", state, text)
    ("cache", cache, model) ("home", lang) ("direction", lang) ("auto_flip", on)
    ("error", text)                                              the input was dropped

Inputs are the methods named _in_. A translator's answer comes line by line (pump.py).
"""
import collections
import re

from .. import js
from . import cut, fillers, quotes
from .direction import Direction
from .early import VERB_LAST, Said
from .gate import Gate
from .joins import Joins
from .model import Cap, Config, Row
from .packets import Packets
from .pump import Lane, Pump
from .router import EVERY, Answers, Router
from .seams import Commits, patch
from .stream import AGAIN, BARE_WORDS, DRY_WAIT_MS, NEAR, TIMES, begins, behind, unsure
from .sxlane import SxLane
from .wet import Wet
from .words import Token, Words, majority

LAG_STALE_MS = 1000                # no audio sent this long: there is no "behind the room" to measure
QUOTE_MS, QUOTE_BEFORE = 3000, 3
BACK_MS = 2500                     # a change of settings opens the next streams no further back than this (due)
REPLY_WAIT_MS = 1000               # give the original stream time to report a reply another stream translated
AHEAD_MS = 2000                    # a row waits for the last words of its captions, if they are no further on than this
SPOKEN_LETTERS = 20                # a run this long in one language says who speaks now: not a word or two quoted
APART_LETTERS = 12                 # a passage Soniox does not translate, not a word it was unsure of (as gate.py's TONGUE_LETTERS)
HELD = {"singing": "(music — not translated)", "prayer": "(communal prayer — not translated)"}
LANE_CALLS = 200                   # whose each call was: the newest kept
RECENT = 8                         # units kept for a translator that takes over from a language's own stream
OFF_BAND = 5                       # a caption no band shows: its language is the one spoken (sxlane.py)
NOTED = 500                        # captions whose spoken language is remembered (spoken_in)
APART_MS = 60000                   # in the record, what is said after a Start stands so far from what was said before
_MARK = re.compile("[.,!?;:…]")


def _number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


class Cut:
    """A unit as it was cut, for every translator it goes to. ats, begun: where each of its words ended in
    the page's audio, and began; src: the language spoken then; after: where a stream begins that is to hear it."""
    __slots__ = ("text", "row", "said", "conf", "span", "ats", "src", "after", "begun")

    def __init__(self, text, row, said, conf, span, ats, src, after, begun=()):
        self.text, self.row, self.said, self.conf, self.span = text, row, said, conf, span
        self.ats, self.src, self.after, self.begun = ats, src, after, begun

    def since(self, place):
        """What of it was said after a place: all of it, its last words, or None. A mark standing alone
        (a dash, a "?" that came late) has no place: it is of the words before it."""
        words, known = js.words(self.text), [i for i, at in enumerate(self.ats) if at is not None]
        if place is None or not known or len(words) != len(self.ats):
            return self
        n = next((i for i in known if self.ats[i] > place + NEAR), len(words))
        if n == known[0]:
            return self
        return (Cut(" ".join(words[n:]), self.row, self.said[n:], self.conf[n:], self.span, self.ats[n:], self.src, place, self.begun[n:])
                if n < len(words) else None)


class Pipeline:
    def __init__(self, cfg=None, home="", caps=0):
        """home: the room's language, from services before. caps: the last caption's number."""
        self.cfg, self.now, self.wall, self.placed = cfg or Config(), 0, 0, False
        self._fx, self._calls, self._call, self._rests, self._armed = [], {}, 0, 0, set()
        self.cutter = cut.Cutter(self.cfg)
        self.tail_toks, self.audio_ms, self.bare_words = [], 0, BARE_WORDS
        self._idle, self._depth, self._xl_run, self.editable = None, 0, False, {}
        self.units, self.wet, self.pump = 0, Wet(self), Pump(self)
        self.lanes, self._lane_calls = {}, {}            # three languages or more: each's translator; their calls
        self.sx = {}                                     # ...where Soniox writes them: each's own stream (sxlane.py)
        self.gate, self.direction, self.router, self.answers = Gate(home), Direction(), Router(self), Answers()
        self.quotes, self.commits, self.joins = quotes.Quotes(self._edit, self.log), Commits(), Joins(self, self)
        self.lines, self.rows = [], {}                   # every row as the record has it; those in the transcript
        self.page, self.dead = 0, 0                      # counts the clears; the newest caption wiped
        self.last, self.caps = None, caps                # the newest caption
        self.mode, self.listening, self.held, self.stream = "speaking", False, False, False
        self.segments, self.spoke_at = 0, 0
        self._seq, self._unit_at, self._gap, self._ear_prev = 0, 0, 0, ""
        self._going = ""                                 # the language of the last unit
        self.spoken, self._run_lang, self._run_letters, self._run_from = "", "", 0, None   # who speaks (_spoken)
        self._join, self._src_at = False, 0
        self._bare, self._run, self._dry_at, self._fin = 0, 0, 0, False
        # A place is ms of the page's audio since its first, through every stream and socket
        # (aron/soniox.py). `taken`: where the last word taken from what is heard ended: cut into a
        # unit, or (Soniox's captions) committed with its translation. Whenever a stream goes, what
        # was heard after it is forgotten, `taken` moves up to just before the first word of it
        # (begins), and the next stream begins there and hears it again. `got`: the words of a
        # language's captions up to a place were another's to make: {lang: place}. `_left`: where
        # those of a language since taken away stood.
        # placed: the streams' places are told. Where they are not (the comparison with the v2 page),
        # the words stay, and what wet ink owes is paid by the words heard again (wet.py), as there.
        self.base, self.taken, self.got, self._left = 0.0, 0.0, {}, {}
        self._from, self._caught = 0.0, 0                # `taken` as this stream opened; opened anew to catch up, so often in a row
        self._told = 0.0                                 # where the last word it told ends
        self._recent, self._refill, self._dry_to = collections.deque(maxlen=RECENT), collections.deque(), 0.0
        self._past = {}                                  # the rows a Clear took off the page: a caption of theirs may be on its way
        # For what the room is shown, which is the Transcript's to say: a caption -> the language its words were
        # spoken in (_place); the rows finished since it last looked, in a language of the service (_as_said).
        self.spoken_in, self.own = {}, []
        # What the operator's rows go by (packets.py). zero: places begin anew at every Start, and in the record
        # they go on (_told).
        self.packets, self.zero = Packets(), 0
        self._forget()
        self.direction.set_langs((), self.cfg)
        self._sync_sx()

    # ---- in and out --------------------------------------------------------------------------
    def handle(self, now, wall, what, /, **data):
        self.now, self.wall = now, wall
        try:
            getattr(self, "_in_" + what)(**data)
            self.router.run()                            # after the input, as a promise waits for the script
            for x in list(self.sx.values()):
                x.router.run()
            for joins in self._all_joins():
                joins.settle()
        except Exception as exc:                         # noqa: BLE001 -- what was done stands
            self.emit("error", f"{what}: {type(exc).__name__}: {exc}")
        fx, self._fx = self._fx, []
        return fx

    def emit(self, *effect):
        self._fx.append(effect)

    def log(self, level, text):
        self.emit("log", level, text)

    def light(self, state, text):
        self.emit("light", state, text)

    def lat(self, key, ms):
        if ms is not None and 0 <= ms < float("inf"):
            self.emit("lat", key, ms)

    def new_call(self):
        self._call += 1
        return self._call

    def rest(self, ms, done, call=None):
        """done(None, True) after `ms`, unless unask comes first. Where nobody is asked anything meanwhile, its number
        is below nought."""
        if call is None:
            self._rests -= 1
            call = self._rests
        self._calls[call] = done
        self.emit("timer", f"call {call}", ms)
        return call

    def ask(self, what, body, ms, done):
        """done(answer, late) once: the provider's answer, or None; late when `ms` ran out."""
        call = self.rest(ms, done, self.new_call())
        self.emit("ask", call, what, body)
        return call

    def unask(self, call):
        """It is not waited for any more."""
        if self._calls.pop(call, None):
            self.emit("cancel", f"call {call}")
            if call > 0:
                self.emit("drop", call)

    def arm(self, name, ms):
        self._armed.add(name)
        self.emit("timer", name, ms)

    def cancel(self, name):
        if name in self._armed:
            self._armed.discard(name)
            self.emit("cancel", name)

    def owns(self, call, pump):
        """A translator's call, and whose it is: the one translator's, or a lane's."""
        self._lane_calls.pop(call, None)
        if pump is not self.pump:
            self._lane_calls[call] = pump
            while len(self._lane_calls) > LANE_CALLS:
                del self._lane_calls[next(iter(self._lane_calls))]

    def pump_of(self, call):
        return self._lane_calls.get(call, self.pump)

    def pumps(self):
        """The one translator, and with three languages or more each language's."""
        return [self.pump, *(lane.pump for lane in self.lanes.values())]

    def waiting(self):
        """Units waiting for a translator, or lines for their turn before the wall: the most any one has."""
        return max(*(len(p.pending) for p in self.pumps()), *(r.waiting() for r in (self.router, *(x.router for x in self.sx.values()))))

    def lane(self, lang):
        if lang not in self.lanes:
            self.lanes[lang] = Lane(self, lang)
        return self.lanes[lang]

    def _in_answer(self, call, data):
        """data: what the provider gave; {"error": why}; None for nothing."""
        pump = self.pump_of(call)
        if call in pump.calls:
            pump.answer(call, data)
            return
        done = self._calls.pop(call, None)
        if done:
            self.emit("cancel", f"call {call}")
            done(data, False)

    def _in_line(self, call, line):
        """One line of a translator's answer."""
        self.pump_of(call).line(call, line)

    def _in_end(self, call):
        self.pump_of(call).end(call)

    def _in_timer(self, name):
        what, _, n = name.partition(" ")
        self._armed.discard(name)
        if what == "call":
            done = self._calls.pop(int(n), None)
            if done:
                if int(n) > 0:
                    self.emit("drop", int(n))
                done(None, True)
        elif what == "idle":
            self._idle_rang()
        elif what == "replies":
            self._fill_replies()
        elif what == "wet":
            if self.wet_on():
                self._cut("size", keep_idle=True)        # the idle timer's count goes on
        elif what == "early":
            self.begin_early()
        else:
            self.pump_of(int(n)).timer(what, int(n))

    # ---- a session ---------------------------------------------------------------------------
    def _forget(self):
        """What was half said is gone with the stream it was said on. Its row, if nothing is in it, is
        the next words'."""
        self._end_early()
        empty = [r for r in (*self._refill, self._live) if r is not None and r.upto is None and not r.captioned()] if self.placed else ()
        self.words, self._live, self.tap = Words(), None, None       # _live: the row of what is being heard
        self._replies = []
        self.cancel("replies")
        self._backup, self._skip_to = None, None         # another target supplying the original during a reconnect
        self._owed_to = 0                                # Soniox's captions: where the newest word waiting for its translation ends
        self._since = None                               # `taken` before the words here that it never translates
        self._xl, self._xl_src, self._in_run, self._lang = "", None, False, ""
        self.tail_toks, self._xl_run = [], False
        if self.placed:
            self._unit_at = 0                            # the v2 page counted the time muted as waiting
        self._recent.clear()
        self._refill = collections.deque(empty)
        self._cancel_idle()
        self.wet.reset()
        self.router.forget()
        for x in self.sx.values():
            x.forget()

    def caption_mode(self):
        """With one target, or a pair translated both ways, this stream's segments are the captions.
        With streams of their own, SxLane reads each one's captions instead."""
        return self.cfg.by_segments()

    def wet_on(self):
        return not self.caption_mode()

    def soniox_cuts(self):
        """The captions are Soniox's own segments. Each goes by the language its words were in
        (band_for), so the language spoken follows the speaker with Auto off too: held by hand, it
        would only mislabel them (2026-12-14)."""
        return self.cfg.soniox_cuts()

    def named(self, by):
        """Who wrote a caption, where the page says it: always with the Router; where the Model writes
        them all, only of one that it did not write."""
        return by if self.cfg.router or self.cfg.every and by != self.cfg.model else ""

    def wrote(self, cap, why, by, alone, tag=""):
        """A segment's caption went up. Where a Model writes them all, one can be corrected with a click, as with
        a unit's; alone: its row has no other (keep)."""
        self.log("info", f"{tag}{'Soniox' if why == 'soniox' else by if why == EVERY else 'Router → ' + why} caption [{js.length(cap.text)}c] {js.clip(cap.text, 60)}")
        if why == EVERY and alone and cap.text:
            self.editable[cap.id] = cap

    # ---- each language's own stream (sxlane.py) ---------------------------------------------------
    def sx_on(self):
        """Multiple targets, with Soniox writing at least one of them by a stream of its own."""
        return self.soniox_cuts() and self.cfg.several() and not self.cfg.two_way()

    def sx_langs(self):
        """The languages with a stream of their own, in the order ticked."""
        return self.cfg.own_streams()

    def _sync_sx(self):
        want = self.sx_langs()
        if self._backup not in want:
            self._backup = None
        for x in [x for x in self.sx if x not in want]:
            gone = self.sx.pop(x)
            gone.joins.over(gone=True)
            _add_tally(self.router.tally, gone.router.tally)
        for x in want:
            if x not in self.sx:                         # it begins where its captions stand; one just ticked, with the sentence being said
                self.sx[x] = SxLane(self, x, self.got.get(x, self.begins()))

    def _in_lane_open(self, lang, tap=None, base=None):
        x = self.sx.get(lang)
        if x is not None and self.listening and not self.held:
            self.placed = self.placed or base is not None
            x.open(tap, base)

    def _in_lane_soniox(self, lang, msg, audio=None):
        x = self.sx.get(lang)
        if x is not None and self.listening and not self.held:
            # While the first target reconnects, take the original from just one
            # surviving stream. Its translations still belong to its own reader.
            if not self.stream and self.cfg.shared_target and x.stream and self._backup in (None, lang):
                if self._backup is None:
                    self._backup, self.tap = lang, None
                    self._begin_original(x.base)
                self._read_original(msg, audio)
            x.soniox(msg, audio)

    def _in_lane_lost(self, lang):
        if self._backup == lang:
            self._backup = None
        x = self.sx.get(lang)
        if x is not None:
            x.lost()

    def band_for(self, lang, src=None):
        """A caption's band: its language's while the language its words were in is spoken (one not
        ticked: the one spoken now). OFF_BAND, which no band shows, while its own language is the one
        spoken; None with one language."""
        c = self.cfg
        if c.targets_only and c.several():
            bands = [x for x in c.langs if x != (src or self.direction.src)]
            return bands.index(lang) if lang in bands else OFF_BAND
        spoken = src if src in c.speakable() else self.direction.src
        if spoken == lang or lang not in c.langs or len(c.langs) < 2:
            return OFF_BAND if len(c.langs) >= 2 else None
        bands = [c.langs[0] if x == spoken else x for x in c.langs[1:]]
        return bands.index(lang) if lang in bands else OFF_BAND

    def row_at(self, t, place=None):
        """The row a caption of a language's own stream sits beside: the one its last word was said in.
        place: where that word ends in the page's audio. Not told, it is the newest whose first word was
        said by t, when the caption's last was; with no time, or none so early, the newest. (By t, a
        caption of words heard again went beside the next sentence: heard from what is kept, they all
        seem said just now. 2026-12-15)"""
        live = self._live
        if self.placed and place is not None:
            known = [*self._past.values(), *self.rows.values()] if place <= self.taken + NEAR else ()    # else they are still to be cut
            own = next((r for r in reversed(known) if r is not live and r.after is not None and r.after < place - NEAR), None)
            if own is not None:
                return own
            live = self._live = live or self._open_row()
            live.upto = max(live.upto or 0.0, place)     # it is cut no shorter than this
            return live
        if t is not None:
            first = self._live_said0()
            if live is not None and first is not None and first <= t:
                return live
            for row in reversed(self.rows.values()):
                if row is not live and row.said0 is not None and row.said0 <= t:
                    return row
        if live is not None:
            return live
        newest = next(reversed(self.rows.values()), None)
        if newest is None:
            newest = self._live = self._open_row()      # nothing heard yet: the row the main stream fills next
        return newest

    def said_in(self, lang, place):
        """How far on from a place, by the rows, all was said in this language."""
        after = []
        for row in reversed(self.rows.values()):
            if row.after is not None:                    # not the one being filled
                if row.upto <= place + NEAR:
                    break
                after.append(row)
        for row in reversed(after):
            if row.j.get("src_lang") != lang:
                break
            place = row.upto
        return place

    def _live_said0(self):
        for tok in (self.words.toks[0] if self.words.toks else None, self.tail_toks[0] if self.tail_toks else None):
            if tok is not None and tok.said is not None:
                return tok.said
        return None

    def entry(self, row, lang, src_lang=None):
        """Where the Router keeps what it decided of a row's caption: with the caption."""
        return self.kept(row, lang, self.band_of(lang, src_lang or row.j.get("src_lang")))

    def router_tally(self):
        """The Router's counts, every language's stream's with its own."""
        out = {k: (dict(v) if isinstance(v, dict) else v) for k, v in self.router.tally.items()}
        for x in self.sx.values():
            _add_tally(out, x.router.tally)
        return out

    def target(self):
        """The language a unit cut now is translated into."""
        return self.direction.other(self.cfg)

    def _in_start(self):
        self._forget()
        for pump in self.pumps():
            pump.reset()
        self._unit_at = self._gap = self.segments = self.audio_ms = 0
        self.spoken, self._run_lang, self._run_letters, self._run_from = "", "", 0, None
        self._forget_joins()
        self.base = self.taken = self._from = self._dry_to = self._told = 0.0    # the page's audio begins anew
        self.zero = self._furthest() + APART_MS
        self.packets.begin()
        self.got, self._left, self._caught = {}, {}, 0
        for row in self.rows.values():
            row.after = row.upto = row.first = None      # places in audio that is over: _again_from goes by them
        self._past = {}
        for x in self.sx.values():
            x.begin()
        self.spoke_at = self.now
        self.direction.reset(self.cfg)
        self.held, self.listening = False, True
        self.answers.forget()
        if self.mode == "speaking":
            self.emit("stream", "open")
        else:
            self._hold("session started while held")

    def _in_stop(self):
        self._fill_replies()
        self.listening = self.stream = False
        self.emit("stream", "close")
        self._cut("stop")
        self._end_joins()
        self.log("info", f"stopped · {self.segments} segment(s)")

    def _in_mic(self, mode, why=""):
        """The Mic moved. Muted, the stream is closed: what is sung costs nothing."""
        self.mode = mode
        if not self.listening:
            return
        if mode != "speaking" and not self.held:
            self._hold(why)
        elif mode == "speaking" and self.held:
            self.held, self.spoke_at = False, self.now   # the held stretch is not silence
            self.log("info", "pipeline resumed — reconnecting Soniox" + (f" ({why})" if why else ""))
            self.emit("stream", "open")

    def _hold(self, why):
        self.held, self.stream = True, False
        self._keep_live()
        self._forget()
        self._end_joins()
        self.emit("stream", "close")
        self.log("info", "pipeline held — Soniox socket closed" + (f" ({why})" if why else ""))

    # ---- the stream --------------------------------------------------------------------------
    def _in_open(self, base=None):
        """base: where in the page's audio it begins."""
        self.stream, self._backup = True, None
        self._begin_original(base)
        shared = self.sx.get(self.cfg.shared_target)
        if shared is not None:
            shared.open(None, base)

    def _begin_original(self, base):
        # A reconnect can replay audio for an unfinished translation, including
        # words already supplied by a different stream while this one was down.
        self._join, self._skip_to = True, None
        if self.cfg.shared_target and base is not None:
            # Retained words may have been timed on a stream that began elsewhere.
            for t in self.words.toks:
                if t.at is not None and t.s is not None:
                    t.s, t.e = t.at - base - (t.e - t.s), t.at - base
            through = self._through()
            if through > base:
                self._skip_to = through
        self._bare = self._run = self._dry_at = 0
        if base is not None:
            self.placed, self.base, self.taken = True, base, max(self.taken, base)
            self._from = self.taken
            self.audio_ms, self._told = 0, 0.0           # its own count of what it heard

    def _in_tap(self, tap):
        """The stream's audio, as the ears and the hearing translator ask for it."""
        self.tap = tap

    def _in_lost(self, every=False):
        """every: the page's socket went, and each language's own stream with this one."""
        self.stream, self._backup = False, None
        for x in self.sx.values() if every else ():
            x.lost()
        if self.listening and not self.held:
            if self.placed:
                self._unhear()
            else:
                self.wet.lost(again=True)                # its tail went with it; the next hears what it owed

    def _pending(self):
        return cut.Heard(self.words, self.wet.tail, self.tail_toks, self.wet.skip_chars, self.audio_ms)

    def begins(self):
        """Where the next stream begins, should this one go now: it is to hear every word not taken."""
        first = self._pending().first(self.taken + NEAR)
        return begins(self.taken, first and first[0], self.base + self.audio_ms, self._fin, self._told)

    def unsure(self):
        first = self._pending().first(self.taken + NEAR)
        return unsure(self.taken, first, self.base + self.audio_ms, self._told, self.now - self._src_at)

    def due(self, end, new):
        """The settings `new` open a stream. Is now the time for them (Transcript._page_said): the sentence
        before is captioned, it is known whether another word follows (stream.unsure), and the next began no
        further back than Soniox works through at once? end: the page's newest audio. What is said in a
        language that they tick, and these do not, waits for them."""
        c = self.cfg
        saying = majority([t.lang for _, _, t in self._pending().segs[-6:]])
        if len(c.langs) >= 2 and saying in new.langs and saying not in c.langs:
            return True
        heard = [x for lang, x in self.sx.items() if lang in new.langs]
        if not heard or not new.own_streams():
            heard.append(self)                           # no continuing target stream to time the change
        if any(x.unsure() for x in heard):
            return False
        places = [x.begins() for x in heard]
        for pump in self.pumps():                        # a Model's caption on its way is the last it makes of them
            if any(self._maker(new, lang) != "model" for lang in pump.calling()):
                return False
            places += pump.unbegun() if new.soniox_cuts() else []      # Soniox hears these again (_give_over)
        return end - min(places) <= BACK_MS

    def _unhear(self):
        """What was heard and not taken: the next stream hears it again."""
        self._fill_replies()
        shared = self.sx.get(self.cfg.shared_target)
        if shared is not None and shared.stream:
            shared.lost()
        self.taken, self.audio_ms = self.begins(), 0
        # A surviving target may already have sent the same words. It will
        # continue mid-sentence, so keep finals and skip them on replay.
        if not self.cfg.shared_target or not any(x.stream for x in self.sx.values()):
            self.words.forget_after(self.taken)
        self._xl, self._xl_src, self._in_run, self._xl_run = "", None, False, False
        self.tail_toks, self._unit_at, self._owed_to = [], 0, 0
        if not self.words.text:
            self._since = None
        self._cancel_idle()
        self.wet.reset()
        for pump in self.pumps():
            pump.early.again()
        if self.cfg.shared_target and self.words.text:
            self._arm_idle()                             # no new words may come after a disconnect

    def _ends(self, tk):
        """Where a token ended in the page's audio."""
        end = tk.get("end_ms")
        return self.base + end if self.placed and end is not None else None

    def _took(self, place):
        """Everything up to there is taken. Returns where it stood before these words."""
        before, self._since = self._since if self._since is not None else self.taken, None
        self.taken = max(self.taken, place or 0.0)
        return before

    def _through(self):
        """Where the latest final word of the original ends, including the unfinished row."""
        return max([self.taken] + [t.at for t in self.words.toks if t.at is not None])

    def offer_reply(self, words, n, end):
        """Another stream translated words the original may have missed (v6, especially
        when the speaker is using the first target language). Keep its actual source tokens
        briefly in case this is just a difference in arrival times."""
        through = self._through()
        if not self.stream or end is None or end <= through:
            return
        first = words.first(n)
        if first is None or first[0] < through:
            return
        tokens = []
        for t in words.toks:
            if t.a >= words.sent + n:
                break
            if t.at is None or t.s is None:
                return
            tokens.append(dict(text=words.text[t.a - words.sent:t.b - words.sent], language=t.lang,
                               start_ms=t.at - self.base - (t.e - t.s), end_ms=t.at - self.base, confidence=t.conf,
                               is_final=True, translation_status="original"))
        # The translation gets a row immediately. If the audio already contains a
        # full pause, finish the previous sentence before assigning that row, even
        # when the idle timer is still waiting for the first stream. Leave any
        # tentative continuation or earlier outstanding reply alone.
        if (self._live and self.words.text and not self.wet.tail and not self._replies
                and first[0] - through >= self.cutter.stop()["pause"]):
            self._cut("hardidle")
        if not self._replies:
            self.arm("replies", REPLY_WAIT_MS)
        self._replies.append((first[0], end, tokens))

    def _fill_replies(self, before=None):
        """Only fill complete gaps. Never replace a word or infer one from a translation."""
        if not self._replies:
            return
        keep = []
        for start, end, tokens in sorted(self._replies, key=lambda r: r[0]):
            through = self._through()
            if end <= through or start < through:
                continue
            if before is not None and end > before:
                keep.append((start, end, tokens))
                continue
            self.wet.passed()                            # what was sent early was said before these
            if not js.has_letnum(self.words.text):       # ... and has its full stop, which can come in front of them here
                tokens = tokens[next((i for i, t in enumerate(tokens) if js.has_letnum(t["text"])), 0):]
            self._read_original({"tokens": tokens}, None)
            self._skip_to = end                          # ignore a late copy of the same words
        self._replies = keep
        if not keep:
            self.cancel("replies")

    def _in_soniox(self, msg, audio=None):
        """One message. audio: (how much this stream was sent, ms; how long ago the last went)."""
        if self._replies:
            for tk in msg.get("tokens") or ():
                if tk.get("is_final") and tk.get("translation_status") != "translation" and tk.get("start_ms") is not None:
                    self._fill_replies(self.base + tk["start_ms"])
                    break
        self._read_original(msg, audio)
        shared = self.sx.get(self.cfg.shared_target)
        if shared is not None:
            shared.soniox(msg, audio)
        self._check_dry()
        self._check_late(audio)

    def _read_original(self, msg, audio):
        starting, before, caption = not js.trim(self.words.text), self.spoke_at, self.caption_mode()
        tail, active, translated, final, end, first = "", False, False, False, 0, True
        self.tail_toks = []                              # the tentative tail is new every message
        total = msg.get("total_audio_proc_ms")
        if _number(total) and total > self.audio_ms:
            self.audio_ms = total
        for tk in msg.get("tokens") or ():
            tx = tk.get("text") or ""
            if tx == "<end>":                            # a pause: the tail first, as this message has it
                if self.wet_on() or self.wet.debt > 0:
                    self.wet.sync(tail)
                self._apart()
                self._cut("endpoint")
                active = True
                continue
            if tx == "<fin>":
                if self._dry_at:
                    self._fin = True                     # what follows is heard again by the next stream
                    break
                continue
            if tk.get("translation_status") == "translation":
                if caption:
                    self._translation(tk, tx)
                    active = translated = True
                elif tk.get("is_final") and not self._xl_run and not self.cfg.several():
                    self._xl_run = active = True         # a segment ended: the cut looks again now
                continue
            if self._skip_to is not None and tk.get("end_ms") is not None and self._ends(tk) <= self._skip_to:
                continue
            if first and self._join and not js.space(tx[:1]) and self.words.open_ended():
                tx = " " + tx                            # a new stream's first word comes without its space
            first = False
            self._unit_at = self._unit_at or self.now
            if js.has_letnum(tx):
                self._told = max(self._told, self._ends(tk) or 0.0)
            if tk.get("is_final"):
                self._join, self._xl_run, final = False, False, True
                self._final(tk, tx, audio)
                end = max(end, tk.get("end_ms") or 0)
            else:
                self.tail_toks.append(Token(len(tail), len(tail) + len(tx), tk, self._said(tk, audio), self._ends(tk)))
                tail += tx
            active = True
        if active:
            if starting:
                self._gap = self.now - before
            self.spoke_at = self.now
        if end > 0 and audio and audio[1] < LAG_STALE_MS:
            self.lat("stt", audio[1] + (audio[0] - end))
        self._spoken_tail(tail)
        wet = self.wet_on()
        if wet or self.wet.debt > 0:                     # every message can complete a sentence
            self.wet.sync(tail)
        else:
            self.wet.tail, self.wet.skip_chars = tail, 0
        if final or (wet and active):
            self._cut("size")
        # The dedicated translation streams can put a caption on the wall before
        # the original has enough words to cut. Show the final words' language now.
        if self.cfg.targets_only and final and self.words.text:
            self._turn(self.words.text, self.words.word_langs(len(self.words.text)), "original")
        if wet and active:
            self._arm_hold()
        if active:
            self._show_live(self.wet.tail)
        if translated:
            self._in_run = False                         # a segment's translation is all in one message
            if self._xl_src is not None:
                self._commit()
        elif final and caption and self._owes():
            self._ahead()
        if active and js.trim(self.words.text + (self.wet.tail if wet else "")):
            self._arm_idle()                             # the backstop, once speech stops
        if self.cfg.early:
            self.begin_early()

    def _said(self, tk, audio):
        """When a token's last sound was made: epoch ms, from where it ends in the stream's audio."""
        end = tk.get("end_ms")
        return self.wall - audio[1] - (audio[0] - end) if audio and end is not None else None

    def _final(self, tk, tx, audio):
        self._in_run, self._src_at = False, self.now     # a source word closes the translation before it
        at, counts = self._ends(tk), js.has_letnum(tx)
        self._spoken(tk, tx, at)
        owing = counts and tk.get("translation_status") != "none"
        if owing:
            self._apart()
        self.words.add(tx, tk, self._said(tk, audio), at)
        if owing:
            self._owed_to = self.words.end
        elif counts and self.caption_mode() and not self._owes():
            since = self._since if self._since is not None else self.taken
            self._took(at)                               # never translated: nothing more comes of it
            self._since = since                          # but its row, when it is cut, begins where they did
        if at is not None and at <= self._dry_to:
            return                                       # heard again: it was counted
        if _MARK.search(tx):
            self._bare = 0
        elif js.space(tx[:1]) or not self._bare:
            self._bare += 1                              # a word's first piece
        self._run = max(self._run, self._bare)

    def _spoken(self, tk, tx, at):
        """A run of final words in one language: who speaks now, and where they began. The streams follow
        (Transcript._spoken): a target whose language is being spoken needs none of its own."""
        lang, letters = tk.get("language") or "", js.letters(tx)
        if not self.cfg.targets_only or not lang or not letters:
            return
        if lang != self._run_lang:
            start = None
            if at is not None and tk.get("end_ms") is not None and tk.get("start_ms") is not None:
                start = at - (tk["end_ms"] - tk["start_ms"])
            self._run_lang, self._run_letters, self._run_from = lang, 0, start
        self._run_letters += letters
        self._say_spoken(lang, self._run_letters, self._run_from)

    def _spoken_tail(self, tail):
        """The tentative words too: Soniox finalises words it does not translate late (a guest's Greek in a
        pair's stream came final 8 s after it began, tentative after 2.4 s; 2026-12-19). The run is not
        kept: the tail is new every message."""
        if not self.cfg.targets_only:
            return
        lang, n, start = self._run_lang, self._run_letters, self._run_from
        for t in self.tail_toks:
            letters = js.letters(tail[t.a:t.b])
            if not t.lang or not letters:
                continue
            if t.lang != lang:
                lang, n = t.lang, 0
                start = t.at - (t.e - t.s) if None not in (t.at, t.s, t.e) else None
            n += letters
        self._say_spoken(lang, n, start)

    def _say_spoken(self, lang, letters, start):
        if letters >= SPOKEN_LETTERS and lang != self.spoken:
            self.spoken = lang
            self.emit("spoken", lang, start)

    def _owes(self):
        """Soniox's captions: a word kept here waits for its translation."""
        return self._owed_to > self.words.sent

    def _apart(self):
        """Soniox's captions: what waits is a passage it does not translate (a pair's third language;
        one way, what is in the captions' language already). It is no part of the sentence that
        follows: a row of its own. It went up front of that sentence, which was held with it, or
        checked and translated with words that were not its own (2026-12-15)."""
        w = self.words
        n = len(w.text)
        if not self.placed or not self.caption_mode() or self._owes() or js.letters(w.text) < APART_LETTERS:
            return
        said, conf, langs, letters, begun = w.said(n), w.conf(n), w.word_langs(n), w.lang_letters(n), self.told(w.starts(n))
        first, after = w.first(n), self._took(w.place(n))
        src, lang = js.trim(w.take(n)), majority(w.langs)
        w.langs, self._unit_at = [], 0
        row = self._seal(src, lang, begun)
        self._stands(row, said, after, first)
        held = self._tongues(letters, conf) or self.gate.same_language(src, langs, self.cfg)
        if self.cfg.targets_only:
            self._turn(src, langs, "original")
        self._heard(langs)
        self._own_words(row, held)
        if held:
            self._hold_row(row, held, src)

    def _translation(self, tk, tx):
        if tk.get("language"):
            self._lang = tk["language"]
        if not tk.get("is_final"):
            return
        if not self._in_run:
            self._in_run, self._xl_src = True, self.words.end
            if self._src_at and self.router.waits():
                self.lat("sxmt", self.now - self._src_at)
        self._xl += tx

    def _check_dry(self):
        if not self.stream:
            return
        if not self._dry_at and self._run >= self.bare_words:
            self._dry_at, self._fin = self.now, False
            self.log("warn", f"Soniox: {self._run} words with no punctuation — finalizing, then re-opening the stream")
            self.emit("stream", "finalize")
        if self._dry_at and (self._fin or self.now - self._dry_at >= DRY_WAIT_MS):
            waited, how = js.js_round(self.now - self._dry_at), "finalized" if self._fin else "no <fin>"
            if self.placed:                              # none of these words again: 40 new ones, before it is done again
                self._dry_to = max([self._dry_to] + [t.at for t in self.words.toks if t.at is not None])
                self._unhear()                           # finalized, with no word left: from the moment it was asked
            elif self.wet.debt > 0:
                self.wet.lost()
            self._bare = self._run = self._dry_at = 0
            self._fin = self.stream = False
            self.log("info", f"Soniox re-opened — punctuation had stopped ({how} after {waited} ms)")
            self.emit("stream", "reopen")

    def _check_late(self, audio):
        """It has fallen behind (stream.py): the next begins with the sentence that follows."""
        late = behind(audio, self.audio_ms)
        if late is False:
            self._caught = 0
        elif (late and self.placed and self.stream and not self._dry_at and self._caught < TIMES and self.taken > self._from + NEAR
              and not self.unsure() and self.base + self.audio_ms - self.begins() < AGAIN):
            self._caught, self.stream = self._caught + 1, False
            self._unhear()
            self.log("info", "Soniox re-opened — catching up")
            self.emit("stream", "reopen")

    # ---- rows --------------------------------------------------------------------------------
    def add_row(self, **j):
        row = Row(j.get("seq"), {"n": len(self.lines) + 1, "opened": self.wall, **j}, self.page)
        self.lines.append(row.j)
        self.touch(row)
        return row

    def kept(self, row, lang, band):
        """Where a row keeps a caption. With one or two languages it is the row's own, and with more
        the first band's is, unless the row has one in another language already; the rest are its `more`."""
        j = row.j
        if not band and (not j.get("tgt") or j.get("lang") == lang):
            return j
        return j.setdefault("more", {}).setdefault(lang, {})

    def keep(self, into, row, lang, text, cap="", begun=(), src="", by=""):
        """A caption, in its place in its row. It follows one that is there: the language's own stream
        made two of one row, or another made the rest of it (_give_over). A click corrects neither:
        the cell holds both. begun: where each of the words began that it translates, src, for those who show
        it beside them (packets.py)."""
        if self.placed and cap:
            self.packets.add(into, row, cap, js.trim(text), lang, begun, src, by)
        if into.get("tgt"):
            self.editable = {k: c for k, c in self.editable.items() if c.row is not row or c.lang != lang}
            if "went_up" in into:
                into["went_up"] = js.trim(f"{into['went_up']} {text}")
            text = f"{into['tgt']} {text}"
        into["tgt"] = js.trim(text)

    def done(self, row, spoken, lang, band, tgt=None, cap="", begun=(), src="", named="", **o):
        """A row's caption settled, or (no tgt) it failed: who made it and how (the page's jDone). cap, begun
        and src: as keep has them. named: who wrote it, where the page says so."""
        j, into = row.j, self.kept(row, lang, band)
        if into is not j:
            o["band"] = band                             # kept under its language
        elif tgt is not None:
            o["lang"] = lang
        if tgt:
            self.keep(into, row, lang, tgt, cap, begun, src, named)
        for k, v in o.items():
            if v is not None and v != "":
                into[k] = v
        into["shown"] = shown = js.js_round(self.wall)
        w = sorted(t for t in spoken or () if t is not None)
        if w:                                            # early: [[when, how much of it was up]], for a caption that was begun (early.py)
            up = next((at for at, n in o.get("early") or () if n >= len(js.unit_spans(tgt or "")) / 2), shown)
            j["spoke"], into["word_lag_ms"] = js.js_round(w[0]), js.js_round(up - w[len(w) >> 1])
        self.touch(row)

    def revised(self, seq, text):
        """A row's words as Soniox finalised them, where wet ink sent them otherwise: the
        transcript's line. The record keeps what was sent."""
        if seq in self.rows:
            self.emit("revised", seq, text)

    def touch(self, row):
        self.emit("row", row.j, row.page == self.page)

    def row_of(self, seq):
        """A row by its number: one that a Clear has just taken off the page too, where its caption is the record's."""
        return self.rows.get(seq) or (self._past.get(seq) if self.placed else None)

    def _open_row(self):
        if self._refill:                                 # its words are being heard again (_again_from), or it was left empty
            row = self._refill.popleft()
            if not row.j.get("src"):
                row.j["opened"] = self.wall
                self.touch(row)
            return row
        self._seq += 1
        row = self.rows[self._seq] = self.add_row(seq=self._seq)
        return row

    def live_row(self):
        """The row of what is being said."""
        self._live = self._live or self._open_row()
        return self._live

    def _show_live(self, tail):
        if js.trim(self.words.text + tail):
            self._live = self._live or self._open_row()
            at = {}
            if self.sx and self.placed:                  # a language's own stream may have captioned some of it already
                heard = self._pending()
                at = self._stood(heard.full, self.told(heard.starts(heard.full, len(heard.full))))
            self.emit("live", self._live.seq, self.words.text, tail, *([at] if at else ()))

    def told(self, places):
        """Where each word began, as the record has it: there the places go on through every Start, so they are told as
        the words are taken (their caption may come after the next one). A mark standing alone has no place: it is
        where the word before it is."""
        out = [None if at is None else js.js_round(self.zero + at) for at in places] if self.placed else []
        last = next((at for at in out if at is not None), None)
        if last is None:
            return []
        for i, at in enumerate(out):
            last = out[i] = last if at is None else at
        return out

    def _stood(self, text, at):
        """Where the words of a text began, for its row: {at, upto?} (packets.py), or {}. at: as told has it."""
        spans = js.unit_spans(text)
        if not at or len(at) != len(spans):
            return {}
        return {"at": at, **({"upto": [js.length(text[:b]) for _, b in spans]} if len(spans) != len(js.words(text)) else {})}

    def _furthest(self):
        """The last place in the record."""
        rows = [j for j in self.lines[-50:] if j]
        return max((x for j in rows for x in (*(j.get("at") or ())[-1:], *(p["of"][1] for m in (j, *(j.get("more") or {}).values())
                                                                          for p in m.get("packets") or () if "of" in p))), default=-APART_MS)

    def _seal(self, text, lang, begun=()):
        """The live row is what was heard. begun: where each of its words did."""
        row, self._live = self._live or self._open_row(), None
        for key in ("at", "upto"):
            row.j.pop(key, None)                         # its words are heard anew, and may be others
        row.j.update(src=text, heard=self.wall, **({"src_lang": lang} if lang else {}), **self._stood(text, begun))
        self.touch(row)
        prev, self._ear_prev = self._ear_prev, text
        if self.cfg.ears and self.stream:
            self.emit("packet", row.seq, text, prev)
        return row

    def _stands(self, row, said, after, first):
        """When its first word was said, and where its words stand in the page's audio. A row to be
        filled anew whose words these were too, heard again and cut otherwise, waits for the next."""
        row.said0, row.after, row.upto = min((x for x in said if x is not None), default=None), after, self.taken
        row.first = first[1] if first else after
        for r in self._refill:
            if r.j.get("src") and not r.captioned() and r.upto <= self.taken + NEAR:
                r.anew(words=False)
                self.touch(r)
                self.emit("live", r.seq, "", "")

    def _keep_live(self):
        """A language's own stream has captioned some of what is being heard, or its caption is being
        checked: what that was is kept with it. With none, what was half said goes with its stream."""
        self._fill_replies()
        if self._live is not None and (self._live.captioned() or self._live.upto is not None or any(x.early.up for x in self.pumps())):
            self._cut("stop")

    def note_spoken(self, cap, lang):
        """The language a caption's words were in: that of its band (band_for)."""
        self.spoken_in[cap] = lang or self.direction.src
        if len(self.spoken_in) > NOTED:
            del self.spoken_in[next(iter(self.spoken_in))]

    def _own_words(self, row, held):
        """A row in one of the service's languages. Not one that is unclear, or was said while the Mic was
        muted; that it needs no translating is no reason."""
        if row.j.get("src_lang") in self.cfg.langs and (not held or held["code"] == "same-lang"):
            self.own.append((row.j, row.said0))

    def _hold_row(self, row, why, text):
        self.emit("held", row.seq, why["note"])
        self.log("info", f"translator held [{why['code']}" + (" " + why["detail"] if why.get("detail") else "")
                 + f"] {js.length(text)}c · {js.clip(text, 50)}")

    def _in_ear(self, seq, name, text):
        """One ear's reading of a row. The first stands: it may be what a translator was given."""
        row = self.rows.get(seq)
        if row and text and name not in row.ears:
            row.ears.add(name)
            row.j.setdefault("ears", {})[self.cfg.ear_labels.get(name) or name] = text
            self.touch(row)

    def ear_clues(self, *seqs):
        """The ears' part of a translator's request, for these rows."""
        return {"readings": True, "ears": list(self.cfg.ears), "packets": list(seqs)} if self.cfg.ears and seqs else {}

    def ears_used(self, seqs, readings):
        """What a translator was given of each ear: on the first of its rows still here."""
        row = next((self.rows[s] for s in (seqs if isinstance(seqs, list) else [seqs]) if s in self.rows), None)
        if row:
            for name, text in readings.items():
                row.ears.add(name)
                row.j.setdefault("ears_sent", {})[self.cfg.ear_labels.get(name) or name] = text
            self.touch(row)

    # ---- a segment ---------------------------------------------------------------------------
    def _ahead(self):
        """Its words are final: the Model may begin on them (Router.ahead)."""
        w, n, langs = self.words, len(self.words.text), self.cfg.langs
        spoken = majority(w.word_langs(n))
        into = next((x for x in langs if x != spoken), langs[0])         # of a pair, the other one
        self.router.ahead(js.trim(w.text), w.said(n), w.span(n, self.tap), into, w.conf(n))

    def _commit(self):
        w, n, text = self.words, self.words.cut(self._xl_src), fillers.drop(js.trim(self._xl))
        self._xl, self._xl_src = "", None
        said, span, conf, langs, letters = w.said(n), w.span(n, self.tap), w.conf(n), w.word_langs(n), w.lang_letters(n)
        first, end, begun = w.first(n), w.place(n), self.told(w.starts(n))
        after = self._took(end)
        src, row = js.trim(w.take(n)), None
        if n:
            self._unit_at = self.now if js.trim(w.text) else 0   # what is left has waited since now
        if src:
            lang, w.langs = majority(w.langs), []
            row = self._seal(src, lang, begun)
            self._stands(row, said, after, first)
            if js.trim(w.text):
                self._show_live("")                      # what is left starts the next row
        held = self._tongues(letters, conf)
        self._heard(langs)
        if src and not held:
            self._turn(src, [x for x in langs if x], "segment")   # Soniox translates both ways: the speaker, followed
        if self.cfg.targets_only and not held:
            held = self.gate.same_language(src, langs, self.cfg)
        if src and not held:
            held = self.gate.repeats(src, said, self.wall)
        if row:
            self._own_words(row, held)
        if held:
            if row:
                self._hold_row(row, held, src)
        elif text:
            row = row or self.add_row(src="")
            lang = self._lang or self.cfg.langs[0]
            if self.placed and (lang not in self.cfg.langs or end is not None and end <= self.got.get(lang, -1) + NEAR):
                pass                                     # not ticked any more, or its captions have these words already
            elif self.cfg.in_line():
                self.router.commit(src, text, row, said, span, lang, conf, begun=begun)
            else:
                self.show(text, row, said, lang, "soniox", src=src, begun=begun)

    def _tongues(self, letters, conf):
        held, would = self.gate.tongues(letters, conf, self.cfg, self.now)
        if would:
            self.log("info", f"tongues gate would hold [{would['code']} {would['detail']}] (watch only)")
        return held

    def _heard(self, langs):
        if self.gate.heard(langs, self.cfg):
            self.emit("home", self.gate.home)

    # ---- a unit, cut from what is heard ----------------------------------------------------
    def _cut(self, reason, keep_idle=False):
        """flushSonioxThought: a unit off the front of what is heard, if one is whole. Under
        Soniox's segments only Stop cuts: what was heard and never translated is a row of its own."""
        if not keep_idle:
            self._cancel_idle()
        if self.caption_mode() and reason != "stop":
            return
        w, wet = self.words, self.wet
        fin = w.text
        pend = fin + wet.eligible(reason)
        heard = cut.Heard(w, wet.tail, self.tail_toks, wet.skip_chars, self.audio_ms)
        n, why = self.cutter.cut(reason, pend, heard), self.cutter.why
        if n > 0 and self._live is not None and self._live.upto:     # a language's own stream captioned so much of it already
            if NEAR < self._live.upto - heard.last() < AHEAD_MS and reason not in ("stop", "hardidle"):
                return                                   # and is ahead of this one: the row's last words are about to be heard
            n = max(n, heard.upto(pend, self._live.upto + NEAR))
        # A unit holds one speaker's: what the next says in another language is a unit of its own, or it
        # goes where the first one's goes, and one language's readers never get it; or is held with a
        # stranger's. And it goes as the next is heard: a word or two would wait for the other's sentence
        # to end. (The comparison with the v2 page is without.)
        turn = cut.turn(pend, heard.letters(pend, len(pend)), self._going) if self.placed else 0
        if turn and js.letters(pend[:turn]) >= self.cutter.floor:
            n = min(n, turn) if n > 0 else turn
        else:
            turn = 0
        if n <= 0:
            return
        text = js.trim(pend[:n])
        said, conf, span = heard.said(pend, n), heard.conf(pend, n), heard.span(pend, n, self.tap)
        langs, letters, ats = heard.langs(pend, n), heard.letters(pend, n), heard.places(pend, n)
        first, after = heard.first(-1), self._took(max((x for x in ats if x is not None), default=None))
        owed = pend[len(fin):n] if n > len(fin) else ""  # what of it was the tail's
        del wet.words[:len(wet.pieces(fin if owed else fin[:n]))]
        w.take(min(n, len(fin)))                         # the cursor first: it is the whole defence against saying twice
        if not js.has_letter(text):
            if owed:
                wet.book(owed, 0, "")                    # nothing went, but the tail's words are spent
            if not js.trim(w.text):
                self._live, w.langs, self._unit_at = None, [], 0
            return
        now = self.now
        held_ms = now - self._unit_at if self._unit_at else None
        tail_ms = now - self.spoke_at if self.spoke_at else None
        self.lat("accum", held_ms)
        self.lat("tail", tail_ms)
        self.emit("reason", reason)
        self._turn(text, langs, reason)                  # the direction, before the unit's target is stamped
        lang = self._going = majority(langs)
        row = self._seal(text, lang, self.told(heard.starts(pend, n)))
        self._stands(row, said, after, first)
        self.segments += 1
        if owed:
            wet.book(owed, row.seq, fin)
        self.log("info", f"Soniox unit [{lang or '?'}] ({reason}{' · ' + why if why else ''}, {js.length(text)}c"
                 + (f", {js.length(js.trim(owed))}c wet" if owed else "")
                 + f", held {'NaN' if held_ms is None else js.js_round(held_ms)}ms"
                 + (f", {js.js_round(tail_ms)}ms of it waiting for the pause" if tail_ms is not None and tail_ms >= 50 else "")
                 + f") · {js.clip(text, 50)}")
        on = self.mode == "speaking"
        held = (self._tongues(letters, conf) or self.gate.same_language(text, langs, self.cfg)
                or self.gate.repeats(text, said, self.wall)) if on else {"code": self.mode, "note": HELD[self.mode]}
        self._own_words(row, held)
        if held:
            self._hold_row(row, held, text)
        elif not self.caption_mode():
            self._queue(Cut(text, row.seq, said, conf, span, ats, self.direction.src, begins(after, first[0], after) if first else after,
                            self.told(heard.starts(pend, n, js.word_spans))))
        if on:
            self._heard(langs)
        self._end_early()                                # those begun that no translator was given
        left = js.trim(w.text + (wet.tail if self.wet_on() else ""))
        if not left:
            w.langs = []
        self._unit_at = now if left else 0              # what is left has waited since now
        if left and (turn or self.cutter.again(reason)) and self._depth < 6:
            self._depth += 1                             # the next speaker's; and one burst can close two
            try:
                self._cut(reason, keep_idle)
            finally:
                self._depth -= 1

    def _queue(self, u):
        """A unit to translate: into the one language, or into each of the others, band by band."""
        self._recent.append(u)
        if not self.cfg.several():
            if self.target():
                self._give(u, self.target())
        elif self.pump.fresh(u.text, u.said):
            if u.src in self.lanes:
                self.lanes[u.src].joins.over()           # who reads that language reads this as it was said: what comes after it does not go on from before
            for band, lang in enumerate(self.direction.targets(self.cfg)):
                if lang not in self.sx and not self.cfg.none():   # its own stream makes its captions; "none": no translator
                    self._give(u, lang, band)

    def _give(self, u, lang, band=None, again=False):
        """To a language's translator, without the words its captions have already."""
        u = u.since(self.got.get(lang))
        if u is not None:
            self._pump(lang).queue(u.text, u.row, u.said, u.conf, u.span, band, after=u.after, src=u.src, target=lang, again=again, begun=u.begun)

    def _pump(self, lang):
        return self.lane(lang).pump if self.cfg.several() else self.pump

    # ---- a long one begins before its end (early.py) ---------------------------------------------
    def begin_early(self):
        """Something was heard, an answer came, or it is time: each translator into another language sees to its
        caption of what is being said. Not where another speaker may have begun: the language is not that of the unit before."""
        self.cancel("early")
        heard = self._pending()
        if (not self.cfg.early or not self.wet_on() or not self.listening or self.held or self.mode != "speaking"
                or not js.has_letter(heard.full)):
            return
        lang = majority([t.lang for _, _, t in heard.segs[-8:]])
        if not lang or lang != self._going or lang in VERB_LAST:
            return
        said = Said(heard)
        waits = [x for x in (pump.early.look(said, target, band) for pump, target, band in self._translators(lang)) if x is not None]
        if waits:
            self.arm("early", max(10, min(waits)))

    def _translators(self, spoken):
        """[(translator, into what, its band)] for a unit in this language, as _queue gives it to them."""
        if not self.cfg.several():
            return [(self.pump, self.target(), None)] if self.target() not in ("", spoken) else []
        return [(self._pump(x), x, band) for band, x in enumerate(self.direction.targets(self.cfg))
                if x not in self.sx and not self.cfg.none() and x != spoken and self.got.get(x, 0.0) <= self.taken + NEAR]

    def _end_early(self):
        """What was being said is a unit now, or gone: a caption begun that nobody goes on with ends as it is."""
        for pump in self.pumps():
            pump.early.over()
        self.cutter.floor = 0

    def _arm_idle(self):
        self._cancel_idle()
        self._idle = "soft"
        self.arm("idle", max(700, self.cutter.stop()["pause"]))

    def _cancel_idle(self):
        if self._idle:
            self._idle = None
            self.cancel("idle")

    def _idle_rang(self):
        """Nothing came: what is whole goes, then a while later whatever is left."""
        was, self._idle = self._idle, None
        if was == "soft":
            self._cut("idle")
            if js.trim(self.words.text + (self.wet.tail if self.wet_on() else "")):
                self._idle = "hard"
                self.arm("idle", max(1500, self.cutter.stop()["pause"]))
        elif was == "hard":
            self._cut("hardidle")

    def _arm_hold(self):
        """A cut blocked by the hold on the newest words alone is looked at again when it turns."""
        self.cancel("wet")
        if not self.wet_on() or not js.trim(self.wet.tail):
            return
        hold, wait = self.cutter.stop().get("hold", 0), 0
        for _, heard in self.wet.words:
            wait = max(wait, hold - (self.now - heard))
        if wait > 0:
            self.arm("wet", wait + 10)

    def _into(self):
        """The languages being translated into, by name, band by band."""
        return ", ".join(self.cfg.name(x) for x in self.direction.targets(self.cfg))

    def _turn(self, text, langs, reason):
        d, c = self.direction, self.cfg
        turned = d.consider(text, langs, c, self.now, always=self.soniox_cuts())
        if turned:
            self.log("info", f"direction → {c.name(d.src)} → {self._into()} (whole packet, {js.js_round(turned[0] * 100)}% of {turned[1]} tokens"
                     + (f", after {js.js_round(self._gap)}ms pause" if self._gap else "") + f" · {reason})")
            self.emit("direction", d.src)

    # ---- a caption ---------------------------------------------------------------------------
    def show(self, text, row, said, lang, why, by="", src_lang=None, src="", begun=()):
        """To the wall, the voice and every output. src: the words it translates; begun: where each of them did."""
        was, before = self.quotes.open, self.last        # a quotation this caption may go on with
        text = self.quotes.fix(text, lang)
        j, times = row.j, sorted(t for t in said or () if t is not None)
        band, by = self.band_of(lang, j.get("src_lang")), by or "Soniox"    # a band: it waited for its check as a third language was ticked
        into, shown = self.kept(row, lang, band), js.js_round(self.wall)    # the page's Math.round(epochNow())
        alone = not into.get("tgt")
        if text:
            self.keep(into, row, lang, text, f"s{self.caps + 1}", begun, src, self.named(by))
        into.update(by=by, shown=shown, **({"why": why} if why else {}), **({"band": band} if into is not j else {"lang": lang} if lang else {}))
        if times:
            j["spoke"], into["word_lag_ms"] = js.js_round(times[0]), js.js_round(shown - times[len(times) >> 1])
        self.touch(row)
        self.caps += 1
        cap = Cap(self.caps, row, lang, text, band)
        self.note_spoken(cap.id, j.get("src_lang"))
        self.emit("caption", "final", cap.id, text, lang, j.get("src"), j.get("spoke"), j["n"], *(() if band is None else (band, by)))
        self.commits.note(text)
        self.seam(text, lang)
        self.last = cap
        self.quotes.bind(cap)
        if was and (self.quotes.open is was or self.quotes.shut):
            self._ask_quote(was, before, cap, self.quotes.shut)
        self.emit("shown", cap.id, said)
        self.segments += 1
        self.emit("reason", why)
        self.wrote(cap, why, by, alone)
        if not band:
            self.emit("say", cap.id, text, lang, j.get("spoke"))
        self.joins.up(cap, src)

    def standing(self, cap):
        """Still in the transcript, and not wiped from the wall."""
        return cap.row.page == self.page and cap.n > self.dead

    def _edit(self, cap, fn):
        """A caption already on the wall, changed in place."""
        if not cap.text or not self.standing(cap):
            return False
        text = js.one_space(fn(cap.text))
        if text == js.trim(cap.text):
            return False
        cap.text = text
        self._fix(cap, text, None)
        return True

    def mend(self, cap, text, src):
        """The mark at a caption's end is another one, now that the next is there (joins.py): where it shows, in its
        row, and in what the translator is told was said."""
        if not self._edit(cap, lambda t: text):
            return
        self._reads(cap)
        if src:
            pair = self.cfg.pair()
            self.emit("history_fix", {"src": src, "tgt": cap.text, "target_lang": cap.lang, **({"pair": pair} if pair else {})})

    def _reads(self, cap):
        """A caption was set right on the wall: its row, which the record and the downloads have, says the same."""
        into = self.kept(cap.row, cap.lang, cap.band)
        beside = [c for c in cap.row.caps if c.kept and c.lang == cap.lang and self.kept(c.row, c.lang, c.band) is into]
        if cap in beside and into["tgt"] == " ".join(c.kept for c in beside):      # a row may hold two
            into.setdefault("went_up", into["tgt"])      # as the room first read it
            cap.kept = cap.text
            self.packets.reads(cap.id, cap.text)
            into["tgt"] = " ".join(c.kept for c in beside)
            self.touch(cap.row)

    def _all_joins(self):
        return [self.joins, *(x.joins for x in (*self.sx.values(), *self.lanes.values()))]

    def still(self):
        """No caption of the one line is on its way up."""
        return self.router.idle() and self.pump.still()

    def _end_joins(self):
        """What comes next does not go on from the captions that are up."""
        for joins in self._all_joins():
            joins.over()

    def _forget_joins(self):
        for joins in self._all_joins():
            joins.reset()

    def _fix(self, cap, text, lang):
        if cap.band is None:
            self.emit("caption", "fix", cap.id, text, lang, None, None, cap.row.j["n"])
        else:
            self.emit("caption", "fix", cap.id, text, cap.lang, None, None, cap.row.j["n"], cap.band)

    def seam(self, text, lang, home=None):
        """The caption before this one goes on into it. home: whose caption before (a lane's)."""
        c = (home or self).last
        if not c or c.lang != lang or not self.standing(c):
            return
        fixed = patch(js.trim(c.text), text)
        if fixed != js.trim(c.text):
            c.text = fixed
            self._fix(c, fixed, lang)
            if self.cfg.marks():                         # as every mark that is set there; else the row keeps it, as the old page's did
                self._reads(c)
            self.log("info", "seam: dropped the previous caption's full stop")

    # ---- the quotation judge, one caption later ----------------------------------------------
    def _ask_quote(self, o, before, cap, shut):
        """Is this caption still the quoted words? The recogniser often closes a quotation one to
        four captions late, over the preacher's own."""
        mode = self.cfg.quote_judge
        if mode in (None, "", "off") or not before or before.lang != cap.lang:
            return
        a, z = self._place(o.cap.row.j), self._place(cap.row.j)
        if a is None or z is None or z <= a:
            return
        own = lambda j: j.get("tgt") and j.get("lang") == cap.lang                # noqa: E731
        first = []
        for j in reversed(self.lines[:a]):
            if len(first) == QUOTE_BEFORE:
                break
            if own(j):
                first.insert(0, j)
        lines = first + [j for i, j in enumerate(self.lines[a:z + 1], a) if i in (a, z) or own(j)]
        self.ask("quote", {"lines": [{"ro": j.get("src") or "", **({"en": j["tgt"]} if "tgt" in j else {})} for j in lines], "at": len(first)}, QUOTE_MS,
                 lambda d, late: self._judged(mode, o, before, cap, shut, d))

    def _place(self, j):
        return next((i for i in reversed(range(len(self.lines))) if self.lines[i] is j), None)

    def _judged(self, mode, o, before, cap, shut, d):
        if not isinstance(d, dict) or isinstance(d.get("qin"), bool) or not isinstance(d.get("qin"), (int, float)):
            return
        j, qin = cap.row.j, float(js.to_fixed(d["qin"], 2))
        j["quote"] = q = {"qin": qin, "act": d.get("act") or "", **({"ms": d["ms"]} if "ms" in d else {})}
        self.touch(cap.row)
        if d.get("act") != "close":
            return
        if mode != "on":
            self.log("info", f"quote judge (log only): the quotation ended on the caption before ({js.num(qin)})")
        elif not self.last or self.last.row is not cap.row:
            q["late"] = True                             # a newer caption is up: leave it
        else:
            self.quotes.close_back(o, before, cap, shut, js.num(qin))
            q["done"] = True

    # ---- the operator --------------------------------------------------------------------------
    def _in_set(self, reach=None, **changes):
        """reach: where in the page's audio a language began that the streams opened now are for
        (Transcript._spoken): they hear it from there, so its first words are translated too."""
        c, was = self.cfg, self.cfg.but()
        if any(x.early.up for x in self.pumps()) and any(getattr(c, k, None) != v for k, v in changes.items()):
            self._cut("hardidle")                        # a caption that is begun is finished by those who began it
        lines = self._give_over(c.but(**changes), reach) if self.placed else ()
        c.set(**changes)
        if was.model != c.model and self.answers.well(was.model):
            self.emit("trouble", was.model, "", "")      # nobody asks it any more
        if "langs" in changes:
            self.direction.set_langs(was.langs, c)
            if self.placed:
                self.gate.ticked.update(was.langs)
        for router in lines:
            router.flush()                               # in the bands as they are now
        apart = c.several() and not c.two_way()          # each language has its marks to itself, or one line has them all
        for joins in self._all_joins():
            if not c.marks() or (joins is self.joins) == apart:
                joins.over()
        self._sync_sx()
        if self.placed:
            self._take_over(was)

    # A language's captions have one maker at a time. The settings decide who: this stream's own
    # segments, a stream of its own, or a Model. When that changes mid-service, what the last one
    # took stays its to finish, and the next begins with the first word after (2026-12-15).
    @staticmethod
    def _maker(c, lang):
        """Who makes a language's captions with these settings, or "": nobody."""
        if lang not in c.langs:
            return ""
        if not c.soniox_cuts():
            return "model"
        if not c.several() or c.two_way():
            return "segments"
        return "stream" if lang in c.own_streams() else "" if c.none() else "model"

    def _give_over(self, new, reach=None):
        """The settings are about to be `new`: what each maker is in the middle of is finished,
        handed on, or (its language no longer ticked) dropped. Then `got` says where the
        captions of each language whose maker changes stand. Returns the Routers whose line goes up
        as it is: theirs is no longer the caption."""
        c, stands, lines = self.cfg, {}, []
        for lang in c.langs:
            x = self.sx.get(lang)
            stands[lang] = x.taken if x is not None else max(self.begins(), self.got.get(lang, 0.0))
        gone = [x for x in c.langs if x not in new.langs]
        for router, langs in [(self.router, c.langs)] + [(x.router, [x.lang]) for x in self.sx.values()]:
            router.drop(gone)
            if not new.in_line() or any(self._maker(c, x) != self._maker(new, x) for x in langs if x not in gone):
                lines.append(router)
        for pump in self.pumps():
            for lang in pump.langs():
                to = None
                if self._maker(new, lang) == "model":
                    to = self.lane(lang).pump if new.several() else self.pump
                if to is not None:
                    if to is not pump:
                        pump.give(lang, to)
                elif lang in gone or lang not in c.langs:
                    pump.drop(lang)
                elif self._maker(c, lang) != self._maker(new, lang) and self.listening and not self.held:
                    # Soniox's from here: it hears again what no Model has begun to answer. (Its already: what a
                    # Model still has is not heard again, so it is left to finish.)
                    first = pump.drop(lang, begun=False)
                    if first is not None:
                        stands[lang] = min(stands[lang], first)
        for lang in c.langs:
            if lang in gone:
                self.got.pop(lang, None)
                self._left[lang] = stands[lang]
            elif self._maker(c, lang) != self._maker(new, lang):
                if reach is not None and self._maker(new, lang) == "stream":
                    # Not before what its captions already have: only the new language's words again.
                    stands[lang] = max(min(stands[lang], reach), self.got.get(lang, 0.0))
                self.got[lang] = stands[lang]
        for lang in new.langs:                           # one put back at once: not again what it has had
            if lang not in c.langs and self._left.get(lang, 0.0) > self.taken:
                self.got[lang] = self._left[lang]
        return lines

    def _take_over(self, was):
        """The settings were `was`: those who make the captions now begin."""
        c = self.cfg
        if (c.langs == was.langs and c.soniox_cuts() == was.soniox_cuts()
                and c.own_streams() == was.own_streams() and c.by_segments() == was.by_segments()):
            return
        live = self.listening and not self.held
        if live and self.caption_mode() and not was.by_segments():
            self._again_from(min([self.taken] + [self.got[x] for x in c.langs if x in self.got]))
        for lang in c.langs if live else ():
            if self._maker(was, lang) == "stream" and self._maker(c, lang) == "model":
                for u in self._recent:                   # cut into rows while its own stream made its captions
                    if u.src != lang:
                        self._give(u, lang, self.band_of(lang, u.src), again=True)
        for pump in self.pumps():
            pump.settled()

    def band_of(self, lang, src):
        """A translator's caption's band; None with one or two languages."""
        return self.band_for(lang, src) if self.cfg.several() else None

    def _again_from(self, place):
        """What was said after `place` is heard again by a stream that makes captions and rows of it.
        The rows it had that nothing was made of are filled anew, so the Original says it once."""
        if place >= self.taken - NEAR:
            return
        self.taken = place
        rows = [r for r in self.rows.values() if r.first is not None and r.first > place and not r.captioned()]
        for row in rows:
            row.anew()
            self.touch(row)
            self.emit("held", row.seq, "")               # nor is it held, if it was
        if rows:
            if self._live is not None and self._live not in rows:
                rows.append(self._live)
                self.emit("live", self._live.seq, "", "")     # what it showed is heard again, in the first of them
            self._live, self._refill = rows[0], collections.deque(rows[1:])

    def _in_swap(self):
        c, d = self.cfg, self.direction
        if not c.pair():
            return
        d.swap(c, self.now)
        was, c.auto_flip = c.auto_flip, False            # by hand takes it off Auto
        if was:
            self.emit("auto_flip", False)
        self.log("info", f"direction swapped → {c.name(d.src)} → {c.name(d.other(c))}"
                 + (" (auto-flip off until Auto is tapped)" if was else " (manual)"))
        self.emit("direction", d.src)

    def _in_source(self, lang):
        """By hand: this language is being spoken. With two, as the swap."""
        c, d = self.cfg, self.direction
        if not d.set_src(lang, c, self.now):
            return
        was, c.auto_flip = c.auto_flip, False            # by hand takes it off Auto
        if was:
            self.emit("auto_flip", False)
        self.log("info", f"direction set → {c.name(d.src)} → {self._into()}"
                 + (" (auto-flip off until Auto is tapped)" if was else " (manual)"))
        self.emit("direction", d.src)

    def _in_clip(self, parts):
        """The voice cut a clip from these (aron/tts.py on_clip): the rows end where it does."""
        for row in self.packets.clip(parts):
            self.touch(row)

    def _in_edit(self, cap, text):
        """The operator corrected a translator's caption: everywhere it shows, and in the record."""
        c = self.editable.get(cap)
        if c is None or c.row.page != self.page or not isinstance(text, str):
            return
        cur, val = js.trim(c.text), js.trim(text)
        if not val or val == cur:
            return
        j, into = c.row.j, self.kept(c.row, c.lang, c.band)
        into.setdefault("edits", []).append({"at": self.wall, "from": cur, "to": val})
        into["tgt"] = c.text = c.kept = val
        self.packets.reads(cap, val)
        self.touch(c.row)
        self.emit("caption", "edit", cap, val, c.lang, None, None, j["n"], *(() if c.band is None else (c.band,)))
        self.log("info", "translation edited — projector + export updated")

    def _in_clear(self):
        """The transcript and the wall. The record keeps its rows."""
        self._wipe()
        self._turn_page()
        self.log("info", "captions cleared")

    def _in_clear_wall(self):
        self._wipe()
        self.log("info", "wall cleared (transcript kept)")

    def _wipe(self):
        self._forget_joins()                             # a mark they owe is put first, for the record
        for pump in self.pumps():
            pump.early.forget()                          # what was begun is off it: the rest comes whole
        self.cutter.floor = 0
        self.dead = self.caps                            # what is in flight stays off it too
        self.router.clear()
        for x in self.sx.values():
            x.router.clear()

    def _in_fresh(self):
        """A new record, and an empty transcript. The wall stays."""
        self._forget_joins()
        self._turn_page()
        self.lines, self._past = [], {}

    def _turn_page(self):
        self.page += 1
        self._keep_live()                                # in the transcript that was: the page has emptied it
        self._past.update(self.rows)
        self._refill.clear()
        self.rows, self._live, self.editable = {}, None, {}   # the sentence in progress goes on in a new row


def _add_tally(out, more):
    """The Router's counts of one stream, with another's."""
    for k, v in more.items():
        if isinstance(v, dict):
            for why, n in v.items():
                out[k][why] = out[k].get(why, 0) + n
        else:
            out[k] = out.get(k, 0) + v
