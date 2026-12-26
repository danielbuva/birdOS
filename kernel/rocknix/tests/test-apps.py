#!/usr/bin/env python3
"""App packages: the format, the checks and upstream pins (tools/apps/app.py)."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("app", ROOT/"tools/apps/app.py")
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)

TEXT = """birdapp\t1
id\tclock
number\t2
version\t1.1
name\tClock
about\tClock, stopwatch and timer
license\tGPL-2.0-or-later
source\thttps://example.org/clock
start\tscreen\tbin/clock
row\ttools\tCLOCK
row\ttools\tTIMER\ttimer
needs\tsound
folder\tCREATE/Clock
on\tstart\talarm-set\tbin/clock
"""


def make(folder, text=TEXT):
    (folder/"bin").mkdir(parents=True)
    (folder/"LICENSES").mkdir()
    (folder/"LICENSES/clock").write_text("GPL\n")
    (folder/"app.tsv").write_text(text)
    (folder/"bin/clock").write_text("#!/bin/bash\necho hello\n")
    (folder/"bin/clock").chmod(0o755)
    return folder


class Format(unittest.TestCase):
    def test_reads(self):
        app = A.parse(TEXT)
        self.assertEqual([A.address(app, r[2:]) for r in app["row"]], ["clock", "clock/timer"])
        for event in ("online", "wifi", "waiting", "job"):
            A.parse(TEXT.replace("on\tstart", "on\t" + event))
        A.parse(TEXT + "folder\tPHOTOS\n")
        A.parse(TEXT + "opens\tCREATE/Clock\n")

    def test_refuses(self):
        for old, new in (("birdapp\t1", "birdapp\t2"), ("id\tclock", "id\tstore"), ("id\tclock", "id\t../x"),
                         ("number\t2", "number\t0"), ("bin/clock\nrow", "../clock\nrow"), ("screen", "kms"),
                         ("tools\tCLOCK", "quit\tCLOCK"), ("tools\tCLOCK", "tools\tClock"),
                         ("\ttimer\n", "\n"), ("needs\tsound", "needs\tapp\tx"), ("needs\tsound", "wants\tsound"),
                         ("CREATE/Clock", "CREATE/../../Bird"), ("CREATE/Clock", "Bird/state"),
                         ("needs\tsound", "needs\tsound\nneeds\tsound"), ("alarm-set", "a/b"),
                         ("on\tstart", "on\tboot"), ("needs\tsound", "opens\tLISTEN/Radio"),
                         ("on\tstart", "on\twaiting\ta\tbin/clock\non\twaiting"),
                         ("start\tscreen\tbin/clock\n", ""), ("version\t1.1", "version\t1.1\nversion\t1.2"),
                         ("needs\tsound", "job\tradio"), ("needs\tsound", "sha256\t" + "0"*64)):
            with self.subTest(new=new), self.assertRaises(A.Bad):
                self.assertIn(old, TEXT)
                A.parse(TEXT.replace(old, new, 1))

    def test_looks_at_programs(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = make(Path(tmp)/"a")
            A.load(folder)
            (folder/"bin/clock").write_text("#!/usr/bin/perl\n")
            self.assertRaisesRegex(A.Bad, "does not promise", A.load, folder)
            (folder/"bin/clock").chmod(0o644)
            self.assertRaisesRegex(A.Bad, "can't be run", A.load, folder)
            (folder/"x").symlink_to("/etc/passwd")
            self.assertRaisesRegex(A.Bad, "link to nowhere", A.load, folder)

    def test_libraries(self):
        cc = shutil.which("aarch64-linux-gnu-gcc")
        if not cc:
            print("skip - no aarch64-linux-gnu-gcc")
            return
        with tempfile.TemporaryDirectory() as tmp:
            folder = make(Path(tmp)/"a")
            (folder/"lib").mkdir()
            run = lambda *a: subprocess.run([cc, "-x", "c", "-", *a], input=b"int f(void){return 1;}", check=True)
            run("-shared", "-nostdlib", "-Wl,-soname,libodd.so.1", "-o", folder/"lib/libodd.so.1")
            subprocess.run([cc, "-x", "c", "-", "-x", "none", folder/"lib/libodd.so.1", "-o", folder/"bin/clock"],
                           input=b"int f(void); int main(void){return f();}", check=True)
            self.assertIn("libodd.so.1", A.libraries(folder/"bin/clock")[0])
            A.load(folder)
            (folder/"lib/libodd.so.1").unlink()
            self.assertRaisesRegex(A.Bad, "needs libodd.so.1", A.load, folder)

    def test_vulkan(self):
        """What every port gets comes from one app and is a fixed list."""
        self.assertRaisesRegex(A.Bad, "only the Vulkan add-on", A.parse, TEXT + "use\tvulkan\n")
        with tempfile.TemporaryDirectory() as tmp:
            folder = make(Path(tmp)/"a", TEXT.replace("id\tclock", "id\tvulkan") + "use\tvulkan\n")
            self.assertRaisesRegex(A.Bad, "goes to every port", A.load, folder)
            (folder/"lib").mkdir()
            for name in A.VULKAN:
                (folder/"lib"/name).touch()
            A.load(folder)
            (folder/"lib/libz.so.1").touch()
            self.assertRaisesRegex(A.Bad, "goes to every port", A.load, folder)


@unittest.skipUnless(shutil.which("mksquashfs") and shutil.which("openssl"), "needs mksquashfs and openssl")
class File(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.at = Path(self.tmp.name)
        for name in ("key", "other"):
            subprocess.run(["openssl", "genrsa", "-out", self.at/name, "2048"], check=True, stderr=subprocess.DEVNULL)
            subprocess.run(["openssl", "rsa", "-in", self.at/name, "-pubout", "-out", self.at/(name+".pub")],
                           check=True, stderr=subprocess.DEVNULL)
        self.folder = make(self.at/"clock")
        self.file = self.at/"clock-2.birdapp"
        A.pack(self.folder, self.at/"key", self.file)

    def test_whole(self):
        app = A.read(self.file, self.at/"key.pub")
        self.assertEqual(app["number"], "2")
        self.assertEqual(int(app["size"]) % 4096, 0)
        self.assertRaisesRegex(A.Bad, "another key", A.read, self.file, self.at/"other.pub")
        again = self.at/"again.birdapp"
        os.utime(self.folder/"bin/clock", (5, 5))
        A.pack(self.folder, self.at/"key", again)
        self.assertEqual(again.read_bytes(), self.file.read_bytes(), "the same folder gives the same bytes")

    def test_every_change_is_seen(self):
        data = self.file.read_bytes()
        for at in (0, 5000 % len(data), len(data) - 31, len(data) - 300, len(data) - 32 - 256 - 5, len(data) - 1):
            broken = self.at/"broken.birdapp"
            broken.write_bytes(data[:at] + bytes([data[at] ^ 1]) + data[at+1:])
            with self.subTest(at=at), self.assertRaises(ValueError):
                A.read(broken, self.at/"key.pub")
        (self.at/"broken.birdapp").write_bytes(data[:-1])
        self.assertRaises(A.Bad, A.read, self.at/"broken.birdapp")

    def test_catalogue(self):
        A.catalogue(self.at, "https://example.org/apps/", self.at/"apps.tsv")
        lines = (self.at/"apps.tsv").read_text().splitlines()
        self.assertEqual((lines[0], lines[-1]), ("bird-catalogue\t1", "end\t2"))
        self.assertTrue(lines[1].endswith("https://example.org/apps/clock-2.birdapp"))


@unittest.skipUnless(shutil.which("mksquashfs") and shutil.which("git"), "needs mksquashfs and git")
class Upstream(unittest.TestCase):
    def test_build_and_try(self):
        with tempfile.TemporaryDirectory() as tmp:
            at = Path(tmp)
            origin = at/"origin"
            origin.mkdir()
            env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.org",
                       GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.org")
            def git(*a):
                return subprocess.run(["git", *a], cwd=origin, env=env, check=True, stdout=subprocess.PIPE).stdout.decode().strip()
            git("init", "-q")
            git("config", "uploadpack.allowAnySHA1InWant", "true")
            (origin/"clock.sh").write_text("#!/bin/bash\necho one\necho two\necho three\n")
            git("add", ".")
            git("commit", "-qm", "1")
            git("tag", "v1")
            first = git("rev-parse", "HEAD")
            (origin/"other").write_text("x\n")
            git("add", ".")
            git("commit", "-qm", "2")
            git("tag", "v2")
            (origin/"clock.sh").write_text("#!/bin/bash\necho new\n")
            git("commit", "-qam", "3")
            git("tag", "v3")
            apps, A.APPS = A.APPS, at/"apps"
            self.addCleanup(setattr, A, "APPS", apps)
            recipe = at/"apps/clock"
            recipe.mkdir(parents=True)
            (recipe/"app.tsv").write_text(TEXT)
            (recipe/"build.sh").write_text('set -e\nmkdir -p "$1/bin" "$1/LICENSES"\necho GPL >"$1/LICENSES/clock"\n'
                                           'install -m755 clock/clock.sh "$1/bin/clock"\n')
            (recipe/"0001-bird.patch").write_text("--- a/clock.sh\n+++ b/clock.sh\n@@ -1,4 +1,4 @@\n #!/bin/bash\n"
                                                  " echo one\n-echo two\n+echo bird\n echo three\n")
            url = "https://example.org/clock.git"
            (recipe/"upstream.tsv").write_text(f"upstream\t1\ngit\tclock\t{url}\tv1\t{first}\n"
                                               "patch\tclock\t0001-bird.patch\tSays bird\n")
            # The address must be https, so point git at the folder instead.
            config = at/"config"
            config.write_text(f'[url "{origin}"]\n\tinsteadOf = {url}\n')
            old = os.environ.get("GIT_CONFIG_GLOBAL")
            os.environ["GIT_CONFIG_GLOBAL"] = str(config)
            self.addCleanup(lambda: os.environ.pop("GIT_CONFIG_GLOBAL") if old is None else
                            os.environ.__setitem__("GIT_CONFIG_GLOBAL", old))
            subprocess.run(["openssl", "genrsa", "-out", at/"key", "2048"], check=True, stderr=subprocess.DEVNULL)
            file = A.build("clock", str(at/"key"), at/"out")
            self.assertEqual(file.name, "clock-2.birdapp")
            text = subprocess.run(["unsquashfs", "-cat", file, "bin/clock"], check=True, stdout=subprocess.PIPE).stdout
            self.assertIn(b"echo bird", text)
            self.assertFalse(A.attempt("clock", "clock", "v2", None))
            self.assertTrue(A.attempt("clock", "clock", "v3", None))


class Recipes(unittest.TestCase):
    def test_every_recipe_in_the_tree(self):
        for path in sorted((ROOT/"apps").glob("*/app.tsv")):
            with self.subTest(app=path.parent.name):
                self.assertEqual(A.parse(path.read_text())["id"], path.parent.name)
                A.upstream(path.parent.name)

    def test_the_first_list_knows_every_app(self):
        lines = [x.split("\t") for x in (ROOT/"tools/apps/list.tsv").read_text().splitlines() if x and x[0] != "#"]
        for state, _, *why in lines:
            self.assertTrue(state == "list" and not why or state == "hold" and len(why) == 1 and why[0])
        apps = [p.parent.name for p in (ROOT/"apps").glob("*/app.tsv") if "\nmenu\t" not in p.read_text()]
        self.assertEqual(sorted(x[1] for x in lines), sorted(apps))
        for state, app, *_ in lines:
            picture = [ROOT/folder/f"{app}.png" for folder in ("configurator/held/apps", "site/apps")]
            self.assertTrue(state == "hold" or any(p.is_file() for p in picture), f"{app} has no picture")
        for app in apps:
            # What the store's list shows without cutting it off.
            self.assertLessEqual(len(A.parse((ROOT/"apps"/app/"app.tsv").read_text())["about"]), 51, app)
        # It is refused before anything is built with a key the handheld can't check.
        done = subprocess.run([ROOT/"tools/apps/release.sh", "/dev/null", self.enterContext(tempfile.TemporaryDirectory())],
                              capture_output=True, text=True)
        self.assertEqual((done.returncode, "3072" in done.stderr), (1, True), done.stderr)


if __name__ == "__main__":
    if sys.version_info < (3, 11):
        print("SKIP: needs Python 3.11")
        sys.exit(77)
    unittest.main()
