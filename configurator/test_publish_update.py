#!/usr/bin/env python3
"""The step that puts an update behind the testers' link (publish-update.py)."""
import hashlib
import http.server
import io
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile

HERE = Path(__file__).resolve().parent
try:
    import cryptography  # noqa: F401
except ImportError:
    print("SKIP: needs the cryptography package")
    sys.exit(77)
if not shutil.which("openssl"):
    print("SKIP: needs openssl")
    sys.exit(77)

step = runpy.run_path(str(HERE / "publish-update.py"))
Refused, publish, unseal, update_key = (step[n] for n in ("Refused", "publish", "unseal", "update_key"))
LINK, COMMIT = bytes(32), "a" * 40
KEY = update_key(LINK)


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Publish(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.place = self.work / "place"
        self.key, self.trust = self.work / "release.pem", self.work / "trust.pubs"
        subprocess.run(["openssl", "genrsa", "-out", self.key, "2048"], check=True, capture_output=True)
        subprocess.run(["openssl", "pkey", "-in", self.key, "-pubout", "-out", self.trust], check=True)
        self.looks = self.work / "looks"
        (self.looks / "apps").mkdir(parents=True)

    def build(self, number, release=None, loaders=("aaaaaaaa",), look=True):
        """A made-up signed update file with one theme beside it, its source bundle and records."""
        release = release or f"v0.1.0-dev.{number}-i0000000"
        folder = self.work / f"{number}-{len(list(self.work.iterdir()))}"
        folder.mkdir()
        theme = f"apps/linnet-{number}.birdapp"
        listed = b""
        if look:
            body = f"linnet {number}".encode()
            (self.looks / theme).write_bytes(body)
            listed = f"{theme}\t{len(body)}\t{sha(body)}\n".encode()
        desc = dict(release=release, build=number, loaders=list(loaders),
                    boot={"update/along.tsv": [len(listed), sha(listed)]})
        body = json.dumps(desc).encode()
        signature = subprocess.check_output(["openssl", "dgst", "-sha256", "-sign", self.key], input=body)
        update = folder / "new.birdupdate"
        with zipfile.ZipFile(update, "x") as out:
            out.writestr("build.json", body)
            out.writestr("build.sig", signature)
            out.writestr("boot/update/along.tsv", listed)
            out.writestr("runtime/SYSTEM", bytes(range(256)) * 20)
        # One source file is the same in every build, one is the build's own.
        sources = folder / "source"
        rows = ["file\tsha256\tbytes\tlicense\torigin"]
        for name, data, origin in (("locked/linux.tar", b"linux" * 900, "kernel.org"),
                                   (f"birdos/{number}.tar.gz", f"ours {number}".encode(), f"github at {COMMIT}")):
            (sources / name).parent.mkdir(parents=True, exist_ok=True)
            (sources / name).write_bytes(data)
            rows.append(f"{name}\t{sha(data)}\t{len(data)}\tGPL\t{origin}")
        (sources / "MANIFEST.tsv").write_text("\n".join(rows) + "\n")
        return dict(number=number, update=update, sources=sources, **self.records(update))

    def records(self, update, tests=None, handheld=None):
        digest = sha(update.read_bytes())
        number = json.loads(zipfile.ZipFile(update).read("build.json"))["build"]
        paths = {}
        for kind, body, change in (
                ("tests", dict(commit=COMMIT, what_changed="Faster start", release_sh=True,
                               github_run="https://github.com/x/y/actions/runs/1", starts_and_first_press=True,
                               update_from_testers_build=True,
                               changed=dict(updater_filesystem_or_start=False, kernel_fast_start_or_late_code=False)),
                 tests),
                ("handheld", dict(unit="B", from_build=number - 1, five_starts=True, power_off=True, game_save=True,
                                  sound=True, wifi=True, lid=True, changed=dict(kernel_or_card_speed=False)),
                 handheld)):
            path = update.parent / f"{kind}.json"
            body = dict(record=kind, sha256=digest) | body | (change or {})
            path.write_text(json.dumps({k: v for k, v in body.items() if v is not None}))
            paths[kind] = path
        return paths

    def go(self, made, owner=False):
        return publish(made["update"], self.place, LINK, self.trust, made["tests"], made["handheld"],
                       made["sources"], self.looks, owner=owner, url="https://example.invalid/r", piece=1000)

    def state(self):
        return {p.name: p.read_bytes() for p in self.place.iterdir()} if self.place.is_dir() else {}

    def refused(self, why, made, **kwargs):
        before = self.state()
        with self.assertRaisesRegex(Refused, why):
            self.go(made, **kwargs)
        self.assertEqual(self.state(), before)

    def whole(self, name, what, size):
        sealed = (self.place / name).read_bytes()
        count = -(-size // 1000)
        out = b"".join(unseal(KEY, f"{what} {n} {count}", sealed[n * 1028:(n + 1) * 1028]) for n in range(count))
        self.assertEqual(len(out), size)
        return out

    def test_the_first_build_needs_the_owner_and_the_next_ones_go_by_themselves(self):
        first = self.build(39)
        self.refused("first build", first)
        sent = [p.name for p in self.go(first, owner=True)]
        self.assertEqual(sent[-3:], ["newest", "sources", "builds"])
        self.assertEqual(sum(n.startswith("source-") for n in sent), 2)
        second = self.build(40)
        sent = [p.name for p in self.go(second)]
        # Only the source that changed goes up again.
        self.assertEqual(sum(n.startswith("source-") for n in sent), 1)
        self.assertIn("update-40", sent)
        self.assertFalse((self.place / "update-39").exists())
        builds = json.loads(unseal(KEY, "builds", (self.place / "builds").read_bytes()))
        self.assertEqual([(b["build"], b["line"]) for b in builds], [(40, "Faster start"), (39, "Faster start")])
        self.assertEqual(self.whole("update-40", "update 40", builds[0]["bytes"]), second["update"].read_bytes())
        self.assertEqual(unseal(KEY, "linnet-40.birdapp", (self.place / "along-linnet.birdapp").read_bytes()),
                         b"linnet 40")
        self.assertIn(b"birdos/40.tar.gz", unseal(KEY, "manifest-40", (self.place / "manifest-40").read_bytes()))
        for name, data in self.state().items():
            self.assertNotIn(b"v0.1.0-dev", data, name)
        newest = unseal(KEY, "newest", (self.place / "newest").read_bytes())
        with zipfile.ZipFile(io.BytesIO(newest)) as z:
            self.assertEqual(z.read("where").decode(),
                             f"https://example.invalid/r/update-40\n{builds[0]['bytes']}\n")
            self.assertEqual(z.read("news"), b"Faster start")

    def test_both_records_must_name_exactly_this_file_and_be_full(self):
        made = self.build(39)
        other = self.build(39, loaders=("bbbbbbbb",))
        self.refused("tests record is for another file", made | dict(tests=other["tests"]), owner=True)
        self.refused("handheld record is for another file", made | dict(handheld=other["handheld"]), owner=True)
        self.refused("not a tests record", made | dict(tests=made["handheld"]), owner=True)
        self.refused("not a handheld record", made | dict(handheld=self.work / "none"), owner=True)
        for why, change in (("release_sh", dict(tests=dict(release_sh=False))),
                            ("github_run", dict(tests=dict(github_run=None))),
                            ("changed.updater", dict(tests=dict(changed={}))),
                            ("power_cut_cases", dict(tests=dict(changed=dict(
                                updater_filesystem_or_start=True, kernel_fast_start_or_late_code=False)))),
                            ("failure_cases", dict(tests=dict(changed=dict(
                                updater_filesystem_or_start=False, kernel_fast_start_or_late_code=True)))),
                            ("lid", dict(handheld=dict(lid=None))),
                            ("restarts_50", dict(handheld=dict(changed=dict(kernel_or_card_speed=True)))),
                            ("names the unit", dict(handheld=dict(unit=""))),
                            ("what_changed", dict(tests=dict(what_changed="x" * 61))),
                            ("sources are not of commit", dict(tests=dict(commit="b" * 40)))):
            with self.subTest(why):
                self.refused(why, made | self.records(made["update"], **change), owner=True)
        # A record from before the file was made again is no use.
        with zipfile.ZipFile(made["update"], "a") as out:
            out.writestr("runtime/more", b"changed after testing")
        self.refused("another file", made, owner=True)

    def test_no_update_goes_without_its_sources_and_themes(self):
        made = self.build(39)
        (made["sources"] / "locked/linux.tar").write_bytes(b"something else")
        self.refused("not what its manifest says", made, owner=True)
        (made["sources"] / "locked/linux.tar").unlink()
        self.refused("not what its manifest says", made, owner=True)
        made = self.build(39)
        (made["sources"] / "MISSING.txt").write_text("linux\n")
        self.refused("incomplete", made, owner=True)
        self.refused("not a source bundle", made | dict(sources=self.work / "none"), owner=True)
        made = self.build(39)
        (self.looks / "apps/linnet-39.birdapp").write_bytes(b"another")
        self.refused("--looks has no apps/linnet-39", made, owner=True)

    def test_what_still_needs_the_owner_or_never_goes(self):
        self.go(self.build(39), owner=True)
        both = ("aaaaaaaa", "bbbbbbbb")
        self.refused("other bootloaders", self.build(40, loaders=both))
        self.refused("not newer", self.build(39))
        self.refused("not a development build", self.build(41, "v0.1.0-alpha.1-i0000000"), owner=True)
        made = self.build(40)
        self.refused("over build 39", made | self.records(made["update"], handheld=dict(from_build=38)))
        self.go(self.build(40, loaders=both), owner=True)
        # A key that did not sign the build, and another link's list.
        subprocess.run(["openssl", "genrsa", "-out", self.key, "2048"], check=True, capture_output=True)
        self.refused("signature verification failed", self.build(41, loaders=both))
        with self.assertRaisesRegex(Refused, "another key"):
            step["opened"](self.place, update_key(b"x" * 32), "builds")


class Real(unittest.TestCase):
    """check-channel.py against a pretend release: a redirect, then a server that can go on in the middle."""

    @unittest.skipUnless(shutil.which("curl"), "needs curl")
    def test_what_the_real_address_is_asked(self):
        data = bytes(range(256)) * 100

        class Page(http.server.BaseHTTPRequestHandler):
            log_message = lambda *args: None
            ranges = True

            def do_GET(self):
                if self.path == "/release/probe":
                    self.send_response(302)
                    self.send_header("Location", "/files/probe")
                    return self.end_headers()
                if self.path != "/files/probe":
                    return self.send_error(404)
                first = int(self.headers["Range"][6:-1]) if self.headers["Range"] and self.ranges else 0
                self.send_response(206 if first else 200)
                if first:
                    self.send_header("Content-Range", f"bytes {first}-{len(data) - 1}/{len(data)}")
                self.send_header("Content-Length", str(len(data) - first))
                self.end_headers()
                self.wfile.write(data[first:])

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        check = runpy.run_path(str(HERE / "check-channel.py"))["transfers"]
        base = f"http://127.0.0.1:{server.server_port}/release"
        self.assertEqual([passed for _, passed in check(base, data, "=http")[0]], [True, True, True, True])
        Page.ranges = False
        self.assertEqual([passed for _, passed in check(base, data, "=http")[0]], [True, False, True, True])


if __name__ == "__main__":
    unittest.main()
