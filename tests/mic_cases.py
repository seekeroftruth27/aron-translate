"""What the Mic must do, as tests to run against whoever decides it: the page's own code
(PageMic, PageBox) and the server's port of it (ServerMic, ServerBox). tests/mic_page.py
has the drivers."""

HOP_MS = 500


class GateCases:
    """When a song closes the gate and when speech opens it again. One YAMNet window every
    half second, as the share of music in it (music / (music + speech))."""

    make = None

    def setUp(self):
        self.m = self.make()
        self.addCleanup(self.m.close)
        self.m.start(1000)
        self.m.gates(1000, True, False)
        self.moved = []
        self.at = 100 * HOP_MS      # past the anti-strobe guard of a fresh page

    def after(self):
        self.moved += [(self.at, d["mode"]) for k, d in self.m.did() if k == "mode"]
        return self.m.state()["mode"]

    def feed(self, *raws):
        """One window per value; returns the mode after the last one."""
        mode = None
        for raw in raws:
            self.at += HOP_MS
            self.m.music(self.at, *((0.0, 0.0) if raw is None else (raw, 1 - raw)))
            mode = self.after()
        return mode

    def song_from_speech(self):
        self.feed(*[0.02] * 12)

    def seconds_to(self, mode, raw, limit=30):
        """Seconds of windows at `raw` until the gate is in `mode` (None: not within the limit)."""
        for n in range(1, int(limit * 1000 / HOP_MS) + 1):
            if self.feed(raw) == mode:
                return n * HOP_MS / 1000
        return None

    # --- a song starts -----------------------------------------------------
    def test_a_song_closes_the_gate_in_about_two_seconds(self):
        self.song_from_speech()
        took = self.seconds_to("singing", 0.95)
        self.assertIsNotNone(took)
        self.assertLessEqual(took, 2.5)
        self.assertGreaterEqual(took, 1.5)

    def test_one_loud_window_does_not(self):
        self.song_from_speech()
        self.assertEqual(self.feed(0.99, 0.02, 0.02), "speaking")

    def test_three_windows_are_not_enough(self):
        self.song_from_speech()
        self.assertEqual(self.feed(0.95, 0.95, 0.95), "speaking")

    def test_a_song_that_is_not_clear_waits_for_the_timer(self):
        """Music at 70% is a song, but not one to mute on four windows."""
        self.song_from_speech()
        took = self.seconds_to("singing", 0.7)
        self.assertIsNotNone(took)
        self.assertGreater(took, 3.5)

    def test_silence_is_no_vote(self):
        self.song_from_speech()
        self.feed(0.95, 0.95, 0.95)
        self.assertEqual(self.feed(*[None] * 20), "speaking")

    # --- speech starts over a song ----------------------------------------
    def in_song(self):
        self.song_from_speech()
        self.seconds_to("singing", 0.95)
        self.feed(*[0.95] * 12)          # well past the guard

    def test_speech_after_a_song_opens_the_gate_in_about_two_seconds(self):
        self.in_song()
        took = self.seconds_to("speaking", 0.02)
        self.assertIsNotNone(took)
        self.assertLessEqual(took, 2.5)

    def test_two_speech_like_windows_inside_a_song_do_not(self):
        """A breath between phrases, a soft verse: the gate stays shut."""
        self.in_song()
        self.assertEqual(self.feed(0.1, 0.1, 0.95, 0.95), "singing")
        self.assertEqual(self.feed(0.2, 0.1), "singing")

    def test_three_do_not_either(self):
        self.in_song()
        self.assertEqual(self.feed(0.1, 0.1, 0.1), "singing")

    # --- the guard --------------------------------------------------------
    def test_the_gate_holds_for_the_guard_after_a_move(self):
        self.song_from_speech()
        self.seconds_to("singing", 0.95)
        t = self.moved[-1][0]
        # four speech windows would release it, but not inside MD_GUARD_MS
        while self.at - t < 4000:
            self.assertEqual(self.feed(0.02), "singing")
        self.assertEqual(self.seconds_to("speaking", 0.02), 1.0)    # the guard ends at 5 s

    # --- Auto / Manual ------------------------------------------------------
    def click(self, mode):
        self.at += HOP_MS
        self.m.set(self.at, mode)
        return self.after()

    def manual(self):
        return self.m.state()["manual"]

    def auto(self):
        self.at += HOP_MS
        self.m.auto(self.at)
        return self.after()

    def gates(self, music, prayer):
        self.m.gates(self.at, music, prayer)
        return self.after()

    def test_a_click_goes_manual_and_an_unmute_in_a_song_stays_on(self):
        """It used to last the 5 s guard, then Gate music muted again, and again."""
        self.in_song()
        self.assertFalse(self.manual())
        self.assertEqual(self.click("speaking"), "speaking")
        self.assertTrue(self.manual())
        self.assertEqual(self.feed(*[0.95] * 60), "speaking")      # 30 s more of the song

    def test_manual_stays_manual_until_auto(self):
        """No letting go by itself: speech, then the next song, and the Mic stays put."""
        self.in_song()
        self.click("speaking")
        self.feed(*[0.02] * 20)                                     # the pastor, alone
        self.assertTrue(self.manual())
        self.assertEqual(self.feed(*[0.95] * 20), "speaking")      # the next song: still on
        self.auto()
        self.assertFalse(self.manual())
        took = self.seconds_to("singing", 0.95)                     # Auto: Gate music mutes it
        self.assertIsNotNone(took)
        self.assertLessEqual(took, 1.0)                             # it has heard the song already

    def test_a_mute_by_you_stays_through_speech(self):
        """It used to be lifted after 5 s of speech."""
        self.song_from_speech()
        self.assertEqual(self.click("singing"), "singing")
        self.assertEqual(self.feed(*[0.02] * 60), "singing")

    def test_auto_hands_your_mute_to_gate_music_and_speech_ends_it(self):
        self.song_from_speech()
        self.click("singing")
        self.feed(*[0.95] * 20)                                     # the song you muted for
        self.assertEqual(self.auto(), "singing")                    # Auto keeps it muted...
        self.assertEqual(self.m.state()["by"], "music")             # ...as Gate music's hold
        self.assertIsNotNone(self.seconds_to("speaking", 0.02, limit=5))   # the song ends

    def test_no_manual_without_a_gate(self):
        self.gates(False, False)
        self.click("singing")
        self.assertFalse(self.manual())
        self.click("speaking")
        self.assertFalse(self.manual())

    def test_switching_the_gates_off_ends_manual(self):
        self.in_song()
        self.click("speaking")
        self.gates(False, False)
        self.assertFalse(self.manual())

    def test_auto_with_only_gate_prayer_unmutes_your_mute(self):
        """Gate prayer never ends a mute, so on Auto nothing would: Auto lifts it."""
        self.gates(False, True)
        self.click("singing")
        self.assertTrue(self.manual())
        self.assertEqual(self.auto(), "speaking")

    def test_auto_when_already_auto_changes_nothing(self):
        self.song_from_speech()
        self.assertEqual(self.auto(), "speaking")
        self.assertEqual(self.moved, [])

    # --- the Gate's switch ------------------------------------------------------
    def test_switching_the_gate_off_lets_go_of_its_mute_but_not_of_yours(self):
        self.in_song()
        self.assertEqual(self.gates(False, False), "speaking")
        self.assertEqual(self.click("singing"), "singing")
        self.assertEqual(self.gates(True, False), "singing")
        self.assertEqual(self.gates(False, False), "singing")

    def test_switching_the_gate_on_starts_from_what_it_hears_from_now(self):
        self.gates(False, False)
        self.feed(*[0.7] * 20)                                      # a long verdict, unwatched
        self.gates(True, False)
        self.assertEqual(self.feed(*[0.7] * 9), "speaking")
        self.assertEqual(self.feed(0.7, 0.7), "singing")

    def test_a_session_starts_with_the_gates_in_charge_and_keeps_its_mode(self):
        self.song_from_speech()
        self.click("singing")
        self.m.stop(self.at)
        self.m.start(self.at)
        self.assertFalse(self.manual())
        self.assertEqual(self.m.state()["mode"], "singing")

    def test_the_thresholds(self):
        """So a change to them has to change this test too."""
        self.assertEqual(self.m.consts("MD_ON MD_OFF MD_ON_MS MD_OFF_MS MD_MEDIAN_N MD_OFF_FAST_N MD_FAST_ON_N MD_FAST_ON_AT GUARD_MS MIN_CONF"),
                         [0.6, 0.4, 2500, 1500, 9, 4, 4, 0.8, 5000, 0.05])


