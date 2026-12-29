#!/usr/bin/env python3
"""The app store's work on the card (tools/system/bird-store.h), without its screen.

Real packages from tools/apps/app.py, a real curl against a local server that
drops connections, and a stop at every single change to the card."""
import functools
import hashlib
import http.server
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
from host_wait import process_read
import sys
import tempfile
import threading
import time
import unittest

if sys.platform != "linux" or not all(map(shutil.which, ("mksquashfs", "openssl", "curl"))):
    print("SKIP: needs Linux, mksquashfs, openssl and curl")
    sys.exit(77)

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("app", ROOT/"tools/apps/app.py")
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)
spec = importlib.util.spec_from_file_location("try_app", ROOT/"apps/kit/try_app.py")
APP = importlib.util.module_from_spec(spec)
spec.loader.exec_module(APP)
CUT = 91


class Server(http.server.BaseHTTPRequestHandler):
    """Static files with ranges. `drop` ends that many answers halfway."""
    folder, drop, asked, ranges, hang = None, 0, [], True, False

    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.folder/self.path.lstrip("/")
        type(self).asked.append((self.path, self.headers.get("Range"), self.headers.get("User-Agent")))
        if not path.is_file():
            return self.send_error(404)
        data, first = path.read_bytes(), 0
        if self.headers.get("Range") and self.ranges:
            first = int(self.headers["Range"].split("=")[1].split("-")[0])
        self.send_response(206 if first else 200)
        if first:
            self.send_header("Content-Range", f"bytes {first}-{len(data)-1}/{len(data)}")
        self.send_header("Content-Length", str(len(data) - first))
        self.end_headers()
        body = data[first:]
        if self.hang:
            self.wfile.write(body[:len(body)//2])
            while self.hang:
                time.sleep(0.05)
        if type(self).drop:
            type(self).drop -= 1
            body = body[:len(body)//2]
        try:
            self.wfile.write(body)
        except ConnectionError:
            pass
        self.close_connection = True


class Store(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.at = Path(cls.temp.name)
        for name in ("key", "bad", "build"):
            subprocess.run(["openssl", "genrsa", "-out", cls.at/name, "3072"], check=True, stderr=subprocess.DEVNULL)
        cls.web = cls.at/"web"
        cls.web.mkdir()
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        Server.folder = cls.web
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.card, cls.storage = cls.at/"card", cls.at/"storage"
        update = cls.at/"releases/v1-iabc/update"
        update.mkdir(parents=True)
        pub = subprocess.run(["openssl", "rsa", "-in", cls.at/"key", "-pubout"], check=True, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL).stdout
        (update/"apps.pubs").write_bytes(pub)
        (update/"trust.pubs").write_bytes(subprocess.run(
            ["openssl", "rsa", "-in", cls.at/"build", "-pubout"], check=True, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL).stdout)
        (update/"newest").write_text(cls.url+"/newest\n")
        (cls.at/"cmdline").write_text("quiet bird_release=v1-iabc rw\n")
        defines = dict(DATA=cls.card, STORAGE=cls.storage, APP_MOUNTS=cls.at/"mounts", STORE_CMDLINE=cls.at/"cmdline",
                       STORE_RELEASES=cls.at/"releases", STORE_URL=cls.url+"/apps.tsv", STORE_PROTO="=http",
                       STORE_CURL=shutil.which("curl"), STORE_PHONE=cls.at/"phone", STORE_REQUEST=cls.at/"request",
                       FOLDER_CHANGED=cls.at/"library-changed", STORE_SELECTOR=cls.at/"selector")
        cls.tool = cls.at/"bird-store"
        subprocess.run([os.environ.get("CC", "clang"), "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-DSTORE_TEST",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        *(f'-D{k}="{v}"' for k, v in defines.items()), f"-I{ROOT/'tools/system'}",
                        f"-I{ROOT/'launcher'}", f"-I{ROOT/'apps/kit'}", "-o", cls.tool, ROOT/"tools/system/bird-store.c",
                        ROOT/"apps/kit/bird-kit.c", ROOT/"apps/kit/qrcodegen.c"], check=True)
        cls.model = b"model" * 100000
        cls.packages = cls.at/"packages"
        cls.packages.mkdir()
        cls.one = cls.package("clock", 1)
        cls.two = cls.package("clock", 2)
        cls.photos = cls.package("photos", 7)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.temp.cleanup()

    @classmethod
    def package(cls, name, number, key="key", more="", size=300000):
        folder = cls.at/"src"
        shutil.rmtree(folder, ignore_errors=True)
        (folder/"bin").mkdir(parents=True)
        (folder/"LICENSES").mkdir()
        (folder/"LICENSES/x").write_text("GPL\n")
        (folder/"bin/x").write_text("#!/bin/sh\n")
        (folder/"bin/x").chmod(0o755)
        (folder/"noise").write_bytes(b"".join(os.urandom(1000) for _ in range(size//1000)))
        (folder/"app.tsv").write_text(
            f"birdapp\t1\nid\t{name}\nnumber\t{number}\nversion\t1.{number}\nname\t{name.title()}\nabout\tTest\n"
            f"license\tGPL-2.0-or-later\nsource\thttps://example.org/\nstart\tscreen\tbin/x\n"
            f"row\ttools\t{name.upper()}\nrow\ttools\tMORE\tmore\n{more}")
        out = cls.packages/f"{name}-{number}{'' if key == 'key' else key}.birdapp"
        A.pack(folder, cls.at/key, out)
        return out

    def setUp(self):
        for path in (self.card, self.storage):
            shutil.rmtree(path, ignore_errors=True)
            path.mkdir()
        self.apps = self.card/"Bird/apps"
        Server.drop, Server.ranges = 0, True
        Server.asked.clear()

    def run_tool(self, *args, **env):
        done = subprocess.run([self.tool, *map(str, args)], capture_output=True, text=True, env={**os.environ, **env})
        self.said = done.stderr.strip().splitlines()[-1] if done.stderr.strip() else ""
        self.assertIn(done.returncode, (0, 1, CUT), done.stderr)
        return done.returncode

    def copy(self, package):
        target = self.card/package.name
        shutil.copy(package, target)
        return target

    def installed(self):
        """The list, if whole: {id: number}. Each named package must be there and be the signed bytes."""
        path = self.apps/"installed.tsv"
        text = path.read_text() if path.is_file() else ""
        lines = text.splitlines()
        if not lines or lines[0] != "bird-apps 1" or lines[-1] != f"end\t{len(lines)-2}":
            return {}
        apps = {}
        for line in lines[1:-1]:
            f = line.split("\t")
            if f[0] == "app":
                file = self.apps/f"{f[1]}-{f[2]}.birdapp"
                self.assertEqual(file.stat().st_size, int(f[4]))
                self.assertEqual(file.read_bytes(), (self.packages/file.name).read_bytes())
                apps[f[1]] = int(f[2])
        return apps

    def names(self):
        return sorted(p.name for p in self.apps.iterdir()) if self.apps.is_dir() else []

    def publish(self):
        A.catalogue(self.web, self.url, self.web/"apps.tsv")

    def test_add_update_remove(self):
        source = self.copy(self.one)
        self.assertEqual(self.run_tool("add", source), 0, self.said)
        self.assertFalse(source.exists())
        self.assertEqual((self.apps/"installed.tsv").read_text(),
                         f"bird-apps 1\napp\tclock\t1\t1.1\t{self.one.stat().st_size}\tCLOCK\n"
                         "row\tclock\ttools\tCLOCK\nrow\tclock/more\ttools\tMORE\nend\t3\n")
        self.assertEqual(self.run_tool("add", self.copy(self.one)), 1)
        self.assertEqual(self.said, "ALREADY ADDED")
        self.assertEqual(self.run_tool("add", self.copy(self.two)), 0, self.said)
        self.assertEqual(self.names(), ["clock-2.birdapp", "installed.tsv"])
        self.assertEqual(self.run_tool("add", self.copy(self.one)), 1)
        self.assertEqual(self.said, "A NEWER VERSION IS ALREADY ADDED")
        home, files, own = (self.storage/".config/bird-apps/clock", self.card/"Bird/app-files/clock",
                            self.card/"MEDIA/CREATE/Clock")
        for folder in (home, files, own):
            folder.mkdir(parents=True)
            (folder/"x").write_text("x")
        self.assertEqual(self.run_tool("remove", "clock"), 0, self.said)
        self.assertEqual((self.installed(), self.names()), ({}, ["installed.tsv"]))
        self.assertTrue((home/"x").exists() and (own/"x").exists() and not files.exists())
        self.run_tool("add", self.copy(self.two))
        self.assertEqual(self.run_tool("remove", "clock", "settings"), 0, self.said)
        self.assertTrue((own/"x").exists() and not home.exists())

    def test_refuses(self):
        source = self.copy(self.package("evil", 1, "bad"))
        self.assertEqual(self.run_tool("add", source), 1)
        self.assertEqual(self.said, "NOT SIGNED FOR THIS HANDHELD")
        self.assertTrue(source.exists(), "a refused file stays the person's")
        data = self.one.read_bytes()
        for at in (100, len(data)//2, len(data)-20):
            source.write_bytes(data[:at] + bytes([data[at] ^ 1]) + data[at+1:])
            self.assertEqual(self.run_tool("add", source), 1)
            self.assertIn(self.said, ("THE FILE IS DAMAGED", "NOT SIGNED FOR THIS HANDHELD"))
            self.assertEqual([n for n in self.names() if n != "installed.tsv"], [])
        source.write_bytes(data[:-1])
        self.assertEqual(self.run_tool("add", source), 1)
        source.write_bytes(b"")
        self.assertEqual(self.run_tool("add", source), 1)
        for name in ("../x", "store", "a/b", ""):
            self.assertEqual(self.run_tool("remove", name), 1)

    def test_a_file_dropped_into_the_folder_is_checked(self):
        self.apps.mkdir(parents=True)
        shutil.copy(self.photos, self.apps/"photos-7.birdapp")
        shutil.copy(self.package("evil", 1, "bad"), self.apps/"evil-1.birdapp")
        shutil.copy(self.one, self.apps/"clock-9.birdapp")  # another number than it is
        self.run_tool("index")
        self.assertEqual(self.installed(), {"photos": 7})

    def test_too_many(self):
        rows = "".join(f"row\ttools\tR{i}\tr{i}\n" for i in range(6))
        more = lambda i: self.package(f"many{i:02}", 1, more=rows, size=1000)
        for i in range(8):  # eight rows each: 64 rows
            self.assertEqual(self.run_tool("add", self.copy(more(i))), 0, self.said)
        self.assertEqual(self.run_tool("add", self.copy(self.one)), 1)
        self.assertEqual(self.said, "TOO MANY APPS AND THEMES. REMOVE SOME")
        self.assertEqual(len(self.installed()), 8)
        self.assertNotIn("clock-1.birdapp", self.names())
        # Laid there by hand: what is listed stays, and the list counts what is left.
        before = self.installed()
        shutil.copy(self.one, self.apps/"clock-1.birdapp")
        self.assertEqual(self.run_tool("index"), 1)
        self.assertEqual(self.said, "TOO MANY APPS AND THEMES. REMOVE SOME")
        self.assertEqual(self.installed(), before)
        self.assertIn("\nleft\t1\nend\t", (self.apps/"installed.tsv").read_text())
        # It comes in once there is room.
        self.assertEqual(self.run_tool("remove", "many07"), 0, self.said)
        self.assertEqual(self.run_tool("index"), 0, self.said)
        self.assertIn("clock", self.installed())
        self.assertNotIn("\nleft\t", (self.apps/"installed.tsv").read_text())

    def lay(self, name, more=""):
        """A theme of one row, put there by hand."""
        package = self.package(name, 1, more=more, size=100)
        self.apps.mkdir(parents=True, exist_ok=True)
        shutil.copy(package, self.apps/package.name)

    def test_what_fits_first(self):
        for i in range(100):
            self.lay(f"t{i:03}")
        selector = self.at/"selector"
        selector.write_text("  INITRD /bird-menu/rel1/t098-1.cpio.gz\n")
        self.assertEqual(self.run_tool("index"), 1)
        first = set(self.installed())  # two rows each, so half of 64
        self.assertEqual(len(first), 32)
        self.assertIn("t098", first)
        self.assertIn("t000", first)
        self.assertNotIn("t099", first)
        text = (self.apps/"installed.tsv").read_bytes()
        self.assertLessEqual(len(text), 8192)
        self.assertLessEqual(text.count(b"\nrow\t"), 64)
        self.assertIn(f"\nleft\t{100 - len(first)}\nend\t".encode(), text)
        # An app that does something by itself comes in before what is listed.
        self.lay("zz-hook", more="on\tfetch\t-\tbin/x\n")
        self.assertEqual(self.run_tool("index"), 1)
        self.assertLessEqual({"zz-hook", "t098"}, set(self.installed()))
        # With another look chosen it takes its place.
        selector.write_text("  INITRD /bird-menu/rel1/t099-1.cpio.gz\n")
        self.assertEqual(self.run_tool("index"), 1)
        self.assertLessEqual({"zz-hook", "t099"}, set(self.installed()))
        self.assertNotIn("t098", self.installed())  # listed, but last by the alphabet

    def cuts(self, start, action, states, finish):
        """Stop at every change. What is left must be one of `states`, and doing
        it again must end like an undisturbed run."""
        seen = set()
        for n in range(1, 400):
            self.setUp()
            start()
            code = self.run_tool(*action(), STORE_CUT=str(n))
            # A torn list: the menu shows no app rows until the store is opened.
            if n % 3 == 0 and code == CUT and (self.apps/"installed.tsv").exists():
                text = (self.apps/"installed.tsv").read_text()
                (self.apps/"installed.tsv").write_text(text[:len(text)//2])
            self.assertEqual(self.run_tool("index"), 0, self.said)
            now = self.installed()
            self.assertIn(now, states, f"cut {n}")
            seen.add(tuple(now.items()))
            if code != CUT:
                self.assertEqual(now, finish)
                break
            self.run_tool(*action())
            self.assertEqual(self.installed(), finish, f"again after cut {n}: {self.said}")
            self.assertEqual([x for x in self.names() if x.startswith(".")], [], f"cut {n}")
        else:
            self.fail("never finished")
        self.assertGreater(n, 5)
        self.assertEqual(len(seen), len(states))

    def test_power_cut_while_adding(self):
        self.cuts(lambda: self.copy(self.photos) and self.run_tool("add", self.card/self.photos.name),
                  lambda: ("add", self.card/self.one.name if (self.card/self.one.name).exists() else self.copy(self.one)),
                  [{"photos": 7}, {"photos": 7, "clock": 1}], {"photos": 7, "clock": 1})

    def test_power_cut_while_updating(self):
        self.cuts(lambda: self.run_tool("add", self.copy(self.one)),
                  lambda: ("add", self.card/self.two.name if (self.card/self.two.name).exists() else self.copy(self.two)),
                  [{"clock": 1}, {"clock": 2}], {"clock": 2})

    def test_power_cut_while_removing(self):
        self.cuts(lambda: self.run_tool("add", self.copy(self.one)), lambda: ("remove", "clock"),
                  [{"clock": 1}, {}], {})

    def test_a_cut_removal_leaves_nothing_without_its_app(self):
        """A removed app has no row to remove its files or settings with."""
        left = [self.card/"Bird/app-files/clock", self.storage/".config/bird-apps/clock"]
        for n in range(1, 40):
            self.setUp()
            self.run_tool("add", self.copy(self.one))
            for folder in left:
                folder.mkdir(parents=True)
                (folder/"x").write_text("x")
            code = self.run_tool("remove", "clock", "settings", STORE_CUT=str(n))
            self.run_tool("index")
            if self.installed():
                self.assertEqual(self.run_tool("remove", "clock", "settings"), 0, self.said)
            self.assertEqual([f for f in left if f.exists()], [], f"cut {n}")
            if code != CUT:
                break
        self.assertGreater(n, 5)

    def test_a_copy_that_was_cut_goes_with_the_next_version(self):
        self.run_tool("add", self.copy(self.one), STORE_CUT="4")
        self.assertIn(".get-clock-1.birdapp", self.names())
        self.assertEqual(self.run_tool("add", self.copy(self.two)), 0, self.said)
        self.assertEqual(self.names(), ["clock-2.birdapp", "installed.tsv"])

    def test_download(self):
        for package in (self.one, self.photos):
            shutil.copy(package, self.web)
        self.publish()
        self.assertEqual(self.run_tool("refresh"), 0, self.said)
        Server.drop = 2
        self.assertEqual(self.run_tool("get", "photos"), 0, self.said)
        self.assertEqual(self.installed(), {"photos": 7})
        asked = [r for p, r, _ in Server.asked if p == "/photos-7.birdapp"]
        self.assertEqual(asked[0], None)
        self.assertTrue(asked[1].startswith("bytes=") and len(asked) == 3, "it goes on where it stopped")
        self.assertEqual({a for _, _, a in Server.asked}, {"birdOS"}, "nothing about the person is sent")
        # B leaves the wait, and the next try goes on.
        self.assertEqual(self.run_tool("get", "clock", STORE_STOP="CHECKING"), 1)
        self.assertEqual((self.said, self.installed()), ("STOPPED", {"photos": 7}))
        self.assertIn(".get-clock-1.birdapp", self.names())
        self.assertEqual(self.run_tool("get", "clock"), 0, self.said)
        self.assertEqual(self.installed(), {"photos": 7, "clock": 1})
        # A server without ranges, and a wrong start that a power cut left.
        self.run_tool("remove", "clock")
        (self.apps/".get-clock-1.birdapp").write_bytes(b"\0" * 5000)
        self.assertEqual(self.run_tool("get", "clock"), 0, self.said)
        self.run_tool("remove", "clock")
        Server.ranges, Server.drop = False, 1
        self.assertEqual(self.run_tool("get", "clock"), 0, self.said)
        # The list offers something else than the file is.
        self.run_tool("remove", "clock")
        shutil.copy(self.two, self.web/"clock-1.birdapp")
        self.assertEqual(self.run_tool("get", "clock"), 1)
        self.assertEqual(self.installed(), {"photos": 7})
        # A torn catalogue leaves the last good one.
        good = (self.storage/".cache/bird-store/apps.tsv").read_bytes()
        (self.web/"apps.tsv").write_bytes(good[:-3])
        self.assertEqual(self.run_tool("refresh"), 1)
        self.assertEqual((self.storage/".cache/bird-store/apps.tsv").read_bytes(), good)
        for path in self.web.iterdir():
            path.unlink()

    def test_download_messages(self):
        self.release(self.one)
        self.assertEqual(self.run_tool("refresh"), 0, self.said)
        path = self.web / self.one.name
        partial = self.apps / (".get-" + self.one.name)
        path.unlink()
        self.assertEqual(self.run_tool("get", "clock"), 1)
        self.assertFalse(partial.exists())
        self.assertEqual(self.said, "COULDN'T DOWNLOAD THE FILE")
        shutil.copy(self.one, self.web)
        Server.drop = 4
        self.assertEqual(self.run_tool("get", "clock"), 1)
        self.assertTrue(0 < partial.stat().st_size < path.stat().st_size)
        self.assertEqual(self.said, "PART OF THE FILE IS SAVED. TRY AGAIN.")
        self.assertEqual(self.run_tool("get", "clock"), 0, self.said)
        self.assertEqual(self.installed(), {"clock": 1})
        self.assertTrue(Server.asked[-1][1].startswith("bytes="))

    def test_extra_files(self):
        (self.web/"m.bin").write_bytes(self.model)
        digest = hashlib.sha256(self.model).hexdigest()
        self.assertEqual(self.run_tool("add", self.copy(self.package("chat", 1, more="".join(
            f"get\tmodel\t{label}\tmodels/{file}\t{len(self.model)}\t{digest}\thttps://example.org/{file}\n"
            for label, file in (("Small", "s.bin"), ("Large", "l.bin")))))), 0, self.said)
        # Without Wi-Fi: the same file beside the package. The other one can't come over http here.
        (self.card/"s.bin").write_bytes(self.model)
        self.assertEqual(self.run_tool("extra", "chat", "Small"), 0, self.said)
        self.assertEqual((self.card/"Bird/app-files/chat/models/s.bin").read_bytes(), self.model)
        self.assertFalse((self.card/"s.bin").exists())
        self.assertEqual(self.run_tool("extra", "chat", "Small"), 0)
        # An update with the same file keeps it. One that changed goes, although its size is the same.
        extra = self.card/"Bird/app-files/chat/models/s.bin"
        for number, digest, there in ((2, digest, True), (3, "0"*64, False)):
            self.assertEqual(self.run_tool("add", self.copy(self.package("chat", number, more=
                f"get\tmodel\tSmall\tmodels/s.bin\t{len(self.model)}\t{digest}\thttps://example.org/s.bin\n"))), 0, self.said)
            self.assertEqual(extra.exists(), there)
        self.assertEqual(self.run_tool("remove", "chat"), 0)
        self.assertFalse((self.card/"Bird/app-files/chat").exists())
        (self.web/"m.bin").unlink()

    # ---- the screen ----
    def screen(self, phone="echo 'ready 192.0.2.1 open'; read x", word=None, space=None):
        (self.at/"phone").write_text("#!/bin/sh\n" + phone + "\n")
        (self.at/"phone").chmod(0o755)
        env = {"STORE_FREE": str(space)} if space is not None else {}
        self.app = APP.App([self.tool, *([word] if word else [])], env=env, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.close)
        time.sleep(0.6)

    def close(self):
        if self.app.process.returncode is None:
            self.app.press("b")
            self.app.press("b")
            self.assertEqual(self.app.end(), 0, process_read(self.app.process, self.app.process.stderr.read, "app-store stderr EOF"))
        self.app.process.stderr.close()

    def look(self, name):
        """For a person: BIRD_SHOTS=folder keeps the pictures."""
        if os.environ.get("BIRD_SHOTS"):
            self.app.shot(Path(os.environ["BIRD_SHOTS"])/f"store-{name}.png")

    def until(self, check, seconds=6):
        """Looks while the store is at work: a removal takes the package first, then writes the list
        (bird-store.h), so for a moment the list names a file that is gone. That has to end."""
        def done():
            try:
                return check()
            except FileNotFoundError:
                return False
        end = time.monotonic() + seconds
        while not done():
            self.assertLess(time.monotonic(), end, "nothing happened")
            time.sleep(0.02)
        time.sleep(0.3)

    def release(self, *packages):
        folder = self.at/"release"
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
        for package in packages:
            shutil.copy(package, folder)
            shutil.copy(package, self.web)
        A.catalogue(folder, self.url, self.web/"apps.tsv")

    def language(self, code="es", words="HELLO\tHOLA\n", key="build"):
        """A released language as published: in the signed list."""
        parts = [b"\0\0\0\0", words.encode() + b"\0", b"\0"]
        data = b"BIRDLANG" + b"".join(len(p).to_bytes(4, "little") for p in parts) + b"".join(parts)
        (self.web/f"{code}.birdlang").write_bytes(data)
        A.languages(self.web, self.url, self.at/key, self.web/"languages")
        return self.web/f"{code}.birdlang"

    def test_language(self):
        chosen = self.card/"Bird/state/language"
        chosen.parent.mkdir(parents=True)
        there = self.card/"Bird/languages/es.birdlang"
        published = self.language()
        self.assertEqual(self.run_tool("language", "refresh"), 0, self.said)
        Server.drop = 1
        self.assertEqual(self.run_tool("language", "get", "es"), 0, self.said)
        self.assertEqual(there.read_bytes(), published.read_bytes())
        self.assertEqual(self.installed(), {})
        # It goes with the choice of it; another choice stays.
        chosen.write_text("pt\n")
        self.assertEqual(self.run_tool("language", "remove", "es"), 0, self.said)
        self.assertFalse(there.exists())
        self.assertTrue(chosen.exists())
        chosen.write_text("es      \n")
        self.assertEqual(self.run_tool("language", "remove", "es"), 0, self.said)
        self.assertFalse(chosen.exists())
        # A list signed by somebody else, the apps' key too, or changed, is not taken.
        for key in ("bad", "key"):
            self.language(words="HELLO\tMAL\n", key=key)
            self.assertEqual(self.run_tool("language", "refresh"), 1)
            self.assertEqual(self.said, "NOT SIGNED FOR THIS HANDHELD")
        self.language()
        listed = self.web/"languages"
        listed.write_bytes(listed.read_bytes().replace(b"language\tes", b"language\tpt"))
        self.assertEqual(self.run_tool("language", "refresh"), 1)
        # A file that is not the listed one does not arrive.
        published = self.language()
        self.assertEqual(self.run_tool("language", "refresh"), 0, self.said)
        published.write_bytes(published.read_bytes().replace(b"HOLA", b"ADIO"))
        self.assertEqual(self.run_tool("language", "get", "es"), 1)
        self.assertEqual(sorted(p.name for p in there.parent.iterdir()), [])
        # A power cut at any change leaves a whole file or none.
        published = self.language()
        self.assertEqual(self.run_tool("language", "refresh"), 0, self.said)
        for n in range(1, 40):
            shutil.rmtree(there.parent, ignore_errors=True)
            code = self.run_tool("language", "get", "es", STORE_CUT=str(n))
            self.assertTrue(not there.exists() or there.read_bytes() == published.read_bytes(), n)
            if code != CUT:
                break
        self.assertEqual(code, 0)

    def test_released_languages(self):
        screen = (ROOT/"tools/system/bird-store-screen.h").read_text()
        table = screen.split("released[] = {")[1].split("};")[0]
        import re
        menu = (ROOT/"launcher/menu.tsv").read_text()
        choices = [(v, label, "true" if note == "NOT CHECKED BY A NATIVE SPEAKER YET" else "false")
                   for label, v, note in re.findall(r"^language\tword\t([^\t]+)\t([^\t]*)\t(.*)$", menu, re.M)]
        # The screen offers what the menu does, and marks the same ones unread.
        self.assertEqual(re.findall(r'\{ "(\w*)", "([^"]+)", (true|false) \}', table), choices)

    def test_screen_languages(self):
        self.language()
        there = self.card/"Bird/languages/es.birdlang"
        chosen = self.card/"Bird/state/language"
        self.screen("exit 78", word="languages")
        self.look("languages-without-wifi")
        self.close()
        # Added from the screen, it is the choice, and the screen is done.
        self.screen(word="languages")
        self.until(lambda: (self.storage/".cache/bird-store/languages").exists())
        self.app.press("down")
        self.look("languages")
        self.app.press("a")
        self.assertEqual(self.app.end(), 0)
        self.assertEqual(chosen.read_text(), "es")
        self.assertTrue(there.exists())
        # On the card it is chosen without Wi-Fi, and English is always there.
        self.screen("exit 78", word="languages")
        self.look("language-added")
        self.app.press("up")
        self.app.press("a")
        self.assertEqual(self.app.end(), 0)
        self.assertFalse(chosen.exists())
        self.screen("exit 78", word="languages")
        self.app.press("down")
        self.app.press("x")
        self.look("language-remove")
        self.app.press("a")
        self.until(lambda: not there.exists())
        self.app.press("b")

    def test_screen_unknown_folders(self):
        data = self.storage/"bird-data/Bird"
        (data/"library").mkdir(parents=True)
        (data/"state").mkdir()
        (data/"library/unknown-folders").write_text("Favs\t\tMD=MEGA DRIVE;SNES=SNES\nmystery\t-\tSNES=SNES\n")
        choices, changed = data/"state/folder-consoles", self.at/"library-changed"
        choices.write_text("gone\tMD\n")
        changed.unlink(missing_ok=True)
        self.screen(word="folders")
        self.look("folders")
        self.app.press("b")
        self.assertEqual(self.app.end(), 0)
        self.assertFalse(changed.exists())
        self.screen(word="folders")
        self.app.press("a")
        self.look("folder-consoles")
        self.app.press("down")
        self.app.press("a")
        self.until(lambda: changed.exists())
        self.app.press("b")
        self.assertEqual(self.app.end(), 0)
        # A line for a folder that is not listed now is kept.
        self.assertEqual(choices.read_text(), "gone\tMD\nFavs\tSNES\nmystery\t-\n")
        # Choices that are there and can't be read are not written over.
        choices.write_bytes(b"gone\tMD\0\n")
        self.screen(word="folders")
        self.app.press("a")
        self.app.press("a")
        self.look("folder-not-saved")
        self.app.press("b")
        self.assertEqual(self.app.end(), 0)
        self.assertEqual(choices.read_bytes(), b"gone\tMD\0\n")

    def test_screen_add_open_remove(self):
        self.release(self.two, self.photos)
        self.screen()
        self.until(lambda: (self.storage/".cache/bird-store/apps.tsv").exists())
        self.look("list")
        self.app.press("a")
        self.look("app")
        self.app.press("a")
        self.until(lambda: "clock" in self.installed())
        self.look("added")
        self.app.press("a")
        self.assertEqual(self.app.end(), 23)
        self.assertEqual((self.at/"request").read_text(), "clock\n")
        (self.storage/".config/bird-apps/clock").mkdir(parents=True)
        self.screen()
        self.app.press("a")
        self.look("installed")
        self.app.press("x")
        self.look("remove")
        self.app.press("a")
        self.look("settings")
        self.app.press("a")
        self.until(lambda: self.installed() == {})
        self.assertTrue((self.storage/".config/bird-apps/clock").exists())
        self.look("removed")

    def test_screen_space(self):
        source = self.copy(self.one)
        self.screen("exit 78", space=11000000)
        self.app.press("a")
        self.look("space")
        before = self.app.pixels()
        self.app.press("a")
        self.assertEqual(self.app.pixels(), before)
        self.assertTrue(source.exists())
        self.assertEqual(self.installed(), {})
        self.close()
        # The reserve applies to an installation, never to opening what is there.
        self.assertEqual(self.run_tool("add", source), 0, self.said)
        self.screen("exit 78", space=0)
        self.app.press("a")
        self.look("open-full")
        self.app.press("a")
        self.assertEqual(self.app.end(2), 23)
        self.assertEqual((self.at / "request").read_text(), "clock\n")

    def test_screen_space_to_resume(self):
        self.release(self.one)
        self.apps.mkdir(parents=True)
        partial = self.apps / (".get-" + self.one.name)
        partial.write_bytes(self.one.read_bytes()[:-4096])
        self.screen(space=(16 << 20) + 4096)
        self.until(lambda: (self.storage/".cache/bird-store/apps.tsv").exists())
        self.app.press("a")
        self.look("space-resume")
        self.app.press("a")
        self.until(lambda: "clock" in self.installed())
        self.assertIn("bytes=%d-" % (self.one.stat().st_size - 4096), [r for p, r, _ in Server.asked])
        self.app.press("b")

    def test_screen_without_wifi(self):
        self.screen("exit 78")
        self.look("empty")
        self.close()
        self.copy(self.one)
        self.copy(self.package("evil", 1, "bad"))
        self.screen("exit 78")
        self.look("copied")
        self.app.press("a")
        self.app.press("a")
        self.until(lambda: "clock" in self.installed())
        self.assertFalse((self.card/self.one.name).exists())
        self.assertEqual(set(self.installed()), {"clock"})
        self.app.press("b")

    def test_screen_update_and_choice(self):
        files = {name: name.encode() * n for name, n in (("small", 20000), ("big", 900000))}
        for name, data in files.items():
            (self.web/(name + ".bin")).write_bytes(data)
        more = "job\tchat\npick\tWORKS WITHOUT WI-FI\n" + "".join(
            f"get\tmodel\t{name.title()} model\t{name}.bin\t{len(data)}\t{hashlib.sha256(data).hexdigest()}\t"
            f"https://example.org/{name}.bin\n" for name, data in files.items())
        new = self.package("chat", 2, more=more)
        other = self.package("talk", 1, more="job\tchat\npick\tNEEDS AN ACCOUNT\nneeds\twifi\n")
        self.assertEqual(self.run_tool("add", self.copy(self.package("chat", 1))), 0)
        # The downloads lie on the card, as somebody without Wi-Fi would do it.
        for name, data in files.items():
            (self.card/(name + ".bin")).write_bytes(data)
        self.release(new, other)
        self.screen()
        self.until(lambda: (self.storage/".cache/bird-store/apps.tsv").exists())
        self.look("update")
        self.app.press("a")
        self.look("update-app")
        self.app.press("a")
        self.until(lambda: self.installed().get("chat") == 2)
        self.look("which")
        self.app.press("down")
        self.app.press("a")
        kept = self.card/"Bird/app-files/chat"
        self.until(lambda: (kept/"big.bin").exists())
        self.look("complete")
        self.app.press("y")
        self.app.press("a")
        self.until(lambda: not (kept/"big.bin").exists())
        self.assertEqual([p.name for p in kept.iterdir()], ["small.bin"])

    def test_screen_stop(self):
        """B ends a download that hangs, and what came is kept."""
        self.release(self.two)
        self.screen()
        self.until(lambda: (self.storage/".cache/bird-store/apps.tsv").exists())
        Server.hang = True
        self.addCleanup(setattr, Server, "hang", False)
        self.app.press("a")
        self.app.press("a")
        self.app.settle(1)
        self.look("download")
        began = time.monotonic()
        self.app.press("b")
        self.app.press("b")
        self.app.press("b")
        self.assertEqual(self.app.end(), 0)
        self.assertLess(time.monotonic() - began, 1)
        self.assertEqual(self.names(), [".get-clock-2.birdapp", "installed.tsv"])


if __name__ == "__main__":
    unittest.main()
