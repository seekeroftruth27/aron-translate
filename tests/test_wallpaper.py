"""The projector's wallpaper and dark strip, which .env sets (aron/wallpaper.py, aron/outputs/wall.py)."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aron import engine as eng, hub, settings, wallpaper              # noqa: E402
from aron.clock import FakeClock                                     # noqa: E402
from aron.outputs import wall                                        # noqa: E402
from support import load_server, need_flask                          # noqa: E402
from test_service import service                                     # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 40
JPEG = b"\xff\xd8\xff\xe0" + b"\0" * 40
WEBP = b"RIFF\0\0\0\0WEBPVP8 " + b"\0" * 40
GIF = b"GIF89a" + b"\0" * 40
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'


class Picture(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def test_pictures_only(self):
        self.assertEqual([wallpaper.kind(x) for x in (PNG, JPEG, WEBP, GIF)],
                         ["image/png", "image/jpeg", "image/webp", "image/gif"])
        for raw in (SVG, b"", b"RIFF\0\0\0\0WAVEfmt ", b"<html>"):
            self.assertIsNone(wallpaper.kind(raw))

    def test_the_one_env_names(self):
        """A path, or a name beside the .env; and why not, when it cannot be shown."""
        at = os.path.join(self.dir.name, "wall.jpg")
        with open(at, "wb") as f:
            f.write(JPEG)
        with open(os.path.join(self.dir.name, "wall.svg"), "wb") as f:
            f.write(SVG)
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        folders = [other.name, self.dir.name]
        got = wallpaper.named("wall.jpg", folders)
        self.assertEqual(got[0], at)
        self.assertEqual(got, wallpaper.named(at, [other.name]))
        self.assertRegex(got[1], r"^[0-9a-f]{12}$")
        self.assertEqual(wallpaper.load(at), (JPEG, "image/jpeg"))
        with open(at, "wb") as f:
            f.write(PNG)
        self.assertNotEqual(wallpaper.named(at, folders)[1], got[1])         # another picture is another id
        with open(at, "wb") as f:
            f.write(PNG + b"\0" * wallpaper.MAX_BYTES)
        with self.assertRaisesRegex(ValueError, "over 25 MB"):
            wallpaper.named(at, folders)
        with self.assertRaisesRegex(ValueError, "there is no file .*gone.jpg or .*gone.jpg"):
            wallpaper.named("gone.jpg", folders)
        with self.assertRaisesRegex(ValueError, "wall.svg: not a PNG"):
            wallpaper.named("wall.svg", folders)
        with self.assertRaisesRegex(ValueError, "there is no file"):
            wallpaper.named(self.dir.name, folders)                          # a folder


class ToTheWall(unittest.TestCase):
    """The projectors hear of both with the wall's pace."""

    def test_what_env_says(self):
        for pic, strip in (("", False), ("0f0f", False), ("", True), ("0f0f", True)):
            s = service(projector_wallpaper=pic, projector_strip=strip)
            v = s.resolve({})
            got, named = s.wall(v, s.plan(v)), s.describe(v, s.plan(v))
            self.assertEqual((got["wallpaper"], got["strip"]), (pic, strip))
            self.assertEqual((named["Wall wallpaper"], named["Wall dark strip"]), ("on" if pic else "off", strip))

    def test_the_operator_has_no_say(self):
        """Until 2026-12-24 both were in Settings, too. What an earlier alpha saved there is left out."""
        for key, value in (("wallpaper", "0a1b2c3d4e5f"), ("wallStrip", True)):
            with self.assertRaisesRegex(ValueError, "no such setting"):
                settings.check({key: value})
        kept = settings.migrate({"langs": "en,ro", "wallpaper": "0a1b2c3d4e5f", "wallStrip": True})
        self.assertEqual((kept["langs"], set(kept) & {"wallpaper", "wallStrip"}), ("en,ro", set()))

    def test_with_the_pace(self):
        clock = FakeClock()
        w = wall.Wall(eng.Engine(clock, lambda snap: hub.Hub(clock, snap), log=lambda *a, **k: None), 60)
        w.set_pace({"wps": 8})
        self.assertEqual(set(w.pace) & {"wallpaper", "strip"}, set())
        w.set_pace({"wps": 8, "wallpaper": "abc", "strip": True})
        self.assertEqual((w.pace["wallpaper"], w.pace["strip"]), ("abc", True))
        self.assertEqual(w.snapshot()["pace"]["wallpaper"], "abc")  # a projector that opens later
        for bad in ({"wallpaper": "../x"}, {"wallpaper": 3}, {"wallpaper": "A" * 20}, {"strip": 1}, {"own_line": 1}, {"mark_waits": 1}):
            with self.assertRaises(ValueError, msg=bad):
                w.set_pace({"wps": 8, **bad})


@need_flask
class FromEnv(unittest.TestCase):
    """CT_PROJECTOR_WALLPAPER and CT_PROJECTOR_STRIP."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.at = os.path.join(self.dir.name, "wall.png")
        with open(self.at, "wb") as f:
            f.write(PNG)

    def test_shown_here_and_on_another_computer(self):
        srv = load_server(CT_PROJECTOR_WALLPAPER=self.at, CT_PROJECTOR_STRIP=1, CT_LAN=1)
        c = srv.app.test_client()
        caps, pace = c.get("/caps").get_json(), srv.parts.channel.WALL.snapshot()["pace"]
        self.assertRegex(caps["projector_wallpaper"], r"^[0-9a-f]{12}$")
        self.assertEqual((caps["projector_strip"], pace["wallpaper"], pace["strip"]), (True, caps["projector_wallpaper"], True))
        r = c.get("/wallpaper?v=" + pace["wallpaper"])
        self.assertEqual((r.status_code, r.mimetype, r.data), (200, "image/png", PNG))
        r = c.get("/wallpaper", base_url="http://192.168.1.50:5000", environ_overrides={"REMOTE_ADDR": "192.168.1.77"})
        self.assertEqual((r.status_code, r.data), (200, PNG))
        for m in ("POST", "DELETE"):                               # and nobody sends another
            self.assertEqual(c.open("/wallpaper", method=m, data=JPEG).status_code, 405)

    def test_one_that_is_not_there_is_said(self):
        srv = load_server(CT_PROJECTOR_WALLPAPER=self.at + ".gone")
        c = srv.app.test_client()
        self.assertEqual(c.get("/caps").get_json()["projector_wallpaper"], "")
        self.assertEqual(c.get("/wallpaper").status_code, 404)
        said = [i for i in srv.parts.channel.HEALTH.value()["issues"] if i["key"] == "wallpaper"]
        self.assertEqual(len(said), 1)
        self.assertIn("there is no file " + self.at + ".gone", said[0]["hint"])

    def test_nothing_said(self):
        c = load_server(CT_PROJECTOR_WALLPAPER=" ", CT_PROJECTOR_STRIP="").app.test_client()
        caps = c.get("/caps").get_json()
        self.assertEqual((caps["projector_wallpaper"], caps["projector_strip"]), ("", False))
        self.assertEqual(c.get("/wallpaper").status_code, 404)


if __name__ == "__main__":
    unittest.main()
