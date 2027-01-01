"""A voice for each output of this computer: what each keeps to itself (aron/tts.py OutVoice), and the recording
of a service that was spoken on more than one at once (aron/recorder.py)."""
import io
import json
import os
import tempfile
import unittest
import zipfile

from aron.recorder import mp3_duration, Recording
from support import load_server, need_flask

CLIP = (bytes.fromhex("fff3a4c4") + bytes(380)) * 10


class Recorded(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.r = Recording()
        self.r.enabled, self.r.dir = True, self.dir.name

    def say(self, *said):
        for lang, out in said:
            self.r.add(CLIP, text=f"{lang} {len(self.r._clips)}", lang=lang, out=out, spoke_at=1000 + len(self.r._clips))

    def files(self, folder):
        return sorted(f for f in os.listdir(folder))

    def test_two_languages_that_took_turns_on_one_output_are_one_file_as_the_room_heard_it(self):
        self.say(("en", ""), ("ro", ""), ("en", ""))
        at = self.r.save()
        self.assertEqual(self.files(at), ["audio.mp3", "captions.srt", "captions.vtt", "segments.json", "transcript.html"])
        self.assertEqual(os.path.getsize(os.path.join(at, "audio.mp3")), 3 * len(CLIP))

    def test_spoken_at_the_same_time_each_language_has_its_own(self):
        self.say(("en", ""), ("es", "USB"), ("en", ""), ("es", "USB"))
        with zipfile.ZipFile(io.BytesIO(self.r.zip_bytes())) as z:
            names = sorted(n.split("/")[1] for n in z.namelist())
            self.assertEqual(names, sorted(f"{a}-{lang}.{b}" for lang in ("en", "es")
                                           for a, b in (("audio", "mp3"), ("captions", "srt"), ("captions", "vtt"), ("segments", "json"), ("transcript", "html"))))
            base = z.namelist()[0].split("/")[0]
            self.assertEqual(z.read(f"{base}/audio-es.mp3"), CLIP * 2)
            seg = json.loads(z.read(f"{base}/segments-es.json"))
        self.assertEqual([(s["text"], s["t"], s["off"]) for s in seg["segments"]],                      # where it is in its own file
                         [("es 1", 0, 0), ("es 3", round(mp3_duration(CLIP), 3), len(CLIP))])
        self.assertIn("audio-es.mp3", seg["fields"]["t"])

    def test_what_took_turns_and_moved_to_another_output_is_still_one_file(self):
        self.say(("en", ""), ("en", "USB"))
        self.assertIn("audio.mp3", self.files(self.r.save()))
        self.r.clear()
        self.say(("en", ""), ("ro", ""), ("en", ""), ("ro", "USB"), ("en", "USB"), ("ro", "USB"))
        self.assertIn("audio.mp3", self.files(self.r.save()))

    def test_saved_as_it_goes_on_and_a_second_output_comes(self):
        self.say(("en", ""))
        at = self.r.save()
        self.say(("en", ""))
        self.assertEqual(self.r.save(), at)
        self.say(("es", "USB"), ("en", ""))
        self.assertEqual(self.r.save(), at)
        self.assertEqual([f for f in self.files(at) if f.endswith("mp3")], ["audio-en.mp3", "audio-es.mp3"])     # not beside the one of before
        self.say(("es", "USB"), ("en", ""))
        self.r.save()
        self.assertEqual([os.path.getsize(os.path.join(at, f"audio-{x}.mp3")) for x in ("en", "es")], [4 * len(CLIP), 2 * len(CLIP)])


@need_flask
class Apart(unittest.TestCase):
    def setUp(self):
        self.tts = load_server(ELEVENLABS_API_KEY="k", CT_EL_VOICE="v").parts.tts

    def test_two_languages_spoken_at_once_do_not_cut_each_others_sentences(self):
        opts = {"provider": "soniox", "sx_voice": "Maya"}
        push = lambda text, lang, out: self.tts._clause_push(text, {**opts, "language": lang}, 0.0, out=out)      # noqa: E731
        a = push("The Lord is", "en", "")
        b = push("El Señor es", "es", "USB")
        self.assertFalse(a._ev.is_set() or b._ev.is_set())               # each waits for the end of its own
        push("my shepherd.", "en", "")
        push("mi pastor.", "es", "USB")
        self.assertEqual((a.wait(1), b.wait(1)), ("The Lord is my shepherd.", "El Señor es mi pastor."))
        self.assertIs(a.voice, self.tts.out_voice("").clauses)
        self.assertIs(b.voice, self.tts.out_voice("USB").clauses)
        self.assertIsNot(self.tts.out_voice("").context, self.tts.out_voice("USB").context)

    def test_on_one_output_the_other_language_ends_what_was_begun(self):
        opts = {"provider": "soniox", "sx_voice": "Maya"}
        a = self.tts._clause_push("The Lord is", {**opts, "language": "en"}, 0.0)
        self.tts._clause_push("Domnul este", {**opts, "language": "ro"}, 0.0)
        self.assertEqual(a.wait(1), "The Lord is")

    def test_an_output_is_told_to_the_voice_and_to_the_recording(self):
        got = []
        self.tts.RECORDING.enabled = True
        self.tts.synthesize_stream, was = (lambda text, stats=None, **o: iter([CLIP, CLIP])), self.tts.synthesize_stream
        self.addCleanup(setattr, self.tts, "synthesize_stream", was)
        self.tts.RECORDING.add, add = (lambda audio, **kw: got.append((kw["lang"], kw["out"]))), self.tts.RECORDING.add
        self.addCleanup(setattr, self.tts.RECORDING, "add", add)
        pushed = self.tts._speak_push({"text": "Welcome.", "target_lang": "en", "tts_provider": "elevenlabs", "voice_out": "Hall"}, None)
        list(self.tts._speak_lines(pushed))
        self.assertEqual(got, [("en", "Hall")])


if __name__ == "__main__":
    unittest.main()
