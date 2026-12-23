#!/usr/bin/env python3
"""The app store's work on the card (tools/system/bird-store.h), without its screen.

Real packages from tools/apps/app.py, a real curl against a local server that
drops connections, and a stop at every single change to the card."""
import functools
import http.server
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

if sys.platform != "linux" or not all(map(shutil.which, ("mksquashfs", "openssl", "curl"))):
    print("SKIP: needs Linux, mksquashfs, openssl and curl")
    sys.exit(77)

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("app", ROOT/"tools/apps/app.py")
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)
CUT = 91


class Server(http.server.BaseHTTPRequestHandler):
    """Static files with ranges. `drop` ends that many answers halfway."""
    folder, drop, asked, ranges = None, 0, [], True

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
        for name in ("key", "bad"):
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
        (cls.at/"cmdline").write_text("quiet bird_release=v1-iabc rw\n")
        defines = dict(DATA=cls.card, STORAGE=cls.storage, APP_MOUNTS=cls.at/"mounts", STORE_CMDLINE=cls.at/"cmdline",
                       STORE_RELEASES=cls.at/"releases", STORE_URL=cls.url+"/apps.tsv", STORE_PROTO="=http",
                       STORE_CURL=shutil.which("curl"))
        cls.tool = cls.at/"bird-store"
        subprocess.run([os.environ.get("CC", "clang"), "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-DSTORE_TEST",
                        "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        *(f'-D{k}="{v}"' for k, v in defines.items()), f"-I{ROOT/'tools/system'}",
                        f"-I{ROOT/'launcher'}", "-o", cls.tool, ROOT/"tools/system/bird-store.c"], check=True)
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
        self.assertEqual(self.said, "ALREADY INSTALLED")
        self.assertEqual(self.run_tool("add", self.copy(self.two)), 0, self.said)
        self.assertEqual(self.names(), ["clock-2.birdapp", "installed.tsv"])
        self.assertEqual(self.run_tool("add", self.copy(self.one)), 1)
        self.assertEqual(self.said, "A NEWER ONE IS INSTALLED")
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
        self.assertEqual(self.said, "NOT SIGNED BY BIRDOS")
        self.assertTrue(source.exists(), "a refused file stays the person's")
        data = self.one.read_bytes()
        for at in (100, len(data)//2, len(data)-20):
            source.write_bytes(data[:at] + bytes([data[at] ^ 1]) + data[at+1:])
            self.assertEqual(self.run_tool("add", source), 1)
            self.assertIn(self.said, ("THE FILE IS DAMAGED", "NOT SIGNED BY BIRDOS"))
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
        for i in range(4):
            self.assertEqual(self.run_tool("add", self.copy(self.package(f"many{i}", 1, more=rows, size=1000))), 0, self.said)
        self.assertEqual(self.run_tool("add", self.copy(self.one)), 1)
        self.assertEqual(self.said, "TOO MANY APPS")
        self.assertEqual(len(self.installed()), 4)
        self.assertNotIn("clock-1.birdapp", self.names())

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

    def test_extra_files(self):
        import hashlib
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
        self.assertEqual(self.run_tool("remove", "chat"), 0)
        self.assertFalse((self.card/"Bird/app-files/chat").exists())
        (self.web/"m.bin").unlink()


if __name__ == "__main__":
    unittest.main()
