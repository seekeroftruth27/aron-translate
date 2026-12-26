"""When the voice says each caption, how fast, and which it leaves out (aron/pace.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aron import pace                                                  # noqa: E402

DELAY = 12
DUE = 22_000                                       # his first word at 10 s + the Sentence wait
PIECE = "for the love of God is patient,"          # a clip cut at a comma: its sentence goes on


class Base(unittest.TestCase):
    def setUp(self):
        self.p, self.n, self.steady = pace.Pace(), 0, False

    def go(self, now, queued=0, last="Amen.", quiet=60, text="He spoke.", first=10_000):
        """A clip whose first word he said at 10 s, come to at `now` with `queued` s of speech still ahead
        of it (or the voice silent for `quiet` s), the voice last having said `last`."""
        self.n += 1
        cap = f"v{self.n}"
        self.p._said = last
        self.p.caption(cap, first)
        self.p.words(cap, text)
        return self.p.turn(cap, now, queued, 1, 0 if queued else quiet, DELAY, self.steady)

    def late(self, s, text="He spoke."):
        """A new sentence that can start `s` seconds after its moment (the voice busy until then)."""
        return self.go(DUE + s * 1000 - 2000, queued=2, text=text)


class AFinishedSentence(Base):
    def test_goes_well_before_its_moment(self):
        self.assertEqual(self.go(15_000), {"lead": .3, "pace": 1})

    def test_goes_after_what_the_voice_still_has_to_say(self):
        self.assertEqual(self.go(12_000, queued=1.5), {"lead": .3, "pace": 1})

    def test_may_end_in_a_closing_quote(self):
        self.assertEqual(self.go(12_000, text='and He will be gracious to me."')["lead"], .3)


class AnUnfinishedPiece(Base):
    def test_waits_for_its_moment(self):
        self.assertEqual(self.go(15_000, text=PIECE), {"wait": 1})      # its start, 18 000, is 3 s off
        self.assertEqual(self.go(16_300, text=PIECE), {"wait": .22})    # 1.7 s off, 1.5 s of silence at the most

    def test_goes_up_to_four_seconds_early_after_a_silence(self):
        self.assertEqual(self.go(16_600, text=PIECE)["lead"], 1.4)      # 1.4 s before 18 000

    def test_is_a_new_one_after_a_closing_quote(self):
        self.assertIn("wait", self.go(15_000, last='and He will be gracious to me."', quiet=.5, text=PIECE))

    def test_so_does_a_clip_whose_words_are_unknown(self):
        self.assertIn("wait", self.go(15_000, text=None))

    def test_when_late_starts_after_a_gap_and_not_on_the_last_sound(self):
        self.assertEqual(self.go(25_000, queued=2, text=PIECE)["lead"], .3)     # busy until 27 000, 5 s late

    def test_far_behind_the_gap_narrows_and_stays(self):
        self.assertEqual(self.go(30_000, queued=4, text=PIECE)["lead"], .2)     # quiet at 34 000, 12 s late


class TheRestOfASentence(Base):
    LAST = "beyond a life of obedience,"

    def test_follows_while_the_voice_speaks(self):
        self.assertEqual(self.go(15_000, queued=1, last=self.LAST), {"lead": .08})

    def test_and_within_the_grace_after_it_falls_silent(self):
        self.assertEqual(self.go(16_800, last=self.LAST, quiet=1.3), {"lead": .08})

    def test_long_after_it_is_new_and_waits_if_unfinished(self):
        self.assertIn("wait", self.go(15_000, last=self.LAST, quiet=2, text=PIECE))
        self.assertEqual(self.go(15_000, last=self.LAST, quiet=2)["lead"], .3)

    def test_keeps_the_pace(self):
        for _ in range(3):
            self.late(20)
        self.assertNotIn("pace", self.go(DUE + 25_000, queued=1, last=self.LAST))
        self.assertEqual(self.p.rate, 1.06)

    def test_is_known_by_the_words_said_last(self):
        """The caption's own clips, as they come: another may have come since it was told to go."""
        for cap, text in (("a", "He spoke."), ("b", PIECE), ("c", "and is kind.")):
            self.p.caption(cap, 10_000)
            self.p.words(cap, text)
        self.assertEqual(self.p.turn("a", 15_000, 0, 1, 60, DELAY)["lead"], .3)
        self.p.words("a", "And so,")
        self.assertEqual(self.p.turn("b", 15_000, 1, 1, 0, DELAY), {"lead": .08})
        self.assertEqual(self.p.turn("c", 15_500, 1, 1, 0, DELAY), {"lead": .08})


