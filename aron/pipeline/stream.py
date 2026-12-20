"""Where a Soniox stream begins, and when it is opened anew: the same for the main stream (core.py)
and for each language's own (sxlane.py).

Soniox works through 2.6 s of the audio it is sent at once (v6: 4 s), and through more only 1.1 times as
fast as it is said (measured 2026-12-15): a stream that begins further back stays behind, its
captions late, for a minute and more. So the next begins at the first word not taken, and what it passes
over (a pause) is not heard again. And one that has fallen behind is opened anew after a sentence, where
the next has little to hear again: two or three have caught up.

A word sounds on after the place where Soniox has it end: of a word in one piece it counts 60 ms. Begun there,
with a pause to follow, the next stream often made a word of the rest: the same once more, or one that rhymes
(v5 at 4 sentence ends in 25, v6 at 19 in 35; begun 240 ms later at 1 and 7; 360, 480 and 600 ms later at none:
measured 2026-12-16).

Places are ms of the page's audio (Pipeline.taken).
"""
# Soniox's streams can stop punctuating for good. Healthy runs of words without a mark reach some 27;
# at this many the stream is finalized, and opened anew once that is answered.
BARE_WORDS, DRY_WAIT_MS = 40, 3000
NEAR = 80                          # two places this near are one: a word's end, as two streams heard it
LEAD, MARGIN = 300, 2000           # it begins this long before that word; before what was worked through, where no word waits
TAIL, BEFORE = 600, 120            # ...and this long past the last word's end, if that is no nearer the next than this
TOLD_MS = 1000                     # a word is told before so much is worked through past its beginning
PAUSE_MS, SURE_MS = 1400, 2000     # so much worked through past the last word, or so long since it was told: none follows at once (unsure)
LATE, AGAIN, TIMES = 2000, 1500, 3     # behind what it was sent; no more than this heard again; so often in a row


def begins(taken, first, heard, finalized=False, told=0.0):
    """Where the next one begins. taken: up to where the words are taken; first: where the first one not
    taken begins, or None; heard: up to where this one has worked; finalized: every word before is told;
    told: where the last word it told ends (a message that makes words final may leave out one after them)."""
    if first is not None:
        place, room = first - LEAD, first - BEFORE
    else:
        place, room = heard - (0 if finalized else MARGIN), taken if told > taken + NEAR else heard - TOLD_MS
    return max(taken, place, min(taken + TAIL, room))


def unsure(taken, first, heard, told, since):
    """Its last word was told just now (since: so many ms ago), and the next may have begun."""
    return first is None and 0 < told <= taken + NEAR and heard < taken + PAUSE_MS and since < SURE_MS


def behind(audio, heard):
    """Has it fallen behind what it was sent? None: it has not said (its first answer is 0). audio: as
    Pipeline._in_soniox has it; heard: ms worked through."""
    return None if audio is None or heard <= 0 else heard < audio[0] - LATE