class PrayerCases:
    """A few words of prayer on the wall are fine; a speaker held back is not."""

    make = None
    QUIET = {"score": 0.7, "fast": 0.7, "off_n": 0, "clear": False, "back": False}

    def setUp(self):
        self.m = self.make()
        self.addCleanup(self.m.close)
        self.m.start(1000)
        self.m.gates(1000, False, True)

    def decide(self, t, **o):
        self.m.decide_prayer(t, **{**self.QUIET, **o})

    def mode(self):
        return self.m.state()["mode"]

    def held(self, at=100000):
        """In a hold the prayer detector placed a second ago, so inside the anti-strobe guard."""
        self.m.put(mode="prayer", by="prayer", last_at=at - 1000)

    def test_a_low_score_holds_after_two_seconds(self):
        self.decide(100000)
        self.assertEqual(self.mode(), "speaking")
        self.decide(102000)
        self.assertEqual(self.mode(), "prayer")

    def test_one_clear_window_starts_the_wait_again(self):
        self.decide(100000)
        self.decide(101000, clear=True)
        self.decide(102000)
        self.assertEqual(self.mode(), "speaking")

    def test_the_guard_still_spaces_out_holds(self):
        self.m.put(last_at=100000)
        self.decide(100000)
        self.decide(102000)
        self.assertEqual(self.mode(), "speaking")
        self.decide(105000)
        self.assertEqual(self.mode(), "prayer")

    def test_music_outranks_a_hold(self):
        for i in range(4):
            self.m.music(99000 + i, 0.9, 0.1)
        self.decide(100000)
        self.decide(102000)
        self.assertEqual(self.mode(), "speaking")

    def test_a_speaker_coming_back_ends_a_hold_inside_the_guard(self):
        self.held()
        self.decide(100000, back=True)
        self.assertEqual(self.mode(), "speaking")

    def test_the_fast_score_ends_a_hold_inside_the_guard(self):
        self.held()
        self.decide(100000, off_n=1, fast=1.2)
        self.assertEqual(self.mode(), "speaking")

    def test_a_mute_by_the_operator_stays(self):
        self.m.put(mode="prayer", by="operator")
        self.decide(100000, back=True)
        self.assertEqual(self.mode(), "prayer")

    # --- Auto / Manual ------------------------------------------------------
    def test_an_unmute_during_a_prayer_hold_stays_on(self):
        """A click used to buy the 5 s guard; then the prayer gate held again."""
        self.held(at=100000)
        self.m.set(100500, "speaking")
        self.assertEqual(self.mode(), "speaking")
        self.assertTrue(self.m.state()["manual"])
        for t in range(101000, 131000, 1000):                    # 30 s more of the praying room
            self.decide(t)
        self.assertEqual(self.mode(), "speaking")

    def test_back_on_auto_the_next_prayer_holds(self):
        self.held(at=100000)
        self.m.set(100500, "speaking")
        self.decide(101000, back=True)                            # one voice: still Manual
        self.assertTrue(self.m.state()["manual"])
        self.m.auto(102000)
        self.decide(110000)                                       # a prayer, well past the guard
        self.decide(112000)
        self.assertEqual(self.mode(), "prayer")

    def test_switching_the_gate_off_lets_go(self):
        self.held()
        self.m.gates(100000, False, False)
        self.assertEqual(self.mode(), "speaking")

    def test_a_prayer_heard_before_stop_is_not_the_next_sessions(self):
        """Issue 165: one second into the evening the morning's closing prayer muted the Mic."""
        t = 100000
        self.m.manual(t)                                          # the Gates only watched it
        for _ in range(8):
            t += 1000
            self.m.prayer(t, 0.3, 0.35, -30.0)
        self.m.stop(t)
        t += 8 * 3600 * 1000
        self.m.start(t)
        for _ in range(3):
            t += 1000
            self.m.prayer(t, None, None, -70.0)
        self.assertEqual(self.mode(), "speaking")
        self.assertEqual(self.m.state()["hears"], "")

    def test_the_thresholds(self):
        self.assertEqual(self.m.consts("PG_AVG_N PG_FAST_N PG_ON PG_ON_MS PG_OFF PG_OFF_N PG_RISE_DB PG_ROOM_N SPEAKER_N"),
                         [6, 3, 0.95, 2000, 1.15, 2, 6, 12, 3])


