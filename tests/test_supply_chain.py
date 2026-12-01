"""The supply chain (V3-DESIGN.md §13, R15): CI fails on an unpinned or altered file.

- Every action a workflow uses is pinned to a commit.
- CI installs only requirements.lock: every package exact and hashed, and pip checks each hash as it
  installs (--require-hashes). The lock holds what requirements*.txt ask for.
- Each vendored file (app/vad, app/models) is the one vendored.sha256 names, byte for byte.
- The exe is signed: build-windows.yml checks the signature, and release.yml requires it."""
import glob
import hashlib
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml")))
VENDORED = ("app/vad", "app/models")

try:
    from packaging.requirements import Requirement
except ImportError:                                            # pragma: no cover -- pip has its own
    from pip._vendor.packaging.requirements import Requirement


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def canon(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def asked(path):
    """What a requirements file asks for, and what the files it names ask for."""
    out = []
    for line in read(path).splitlines():
        line = line.split("#")[0].strip()
        if line.startswith("-r"):
            out += asked(line[2:].strip())
        elif line:
            out.append(Requirement(line))
    return out


def locked():
    """{name: (version, [hashes])} of requirements.lock."""
    out = {}
    for entry in read("requirements.lock").replace("\\\n", " ").splitlines():
        entry = entry.split("#")[0].strip()
        if entry:
            m = re.fullmatch(r"([A-Za-z0-9._-]+)==([^\s;]+)\s*(?:;[^-]*)?((?:\s*--hash=sha256:[0-9a-f]{64})+)", entry)
            assert m, f"not exact and hashed: {entry[:80]}"
            out[canon(m.group(1))] = (m.group(2), m.group(3).split())
    return out


class Actions(unittest.TestCase):
    def test_every_action_is_pinned_to_a_commit(self):
        loose = []
        for path in WORKFLOWS:
            for n, line in enumerate(read(path).splitlines(), 1):
                m = re.match(r"\s*(?:-\s*)?uses:\s*(\S+)", line)
                if m and not m.group(1).startswith("./") and not re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", m.group(1)):
                    loose.append(f"{os.path.basename(path)}:{n}: {m.group(1)}")
        self.assertEqual(loose, [])


class Packages(unittest.TestCase):
    def test_ci_installs_the_lock_and_nothing_else(self):
        installs = [(os.path.basename(p), line.strip()) for p in WORKFLOWS for line in read(p).splitlines()
                    if re.search(r"\b(pip|npm|pnpm|yarn)\s+(install|add|ci)\b", line.split("#")[0])]
        self.assertTrue(installs)
        for where, line in installs:
            self.assertEqual(line, "run: pip install --require-hashes -r requirements.lock", where)

    def test_every_package_is_exact_and_hashed(self):
        self.assertGreater(len(locked()), 20)

    def test_the_lock_holds_what_the_requirements_ask(self):
        lock = locked()
        for path in ("requirements.txt", "requirements-dev.txt", "requirements-build.txt"):
            for req in asked(path):
                self.assertIn(canon(req.name), lock, f"{path}: {req} is not in requirements.lock")
                self.assertIn(lock[canon(req.name)][0], req.specifier, f"{path}: {req} is locked elsewhere")


class Vendored(unittest.TestCase):
    def test_each_vendored_file_is_as_published(self):
        sums = dict(reversed(line.split(None, 1)) for line in read("vendored.sha256").splitlines() if line.strip())
        here = sorted(os.path.relpath(os.path.join(d, f), ROOT).replace(os.sep, "/")
                      for top in VENDORED for d, _, files in os.walk(os.path.join(ROOT, top)) for f in files if f != "NOTICE")
        self.assertEqual(sorted(sums), here, "vendored.sha256 lists each vendored file")
        for path, want in sums.items():
            with open(os.path.join(ROOT, path), "rb") as f:
                self.assertEqual(hashlib.sha256(f.read()).hexdigest(), want, path)


class Signed(unittest.TestCase):
    def test_a_release_build_must_be_signed(self):
        self.assertIn("Get-AuthenticodeSignature", read(".github/workflows/build-windows.yml"))
        self.assertRegex(read(".github/workflows/release.yml"), r"require_signed:\s*true")


if __name__ == "__main__":
    unittest.main()
