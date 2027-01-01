"""A service in two languages on the church's website, all the way: Soniox's words through the transcript, the wall
and the website's output, over http to the website's own scripts under PHP, and its page in Chrome. Each reader has
one language, whole; and on a website whose files are from before (tests/website-3.1: 3.1's, as published) nobody has
two mixed. On 2026-12-31 a service had them so, and every test passed: none opened the page.

Skipped without PHP and Chrome; with ARON_NEED_WEBSITE=1 (CI, on Linux) that fails instead."""
import html
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.request

from aron.outputs import web as aron_web
from aron.outputs.wall import Wall
from support import ROOT
from test_room import Spoken

PHP = shutil.which("php")
CHROME = next((p for p in (os.environ.get("CHROME_PATH"), *map(shutil.which, ("google-chrome", "chromium", "chromium-browser")),
                           "/opt/pw-browsers/chromium") if p and os.path.isfile(p)), None)
TOKEN = "t" * 32
SAID = (("We are glad to see you all here tonight.", "en", "ro", "Ne bucurăm să vă vedem."),
        ("Mulțumim fraților pentru invitația voastră.", "ro", "en", "Thank you for the invitation."),
        ("You are welcome at this table.", "en", "ro", "Sunteți bineveniți la masă."),
        ("Domnul este păstorul meu.", "ro", "en", "The Lord is my shepherd."))
IN = {lang: [said if of == lang else text for said, of, _, text in SAID] for lang in ("en", "ro")}
TRANSLATED = [text for *_, text in SAID]


class Website:
    """A folder of the website's files, served by PHP's own server."""

    def __init__(self, files):
        self.dir = tempfile.TemporaryDirectory(prefix="aron-website-")
        root = os.path.join(self.dir.name, "captions")
        shutil.copytree(files, root)
        with open(os.path.join(root, "config.sample.php"), encoding="utf-8") as f:
            text = f.read().replace("CHANGE_ME_TO_A_LONG_RANDOM_STRING", TOKEN)
        with open(os.path.join(root, "config.php"), "w", encoding="utf-8") as f:
            f.write(text)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}/captions/"
        self.php = subprocess.Popen([PHP, "-d", "opcache.enable=0", "-S", f"127.0.0.1:{self.port}", "-t", self.dir.name],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={**os.environ, "PHP_CLI_SERVER_WORKERS": "4"})
        for _ in range(200):
            try:
                self.feed()
                return
            except OSError:
                time.sleep(.05)
        raise RuntimeError("PHP's server did not start")

    def upload(self, files):
        """Newer files over these, its config.php kept."""
        shutil.copytree(files, os.path.join(self.dir.name, "captions"), dirs_exist_ok=True)

    def feed(self):
        with urllib.request.urlopen(self.url + "feed.php?since=-1", timeout=5) as r:
            return json.load(r)

    def read(self, lang):
        """The captions on the page of a reader whose phone is in `lang`, as Chrome shows them."""
        with tempfile.TemporaryDirectory(prefix="aron-chrome-", ignore_cleanup_errors=True) as profile:
            page = subprocess.run([CHROME, "--headless", "--no-sandbox", "--disable-gpu", f"--user-data-dir={profile}", f"--accept-lang={lang}",
                                   "--virtual-time-budget=3000", "--dump-dom", self.url],
                                  capture_output=True, encoding="utf-8", timeout=60).stdout
        return [html.unescape(x) for x in re.findall(r'<div class="seg[^"]*"[^>]*>([^<]*)</div>', page)]

    def close(self):
        self.php.terminate()
        self.php.wait(10)
        self.dir.cleanup()


class TwoLanguages(Spoken):
    def website(self, files, **settings):
        if not (PHP and CHROME):
            (self.fail if os.environ.get("ARON_NEED_WEBSITE") == "1" else self.skipTest)("needs PHP and Chrome")
        site = Website(os.path.join(ROOT, *files))
        self.addCleanup(site.close)
        for k, v in (("CT_PUBLISH_URL", site.url + "publish.php"), ("CT_PUBLISH_TOKEN", TOKEN)):
            old = getattr(aron_web, k)
            setattr(aron_web, k, v)
            self.addCleanup(setattr, aron_web, k, old)
        self.asks = aron_web.WebAsks(aron_web._relay_ask, lambda: None, None, log=lambda *a, **k: None)
        self.asks.once()
        web = aron_web.WebText(lambda p: aron_web._relay_post(aron_web.CT_PUBLISH_URL, p, "publish", 8), apart=lambda: self.asks.apart)
        self.t._wall = Wall(self.e, outputs=(web,))
        self.listen("en,ro", **settings)
        self.service(web)
        return site

    def service(self, web, at=0):
        for i, (said, of, into, text) in enumerate(SAID):
            self.sentence(said, of, at + i * 4000, into, text)
        for _ in range(100):
            if not web.out.state()["waiting"]:
                break
            time.sleep(.05)
        time.sleep(.3)
        self.web = web

    def test_each_reader_has_the_whole_service_in_one_language(self):
        site = self.website(("web", "captions"), webText=["en", "ro"])
        self.assertEqual({lang: site.read(lang) for lang in IN}, IN)

    def test_a_website_from_before_has_each_line_once(self):
        site = self.website(("tests", "website-3.1"), webText=["en", "ro"])
        self.assertEqual((self.asks.apart, site.read("en")), (False, TRANSLATED))

    def test_the_new_files_over_them_in_the_middle_of_a_service(self):
        site = self.website(("tests", "website-3.1"), webText=["en", "ro"])
        site.upload(os.path.join(ROOT, "web", "captions"))
        self.asks.once()
        self.assertTrue(self.asks.apart)
        self.service(self.web, at=60000)
        self.assertEqual({lang: site.read(lang)[-len(SAID):] for lang in IN}, IN)

    def test_and_with_one_language_on_it_that_one_whole(self):
        for files in (("web", "captions"), ("tests", "website-3.1")):
            with self.subTest(files):
                self.setUp()
                self.assertEqual(self.website(files, webText=["en"]).read("en"), IN["en"])        # as told on the night: Romanian's Text off


for _name in [n for n in dir(Spoken) if n.startswith("test_")]:
    setattr(TwoLanguages, _name, None)                   # test_room.py's own
del Spoken


if __name__ == "__main__":
    unittest.main()