class HeldBackCases:
    """Muted by hand and someone starts speaking: the Mic pulses. A Gate's own
    mute is left alone, since it lets go by itself."""

    make = None
    ONE = {"score": 1.3, "fast": 1.3, "off_n": 0, "clear": True, "back": False}
    ROOM = {"score": 0.7, "fast": 0.7, "off_n": 0, "clear": False, "back": False}

    def setUp(self):
        self.m = self.make()
        self.addCleanup(self.m.close)
        self.m.start(1000)
        self.t = 1000

    def seconds(self, n, window):
        for _ in range(n):
            self.t += 1000
            self.m.decide_prayer(self.t, **window)
        return self.m.state()["held_back"]

    def test_muted_by_hand_and_he_speaks(self):
        self.m.put(mode="singing", by="operator")
        self.assertFalse(self.seconds(2, self.ONE))
        self.assertTrue(self.seconds(1, self.ONE))
        self.assertEqual([k for k, _ in self.m.did()], ["held_back"])       # said once, when it begins

    def test_it_lasts_through_a_pause_between_sentences(self):
        self.m.put(mode="singing", by="operator")
        self.seconds(4, self.ONE)
        self.assertTrue(self.seconds(2, self.ROOM))
        self.assertFalse(self.seconds(2, self.ROOM))

    def test_not_when_a_gate_muted_it(self):
        self.m.gates(1000, True, False)
        self.m.put(mode="singing", by="music")
        self.assertFalse(self.seconds(4, self.ONE))

    def test_not_while_the_mic_is_on(self):
        self.assertFalse(self.seconds(4, self.ONE))

    def test_not_while_music_plays(self):
        self.m.put(mode="singing", by="operator")
        for i in range(4):
            self.m.music(1001 + i, 0.9, 0.1)
        self.assertFalse(self.seconds(4, self.ONE))

    def test_not_for_a_room_praying(self):
        self.m.put(mode="singing", by="operator")
        self.assertFalse(self.seconds(6, self.ROOM))


