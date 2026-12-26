"""When the room's voice says each caption, how fast, and which it leaves out (V3-DESIGN.md §8).

The page plays. As its voice comes to the next caption it asks (sensor voice.next), with what only it
can know: how much it still has to say, how fast it is reading, how long it has been silent. It is told
(event voice.turn) to say it after so much silence and at such a pace, to wait and ask again, or to leave
it out. This is for the voice that is cut into clips at full stops (scripts/voice_clauses.py). Until
2026-12-24 the page decided it by itself (player.js holdTicket); the rules and the numbers are the same.

The clips used the preacher's pauses badly and their speed a lot (2026-11-22). A sentence the voice was
late for started on the last one's final sound, and its pace, 1-1.3x by how late sentences started,
seldom came back to 1x: of that service's 78 minutes 70 were sped up, and 403 of the 427 sentences it
started late were glued to the one before. Over four services (validation/scripts/voice_natural_sim.py)
the rules here read 27 of 288 minutes faster than 1x, none past 1.1x, and glue 9 sentences instead of
1,297, a few seconds further behind him at the 90th percentile (15-19 s at a 12 s delay).

  - A caption's moment is his first word + the Sentence wait. A clip that ends a sentence does not wait
    for it: the sentence is whole, so waiting gains nothing (2026-11-23). It starts a natural gap after
    the voice falls quiet: SENT_GAP, or MIN_GAP once over SOFT s behind (the clip's own edge silence
    comes on top).
  - A piece cut before its full stop (at a comma once its moment came, or at a pause) starts at the
    later of that gap and its moment less EARLY.
  - A clip carrying on the sentence just spoken (cut at a comma, here within FOLLOW_S of the voice
    falling silent) follows after CLAUSE_GAP.
  - The page puts the gap into its timeline as silence in front of the clip, so the voice never runs dry
    in it. A longer one than HOLD_OVER is a wait: the page asks again, at least every second.
  - Steady delay (2026-11-29): every sentence waits for its moment, with no EARLY, so the voice keeps the
    Sentence wait in hand. Read straight away it ran close behind him, and then fell silent for as long
    as the next long sentence took to come; held to one delay, those waits become his own pauses.
  - Under SOFT s behind it reads at 1x and catches up in his pauses. Past that the pace rises toward CAP
    at HARD, and only past FAR toward MOST at FAR2, at most STEP a sentence. Above CAP it comes back once
    under FAR; to 1x only under SOFT/2, a step a sentence. 1.1x is a soft limit, 1.2x the hard one
    (2026-12-07). Since then the server may also say a long clip shorter once it would start 6 s behind,
    and leave out one that matters little past 12 s (Settings › Voice › When behind;
    scripts/voice_shorten.py), so 1.2x comes by 18 s, not 26. A fast guest who needed 1.31x: 90% of
    sentences within 24 s of the first word (37 s before), 4% of the speech left out (9%), past 1.1x a
    fifth of the time (four fifths). The pace alone, on the seven services of voice_services.json: past
    1.1x 3% of the time, over 20 s behind 3.5%.
    (validation/results/2026-12-07-fast-speaker, 2026-12-01-voice-pace)
  - Past LATE s behind a whole sentence is left out, with the rest of it, never the middle of one; a
    piece carrying on a sentence only past LATE + CONTINUED.
"""
import collections
import math

from voice_clauses import SENT_END

FOLLOW_S = 1.5
SENT_GAP, MIN_GAP, CLAUSE_GAP, EARLY, HOLD_OVER = 0.3, 0.2, 0.08, 4.0, 1.5
SOFT, HARD, CAP, FAR, FAR2, MOST, STEP = 6.0, 10.0, 1.1, 12.0, 18.0, 1.2, 0.02
LATE, CONTINUED = 30.0, 10.0
KEEP = 400                         # captions remembered; past aron/voice.py's OPEN_MAX nothing waits to be spoken


class Pace:
    def __init__(self):
        self.reset()

    def reset(self):
        """A new service: what the last one still had to say is not said."""
        self._caps = collections.OrderedDict()   # voice id -> [when he said its first word (ms), its clip's words]
        self.rate, self.dropping = 1.0, False    # dropping: the rest of a sentence whose beginning was left out
        self._last, self._said = None, None      # the caption said last, and the words

    def caption(self, cap, first):
        """`cap` will be spoken; he said its first word at `first` (ms), None if nothing says when."""
        self._caps[cap] = [first, None]
        while len(self._caps) > KEEP:
            self._caps.popitem(last=False)

    def words(self, cap, text):
        """A clip's audio begins to come: its words."""
        if text is None or cap not in self._caps:
            return
        self._caps[cap][1] = text
        if cap == self._last:                    # another clip of the caption being said
            self._said = text

    def turn(self, cap, now, queued_s, rate, quiet_s, delay_s, steady=False):
        """The voice comes to `cap` at `now` (ms), with `queued_s` of speech still to say at `rate`, or
        silent for `quiet_s`. -> {lead, pace?}: said after `lead` s of silence, a new sentence at `pace`;
        {wait}: ask again in so many seconds; {drop, behind?}: left out, `behind` s after its moment, or
        with the sentence it carries on."""
        first, text = self._caps.get(cap) or (None, None)
        if not first:                            # it has no moment: straight on
            return self._say(cap, text, 0)
        if self.dropping:
            return self._drop(text)
        on = self._said is not None and not SENT_END.search(self._said) and quiet_s < FOLLOW_S
        quiet = now + queued_s / max(1.0, rate) * 1000           # when the voice falls silent
        due = first + delay_s * 1000
        gap = CLAUSE_GAP if on else MIN_GAP if quiet - due > SOFT * 1000 else SENT_GAP
        start = quiet + gap * 1000
        whole = text is not None and SENT_END.search(text)
        if not on and (steady or not whole):
            start = max(start, due - (0 if steady else EARLY) * 1000)
        lead = (start - quiet) / 1000
        if lead > HOLD_OVER:
            return {"wait": round(min(1.0, lead - HOLD_OVER + 0.02), 3)}
        late = (start - due) / 1000
        if late > LATE + (CONTINUED if on else 0):
            return self._drop(text, late)
        if not on:
            self._sentence(late)
        return self._say(cap, text, lead, None if on else self.rate)

    def _say(self, cap, text, lead, pace=None):
        self._last, self._said = cap, self._said if text is None else text
        return {"lead": round(lead, 3), **({} if pace is None else {"pace": pace})}

    def _sentence(self, late):
        """The pace of a sentence that starts `late` s after its moment."""
        want = (1 if late <= SOFT else 1 + (CAP - 1) * (late - SOFT) / (HARD - SOFT) if late <= HARD else
                CAP if late <= FAR else CAP + (MOST - CAP) * min(1, (late - FAR) / (FAR2 - FAR)))
        if want > self.rate + 1e-9:
            rate = min(want, self.rate + STEP)
        elif self.rate > CAP + 1e-9 and late < FAR:
            rate = max(CAP, self.rate - STEP)
        elif late <= SOFT / 2:
            rate = max(1.0, self.rate - STEP)
        else:
            rate = self.rate
        self.rate = round(math.floor(rate / STEP + 0.5) * STEP, 2)

    def _drop(self, text, late=None):
        """Leave a clip out: a sentence that would start too late, or the rest of one that did. The pieces
        after it carry on its sentence until one ends it, so they go too (a clip whose words are unknown
        ends the run, rather than risk it)."""
        self.dropping = text is not None and not SENT_END.search(text)
        return {"drop": True, **({} if late is None else {"behind": round(late, 1)})}
