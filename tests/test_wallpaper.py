"""The projector's wallpaper (aron/wallpaper.py): the picture, its endpoint, its setting."""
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
HERE, THERE = "127.0.0.1", "192.168.1.77"


class Picture(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def test_pictures_only(self):
        self.assertEqual([wallpaper.kind(x) for x in (PNG, JPEG, WEBP, GIF)],
                         ["image/png", "image/jpeg", "image/webp", "image/gif"])
        for raw in (SVG, b"", b"RIFF\0\0\0\0WAVEfmt ", b"<html>"):
            self.assertIsNone(wallpaper.kind(raw))
            with self.assertRaises(ValueError):
                wallpaper.save(self.dir.name, raw)
        with self.assertRaises(ValueError):
            wallpaper.save(self.dir.name, PNG + b"\0" * wallpaper.MAX_BYTES)

    def test_kept_replaced_removed(self):
        self.assertIsNone(wallpaper.load(self.dir.name))
        a = wallpaper.save(self.dir.name, PNG)
        b = wallpaper.save(self.dir.name, JPEG)
        self.assertRegex(a, r"^[0-9a-f]{12}$")
        self.assertNotEqual(a, b)                                  # a new picture is a new id
        self.assertEqual(wallpaper.save(self.dir.name, JPEG), b)
        self.assertEqual(wallpaper.load(self.dir.name), (JPEG, "image/jpeg"))
        self.assertEqual(os.listdir(self.dir.name), [wallpaper.NAME])   # no .part left behind
        wallpaper.remove(self.dir.name)
        wallpaper.remove(self.dir.name)                            # twice is fine
        self.assertIsNone(wallpaper.load(self.dir.name))


class Setting(unittest.TestCase):
    def test_the_setting_is_an_id(self):
        self.assertEqual(settings.check({"wallpaper": "0a1b2c3d4e5f"}), {"wallpaper": "0a1b2c3d4e5f"})
        self.assertEqual(settings.check({"wallpaper": ""}), {"wallpaper": ""})
        for bad in ("../x", "ABC", "a" * 17, 5, None):
            with self.assertRaises(ValueError, msg=bad):
                settings.check({"wallpaper": bad})

    def test_it_goes_to_the_wall_with_the_pace(self):
        s = service()
        v = s.resolve({})
        self.assertEqual(s.wall(v, 1)["wallpaper"], "")
        self.assertEqual(s.wall({**v, "wallpaper": "abc"}, 1)["wallpaper"], "abc")
        clock = FakeClock()
        w = wall.Wall(eng.Engine(clock, lambda snap: hub.Hub(clock, snap), log=lambda *a, **k: None), 60)
        w.set_pace({"wps": 8})
        self.assertNotIn("wallpaper", w.pace)                      # an older page says nothing of it
        w.set_pace({"wps": 8, "wallpaper": "abc"})
        self.assertEqual(w.pace["wallpaper"], "abc")
        self.assertEqual(w.snapshot()["pace"]["wallpaper"], "abc")  # a projector that opens later
        for bad in ("../x", 3, "A" * 20):
            with self.assertRaises(ValueError):
                w.set_pace({"wps": 8, "wallpaper": bad})

    def test_the_dark_strip_is_opt_in(self):
        s = service()
        v = s.resolve({})
        self.assertIs(s.wall(v, 1)["strip"], False)                # other software may draw one
        self.assertIs(s.wall({**v, **settings.check({"wallStrip": True})}, 1)["strip"], True)
        with self.assertRaises(ValueError):
            settings.check({"wallStrip": "yes"})
        clock = FakeClock()
        w = wall.Wall(eng.Engine(clock, lambda snap: hub.Hub(clock, snap), log=lambda *a, **k: None), 60)
        w.set_pace({"wps": 8})
        self.assertNotIn("strip", w.pace)
        w.set_pace({"wps": 8, "strip": True})
        self.assertIs(w.pace["strip"], True)
        with self.assertRaises(ValueError):
            w.set_pace({"wps": 8, "strip": 1})


@need_flask
class Endpoint(unittest.TestCase):
    def setUp(self):
        self.srv = load_server(CT_LAN=1)
        self.c = self.srv.app.test_client()
        self.addCleanup(lambda: wallpaper.remove(self.srv.RECORDING.save_dir()))

    def far(self, method, **kw):
        return self.c.open("/wallpaper", method=method, base_url="http://192.168.1.50:5000",
                           environ_overrides={"REMOTE_ADDR": THERE}, **kw)

    def test_set_shown_removed(self):
        self.assertEqual(self.c.get("/wallpaper").status_code, 404)
        r = self.c.post("/wallpaper", data=PNG, headers={"Content-Type": "image/png"})
        pic = r.get_json()["wallpaper"]
        self.assertRegex(pic, r"^[0-9a-f]{12}$")
        r = self.c.get("/wallpaper?v=" + pic)
        self.assertEqual((r.status_code, r.mimetype, r.data), (200, "image/png", PNG))
        r = self.far("GET")                                       # a projector on another computer
        self.assertEqual((r.status_code, r.data), (200, PNG))
        for m in ("POST", "DELETE"):                              # …which may not change it
            self.assertEqual(self.far(m, data=JPEG).status_code, 403)
        self.assertEqual(self.c.delete("/wallpaper").get_json(), {"wallpaper": ""})
        self.assertEqual(self.c.get("/wallpaper").status_code, 404)

    def test_refused(self):
        r = self.c.post("/wallpaper", data=SVG, headers={"Content-Type": "image/svg+xml"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("PNG", r.get_json()["error"])
        self.assertEqual(self.c.get("/wallpaper").status_code, 404)


if __name__ == "__main__":
    unittest.main()