class BoxCases:
    """Follow the Mic: the ProPresenter Message is the translation box, shown and cleared."""

    make = None

    def setUp(self):
        self.b = self.make()
        self.addCleanup(self.b.close)
        self.b.caps(quiet_s=10)

    def listen(self, at=0):
        """Start listening with the Mic on."""
        self.b.set(listening=True, mode="speaking", now=at, speech=at)
        self.b.mic()

    def mute(self):
        self.b.set(mode="singing")
        self.b.mic()

    def unmute(self):
        self.b.set(mode="speaking")
        self.b.mic()

    def seconds(self, s, speech=None):
        self.b.set(now=s, **({} if speech is None else {"speech": speech}))
        self.b.tick()

    def calls(self):
        return self.b.calls()

    # --- the Mic -----------------------------------------------------------
    def test_mic_on_shows_the_box(self):
        self.listen()
        self.assertEqual(self.calls(), ["show"])

    def test_mute_clears_it_and_unmute_shows_it_again(self):
        self.listen()
        self.mute()
        self.unmute()
        self.assertEqual(self.calls(), ["show", "clear", "show"])

    def test_stop_clears_it(self):
        self.listen()
        self.b.set(listening=False)
        self.b.mic()
        self.assertEqual(self.calls(), ["show", "clear"])

    def test_the_same_state_is_sent_once(self):
        self.listen()
        self.b.mic()
        self.b.mic()
        self.mute()
        self.b.mic()
        self.assertEqual(self.calls(), ["show", "clear"])

    def test_started_muted_it_is_cleared(self):
        self.b.set(listening=True, mode="singing", now=0, speech=0)
        self.b.mic()
        self.assertEqual(self.calls(), ["clear"])

    # --- silence -----------------------------------------------------------
    def test_ten_seconds_of_silence_clear_it_and_speech_brings_it_back(self):
        self.listen()
        self.seconds(9)
        self.assertEqual(self.calls(), ["show"])      # not yet
        self.seconds(11)
        self.assertEqual(self.calls(), ["show", "clear"])
        self.seconds(30)
        self.assertEqual(self.calls(), ["show", "clear"])      # cleared once, not repeated
        self.seconds(31, speech=31)
        self.assertEqual(self.calls(), ["show", "clear", "show"])

    def test_speech_keeps_the_box_up(self):
        self.listen()
        for s in range(5, 60, 5):
            self.seconds(s, speech=s)
        self.assertEqual(self.calls(), ["show"])

    def test_zero_means_silence_never_clears_it(self):
        self.b.caps(quiet_s=0)
        self.listen()
        self.seconds(3600)
        self.assertEqual(self.calls(), ["show"])

    def test_the_limit_is_the_servers_setting(self):
        self.b.caps(quiet_s=3)
        self.listen()
        self.seconds(2)
        self.assertEqual(self.calls(), ["show"])
        self.seconds(4)
        self.assertEqual(self.calls(), ["show", "clear"])

    def test_silence_while_muted_sends_nothing_more(self):
        self.listen()
        self.mute()
        self.seconds(60)
        self.assertEqual(self.calls(), ["show", "clear"])

    def test_unmuting_after_a_quiet_stretch_shows_the_box(self):
        self.listen()
        self.seconds(11)                                    # silent: cleared
        self.mute()
        self.b.set(mode="speaking", speech=12)              # speech is restamped on resume
        self.seconds(12)
        self.b.mic()
        self.assertEqual(self.calls()[-1], "show")

    def test_silence_is_not_counted_when_not_listening(self):
        self.b.set(listening=False, now=100)
        self.b.tick()
        self.assertEqual(self.calls(), [])

    # --- the Look ------------------------------------------------------------
    def test_another_look_clears_it_and_the_chosen_one_brings_it_back(self):
        self.b.caps(quiet_s=0, look=True)
        self.listen()
        self.b.look(False)
        self.assertEqual(self.calls(), ["show", "clear"])
        self.b.look(False)
        self.assertEqual(self.calls(), ["show", "clear"])
        self.b.look(True)
        self.assertEqual(self.calls(), ["show", "clear", "show"])

    def test_a_show_held_by_the_look_waits_for_it(self):
        self.b.caps(quiet_s=0, look=True)
        self.b.holds = True
        self.listen()
        self.assertEqual(self.calls(), ["show"])
        self.b.holds = False
        self.b.look(True)
        self.assertEqual(self.calls(), ["show", "show"])

    def test_stopped_the_look_is_forgotten(self):
        self.b.caps(quiet_s=0, look=True)
        self.listen()
        self.b.look(False)
        self.b.set(listening=False)
        self.b.mic()
        self.b.tick()
        self.listen(at=50)
        self.assertEqual(self.calls(), ["show", "clear", "show"])
