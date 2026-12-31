"""The Mic (V3-DESIGN.md §9): on or muted, in the Gates' hands or the operator's, and why.

The detectors report one reading a window (aron/sound.py), and the page what its operator did;
this decides. Ported from the page (validation/v2/index.html), thresholds, guard and all: the reasons
for its numbers are there, in the music and prayer detectors' notes.

    speaking   on: the whole pipeline runs
    singing    muted for music, by Gate music or by the operator
    prayer     muted for communal prayer, by Gate prayer

With a Gate on, the Mic is on Auto (the Gates move it) or Manual (only the operator
does, until Auto hands it back). With none on there is nothing to hand it to.

Times are `now`, in ms, on the clock the readings carry: the listening page's. A verdict
waits on time between readings, so the link's delays must not stretch it.
"""
import math

from . import talk as aron_talk
from .js import js_round, to_fixed

MODES = ("speaking", "singing", "prayer")
GUARD_MS = 5000                    # the least time between two moves by a Gate
# Music, a reading every half second. Its share of music is a vote; the median of the
# newest votes moves the Mic after a while, and four sure ones in a row at once: a song
# left late costs the speaker's first words, one seen late puts its first line on the wall.
MIN_CONF = 0.05                    # a window with neither music nor speech is no vote
MD_ON, MD_OFF = 0.60, 0.40
MD_MEDIAN_N, MD_ON_MS, MD_OFF_MS = 9, 2500, 1500
MD_OFF_FAST_N = 4
MD_FAST_ON_N, MD_FAST_ON_AT = 4, 0.8
# Gate music on Loose lets someone talking over soft music through; on Tight (the gate as it was)
# any music mutes. YAMNet's named classes cannot tell a voice talking over a guitar from one
# singing with it (2026-12-08: Singing read 2% in a guest's songs, and Speech missed his voice
# under the guitar in half his windows), so Loose lowers each window's vote by how much its
# embedding sounds like talk (aron/talk.py), and the same median and windows decide. Not while
# drums play: music with a drum kit is a song (the study: validation/results/2026-12-09-talk-over-music).
DRUMS_AT, DRUMS_N = 0.3, 20        # drums this sure in one of the newest 20 windows (10 s)
# Communal prayer, a reading every second: how deep the loudness dips between syllables,
# and how clean the pitch is. Both low is a room. A few words of prayer on the wall are
# fine, a speaker held back is not: one clear window blocks a hold, and a speaker coming
# back over the room's level ends one at once. Clear is the pitch alone (#233): a speaker on
# their own has a clean one, and a voice leading the prayer, however loud, has the room under
# it (2026-11-29: 0.24-0.55 over a praying room, 0.56-0.75 for a speaker back).
PG_AVG_N, PG_FAST_N = 6, 3
PG_ON, PG_ON_MS = 0.95, 2000
PG_OFF, PG_OFF_N = 1.15, 2
PG_RISE_DB, PG_ROOM_N = 6, 12
# An empty room measures like a praying one, so a hold needs voices in its windows too, on average
# (aron/sound.py voices()). How loud they are does not matter: a congregation is 25-40 dB under the
# song before it, and was taken for silence (2026-12-27).
PG_VOICES = 0.5
# Some speakers' pitch is hardly ever clean: one preacher (2026-10-09) would have been held back for a
# minute and more. Their loudness still dips between syllables, window after window; over a praying
# room a leader's does not. So many of those in a row are one voice too.
PG_ONE_N = 5
SPEAKER_N = 3                      # windows of one voice: somebody is speaking
# The feed's level, from the same readings: one that stays this close to where it was has
# nothing coming in (no microphone, the desk off). A service has sound, held or not.
FLAT_DB = 3
# Under SILENT_DB is no sound at all (digital silence reads -120; a quiet room's floor is above
# -80). SILENT_S of it, listening and not held, is a feed that has gone: 2026-12-06 19:28-19:32 the
# church's feed (and its livestream) went silent, and the operator restarted Aron four times while
# the trouble was upstream.
SILENT_DB, SILENT_S = -80.0, 8.0


