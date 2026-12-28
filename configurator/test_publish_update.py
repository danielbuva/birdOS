#!/usr/bin/env python3
"""The step that puts an update behind the testers' link (publish-update.py)."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
import zipfile

HERE = Path(__file__).resolve().parent
try:
    import cryptography  # noqa: F401
except ImportError:
    print("SKIP: needs the cryptography package")
    sys.exit(77)

step = runpy.run_path(str(HERE / "publish-update.py"))
Refused, publish, unseal, update_key = (step[n] for n in ("Refused", "publish", "unseal", "update_key"))
LINK = bytes(32)


class Publish(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.place = self.work / "place"
        self.key, self.trust = self.work / "release.pem", self.work / "trust.pubs"
        subprocess.run(["openssl", "genrsa", "-out", self.key, "2048"], check=True, capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", self.key, "-pubout", "-out", self.trust], check=True)

    def build(self, number, release=None, loaders=("aaaaaaaa",)):
        """A made-up signed update file, and its two records."""
        release = release or f"v0.1.0-dev.{number}-i0000000"
        body = json.dumps(dict(release=release, build=number, loaders=list(loaders))).encode()
        signature = subprocess.check_output(["openssl", "dgst", "-sha256", "-sign", self.key], input=body)
        update = self.work / f"{number}-{len(list(self.work.iterdir()))}.birdupdate"
        with zipfile.ZipFile(update, "x") as out:
            out.writestr("build.json", body)
            out.writestr("build.sig", signature)
            out.writestr("runtime/SYSTEM", bytes(range(256)) * 20)
        return update, *self.records(update)

    def records(self, update, **change):
        sha = hashlib.sha256(update.read_bytes()).hexdigest()
        paths = []
        for kind in ("tests", "handheld"):
            path = self.work / f"{update.stem}.{kind}.json"
            path.write_text(json.dumps(dict(record=kind, sha256=sha, passed=True) | change))
            paths.append(path)
        return paths

    def go(self, made, line="Faster start", owner=False):
        update, tests, ran = made
        return publish(update, self.place, LINK, self.trust, "https://example.invalid/u", line, tests, ran,
                       owner, piece=1000)

    def refused(self, why, *args, **kwargs):
        before = {p.name: p.read_bytes() for p in self.place.iterdir()} if self.place.is_dir() else {}
        with self.assertRaisesRegex(Refused, why):
            self.go(*args, **kwargs)
        after = {p.name: p.read_bytes() for p in self.place.iterdir()} if self.place.is_dir() else {}
        self.assertEqual(after, before)

    def test_the_first_build_needs_the_owner_and_the_next_ones_go_by_themselves(self):
        first = self.build(39)
        self.refused("first build", first)
        self.go(first, owner=True)
        second = self.build(40)
        self.go(second, "Fixes sound after sleep")
        key = update_key(LINK)
        self.assertEqual(sorted(p.name for p in self.place.iterdir()), ["builds", "newest", "update-40"])
        builds = json.loads(unseal(key, "builds", (self.place / "builds").read_bytes()))
        self.assertEqual([(b["build"], b["line"]) for b in builds],
                         [(40, "Fixes sound after sleep"), (39, "Faster start")])
        # The pieces open in order, to the file that was tested.
        sealed, whole = (self.place / "update-40").read_bytes(), b""
        size = builds[0]["bytes"]
        pieces = -(-size // 1000)
        for n in range(pieces):
            length = min(1000, size - n * 1000) + 28
            whole += unseal(key, f"update 40 {n} {pieces}", sealed[n * 1028:n * 1028 + length])
        self.assertEqual(whole, second[0].read_bytes())
        for name in ("builds", "newest", "update-40"):
            self.assertNotIn(b"v0.1.0-dev", (self.place / name).read_bytes())
        with zipfile.ZipFile(__import__("io").BytesIO(unseal(key, "newest", (self.place / "newest").read_bytes()))) as z:
            self.assertEqual(z.read("where").decode(), f"https://example.invalid/u\n{size}\n")

    def test_both_records_must_name_exactly_this_file(self):
        update, tests, ran = self.build(39)
        other = self.build(39, loaders=("bbbbbbbb",))
        self.refused("tests record is for another file", (update, other[1], ran), owner=True)
        self.refused("handheld record is for another file", (update, tests, other[2]), owner=True)
        self.refused("not a tests record", (update, ran, ran), owner=True)
        self.refused("not a handheld record", (update, tests, self.work / "none"), owner=True)
        failed = self.records(update, passed=False)
        self.refused("does not say that tests passed", (update, *failed), owner=True)
        # A record from before the file was made again is no use.
        tests, ran = self.records(update)
        with zipfile.ZipFile(update, "a") as out:
            out.writestr("runtime/more", b"changed after testing")
        self.refused("another file", (update, tests, ran), owner=True)

    def test_what_still_needs_the_owner_or_never_goes(self):
        self.go(self.build(39), owner=True)
        self.refused("other bootloaders", self.build(40, loaders=("aaaaaaaa", "bbbbbbbb")))
        self.refused("not newer", self.build(39))
        self.refused("not a development build", self.build(41, "v0.1.0-alpha.1-i0000000"), owner=True)
        self.refused("one line", self.build(41), "two\nlines")
        self.go(self.build(40, loaders=("aaaaaaaa", "bbbbbbbb")), owner=True)
        # A key that did not sign the build, and another link's list.
        subprocess.run(["openssl", "genrsa", "-out", self.key, "2048"], check=True, capture_output=True)
        self.refused("signature verification failed", self.build(41, loaders=("aaaaaaaa", "bbbbbbbb")))
        with self.assertRaisesRegex(Refused, "another key"):
            step["listed"](self.place, update_key(b"x" * 32))


if __name__ == "__main__":
    unittest.main()
