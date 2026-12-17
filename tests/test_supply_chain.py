"""The supply chain (V3-DESIGN.md §13, R15): CI fails on an unpinned or altered file.

- Every action a workflow uses is pinned to a commit.
- CI installs only requirements.lock: every package exact and hashed, and pip checks each hash as it
  installs (--require-hashes). The lock holds what requirements*.txt ask for.
- Each vendored file (app/vad, app/models) is the one vendored.sha256 names, byte for byte.
- The exe is signed: build-windows.yml checks the signature, and release.yml requires it.
- An official release is built from master only (release.yml's check)."""
import glob
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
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



def release_check_script():
    """The bash of release.yml's "Version, changelog and tag" step, as the runner gets it."""
    text = read(".github/workflows/release.yml")
    m = re.search(r"- name: Version, changelog and tag\n.*?run: \|\n(.*?)\n\n", text, re.S)
    lines = m.group(1).split("\n")
    pad = len(lines[0]) - len(lines[0].lstrip())
    return "\n".join(x[pad:] for x in lines)


@unittest.skipUnless(os.name != "nt" and shutil.which("bash") and shutil.which("git"), "needs a POSIX bash and git")
class ReleaseFromMaster(unittest.TestCase):
    """An official release is built from the default branch only (v3.2.0 was built from a branch
    while master stayed at 3.1.1); a pre-release or a dry run may run from a branch."""

    def run_check(self, version, ref, dry_run="false", skip_mirror="false"):
        with tempfile.TemporaryDirectory() as d:
            for name, body in (("version.txt", version + "\n"), ("CHANGELOG.md", f"## [v{version}]\n")):
                with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                    f.write(body)
            subprocess.run(["git", "init", "-q", d], check=True)
            stub = os.path.join(d, "bin")
            os.mkdir(stub)
            with open(os.path.join(stub, "gh"), "w", encoding="utf-8") as f:
                f.write("#!/bin/sh\nexit 1\n")              # no such release yet
            os.chmod(os.path.join(stub, "gh"), 0o755)
            env = {**os.environ, "PATH": stub + os.pathsep + os.environ.get("PATH", ""), "V": version,
                   "SKIP_MIRROR": skip_mirror, "DRY_RUN": dry_run, "MAIN": "master", "GITHUB_REF": ref,
                   "GH_TOKEN": "x", "GITHUB_OUTPUT": os.path.join(d, "out")}
            r = subprocess.run(["bash", "-c", release_check_script()], cwd=d, env=env,
                               capture_output=True, text=True)
            return r.returncode, r.stdout + r.stderr

    def test_an_official_release_runs_on_master(self):
        self.assertEqual(self.run_check("3.2.1", "refs/heads/master")[0], 0)

    def test_an_official_release_from_a_branch_is_refused(self):
        code, out = self.run_check("3.2.1", "refs/heads/claude/multi-language")
        self.assertNotEqual(code, 0)
        self.assertIn("an official release runs on master", out)

    def test_a_pre_release_or_a_dry_run_may_run_from_a_branch(self):
        self.assertEqual(self.run_check("3.3.0-alpha.1", "refs/heads/x", skip_mirror="true")[0], 0)
        self.assertEqual(self.run_check("3.3.0-alpha.1", "refs/heads/x")[0], 0)     # public as a pre-release
        self.assertEqual(self.run_check("3.2.1", "refs/heads/x", dry_run="true")[0], 0)


class WindowsZip(unittest.TestCase):
    """Each release carries church-translate-vX.Y.Z-windows.zip: the signed exe, .env.example,
    QUICKSTART.pdf and CHANGELOG.md, on the private and the public Release alike, in SHA256SUMS,
    and checked byte for byte between the two."""

    def test_the_zip_is_made_listed_attached_and_checked(self):
        text = read(".github/workflows/release.yml")
        self.assertRegex(text, r'cp "\$RUNNER_TEMP/church-translate\.exe" \.env\.example QUICKSTART\.pdf CHANGELOG\.md')
        self.assertRegex(text, r"sha256sum [^\n]*-windows\.zip[^\n]*> SHA256SUMS")
        self.assertEqual(text.count('"$RUNNER_TEMP/church-translate-$TAG-windows.zip"'), 2)   # private, public
        self.assertIn('"church-translate-$TAG-windows.zip" SHA256SUMS; do', text)            # digest check


if __name__ == "__main__":
    unittest.main()