class Music:
    """What the music detector has heard. Each window votes twice: as Tight, its share of music,
    and as Loose, that share lowered as far as the window sounds like talk. `raw` is the one the
    gate goes by."""

    def __init__(self, loose=False):
        self.votes = {False: [], True: []}
        self.loose, self.score, self.on_since, self.off_since = loose, 0, 0, 0
        self.raw = self.votes[loose]
        self.drums = []

    def read(self, music, speech, talk=None, drums=None):
        """talk: 0 (a song) to 1 (talk), or None (not known: Loose votes as Tight). drums: YAMNet's."""
        self.drums = (self.drums + [drums or 0.0])[-DRUMS_N:]
        if max(music, speech) >= MIN_CONF:
            share = music / (music + speech)
            free = talk is not None and max(self.drums) < DRUMS_AT
            for loose, vote in ((False, share), (True, min(share, 1 - talk) if free else share)):
                self.votes[loose] = (self.votes[loose] + [vote])[-MD_MEDIAN_N:]
            self._use()

    def use(self, loose):
        """Loose or Tight from now. The other's newest votes are there already; its times start now."""
        if loose != self.loose:
            self.loose, self.on_since, self.off_since = loose, 0, 0
            self._use()

    def _use(self):
        self.raw = self.votes[self.loose]
        if self.raw:
            self.score = sorted(self.raw)[len(self.raw) >> 1]

    def heard(self):
        """Music the gate would mute for, on Loose or Tight as it is."""
        return len(self.raw) >= 3 and self.score >= MD_ON

    def playing(self):
        """Music, talked over or not: what Tight would make of it."""
        t = self.votes[False]
        return len(t) >= 3 and sorted(t)[len(t) >> 1] >= MD_ON


class Prayer:
    """What the prayer detector has heard. A window too quiet to judge has no features."""

    def __init__(self):
        self.hist, self.levels, self.sure = [], [], []
        self.score = self.fast = None
        self.voice = self.clear = self.back = self.speaker = False
        self.on_since = self.off_n = self.voice_n = self.one_n = 0

    def read(self, depth, harm, db, voices=None):
        """voices: how sure it is that there are any, 0 to 1, or None: not known (then none are asked for)."""
        self.hist = (self.hist + [None if depth is None else (depth, harm)])[-PG_AVG_N:]
        self.score = _score(self.hist) if len(self.hist) >= PG_AVG_N else None
        self.fast = _pitch(self.hist[-PG_FAST_N:])
        self.sure = (self.sure + [voices])[-PG_AVG_N:]
        room = sorted(self.levels)
        dips = depth is not None and depth / 0.6 > PG_OFF
        self.one_n = self.one_n + 1 if dips else 0
        self.clear = depth is not None and harm / 0.5 > PG_OFF                    # on their own: lets a hold go
        self.voice = (dips or self.clear) and (voices is None or voices >= PG_VOICES)   # loud or clear: somebody
        self.back = self.clear and len(room) >= PG_ROOM_N / 2 and db >= room[len(room) >> 1] + PG_RISE_DB
        self.levels = (self.levels + [db])[-PG_ROOM_N:]

    def heard(self):
        """A room full of voices, and none of them clear."""
        known = [v for v in self.sure if v is not None]
        return self.score is not None and self.score < PG_ON and (not known or sum(known) / len(known) >= PG_VOICES)


def _pitch(windows):
    """The pitch's clarity alone, as the score has it; None when most windows were too quiet."""
    g = [w for w in windows if w]
    if len(g) < math.ceil(len(windows) / 2):
        return None
    h = 0.0
    for _, harm in g:                                    # in order, as the page adds them: not sum()
        h += harm
    return h / len(g) / 0.5


def _score(windows):
    """Under 1 means both features are low; None when most windows were too quiet."""
    g = [w for w in windows if w]
    if len(g) < math.ceil(len(windows) / 2):
        return None
    d = h = 0.0
    for depth, harm in g:
        d += depth
        h += harm
    return max(d / len(g) / 0.6, h / len(g) / 0.5)