class ThePace(Base):
    """1.1x soon, 1.2x by 18 s behind: 1.1x is a soft limit, 1.2x the hard one (2026-12-07)."""

    def run_(self, late, n=1):
        for _ in range(n):
            got = self.late(late)["pace"]
        return got

    def test_on_time_and_a_little_late_it_reads_at_1x(self):
        self.assertEqual([self.run_(s) for s in (0, 3, 5)], [1, 1, 1])

    def test_past_six_seconds_a_little_faster_a_step_a_sentence(self):
        self.assertEqual([self.run_(9), self.run_(9)], [1.02, 1.04])

    def test_a_tenth_faster_by_ten_seconds_and_no_more_until_twelve(self):
        self.assertEqual([self.run_(11, 10), self.run_(12, 5)], [1.1, 1.1])

    def test_a_fifth_faster_by_eighteen_and_never_past_it(self):
        self.assertEqual([self.run_(15, 4), self.run_(20, 12)], [1.08, 1.2])

    def test_back_to_a_tenth_once_under_twelve(self):
        self.run_(20, 12)
        self.assertEqual([self.run_(10), self.run_(10, 8)], [1.18, 1.1])

    def test_holds_until_under_three_and_then_eases_back(self):
        self.run_(11, 10)
        self.assertEqual([self.run_(4), self.run_(2), self.run_(1)], [1.1, 1.08, 1.06])

    def test_a_new_service_begins_at_1x(self):
        self.run_(20, 12)
        self.p.reset()
        self.assertEqual(self.run_(0), 1)


class LeftOut(Base):
    """Whole, never halved."""

    def test_a_sentence_thirty_seconds_late(self):
        self.assertEqual(self.late(31), {"drop": True, "behind": 31.2})

    def test_and_the_rest_of_it(self):
        self.late(31, "for we are His workmanship,")
        self.assertEqual(self.go(DUE, text="created for good works."), {"drop": True})     # whatever its time
        self.assertEqual(self.go(16_600)["lead"], .3)                                      # the next sentence plays

    def test_a_clip_with_no_words_ends_the_run(self):
        self.late(31, None)
        self.assertFalse(self.p.dropping)

    def test_a_piece_carrying_on_not_until_forty(self):
        last = "beyond a life of obedience,"
        self.assertNotIn("drop", self.go(DUE + 33_000, queued=1, last=last))
        self.assertTrue(self.go(DUE + 40_000, queued=1, last=last)["drop"])


class SteadyDelay(Base):
    """Every sentence starts at its moment, never sooner, finished or not."""

    def setUp(self):
        super().setUp()
        self.steady = True

    def test_a_finished_sentence_waits_for_its_moment(self):
        self.assertIn("wait", self.go(15_000))                          # 7 s before 22 000
        self.assertEqual(self.go(DUE - 1200)["lead"], 1.2)

    def test_no_early_start_for_a_piece(self):
        self.assertIn("wait", self.go(16_600, text=PIECE))              # off, it went 1.4 s ahead of 18 000

    def test_a_piece_carrying_on_follows_straight_on(self):
        self.assertEqual(self.go(15_000, last="and so,", quiet=.5, text=PIECE), {"lead": .08})

    def test_late_it_goes_after_a_gap_as_ever(self):
        self.assertEqual(self.late(5)["lead"], .3)


class NoMoment(Base):
    def test_a_caption_nobody_timed_or_knows_goes_straight_on(self):
        self.assertEqual(self.go(15_000, first=None, text=PIECE), {"lead": 0})
        self.assertEqual(self.p.turn("never told of", 15_000, 0, 1, 60, DELAY), {"lead": 0})

    def test_it_remembers_only_so_many(self):
        for n in range(pace.KEEP + 5):
            self.p.caption(str(n), 10_000)
        self.assertEqual((len(self.p._caps), "0" in self.p._caps), (pace.KEEP, False))


if __name__ == "__main__":
    unittest.main()