class Decider:
    """The state machine alone: no clock, no engine. What a call did is added to `did`."""

    def __init__(self, loose=False):
        self.mode, self.by, self.manual = "speaking", "operator", False
        self.gates = {"music": False, "prayer": False}
        self.loose = loose                               # Gate music on Loose, not Tight
        self.last_at = 0
        self.listening = False
        self.music, self.prayer = Music(loose), Prayer()
        self.nudge = self.held_back = False
        self.did = []

    def resume(self, mode, by, manual, since):
        """A page goes on with what it had while the server was away. What it heard then is
        not known: the detectors start again."""
        gates = self.gates
        self.__init__(self.loose)
        self.gates, self.mode, self.by, self.manual, self.last_at, self.listening = gates, mode, by, manual, since, True

    def shift(self, ms):
        """Another page's clock from here: what was stamped keeps its age."""
        self.last_at += ms
        for part, names in ((self.music, ("on_since", "off_since")), (self.prayer, ("on_since",))):
            for k in names:
                if getattr(part, k):
                    setattr(part, k, getattr(part, k) + ms)

    # ---- what the operator does --------------------------------------------------
    def start(self):
        """A listening session: what was heard before it is not this one's, and the
        Gates are in charge. The mode stays: it may be started muted."""
        self.music, self.prayer = Music(self.loose), Prayer()
        self.manual = False
        self.listening = True
        self._remind()

    def stop(self):
        self.listening = False
        self.music = Music(self.loose)
        self._remind()

    def set(self, mode, why, now):
        """The Mic by hand: it is the operator's from here."""
        self._take(mode)
        if mode != self.mode:
            self._move(mode, why, now, "operator")
        self._remind()

    def to_manual(self):
        self._take(self.mode)
        self._remind()

    def _take(self, mode):
        if any(self.gates.values()) and not self.manual:
            self.manual = True
            self.did.append(("manual", {"mode": mode}))

    def to_auto(self, now):
        """The Gates take it back, acting on what they hear now. A mute by hand becomes
        Gate music's, to end with speech; with Gate music off nothing would ever end it."""
        if not self.manual:
            return
        self.manual = False
        self.did.append(("auto", {}))
        if self.mode == "singing":
            if self.gates["music"]:
                self.by = "music"
            else:
                self._move("speaking", "back to Auto", now, "operator")
        self._remind()

    def set_gates(self, music, prayer, now):
        """One switch at a time, as the page's two are. A Gate coming on starts from what it
        hears from now; going off, it lets go of a mute it placed, since nothing else would."""
        if music != self.gates["music"]:
            self.gates["music"] = music
            if music:
                self.music.on_since = self.music.off_since = 0
                self.last_at = now
            elif self.mode != "speaking" and self.by == "music":
                self._move("speaking", "gate music switched off", now, "operator")
            self._gates_changed()
        if prayer != self.gates["prayer"]:
            self.gates["prayer"] = prayer
            if prayer:
                self.prayer.on_since = self.prayer.off_n = 0
                self.last_at = now
            elif self.mode == "prayer" and self.by == "prayer":
                self._move("speaking", "gate prayer switched off", now, "operator")
            self._gates_changed()

    def _gates_changed(self):
        if not any(self.gates.values()):
            self.manual = False                          # no Auto left to hand it back to
        self._remind()

    def set_loose(self, loose):
        """Gate music on Loose or Tight. Both votes of the newest windows are kept, so it goes by
        the other at once; how long one has stood is counted from now."""
        if loose != self.loose:
            self.loose = loose
            self.music.use(loose)
            self._remind()

    # ---- what the detectors hear ---------------------------------------------------
    def hear_music(self, music, speech, now, talk=None, drums=None):
        self.music.read(music, speech, talk, drums)
        self.decide_music(now)

    def hear_prayer(self, depth, harm, db, now, voices=None):
        self.prayer.read(depth, harm, db, voices)
        self.decide_prayer(now)

    def decide_music(self, now):
        m = self.music
        self._remind()
        if len(m.raw) < 3:
            return                                       # no verdict off one or two windows
        if m.score >= MD_ON:
            m.off_since, m.on_since = 0, m.on_since or now
        if m.score <= MD_OFF:
            m.on_since, m.off_since = 0, m.off_since or now
        sure = len(m.raw) >= MD_FAST_ON_N and all(v >= MD_FAST_ON_AT for v in m.raw[-MD_FAST_ON_N:])
        # On Loose, sure music mutes inside the guard too: Loose lets talk go more often, and a
        # song begun within 5 s of that would put its first line on the wall.
        early = 0 <= now - self.last_at < GUARD_MS and not (self.loose and sure and self.mode != "singing")
        if self.manual or early:
            return
        pct = f"{js_round(m.score * 100)}%"
        if self.mode != "singing":
            if sure:
                self._move("singing", f"music — {MD_FAST_ON_N} music windows", now, "music")   # the median may still be speech's (#220)
            elif m.on_since and now - m.on_since >= MD_ON_MS:
                self._move("singing", "music " + pct, now, "music")
        elif len(m.raw) >= MD_OFF_FAST_N and all(v <= MD_OFF for v in m.raw[-MD_OFF_FAST_N:]):
            self._move("speaking", f"music ended — {MD_OFF_FAST_N} speech windows", now, "music")
        elif m.off_since and now - m.off_since >= MD_OFF_MS:
            self._move("speaking", "music ended " + pct, now, "music")

    def decide_prayer(self, now):
        """It holds only from speaking, and never over music: a song scores as prayer too.
        Its release comes before the guard, which only spaces out the holds."""
        p = self.prayer
        p.voice_n = min(SPEAKER_N, p.voice_n + 1) if p.voice and not self.music.playing() else max(0, p.voice_n - 1)
        if p.voice_n >= SPEAKER_N:
            p.speaker = True
        elif not p.voice_n:
            p.speaker = False
        self._remind()
        p.on_since = (p.on_since or now) if p.heard() and not p.clear else 0
        p.off_n = p.off_n + 1 if p.fast is not None and p.fast > PG_OFF else 0
        if self.mode == "prayer" and self.by == "prayer":
            why = "speaker back" if p.back else "prayer ended" if p.off_n >= PG_OFF_N else \
                  f"one voice — {PG_ONE_N} windows" if p.one_n >= PG_ONE_N else None
            if why:
                return self._move("speaking", why + ", score " + to_fixed(p.fast or 0, 2), now, "prayer")
        if self.manual or 0 <= now - self.last_at < GUARD_MS:
            return
        if self.mode == "speaking" and p.on_since and now - p.on_since >= PG_ON_MS and not self.music.playing():
            self._move("prayer", "communal prayer, score " + to_fixed(p.score, 2), now, "prayer")

    # ---- -----------------------------------------------------------------------------
    def _move(self, mode, why, now, by):
        """by: "operator", or the detector that guesses: refused while its Gate is off, and
        on Manual."""
        if mode == self.mode or (by != "operator" and (self.manual or not self.gates[by])):
            return
        self.mode, self.by, self.last_at = mode, by, now
        self.did.append(("mode", {"mode": mode, "why": why, "by": by}))
        self._remind()

    def hears(self):
        """music: what the gate mutes for. talk: someone talking over music, which Loose lets
        through. prayer: a praying room."""
        m = self.music
        return "music" if m.heard() else "talk" if self.loose and m.playing() else "prayer" if self.prayer.heard() else ""

    def _remind(self):
        """nudge: on Manual and on, while a Gate hears what it would mute for. held_back:
        muted by hand, and somebody is speaking. A Gate's own mute lets go by itself."""
        heard = self.hears()
        nudge = self.listening and self.manual and self.mode == "speaking" and self.gates.get(heard, False)
        held = self.listening and self.mode != "speaking" and self.by == "operator" and self.prayer.speaker
        if nudge and not self.nudge:
            self.did.append(("nudge", {"hears": heard}))
        if held and not self.held_back:
            self.did.append(("held_back", {}))
        self.nudge, self.held_back = nudge, held


GONE_S = 30.0                      # a listening page away this long has stopped
DEAF_S = 5.0                       # no reading for this long is said
MOVES_KEEP = 2000


class Mic:
    """The Decider on the engine: commands and readings in, `mic.changed` out.

    listen.start {t, gates?, mic?}  a page listens: its readings are the ones that count.
                                    `mic` is what it had while this server was away
    listen.stop
    mic.set {mode, why?} · mic.auto · mic.manual · gates.set {music, prayer}
    sensor music {music, speech, drums?, emb?, top?} · prayer {depth, harm, db, voices?}

    A command carries the page's `t`; a reading is of the moment it comes. What it did is in
    `moves` too. Every method but `moves` is the engine thread's alone.
    """

    def __init__(self, engine, keep=None, gates=(False, False), health=None, loose=False):
        """keep(music, prayer): the Gates were switched here (the settings hold them). health: what
        is wrong with the input goes there (aron/health.py). loose: Gate music on Loose."""
        self._engine, self._keep, self._health = engine, keep, health
        self.d, self.page = Decider(loose), None
        self.d.gates = dict(zip(("music", "prayer"), gates))
        self.moves = []                                  # replaced, never changed: any thread may read it
        self.watchers, self.did = [], []                 # fn(state, gone); what led to it
        self._base, self._t = None, (0.0, engine.clock.mono())   # whose clock, and what it said when
        self._read_at, self._deaf = {}, []
        self.flat_db, self.sound_at = None, 0.0           # the level, and when it last moved
        self.silent_at, self._ill = None, {}               # no sound since; what the light was told
        self._said = self.state()
        for name, fn in (("listen.start", self._start), ("listen.stop", self._stop), ("mic.set", self._set),
                         ("mic.auto", self._auto), ("mic.manual", self._manual), ("gates.set", self._gates)):
            engine.command(name, self._then_tell(fn))
        engine.sensor("music", self._then_tell(self._music))
        engine.sensor("prayer", self._then_tell(self._prayer))
        engine.snapshot("mic", self.state)
        engine.coming(self._coming)
        engine.gone(self._gone)

    def state(self):
        d = self.d
        return {"page": self.page, "mode": d.mode, "by": d.by, "manual": d.manual, "gates": dict(d.gates),
                "hears": d.hears() if d.listening else "", "nudge": d.nudge, "held_back": d.held_back,
                "deaf": list(self._deaf)}

    def moved(self, kind, **data):
        self.moves = (self.moves + [{"at": self._engine.clock.wall_ms(), "kind": kind, **data}])[-MOVES_KEEP:]

    def set_gates(self, music, prayer):
        """The settings changed, whoever changed them."""
        self.d.set_gates(music, prayer, self._now(None))
        self._tell()

    def set_loose(self, loose):
        """Gate music on Loose or Tight (the settings' musicGate)."""
        self.d.set_loose(loose)
        self._tell()

    # ---- commands --------------------------------------------------------------------
    def _start(self, a):
        gates, had = a.get("gates"), a.get("mic")
        if gates is not None and not (isinstance(gates, dict) and all(isinstance(gates.get(k), bool) for k in ("music", "prayer"))):
            raise ValueError("gates")
        if had is not None and not (isinstance(had, dict) and had.get("mode") in MODES and had.get("by") in ("operator", "music", "prayer")
                                    and isinstance(had.get("manual"), bool) and _num(had.get("since"))):
            raise ValueError("mic")
        self.page = self._engine.by
        self._engine.cancel("mic page")
        now = self._now(a.get("t"))
        if gates is not None and self._keep is None:     # else the settings have them
            self.d.set_gates(gates["music"], gates["prayer"], now)
        if had is None:
            self.d.start()
        else:
            self.d.resume(had["mode"], had["by"], had["manual"], had["since"])
            self.moved("resume", mode=had["mode"], by=had["by"], manual=had["manual"])
        mono = self._engine.clock.mono()
        self._read_at, self._deaf = {"music": mono, "prayer": mono}, []
        self.flat_db = self.silent_at = None
        self._engine.timer("mic deaf", DEAF_S, self._listen_for)

    def _stop(self, a):
        if self._engine.by == self.page:
            self._now(a.get("t"))
            self._stopped()

    def _stopped(self):
        self.page, self._deaf, self.flat_db, self.silent_at = None, [], None, None
        self._engine.cancel("mic deaf")
        self._engine.cancel("mic page")
        self.d.stop()

    def _set(self, a):
        if a.get("mode") not in MODES:
            raise ValueError("mode")
        if a.get("why", "operator") not in ("operator", "key"):
            raise ValueError("why")
        self.d.set(a["mode"], a.get("why", "operator"), self._now(a.get("t")))

    def _auto(self, a):
        self.d.to_auto(self._now(a.get("t")))

    def _manual(self, a):
        self._now(a.get("t"))
        self.d.to_manual()

    def _gates(self, a):
        music, prayer = a.get("music"), a.get("prayer")
        if not (isinstance(music, bool) and isinstance(prayer, bool)):
            raise ValueError("gates")
        self.d.set_gates(music, prayer, self._now(a.get("t")))
        if self._keep is not None:
            self._keep(music, prayer)

    # ---- readings: the listening page's ------------------------------------------------
    def _music(self, r, t=None):
        """drums, emb and top are for Loose: a reading without them, or with them malformed, is
        still Tight's."""
        if self._engine.by == self.page and _num(r.get("music"), 0, 1) and _num(r.get("speech"), 0, 1):
            self._read_at["music"] = self._engine.clock.mono()
            drums = r.get("drums") if _num(r.get("drums"), 0, 1) else None
            self.d.hear_music(r["music"], r["speech"], self._now(t), aron_talk.talk(r.get("emb"), r.get("top")), drums)

    def _prayer(self, r, t=None):
        depth, harm, db, voices = r.get("depth"), r.get("harm"), r.get("db"), r.get("voices")
        fits = (depth is None and harm is None) or (_num(depth, 0, 100) and _num(harm, -10, 10))
        if self._engine.by == self.page and _num(db, -300, 100) and fits:
            self._read_at["prayer"] = self._engine.clock.mono()
            if self.flat_db is None or abs(db - self.flat_db) > FLAT_DB:
                self.flat_db, self.sound_at = db, self._read_at["prayer"]
            if db > SILENT_DB:
                self.silent_at = None
            elif self.silent_at is None:
                self.silent_at = self._read_at["prayer"]
            self.d.hear_prayer(depth, harm, db, self._now(t), voices if _num(voices, 0, 1) else None)

    def flat_for(self):
        """Seconds the listening page's level has stayed within FLAT_DB of where it was: 0 with no
        readings to tell."""
        if self.flat_db is None or "prayer" in self._deaf:
            return 0.0
        return self._engine.clock.mono() - self.sound_at

    def _listen_for(self):
        """Without readings the Mic stays where it is, and says so."""
        mono = self._engine.clock.mono()
        self._deaf = [k for k, at in self._read_at.items() if mono - at >= DEAF_S]
        self._engine.timer("mic deaf", 1.0, self._listen_for)
        self._tell()

    # ---- pages that come and go ----------------------------------------------------------
    def _coming(self, client, hello):
        """The Mic is on when a page opens, unless another is open: a mute nobody can see
        would take the sermon off the wall and look like a crash."""
        if hello["client"] == self.page:
            self._engine.cancel("mic page")
        elif hello["since"] is None and client.role == "operator" and not hello.get("view") and \
                not any(c.role == "operator" for c in self._engine.hub.clients):
            gates = self.d.gates
            self._stopped()
            self.d = Decider(self.d.loose)
            self.d.gates = gates
            self._base, self._t = None, (0.0, self._engine.clock.mono())
            self._tell(gone=True)

    def _gone(self, client):
        if client.name == self.page:
            self._engine.timer("mic page", GONE_S, self._away)

    def _away(self):
        self._stopped()
        self._tell(gone=True)

    # ---- -----------------------------------------------------------------------------------
    def _now(self, t):
        """When an input happened, on the listening page's clock: its own inputs say so.
        Another's, or one without a time, is put by how long ago that page last spoke."""
        mono, who = self._engine.clock.mono(), self._engine.by
        now = self._t[0] + (mono - self._t[1]) * 1000
        if _num(t) and who is not None and who == (self.page or who):
            if who != self._base:
                self.d.shift(t - now)
                self._base = who
            now = t
            self._t = (now, mono)
        return now

    def _then_tell(self, fn):
        def run(*a):
            fn(*a)
            self._tell()
        return run

    def _say_health(self):
        """The input, on the light: only silence coming in, or nothing at all from the page."""
        if self._health is None:
            return
        mono = self._engine.clock.mono()
        bad = {"input": self.page is not None and self.d.mode == "speaking" and self.silent_at is not None
                        and mono - self.silent_at >= SILENT_S,
               "deaf": self.page is not None and "prayer" in self._deaf}
        for key, now in bad.items():
            if now == self._ill.get(key, False):
                continue
            self._ill[key] = now
            if not now:
                self._health.clear(key)
            elif key == "input":
                self._health.set("input", "error", "No sound is coming in",
                                 "The feed into this computer is silent: the sound desk's send, the embedded "
                                 "audio, a cable. Restarting Aron will not bring it back.")
            else:
                self._health.set("deaf", "warn", "No sound is arriving from the page that listens",
                                 "Nothing can be captioned, and the music and prayer gates cannot follow the "
                                 "service. If it does not come back, press Stop and Start, or reload the page.")

    def _tell(self, gone=False):
        self._say_health()
        did, self.d.did = self.d.did, []
        self.did = did                                   # what the watchers are told of was done so
        for kind, data in did:
            self.moved(kind, **data)
        state = self.state()
        if state == self._said and not did:
            return
        self._said = state
        self._engine.hub.publish("mic", "mic.changed", {**state, "did": [{"kind": k, **data} for k, data in did]})
        for fn in self.watchers:
            fn(state, gone)


def _num(x, lo=-1e15, hi=1e15):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and lo <= x <= hi       # NaN fails too
