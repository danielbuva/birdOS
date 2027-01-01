#!/usr/bin/env python3
"""The scraper app (apps/scraper): matching, a whole run against a picture server
of our own, going on after cuts, and what frontends read. No real network.

BIRD_SCRAPER="qemu-aarch64-static OUT/bin/scraper" tests a finished package's program."""
import base64
import host_beside
import http.server
import json
import importlib.util
import os
import pathlib
import resource
import shutil
import signal
import ssl
import struct
import subprocess
from host_wait import process_communicate
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import zipfile
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[3]
APP, KIT = ROOT / "apps/scraper", ROOT / "apps/kit"
sys.path.insert(0, str(KIT))
import try_app  # noqa: E402

CC = shutil.which("clang") or shutil.which("gcc")
if sys.platform != "linux" or not CC:
    print("SKIP: the scraper needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory() as probe:
    source = pathlib.Path(probe, "x.c")
    source.write_text("#include <curl/curl.h>\n#include <png.h>\n#include <zlib.h>\n#include <stdio.h>\n#include <jpeglib.h>\nint main(void){return !curl_version();}\n")
    if subprocess.run([CC, source, "-o", pathlib.Path(probe, "x"), "-lcurl", "-lpng", "-ljpeg", "-lz"], capture_output=True).returncode:
        print("SKIP: the scraper needs the development files of curl, libpng, libjpeg and zlib")
        sys.exit(77)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


catalog = load("bird_catalog", ROOT / "generate-launcher-catalog.py")
index = load("picture_index", APP / "picture-index.py")
SNES, NES = "Nintendo - Super Nintendo Entertainment System", "Nintendo - Nintendo Entertainment System"
GBA, FBNEO = "Nintendo - Game Boy Advance", "FBNeo - Arcade Games"
HEAD, ENTRY = struct.Struct("<QQQII"), struct.Struct("<QQIHHB3xI")


def png(width, height, color=(200, 40, 40), kind=2, interlace=0):
    row = b"\0" + bytes(color[:3]) * width
    chunk = lambda name, data: struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, kind, 0, 0, interlace)) +
            chunk(b"IDAT", zlib.compress(row * height)) + chunk(b"IEND", b""))


def color_of(name):
    value = zlib.crc32(name.encode())
    return value & 255, value >> 8 & 255, value >> 16 & 255


SERVICES = ("adb.arcadeitalia.net", "id.twitch.tv", "api.igdb.com", "images.igdb.com",
            "www.steamgriddb.com", "cdn.example")
JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAIBAQEBAQIBAQECAgICAgQDAgICAgUEBAMEBgUGBgYFBgYGBwkIBgcJBwYGCAsICQoK"
    "CgoKBggLDAsKDAkKCgr/2wBDAQICAgICAgUDAwUKBwYHCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoK"
    "CgoKCgoKCgr/wAARCAEsAMgDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUF"
    "BAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVW"
    "V1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi"
    "4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAEC"
    "AxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVm"
    "Z2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq"
    "8vP09fb3+Pn6/9oADAMBAAIRAxEAPwDzeiiivw8/hsKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiig"
    "AooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooo"
    "oAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKK"
    "KKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKAC"
    "iiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiig"
    "AooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooo"
    "oAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKK"
    "KKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKAC"
    "iiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiig"
    "AooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooo"
    "oAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKK"
    "KKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKAC"
    "iiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiig"
    "AooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooA//2Q==")


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.asked, self.special, self.delay, self.empty = [], {}, 0.0, False
        self.services, self.sent = None, []      # the sources that are asked game by game
        self.lock = threading.Lock()
        threading.Thread(target=self.serve_forever, args=(0.02,), daemon=True).start()

    def handle_error(self, *_):
        pass


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def service(self, path, body):
        """(status, bytes) from the test's own stand-in for a source."""
        with self.server.lock:
            self.server.asked.append(path)
            self.server.sent.append((path, dict(self.headers), body))
        status, data = self.server.services(path, body)
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        self.service(urllib.parse.unquote(self.path), self.rfile.read(int(self.headers["Content-Length"])).decode())

    def do_GET(self):
        path = urllib.parse.unquote(self.path)
        if path.split("/")[1] in SERVICES:
            return self.service(path, "")
        name = path.rsplit("/", 1)[1][:-4]
        with self.server.lock:
            self.server.asked.append(path)
            answers = self.server.special.get(name, [])
            answer = answers.pop(0) if len(answers) > 1 else answers[0] if answers else 200
        if self.server.empty and path.count("/") == 3:      # libretro's own server, up and without a file
            answer = 404
        time.sleep(self.server.delay)
        body = answer if isinstance(answer, bytes) else png(400, 600, color_of(name)) if answer == 200 else b"no"
        self.send_response(200 if isinstance(answer, bytes) else answer)
        if answer == 429:
            self.send_header("Retry-After", "1")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def fnv(path):
    value = 14695981039346656037
    for byte in path.encode():
        value = (value ^ byte) * 1099511628211 % 2**64
    return value


class Scraper(unittest.TestCase):
    scheme = "http"

    @classmethod
    def setUpClass(cls):
        cls.tools = pathlib.Path(tempfile.mkdtemp())
        flags = ["-std=gnu11", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-parentheses", "-Wno-unused-function",
                 "-I", str(KIT), "-I", str(ROOT / "tools/phone"), "-fsanitize=address,undefined", "-fno-sanitize-recover=undefined"]
        if try_app.W == 640:
            flags[0:0] = [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"',
                          "-DKIT_STATUS_SPACING"]
        cls.program = cls.tools / "bird-scraper"
        flags.append(f'-DBIRD_NOTICE_FILE="{cls.tools / "notice"}"')
        cls.command = os.environ.get("BIRD_SCRAPER", str(cls.program)).split()
        sources = [APP / "bird-scraper.c", KIT / "bird-kit.c", KIT / "qrcodegen.c"]
        # Fail a store or job allocation only in the test that asks.
        faults = cls.tools / "faults.c"
        faults.write_text('''#include <stdlib.h>
#include "bird-art.h"
#include <pthread.h>
#include <errno.h>
int __real_pthread_create(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *);
int __wrap_pthread_create(pthread_t *t, const pthread_attr_t *attr, void *(*work)(void *), void *data)
{
    static int started;
    const char *limit = getenv("BIRD_TEST_THREADS");
    if (limit && started++ == atoi(limit))
        return EAGAIN;
    return __real_pthread_create(t, attr, work, data);
}
void *__real_realloc(void *, size_t);
void *__wrap_realloc(void *p, size_t size)
{
    if (p && size == (256 + 1024) * sizeof(struct art_entry) && getenv("BIRD_TEST_NO_TABLE"))
        return NULL;
    if (!p && size == 32 * sizeof(void *) && getenv("BIRD_TEST_NO_QUEUE"))
        return NULL;
    if (!p && size == 256 * sizeof(struct { art_u64 stem; char *file; int rank; }) && getenv("BIRD_TEST_NO_LOCAL"))
        return NULL;
    if (p && getenv("BIRD_TEST_NO_RESIZE"))
        return NULL;
    return __real_realloc(p, size);
}
''')
        sources.extend(["-I", APP, faults, "-Wl,--wrap=realloc,--wrap=pthread_create"])
        libraries = ["-lcurl", "-lpng", "-ljpeg", "-lz", "-lm", "-lpthread"]
        built = subprocess.run([CC, *flags, "-o", cls.program, *sources, *libraries], capture_output=True, text=True)
        if built.returncode and "sanitize" not in built.stderr and "asan" not in built.stderr:
            raise AssertionError(built.stderr)
        if built.returncode:            # no sanitizer runtime on this computer
            subprocess.run([CC, *flags[:-2], "-o", cls.program, *sources, *libraries], check=True)
        cls.tool = index.Tool(cls.tools)
        cls.sets = {name: {} for name in index.collections_used()}
        cls.sets[SNES] = {n: (k, n) for n, k in {
            "Super Metroid (Japan, USA) (En,Ja)": "B", "Super Metroid (Europe)": "B", "Chrono Trigger (USA)": "B",
            "Legend of Zelda, The - A Link to the Past (USA)": "B", "Boy and His Blob, A (USA)": "B",
            "Final Fight 2 (USA)": "B", "Final Fight 3 (USA)": "B", "Pokémon Édition (France)": "B",
            "Rare Thing (Japan)": "S", "Chrono Trigger (Japan)": "S", "Kirby & Co ~ Hoshi no Kirby (Japan)": "B",
            "Star Ocean - Blue Sphere (USA)": "B", "Star Ocean - Red Sphere (USA)": "B",
            "Brain Trainer - Train Every Day in Minutes (USA)": "B"}.items()}
        cls.sets[SNES]["Super Metroid (USA) (Alt)"] = ("B", "Super Metroid (Japan, USA) (En,Ja)")
        cls.sets[NES] = {n: ("B", n) for n in ("Contra (USA)", "Metroid (USA)")}
        cls.sets[GBA] = {f"Game Number {i} (USA)": ("B", f"Game Number {i} (USA)") for i in range(1, 301)}
        cls.sets[FBNEO] = {n: ("B", n) for n in ("Street Fighter Alpha 3 (Euro 980904)",)}
        database = cls.tools / "database"
        (database / "metadat/no-intro").mkdir(parents=True)
        (database / "metadat/fbneo-split").mkdir()
        cls.contra = os.urandom(4096)
        (database / f"metadat/no-intro/{NES}.dat").write_text(
            'clrmamepro (\n\tname "x"\n)\n\ngame (\n\tname "Contra (USA)"\n\trom ( name "Contra (USA).nes" size 4096 crc '
            f"{zlib.crc32(cls.contra):08X} md5 0 )\n)\n")
        (database / "metadat/fbneo-split/FBNeo - Arcade Games.dat").write_text(
            'game (\n\tname "Street Fighter Alpha 3 (Euro 980904)"\n\trom ( name sfa3.zip size 1 crc 00000001 )\n)\n')
        block = 'game (\n\tcomment "{}"\n\t{} {}\n\trom ( crc 00000001 )\n)\n'
        for field, rows in {
                "releaseyear": (("Chrono Trigger (Japan)", '"1994"'), ("Chrono Trigger (USA)", '"1995"')),
                "genre": (("Chrono Trigger (USA)", '"Role-playing (RPG)"'), ("Nothing Drawn (USA)", '"Miscellaneous"')),
                "developer": (("Chrono Trigger (USA)", '"Square / Other"'), ("Nothing Drawn (USA)", '"Caf\u00e9 Games"')),
                "publisher": (("Chrono Trigger (USA)", '"Square"'),), "maxusers": (("Nothing Drawn (USA)", "4"),)}.items():
            (database / f"metadat/{field}").mkdir()
            (database / f"metadat/{field}/{SNES}.dat").write_text("clrmamepro (\n)\n" + "".join(
                block.format(name, "users" if field == "maxusers" else field, value) for name, value in rows))
        extra = {SNES: [(["Chrono Trigger"], {"year": 2001, "players": 1}), (["Star Ocean: Blue Sphere", "Blue"], {"year": 2002}),
                        (["Twin"], {"year": 1991}), (["Twin"], {"year": 1992})]}
        cls.index = cls.tools / "index.bin"
        cls.index.write_bytes(index.build(cls.sets, {n: b"0" * 40 for n in cls.sets}, database, cls.tool, extra))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tools, ignore_errors=True)

    def setUp(self):
        self.folder = pathlib.Path(tempfile.mkdtemp())
        self.roms, self.files, self.state = (self.folder / n for n in ("roms", "files", "state"))
        for folder in (self.roms, self.files, self.state):
            folder.mkdir()
        self.server = Server()
        self.phone("echo ready 10.0.0.2 locked; cat >/dev/null")

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.folder, ignore_errors=True)

    def phone(self, script):
        path = self.folder / "phone"
        path.write_text(f"#!/bin/sh\necho x >>{self.folder}/phone-ran\n{script}\n")
        path.chmod(0o755)

    def phone_runs(self):
        path = self.folder / "phone-ran"
        return len(path.read_text().split()) if path.exists() else 0

    def games(self, wanted):
        """{system: {file: bytes}} on the card and in its catalogue."""
        systems = []
        for system in catalog.SYSTEMS:
            entries = []
            for file, data in wanted.get(system.directory, {}).items():
                path = self.roms / system.directory / file
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                entries.append((file.upper(), f"/storage/roms/{system.directory}/{file}", file))
            if entries:
                systems.append((system, entries))
        (self.state / "library.catalog").write_bytes(catalog.render_binary(systems, []))

    def home(self):
        (self.folder / "home").mkdir(exist_ok=True)
        return self.folder / "home"

    def settings(self, **wanted):
        (self.home() / "settings").write_text("".join(f"{k} {v}\n" for k, v in wanted.items()))

    def accounts(self, **wanted):
        (self.home() / "accounts").write_text("".join(f"{k}={v}\n" for k, v in wanted.items()))

    def presses(self, app, *names):
        for name in names:
            app.press(name, settle=0.3)

    def about_text(self, system, file):
        data = (self.files / f"{system}.pix").read_bytes()
        key = fnv(f"/storage/roms/{system}/{file}")
        for slot in "ab":
            table = self.files / f"{system}.{slot}"
            if table.exists():
                for row in ENTRY.iter_unpack(table.read_bytes()[HEAD.size:]):
                    about = ENTRY.unpack(ENTRY.pack(*row))[-1]
                    if row[0] == key and about:
                        return data[about * 512 + 112:(about + 1) * 512].split(b"\0")[0].decode()
        return ""

    def start(self, env=None, argument=None, **options):
        return try_app.App(self.command + ([argument] if argument else []), env={**(env or {}),
            "BIRD_ROMS": str(self.roms), "BIRD_FILES": str(self.files), "BIRD_STATE": str(self.state),
            "BIRD_PHONE": str(self.folder / "phone"), "BIRD_STAY_AWAKE": str(self.folder / "awake"),
            "BIRD_WIFI_SCREEN": str(self.folder / "wifi-screen"), "ASAN_OPTIONS": "detect_leaks=0",
            "BIRD_PICTURE_INDEX": str(self.index), "no_proxy": "127.0.0.1",
            "BIRD_JOBS": str(self.folder / "jobs"),
            "BIRD_PICTURE_HOST": f"{self.scheme}://127.0.0.1:{self.server.server_port}",
            "BIRD_SOURCE_HOST": f"{self.scheme}://127.0.0.1:{self.server.server_port}",
            "HOME": str(self.home()), "BIRD_SCRAPER_FORM": str(self.folder / "form"), **(env or {})},
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **options)

    def leave(self, app):
        app.press("b")
        out, err = app.process.communicate(timeout=20)
        self.assertEqual(app.end(), 0, err)
        self.assertNotIn("Sanitizer", err)
        self.assertNotIn("runtime error", err)
        words = out.split()
        return dict(zip(words[::2], words[1::2]))

    def until(self, check, seconds=20):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if check():
                return
            time.sleep(0.05)
        self.fail("waited too long")

    def finished(self, app):
        """The count turns green at the end, and only then."""
        y = 343 if try_app.W == 640 else 364
        stride = try_app.W * 4
        self.until(lambda: struct.pack("<I", 0x56d38a) in app.pixels()[stride * y:stride * (y + 27)])
        time.sleep(0.3)

    def run_once(self):
        app = self.start()
        self.finished(app)
        return self.leave(app)

    def test_empty_library(self):
        self.games({})
        app = self.start()
        self.until(lambda: struct.pack("<I", 0xf1f1f1) in app.pixels()[try_app.W * 4 * 343:try_app.W * 4 * 391])
        time.sleep(0.15)
        first = app.pixels()
        if "BIRD_SCRAPER" not in os.environ:
            # The native program should have only its screen thread.
            self.assertEqual(len(list(pathlib.Path(f"/proc/{app.process.pid}/task").iterdir())), 1)
        self.presses(app, "start")
        self.assertNotEqual(first, app.pixels())
        self.presses(app, "b")
        self.until(lambda: app.pixels() == first)
        self.assertEqual(self.leave(app)["games"], "0")
        self.assertEqual(self.phone_runs(), 0)

    def test_store_already_in_use(self):
        import fcntl
        self.games({})
        with (self.files / "lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            app = self.start()
            self.until(lambda: struct.pack("<I", 0x272727) * 10 in app.pixels(), seconds=6)
            self.assertEqual(self.leave(app), {})
        self.assertEqual(self.phone_runs(), 0)

    def test_back_with_unreadable_inputs(self):
        # The planner checks an unknown title's file. The video worker checks
        # the pictures setting. Neither can wait for a writer when B is pressed.
        self.games({"GBA": {"Orchard.gba": b"x"}})
        game = self.roms / "GBA/Orchard.gba"
        game.unlink()
        os.mkfifo(game)
        os.mkfifo(self.state / "pictures")
        app = self.start()
        try:
            self.finished(app)
            app.press("b")
            out, err = app.process.communicate(timeout=5)
        finally:
            if app.process.poll() is None:
                app.process.kill()
                app.process.communicate()
            status = app.end()
        self.assertEqual(status, 0, err)
        self.assertIn("failed 1", out)
        self.assertFalse((self.home() / "seen").exists())
        self.assertEqual(self.phone_runs(), 0)

    def test_local_pictures_and_system_choice(self):
        self.games({"GBA": {"Garden.gba": b"a"}, "SNES": {"Garden.sfc": b"b"}})
        for system in ("GBA", "SNES"):
            folder = self.roms / system / "images"
            folder.mkdir()
            (folder / "Garden.png").write_bytes(png(32, 32))
        # A missing system falls back to the full list. Stay on the finished
        # screen until the keeper has written both tables.
        self.settings(system="MISSING")
        app = self.start()
        self.finished(app)
        self.until(lambda: all(self.table(s)[0] for s in ("GBA", "SNES")))
        self.assertEqual(self.leave(app)["with"], "2")
        # As before, both separators work and the first value wins.
        (self.home() / "settings").write_text("system=GBA\nsystem SNES\nreplace on\n")
        self.assertEqual(self.run_once()["games"], "1")
        self.assertIn("system GBA\n", (self.home() / "settings").read_text())
        self.assertEqual(self.phone_runs(), 0)

    def allocation_failure(self, flag):
        app = self.start({flag: "1"})
        try:
            self.until(lambda: struct.pack("<I", 0xf47784) in app.pixels()[try_app.W * 4 * 375:try_app.W * 4 * 425])
        finally:
            self.leave(app)
        self.assertFalse((self.home() / "seen").exists())

    @unittest.skipIf("BIRD_SCRAPER" in os.environ, "needs the host allocation test")
    def test_table_growth_failure(self):
        self.games({"GBA": {f"Orchard{i}.gba": b"x" for i in range(257)}})
        self.settings(boxart="off")
        self.allocation_failure("BIRD_TEST_NO_TABLE")
        self.assertEqual(self.run_once()["without"], "257")
        self.assertTrue((self.home() / "seen").exists())
        self.assertEqual(self.phone_runs(), 0)

    @unittest.skipIf("BIRD_SCRAPER" in os.environ, "needs the host allocation test")
    def test_job_queue_failure(self):
        self.games({"GBA": {"Game Number 1 (USA).gba": b"x"}})
        app = self.start({"BIRD_TEST_NO_QUEUE": "1"})
        self.finished(app)
        self.assertEqual(self.leave(app)["failed"], "1")
        self.assertFalse((self.home() / "seen").exists())
        self.assertEqual(self.phone_runs(), 0)

    @unittest.skipIf("BIRD_SCRAPER" in os.environ, "needs the host allocation test")
    def test_local_allocation_failure(self):
        self.games({"GBA": {"Garden.gba": b"x"}})
        folder = self.roms / "GBA" / "images"
        folder.mkdir()
        (folder / "Garden.png").write_bytes(png(32, 32))
        # A local picture goes straight to a linked queue. A failed
        # directory read must not trigger a replacement download.
        app = self.start({"BIRD_TEST_NO_LOCAL": "1"})
        self.finished(app)
        self.assertEqual(self.leave(app)["failed"], "1")
        self.assertFalse((self.home() / "seen").exists())
        self.assertEqual(self.run_once()["with"], "1")
        self.assertTrue((self.home() / "seen").exists())
        self.assertEqual(self.phone_runs(), 0)

    @unittest.skipIf("BIRD_SCRAPER" in os.environ, "needs the host allocation test")
    def test_partial_worker_start(self):
        self.games({"GBA": {"Game Number 1 (USA).gba": b"x"}})
        for started in (0, 2, 6):
            app = self.start({"BIRD_TEST_THREADS": str(started)})
            try:
                self.until(lambda: struct.pack("<I", 0x272727) * 10 in app.pixels(), seconds=6)
            finally:
                app.press("b")
                _, err = app.process.communicate(timeout=5)
                self.assertEqual(app.end(), 1, err)
                self.assertNotIn("Sanitizer", err)
            self.assertFalse((self.home() / "seen").exists())
        self.assertEqual(self.phone_runs(), 0)

    @unittest.skipIf("BIRD_SCRAPER" in os.environ, "needs the host allocation test")
    def test_screenshot_table_failure(self):
        self.games({"GBA": {"Garden.gba": b"x"}})
        (self.home() / "shots").write_text("on\n")
        app = self.start({"BIRD_TEST_NO_RESIZE": "1"})
        try:
            self.until(lambda: struct.pack("<I", 0x272727) * 10 in app.pixels(), seconds=6)
        finally:
            app.press("b")
            _, err = app.process.communicate(timeout=5)
            status = app.end()
        self.assertEqual(status, 1, err)
        self.assertFalse((self.home() / "seen").exists())
        self.assertEqual(self.phone_runs(), 0)

    def table(self, system):
        """{path hash: (picture, at, width, height, kind)} of the newest whole table, and its slot."""
        best = (0, {}, None)
        for slot in "ab":
            path = self.files / f"{system}.{slot}"
            data = path.read_bytes() if path.exists() else b""
            if len(data) < HEAD.size:
                continue
            magic, serial, total, count, _ = HEAD.unpack_from(data)
            value = 14695981039346656037 ^ serial ^ count << 32
            body = data[HEAD.size:HEAD.size + count * ENTRY.size]
            for word, in struct.iter_unpack("<Q", body):
                value = (value ^ word) * 1099511628211 % 2**64
                value ^= value >> 32
            if magic == 0x3154524144524942 and value == total and serial > best[0]:
                rows = [ENTRY.unpack_from(body, i * ENTRY.size) for i in range(count)]
                self.assertEqual(rows, sorted(rows))
                best = (serial, {r[0]: r[1:] for r in rows}, path)
        return best[1], best[2]

    def picture(self, system, file):
        """(width, height, first pixel, kind) as a frontend gets it, or None."""
        entry = self.table(system)[0].get(fnv(f"/storage/roms/{system}/{file}"))
        if not entry or not entry[2]:
            return None
        block = (self.files / f"{system}.pix").read_bytes()[entry[1] * 512:][:8]
        c = block[0] | block[1] << 8
        return entry[2], entry[3], ((c >> 11) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c & 31) * 255 // 31), chr(entry[4])

    def assertColor(self, picture, name):
        self.assertIsNotNone(picture, name)
        for got, wanted in zip(picture[2], color_of(name)):
            self.assertLessEqual(abs(got - wanted), 9, name)

    # ---- by itself (docs/SCRAPER.md#by-itself) ----

    def by_itself(self, setting=None, wifi=True, app_open=None, *args):
        home = self.folder / "home"
        home.mkdir(exist_ok=True)
        if setting:
            (home / "auto").write_text(setting + "\n")
        state = self.folder / "wifi-state"
        state.write_text("ready 10.0.0.2 locked\n" if wifi else "starting\n")
        if app_open:
            (self.folder / "app-open").write_text(app_open)
        env = {"HOME": str(home), "BIRD_WIFI_STATE": str(state), "BIRD_APP_OPEN": str(self.folder / "app-open"),
               "BIRD_ASK": str(self.folder / "ask"), "BIRD_NETPLAY": str(self.folder / "netplay"),
               "BIRD_RUN_FOLDER": str(self.folder)}
        return env

    def auto(self, **kwargs):
        env = self.by_itself(**kwargs)
        app = self.start(env=env, argument="--auto")
        out, err = app.process.communicate(timeout=30)
        app.end()
        self.assertEqual(app.process.returncode, 0, err)
        self.assertNotIn("Sanitizer", err)
        self.assertNotIn("runtime error", err)

    def test_by_itself_fetches_new_games_and_then_rests(self):
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"x"}})
        self.auto(setting="on")
        self.assertColor(self.picture("SNES", "Chrono Trigger (USA).sfc"), "Chrono Trigger (USA)")
        self.assertEqual(self.phone_runs(), 1)
        asked = len(self.server.asked)
        self.auto(setting="on")     # nothing new: two files read, nothing opened or asked for
        self.assertEqual((len(self.server.asked), self.phone_runs()), (asked, 1))
        time.sleep(0.02)
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"x", "Final Fight 2 (USA).sfc": b"x"}})
        self.auto(setting="on")
        self.assertColor(self.picture("SNES", "Final Fight 2 (USA).sfc"), "Final Fight 2 (USA)")

    def test_by_itself_never_switches_wifi_on_or_gets_in_the_way(self):
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"x"}})
        for kwargs in (dict(setting="on", wifi=False), dict(setting="off"), dict(setting="on", app_open="moonlight\n")):
            self.auto(**kwargs)
            self.assertEqual((self.server.asked, self.phone_runs()), ([], 0), kwargs)
        (self.folder / "app-open").unlink()
        (self.folder / "netplay").mkdir()
        self.auto(setting="on")
        self.assertEqual((self.server.asked, self.phone_runs()), ([], 0))

    def test_a_game_keeps_it_away_and_stops_it(self):
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"x"}})
        running = self.folder / "content-runner-1234.state"
        running.touch()
        self.auto(setting="on")
        self.assertEqual((self.server.asked, self.phone_runs()), ([], 0))
        running.unlink()
        # A game that starts while it fetches, and that nothing told it about.
        self.server.delay = 30
        app = self.start(env=self.by_itself(setting="on"), argument="--auto")
        self.until(lambda: self.server.asked)
        running.touch()
        app.process.communicate(timeout=5)
        app.end()
        self.assertEqual(app.process.returncode, 0)

    def test_what_a_killed_run_added_is_written_over(self):
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"x"}})
        self.run_once()
        pix = self.files / "SNES.pix"
        size = pix.stat().st_size
        with pix.open("ab") as f:       # added, and ended before a table named it
            f.write(b"\xaa" * 200000)
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"x", "Final Fight 2 (USA).sfc": b"x"}})
        self.run_once()
        self.assertEqual(pix.stat().st_size, size + 200000)
        for name in ("Chrono Trigger (USA)", "Final Fight 2 (USA)"):
            self.assertColor(self.picture("SNES", name + ".sfc"), name)
        self.assertLess(self.table("SNES")[0][fnv("/storage/roms/SNES/Final Fight 2 (USA).sfc")][1] * 512, size + 512)

    def test_nothing_is_fetched_before_the_answer(self):
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"x"}})
        self.auto()
        self.assertEqual((self.server.asked, self.phone_runs()), ([], 0))
        self.assertTrue((self.folder / "ask").exists())
        for press, wanted in (("a", "on\n"), ("b", "off\n")):
            (self.folder / "home/auto").unlink(missing_ok=True)
            app = self.start(env=self.by_itself(), argument="--ask")
            self.until(lambda: any(app.pixels()))
            time.sleep(0.3)
            app.press(press)
            app.process.communicate(timeout=20)
            app.end()
            self.assertEqual((self.folder / "home/auto").read_text(), wanted)
            self.assertFalse((self.folder / "ask").exists())
        app = self.start(env=self.by_itself(), argument="--ask")     # answered: it never comes again
        app.process.communicate(timeout=10)
        self.assertFalse(any(app.pixels()))
        app.end()

    def test_settings_turn_the_automatic_fetch_off_and_on(self):
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"x"}})
        app = self.start(env=self.by_itself())
        self.finished(app)
        self.presses(app, "start", *["down"] * 7)
        for wanted in ("off\n", "on\n"):
            self.presses(app, "a")
            self.assertEqual((self.home() / "auto").read_text(), wanted)
        self.presses(app, "b")
        self.finished(app)
        self.leave(app)

    # ---- matching ----

    def match(self, directory, *names):
        out = subprocess.run([self.tool.path, "match", self.index, directory], input="\n".join(names) + "\n",
                             capture_output=True, text=True, check=True).stdout.split("\n")[:-1]
        return [line.split("\t")[-1] if line != "-" else None for line in out]

    def test_names(self):
        self.assertEqual(self.tool.run(["Boy and His Blob, A (USA)", "a_boy_&_his_blob", "Pokémon Édition", "Pokémon Édition",
                                        "Šašek ł", "Final Fight II", "Final Fight 02 [!]", "Bare ~ Streets"], "keys"),
                         ["boyhisblob", "boyhisblob", "pokemonedition", "pokemonedition", "sasekl", "finalfight2",
                          "finalfight2", "bare\tstreets"])
        metroid = "Super Metroid (Japan, USA) (En,Ja)"
        self.assertEqual(self.match("SNES", "Super Metroid (Japan, USA) (En,Ja)", "super_metroid", "Super Metroid (U) [!]",
                                    "Super Metroid (E)", "0012 - Super Metroid (USA)", "The Legend of Zelda - A Link to the Past",
                                    "Zelda - A Link to the Past", "Hoshi no Kirby (Japan)"),
                         [metroid, "Super Metroid (USA) (Alt)", "Super Metroid (USA) (Alt)", "Super Metroid (Europe)",
                          "Super Metroid (USA) (Alt)"] + ["Legend of Zelda, The - A Link to the Past (USA)"] * 2 +
                         ["Kirby & Co ~ Hoshi no Kirby (Japan)"])

    def test_a_box_beats_a_screenshot_and_a_screenshot_beats_nothing(self):
        self.assertEqual(self.match("SNES", "Chrono Trigger (Japan)", "Rare Thing"), ["Chrono Trigger (USA)", "Rare Thing (Japan)"])

    def test_a_wrong_picture_is_worse_than_none(self):
        self.assertEqual(self.match("SNES", "Final Fight", "Final Fight 4", "Star Ocean", "Metroid", "Unknown", "Sphere", "()", ""),
                         [None] * 8)
        self.assertEqual(self.match("SNES", "Brain Trainer"), ["Brain Trainer - Train Every Day in Minutes (USA)"])

    def test_arcade_names(self):
        self.assertEqual(self.match("CPS2", "sfa3", "SFA3", "sfa9"), ["Street Fighter Alpha 3 (Euro 980904)"] * 2 + [None])

    # ---- clips ----

    def clip(self, file):
        return self.files / "clips" / f"{fnv(f'/storage/roms/SNES/{file}'):016x}.clp"

    def player(self, body):
        path = self.folder / "player"
        path.write_text(f"#!{sys.executable}\nimport pathlib, sys\n"
                        f"pathlib.Path({str(self.folder / 'filmed')!r}).open('a').write(sys.argv[-1] + '\\n')\n"
                        "out = next(pathlib.Path(a.split('=', 1)[1]) for a in sys.argv if a.startswith('--vo-image-outdir='))\n" + body)
        path.chmod(0o755)
        return {"BIRD_PLAYER": str(path)}

    def filmed(self):
        path = self.folder / "filmed"
        return sorted(pathlib.Path(line).name for line in path.read_text().splitlines()) if path.exists() else []

    def clip_run(self, env, wanted=()):
        app = self.start(env)
        self.finished(app)
        self.until(lambda: all(self.clip(name).exists() for name in wanted))
        time.sleep(0.3)
        return self.leave(app)

    def test_clips(self):
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"1", "Contra.sfc": b"2", "Silent.sfc": b"3"}})
        videos = self.roms / "SNES" / "videos"
        videos.mkdir()
        (videos / "Chrono Trigger (USA)-video.mp4").write_bytes(b"film")
        (videos / "Contra.mkv").write_bytes(b"broken")
        (videos / "Nobody.mp4").write_bytes(b"film")
        frame = png(16, 8, (255, 0, 0)).hex()
        width = 208 if try_app.W == 640 else 256
        env = self.player(f"assert any('scale={width}:192:' in arg for arg in sys.argv)\n"
                          "if b'broken' == pathlib.Path(sys.argv[-1]).read_bytes(): sys.exit(1)\n"
                          f"for n in (1, 2, 3): (out / f'{{n:08}}.png').write_bytes(bytes.fromhex('{frame}'))\n")
        # off, as a new card has it: no video is touched
        self.clip_run(env)
        self.assertEqual(self.filmed(), [])
        self.assertFalse((self.files / "clips").exists())
        (self.state / "pictures").write_text("video\n")
        self.clip_run(env, ["Chrono Trigger (USA).sfc"])
        data = self.clip("Chrono Trigger (USA).sfc").read_bytes()
        self.assertEqual(data[:8], b"BIRDCLP1")
        self.assertEqual(struct.unpack_from("<HHHH", data, 8), (16, 8, 12, 3))
        self.assertEqual(len(data), 512 + 3 * 4 * 2 * 8)
        self.assertEqual(struct.unpack_from("<H", data, 512)[0], 0xF800)     # red
        self.assertEqual(sorted(p.name for p in (self.files / "clips").iterdir()), [self.clip("Chrono Trigger (USA).sfc").name])
        # made once; the broken one is tried again, a newer video is made again
        (self.folder / "filmed").unlink()
        self.clip_run(env)
        self.assertEqual(self.filmed(), ["Contra.mkv"])
        (self.folder / "filmed").unlink()
        newer = time.time() + 5
        os.utime(videos / "Chrono Trigger (USA)-video.mp4", (newer, newer))
        self.clip_run(env)
        self.assertEqual(self.filmed(), ["Chrono Trigger (USA)-video.mp4", "Contra.mkv"])

    def test_clip_from_a_real_video(self):
        mpv, ffmpeg = shutil.which("mpv"), shutil.which("ffmpeg")
        if not mpv or not ffmpeg:
            self.skipTest("needs mpv and ffmpeg")
        self.games({"SNES": {"Contra.sfc": b"1"}})
        videos = self.roms / "SNES" / "media" / "videos"
        videos.mkdir(parents=True)
        subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30:duration=2",
                        "-pix_fmt", "yuv420p", videos / "Contra.mp4"], check=True)
        (self.state / "pictures").write_text("video\n")
        self.clip_run({"BIRD_PLAYER": mpv}, ["Contra.sfc"])
        data = self.clip("Contra.sfc").read_bytes()
        width, height, fps, frames = struct.unpack_from("<HHHH", data, 8)
        self.assertEqual((width, height, fps), (208, 156, 12) if try_app.W == 640 else (256, 192, 12))
        self.assertIn(frames, range(23, 27))
        self.assertEqual(len(data), 512 + frames * (width // 4) * (height // 4) * 8)

    # ---- a run ----

    def test_run_and_run_again(self):
        zipped = self.folder / "z.zip"
        with zipfile.ZipFile(zipped, "w") as z:
            z.writestr("readme.txt", "x")
            z.writestr("bad name.nes", self.contra)
        self.games({"SNES": {"Super Metroid (USA).sfc": b"1", "super metroid (u).sfc": b"2", "Nothing Known.sfc": b"3" * 100},
                    "FC": {"dump1.zip": zipped.read_bytes(), "dump2.nes": b"NES\x1a" + bytes(12) + self.contra},
                    "CPS2": {"sfa3.zip": b"4"}, "OPENBOR": {"mod.pak": b"5"}})
        result = self.run_once()
        self.assertEqual((result["games"], result["with"], result["without"], result["failed"]), ("7", "5", "2", "0"))
        self.assertEqual(len(self.server.asked), 3)     # one request for each different picture
        width, height, _, kind = self.picture("SNES", "Super Metroid (USA).sfc")
        self.assertEqual((width, height, kind), (181, 272, "B"))
        # a linked name is asked for by the name of the real file
        self.assertColor(self.picture("SNES", "super metroid (u).sfc"), "Super Metroid (Japan, USA) (En,Ja)")
        for name in ("dump1.zip", "dump2.nes"):
            self.assertColor(self.picture("FC", name), "Contra (USA)")
        self.assertIsNone(self.picture("SNES", "Nothing Known.sfc"))
        self.assertEqual(self.phone_runs(), 1)
        # Again: nothing to do, so no Wi-Fi, no request and no write.
        before = {p.name: (p.stat().st_mtime_ns, p.stat().st_size) for p in self.files.iterdir()}
        self.assertEqual(self.run_once()["with"], "5")
        self.assertEqual((self.phone_runs(), len(self.server.asked)), (1, 3))
        self.assertEqual({p.name: (p.stat().st_mtime_ns, p.stat().st_size) for p in self.files.iterdir()}, before)
        # A renamed game takes its picture along.
        self.games({"SNES": {"Super Metroid (Japan, USA).sfc": b"1"}, "FC": {}, "CPS2": {}})
        self.assertEqual(self.run_once()["with"], "1")
        self.assertEqual(len(self.server.asked), 3)
        self.assertColor(self.picture("SNES", "Super Metroid (Japan, USA).sfc"), "Super Metroid (Japan, USA) (En,Ja)")

    def about(self, system, file):
        entry = self.table(system)[0].get(fnv(f"/storage/roms/{system}/{file}"))
        if not entry or not entry[5]:
            return None
        data = (self.files / f"{system}.pix").read_bytes()[entry[5] * 512:][:512]
        text = lambda at, size: data[at:at + size].split(b"\0")[0].decode("ascii")
        self.assertEqual(len(data), 512)
        return struct.unpack_from("<HB", data) + (text(4, 28), text(32, 40), text(72, 40), text(112, 400))

    def test_screenshots(self):
        """Off unless turned on. On, each game has a second picture, from the
        game itself, in its own store; one the servers lack is asked for once."""
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"1", "Super Metroid (USA).sfc": b"2"}})
        home = self.folder / "home"
        home.mkdir()
        snaps = lambda: [p for p in self.server.asked if "/Named_Snaps/" in p]

        def run():
            app = self.start(env={"HOME": str(home)})
            self.finished(app)
            return self.leave(app)

        self.assertEqual(run()["with"], "2")
        self.assertEqual(snaps(), [])
        self.assertFalse((self.files / "SNES.snap.pix").exists())
        (home / "shots").write_text("on\n")
        self.server.special = {"Super Metroid (Japan, USA) (En,Ja)": [404]}
        result = run()
        self.assertEqual((result["games"], result["with"], result["failed"]), ("2", "2", "0"))
        self.assertEqual({p.rsplit("/", 1)[1] for p in snaps()},
                         {"Chrono Trigger (USA).png", "Super Metroid (Japan, USA) (En,Ja).png"})
        rows = self.table("SNES.snap")[0]
        have = lambda file: rows[fnv(f"/storage/roms/SNES/{file}")]
        self.assertTrue(have("Chrono Trigger (USA).sfc")[2])
        self.assertEqual(chr(have("Chrono Trigger (USA).sfc")[4]), "S")
        self.assertFalse(have("Super Metroid (USA).sfc")[2])
        # The box is where it was, and nothing is asked for again.
        self.assertColor(self.picture("SNES", "Chrono Trigger (USA).sfc"), "Chrono Trigger (USA)")
        asked = len(self.server.asked)
        run()
        self.assertEqual(len(self.server.asked), asked)

    def test_screenshots_switched(self):
        """Turned on in the settings, they arrive."""
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"1"}})
        home = self.folder / "home"
        home.mkdir()
        app = self.start(env={"HOME": str(home)})
        self.finished(app)
        self.presses(app, "start", "down", "down", "a", "b")
        self.until(lambda: (self.files / "SNES.snap.pix").exists() and self.table("SNES.snap")[0])
        self.finished(app)
        self.leave(app)
        self.assertEqual((home / "shots").read_text(), "on\n")
        self.assertTrue(self.table("SNES.snap")[0][fnv("/storage/roms/SNES/Chrono Trigger (USA).sfc")][2])

    # ---- settings and the other sources (docs/SCRAPER.md#sources) ----

    def arcade(self, path, body):
        if path.startswith("/cdn.example/"):
            return 200, png(300, 400, (30, 60, 200))
        name = path.rsplit("game_name=", 1)[1]
        if name != "mystery":
            return 200, b'{"release":6,"result":[]}'
        return 200, json.dumps({"release": 6, "result": [{
            "game_name": name, "url_image_flyer": f"{self.address()}/cdn.example/mystery.png",
            "history": "A caf\u00e9 game \u2013 with a \"cat\".", "history_copyright_short": "(c) Someone"}]}).encode()

    def address(self):
        return f"{self.scheme}://127.0.0.1:{self.server.server_port}"

    def test_arcade_database_fills_what_libretro_lacks(self):
        self.games({"FBNEO": {"mystery.zip": b"x", "nobody.zip": b"x"}})
        self.settings(about="on")
        self.server.services = self.arcade
        result = self.run_once()
        self.assertEqual((result["with"], result["without"], result["failed"]), ("1", "1", "0"))
        self.assertEqual(self.picture("FBNEO", "mystery.zip")[:2], (204, 272))
        self.assertEqual(self.about_text("FBNEO", "mystery.zip"), 'A cafe game - with a "cat". (c) Someone')
        asked = len(self.server.asked)
        self.run_once()                 # neither is asked about again
        self.assertEqual(len(self.server.asked), asked)
        self.assertEqual(self.about_text("FBNEO", "mystery.zip"), 'A cafe game - with a "cat". (c) Someone')

    def igdb(self, path, body):
        if path == "/id.twitch.tv/oauth2/token":
            return 200, b'{"access_token":"tok123","expires_in":5000000}'
        if path == "/api.igdb.com/v4/games":
            return 200, json.dumps([
                {"id": 1, "name": "Homebrew Thing II", "cover": {"id": 8, "image_id": "wrong"}},
                {"id": 2, "name": "Homebrew Thing", "summary": "Small.", "cover": {"id": 9, "image_id": "co1"}}]).encode()
        return 200, JPEG

    def test_igdb_with_the_persons_own_sign_in(self):
        self.games({"SNES": {"Homebrew Thing (World).sfc": b"x"}})
        self.accounts(igdb_id="myid", igdb_secret="s3cret&more")
        self.settings(about="on")
        self.server.services = self.igdb
        app = self.start()
        self.finished(app)
        app.press("b")
        out, err = app.process.communicate(timeout=20)
        app.end()
        self.assertNotIn("s3cret", out + err)
        picture = self.picture("SNES", "Homebrew Thing (World).sfc")
        self.assertEqual(picture[:2], (181, 272))
        for got, wanted in zip(picture[2], (30, 160, 60)):
            self.assertLessEqual(abs(got - wanted), 12)
        self.assertEqual(self.about_text("SNES", "Homebrew Thing (World).sfc"), "Small.")
        self.assertIn("/images.igdb.com/igdb/image/upload/t_cover_big/co1.jpg", self.server.asked)
        token, games = (next(s for s in self.server.sent if s[0] == p) for p in
                        ("/id.twitch.tv/oauth2/token", "/api.igdb.com/v4/games"))
        self.assertIn("client_secret=s3cret%26more", token[2])
        self.assertEqual((games[1]["Client-ID"], games[1]["Authorization"]), ("myid", "Bearer tok123"))
        self.assertIn('search "Homebrew Thing"', games[2])
        self.assertIn("platforms = (19)", games[2])

    def test_a_description_keeps_the_picture_and_the_facts(self):
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"x"}})
        self.accounts(igdb_id="myid", igdb_secret="mine")
        self.settings(about="on", system="N64")        # a system that left the card: all of them

        def answers(path, body):
            if path == "/api.igdb.com/v4/games":
                return 200, b'[{"name":"Chrono Trigger","summary":"Time."}]'
            return self.igdb(path, body)

        self.server.services = answers
        for _ in range(2):
            self.run_once()
            self.assertColor(self.picture("SNES", "Chrono Trigger (USA).sfc"), "Chrono Trigger (USA)")
            self.assertEqual(self.about_text("SNES", "Chrono Trigger (USA).sfc"), "Time.")
        self.assertIn(b"Role-playing", (self.files / "SNES.pix").read_bytes()[-512:])

    def test_steamgriddb_and_a_key_it_turns_down(self):
        self.games({"SNES": {"Homebrew Thing.sfc": b"x"}})
        self.accounts(steamgriddb_key="k3y")

        def answers(path, body):
            if "/search/autocomplete/" in path:
                return 200, b'{"success":true,"data":[{"id":7,"name":"Homebrew Thing"}]}'
            if "/grids/game/7" in path:
                return 200, json.dumps({"success": True, "data": [
                    {"url": f"{self.address()}/cdn.example/g.png"}]}).encode()
            return 200, png(600, 900, (200, 200, 30))

        self.server.services = answers
        self.assertEqual(self.run_once()["with"], "1")
        self.games({"SNES": {"Homebrew Thing.sfc": b"x", "Another One.sfc": b"x"}})
        self.server.services = lambda path, body: (401, b"{}")
        result = self.run_once()
        self.assertEqual((result["with"], result["failed"]), ("1", "1"))     # not settled: asked again later
        self.assertTrue((self.home() / "steamgriddb.refused").exists())

    def test_a_source_moved_above_libretro_is_asked_first(self):
        self.games({"FBNEO": {"mystery.zip": b"x"}, "SNES": {"Chrono Trigger (USA).sfc": b"x"}})
        self.settings(sources="arcade libretro")
        self.server.services = self.arcade
        self.run_once()
        self.assertTrue(any("adb.arcadeitalia" in p for p in self.server.asked))
        self.assertColor(self.picture("SNES", "Chrono Trigger (USA).sfc"), "Chrono Trigger (USA)")

    def test_moving_and_turning_off_sources(self):
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"x"}})
        app = self.start()
        self.finished(app)
        self.presses(app, "start", "a", "a", "down", "down", "a")         # libretro, two places down
        self.presses(app, "y")                                            # and off
        self.presses(app, "b", "b")
        time.sleep(0.5)
        self.leave(app)
        self.assertIn("sources screenscraper thegamesdb -libretro arcade igdb steamgriddb\n",
                      (self.home() / "settings").read_text())

    def test_signing_in_by_phone(self):
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"x"}})
        self.phone(f'if [ "$1" = form ]; then cp "$2" {self.folder}/form-shown; echo "page 10.0.0.2 ABCD locked"; '
                   'printf "answers\\na\\tmyid\\nb\\tmysecret\\n"; else echo ready 10.0.0.2 locked; cat >/dev/null; fi')
        app = self.start()
        self.finished(app)
        self.presses(app, "start", "a", "down", "down", "down", "down", "a", "a")
        self.until(lambda: (self.home() / "accounts").exists())
        self.assertEqual((self.home() / "accounts").read_text(), "igdb_id=myid\nigdb_secret=mysecret\n")
        self.assertEqual((self.home() / "accounts").stat().st_mode & 0o777, 0o600)
        self.assertIn("secret\tb\tClient Secret", (self.folder / "form-shown").read_text())
        self.presses(app, "b", "b")
        self.finished(app)
        self.leave(app)

    def test_box_art_off_and_one_system(self):
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"x"}, "FC": {"Contra (USA).nes": b"x"}})
        self.settings(system="FC")
        self.assertEqual(self.run_once()["games"], "1")
        self.assertFalse((self.files / "SNES.pix").exists())
        self.settings(boxart="off")
        self.run_once()
        self.assertIsNone(self.picture("SNES", "Chrono Trigger (USA).sfc"))

    def test_a_run_that_is_left_goes_on_as_a_job(self):
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"x"}})
        self.server.delay = 30
        app = self.start()
        self.until(lambda: self.server.asked)
        self.leave(app)
        job = self.folder / "jobs/app-scraper"
        self.assertEqual(job.read_text(), "go\n")
        self.server.delay = 0
        asked = len(self.server.asked)
        self.auto(setting="on")                     # by itself stays out of a job's way
        self.assertEqual(len(self.server.asked), asked)
        app = self.start(env=self.by_itself(), argument="--job")
        out, err = app.process.communicate(timeout=30)
        app.end()
        self.assertEqual(app.process.returncode, 0, err)
        self.assertIn("progress ", out)
        self.assertIn("box-art-finished", (self.tools / "notice").read_text())
        self.assertColor(self.picture("SNES", "Chrono Trigger (USA).sfc"), "Chrono Trigger (USA)")

    def test_a_job_without_a_network_tries_later(self):
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"x"}})
        self.phone("exit 75")
        app = self.start(env=self.by_itself(), argument="--job")
        app.process.communicate(timeout=30)
        app.end()
        self.assertEqual(app.process.returncode, 75)

    def test_stop_leaves_no_job(self):
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"x"}})
        self.server.delay = 30
        app = self.start()
        self.until(lambda: self.server.asked)
        app.press("x")
        out, err = app.process.communicate(timeout=20)
        self.assertEqual(app.end(), 0, err)
        self.assertFalse((self.folder / "jobs/app-scraper").exists())
        self.server.delay = 0

    def test_details(self):
        """They need no network and no picture, and a picture that comes later keeps them."""
        trigger, drawn = (1995, 1, "Role-playing", "Square", "", ""), (0, 4, "", "Cafe Games", "", "")
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"1", "chrono trigger.sfc": b"2", "Nothing Drawn.sfc": b"3",
                             "Star Ocean - Blue Sphere (USA).sfc": b"4", "Twin.sfc": b"5", "Contra.sfc": b"6"}})
        self.phone("exit 69")
        app = self.start()
        self.until(lambda: self.about("SNES", "Nothing Drawn.sfc"))
        time.sleep(0.3)
        self.leave(app)
        self.assertEqual(self.server.asked, [])

        def check():
            self.assertEqual(self.about("SNES", "Chrono Trigger (USA).sfc"), trigger)
            self.assertEqual(self.about("SNES", "chrono trigger.sfc"), trigger)
            self.assertEqual(self.about("SNES", "Nothing Drawn.sfc"), drawn)
            self.assertEqual(self.about("SNES", "Star Ocean - Blue Sphere (USA).sfc")[0], 2002)
            self.assertIsNone(self.about("SNES", "Twin.sfc"))       # two games of that name: say nothing
            self.assertIsNone(self.about("SNES", "Contra.sfc"))
        check()
        self.phone("echo ready 10.0.0.2 locked; cat >/dev/null")
        self.run_once()
        check()
        self.assertColor(self.picture("SNES", "Chrono Trigger (USA).sfc"), "Chrono Trigger (USA)")
        self.assertIsNone(self.picture("SNES", "Nothing Drawn.sfc"))
        self.assertEqual(len(self.table("SNES")[0]), 6)
        before = {p.name: p.stat().st_mtime_ns for p in self.files.iterdir()}
        self.run_once()
        self.assertEqual({p.name: p.stat().st_mtime_ns for p in self.files.iterdir()}, before)

    def test_favorites_first(self):
        self.games({"GBA": {f"Game Number {i} (USA).gba": b"x" for i in range(1, 101)}})
        (self.state / "favorites.txt").write_text("system:GBA\n/storage/roms/GBA/Game Number 90 (USA).gba\n")
        (self.state / "recent.txt").write_text("/storage/roms/GBA/Game Number 80 (USA).gba\n")
        self.run_once()
        self.assertEqual({p.split("Number ")[1].split()[0] for p in self.server.asked[:8]} & {"80", "90"}, {"80", "90"})
        self.assertEqual(len(self.server.asked), 100)

    def test_own_pictures(self):
        label = bytearray(png(160, 205, (10, 200, 10)))
        self.games({"SNES": {"Super Metroid (USA).sfc": b"1", "My Hack.sfc": b"2"}, "PICO": {"celeste.p8.png": bytes(label)},
                    "Ports": {"Some Port.sh": b"#"}})
        (self.roms / "SNES/images").mkdir()
        (self.roms / "SNES/images/My Hack-image.png").write_bytes(png(64, 64, (0, 0, 255)))
        (self.roms / "SNES/images/super metroid (usa).PNG").write_bytes(png(640, 320, (0, 255, 0)))
        (self.roms / "Ports/someport").mkdir()
        (self.roms / "Ports/someport/cover.png").write_bytes(png(100, 50, (255, 0, 0), interlace=0))
        (self.roms / "Ports/someport/gameinfo.xml").write_text(
            "<gameList><game><path>./Some Port.sh</path><name>x</name><image>./someport/cover.png</image></game></gameList>")
        self.assertEqual(self.run_once()["with"], "4")
        self.assertEqual((self.phone_runs(), self.server.asked), (0, []))
        self.assertEqual(self.picture("SNES", "My Hack.sfc"), (64, 64, (0, 0, 255), "O"))
        width = 208 if try_app.W == 640 else 288
        self.assertEqual(self.picture("SNES", "Super Metroid (USA).sfc"), (width, width // 2, (0, 255, 0), "O"))
        self.assertEqual(self.picture("PICO", "celeste.p8.png")[:2], (128, 128))
        self.assertEqual(self.picture("Ports", "Some Port.sh"), (100, 50, (255, 0, 0), "O"))
        # another one in its place, and then none
        (self.roms / "SNES/images/super metroid (usa).PNG").write_bytes(png(320, 320, (255, 0, 0)))
        self.run_once()
        side = min(width, 272)
        self.assertEqual(self.picture("SNES", "Super Metroid (USA).sfc")[:3], (side, side, (255, 0, 0)))
        (self.roms / "SNES/images/super metroid (usa).PNG").unlink()
        self.run_once()
        self.assertEqual(self.picture("SNES", "Super Metroid (USA).sfc")[3], "B")

    def test_own_pictures_in_a_folder_of_another_name(self):
        # megadrive is listed as MD/.as/megadrive (docs/LIBRARY_INDEX.md): its pictures lie in it.
        self.games({"MD": {".as/megadrive/Sonic.md": b"1"}})
        images = self.roms / "MD/.as/megadrive/images"
        images.mkdir()
        (images / "Sonic-image.png").write_bytes(png(64, 64, (0, 0, 255)))
        self.assertEqual(self.run_once()["with"], "1")
        self.assertEqual(self.picture("MD", ".as/megadrive/Sonic.md"), (64, 64, (0, 0, 255), "O"))
        self.assertEqual((self.phone_runs(), self.server.asked), (0, []))

    def test_es_de_art_is_used(self):
        # Start with the folders a person copies. The indexer supplies the
        # real catalog, the favorites and the locations of the pictures.
        card = self.folder / "card"
        self.roms, self.state = card / "ROMS", card / "Bird/state"
        games = self.roms / "megadrive"
        (games / "Hacks").mkdir(parents=True)
        for name in ("Sonic.md", "Hacks/Streets.md", "Both.md", "Mix.md"):
            (games / name).write_bytes(b"game")
        source = card / "ES-DE/gamelists/megadrive/gamelist.xml"
        source.parent.mkdir(parents=True)
        source.write_text("<game><path>./Hacks/Streets.md</path><favorite>true</favorite></game>")
        media = card / "ES-DE/downloaded_media/megadrive"
        (media / "covers/Hacks").mkdir(parents=True)
        (media / "miximages").mkdir()
        (media / "covers/Sonic.png").write_bytes(png(64, 64, (0, 0, 255)))
        (media / "covers/Hacks/Streets.png").write_bytes(png(64, 64, (0, 255, 0)))
        (media / "miximages/Sonic.png").write_bytes(png(64, 64, (255, 0, 0)))
        (media / "miximages/Mix.png").write_bytes(png(64, 64, (255, 0, 0)))
        (media / "covers/Both.png").write_bytes(png(64, 64, (255, 0, 0)))
        images = games / "images"
        images.mkdir()
        (images / "Both.png").write_bytes(png(64, 64, (0, 255, 0)))     # the person's own wins
        scan = [sys.executable, "-B", ROOT / "bird-library-index.py", card]
        subprocess.run(scan, check=True)
        favorites = self.state / "favorites.txt"
        self.assertEqual(favorites.read_text(), "/storage/roms/MD/.as/megadrive/Hacks/Streets.md\n")
        # The handheld binds the folder here after scanning.
        shown = self.roms / "MD/.as/megadrive"
        shown.parent.mkdir(parents=True, exist_ok=True)
        shown.symlink_to(games, target_is_directory=True)
        self.assertEqual(self.run_once()["with"], "4")
        for name, colour in (("Sonic.md", (0, 0, 255)), ("Hacks/Streets.md", (0, 255, 0)),
                             ("Both.md", (0, 255, 0)), ("Mix.md", (255, 0, 0))):
            self.assertEqual(self.picture("MD", ".as/megadrive/" + name), (64, 64, colour, "O"), name)
        self.assertEqual((self.phone_runs(), self.server.asked), (0, []))
        favorites.write_text("")
        (games / "New.md").touch()
        subprocess.run(scan, check=True)
        self.assertEqual(favorites.read_text(), "")

    def test_art_of_a_second_card(self):
        # Each game takes the picture of its own card, also one muOS kept apart (docs/SECOND_CARD.md).
        self.games({"SNES": {"Mario.sfc": b"1", ".sd2/sfc/Mario.sfc": b"2", ".sd2/sfc/Only.sfc": b"3",
                             ".sd2/sfc/Zelda.sfc": b"4", ".sd2/sfc/Shared.sfc": b"5"}})
        for name, colour in (("images/Mario.png", (255, 0, 0)), ("images/Shared.png", (255, 0, 0)),
                             (".sd2/sfc/images/Mario-image.png", (0, 255, 0)), (".sd2/sfc/.media/Only.png", (0, 0, 255))):
            path = self.roms / "SNES" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(png(64, 64, colour))
        box = self.roms.parent / "catalogue/Nintendo SNES-SFC/box"
        box.mkdir(parents=True)
        (box / "Zelda.png").write_bytes(png(64, 64, (0, 255, 0)))
        (box / "Mario.png").write_bytes(png(64, 64, (0, 0, 255)))       # the one beside the game wins
        library = self.state.parent / "library"
        library.mkdir(exist_ok=True)
        (library / "card-art").write_text(f"SNES\t{box}\nGB\t{box}\nSNES\t/run/bird/second/card7/gone\n")
        self.assertEqual(self.run_once()["with"], "5")
        for name, colour in (("Mario.sfc", (255, 0, 0)), (".sd2/sfc/Mario.sfc", (0, 255, 0)), (".sd2/sfc/Only.sfc", (0, 0, 255)),
                             (".sd2/sfc/Zelda.sfc", (0, 255, 0)), (".sd2/sfc/Shared.sfc", (255, 0, 0))):
            self.assertEqual(self.picture("SNES", name), (64, 64, colour, "O"), name)
        self.assertEqual((self.phone_runs(), self.server.asked), (0, []))

    # ---- what goes wrong ----

    def test_bad_answers(self):
        names = {i: f"Game Number {i} (USA)" for i in range(1, 9)}
        good = png(400, 600)
        self.server.special = {names[1]: [404], names[2]: [b"<html>not a picture</html>"], names[3]: [good[:-300]],
                               names[4]: [png(7000, 10)], names[5]: [500, 200], names[6]: [404, 200],
                               names[7]: [good[:200] + b"\0\0\0" + good[203:]]}
        self.games({"GBA": {n + ".gba": b"x" for n in names.values()}})
        app = self.start()
        self.finished(app)
        result = self.leave(app)
        self.assertEqual((result["with"], result["without"], result["failed"]), ("3", "5", "0"))
        count = len(self.server.asked)
        self.assertEqual(self.run_once()["without"], "5")
        self.assertEqual(len(self.server.asked), count)     # and it isn't asked again

    def test_first_server_is_empty(self):
        """It is asked a few times, not for every game."""
        self.server.empty, self.server.delay = True, 0.02
        self.games({"GBA": {f"Game Number {i} (USA).gba": b"x" for i in range(1, 101)}})
        self.run_once()
        self.assertEqual(len([e for e in self.table("GBA")[0].values() if e[2]]), 100)
        self.assertLess(len([p for p in self.server.asked if p.count("/") == 3]), 25)

    def test_asked_to_slow_down(self):
        self.server.special = {"Game Number 1 (USA)": [429, 429, 200]}
        self.games({"GBA": {f"Game Number {i} (USA).gba": b"x" for i in range(1, 4)}})
        self.assertEqual(self.run_once()["with"], "3")

    def test_network_goes_and_comes_back(self):
        self.games({"GBA": {f"Game Number {i} (USA).gba": b"x" for i in range(1, 41)}})
        port = self.server.server_port
        self.server.delay = 0.1
        app = self.start()
        self.until(lambda: len(self.server.asked) > 10)
        self.server.shutdown()
        self.server.server_close()
        time.sleep(1.5)
        self.server = Server.__new__(Server)
        http.server.ThreadingHTTPServer.__init__(self.server, ("127.0.0.1", port), Handler)
        self.server.asked, self.server.special, self.server.delay, self.server.lock = [], {}, 0, threading.Lock()
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        app.press("a")
        self.finished(app)
        self.assertEqual(self.leave(app)["with"], "40")

    def test_certificates(self):
        """A picture comes from who it should come from, or not at all."""
        if not shutil.which("openssl"):
            self.skipTest("no openssl")
        for name in ("server", "stranger"):
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=127.0.0.1",
                            "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", self.folder / f"{name}.key",
                            "-out", self.folder / f"{name}.pem"], check=True, capture_output=True)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.folder / "server.pem", self.folder / "server.key")
        self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        self.scheme = "https"
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"x"}})
        app = self.start(env={"BIRD_CERTIFICATES": str(self.folder / "stranger.pem")})
        self.until(lambda: self.phone_runs())
        time.sleep(3)
        self.leave(app)
        self.assertEqual(self.server.asked, [])
        self.assertIsNone(self.picture("SNES", "Chrono Trigger (USA).sfc"))
        app = self.start(env={"BIRD_CERTIFICATES": str(self.folder / "server.pem")})
        self.finished(app)
        self.leave(app)
        self.assertIsNotNone(self.picture("SNES", "Chrono Trigger (USA).sfc"))

    def test_no_wifi_yet(self):
        self.games({"SNES": {"Chrono Trigger (USA).sfc": b"1"}})
        self.phone(f"[ -e {self.folder}/joined ] || exit 78\necho ready 10.0.0.2 open; cat >/dev/null")
        screen = self.folder / "wifi-screen"
        screen.write_text(f"#!/bin/sh\n[ \"$1\" = --wifi ] && touch {self.folder}/joined\n")
        screen.chmod(0o755)
        app = self.start()
        self.until(lambda: self.phone_runs() == 1)
        time.sleep(0.5)
        app.press("a")
        self.finished(app)
        self.assertEqual(self.leave(app)["with"], "1")
        for status in (69, 75):
            shutil.rmtree(self.files)
            self.files.mkdir()
            self.phone(f"exit {status}")
            app = self.start()
            time.sleep(0.7)
            self.assertEqual(self.leave(app)["with"], "0")

    def test_leaving_at_once_keeps_what_is_done(self):
        self.games({"GBA": {f"Game Number {i} (USA).gba": b"x" for i in range(1, 301)}})
        self.server.delay = 0.05
        app = self.start()
        self.until(lambda: len(self.server.asked) > 40)
        began = time.monotonic()
        done = int(self.leave(app)["with"])
        self.assertLess(time.monotonic() - began, 2)
        self.assertGreater(done, 20)
        self.assertEqual(sum(1 for e in self.table("GBA")[0].values() if e[2]), done)
        self.server.delay, before = 0, len(self.server.asked)
        self.assertEqual(self.run_once()["with"], "300")
        self.assertEqual(len(self.server.asked) - before, 300 - done)

    def test_power_cut(self):
        """Killed at any moment, and with torn files: nothing wrong is ever shown."""
        self.games({"GBA": {f"Game Number {i} (USA).gba": b"x" for i in range(1, 301)}})
        self.server.delay = 0.02
        for pause in (0.3, 1.0, 2.3):
            app = self.start()
            time.sleep(pause)
            app.process.kill()
            process_communicate(app.process, "killed scraper fixture output")
            app.end()
            self.check_all()
        self.server.delay = 0
        self.run_once()
        self.assertEqual(self.check_all(), 300)
        newest = self.table("GBA")[1]
        for damage in ("tail", "middle", "empty", "pixels"):
            data = bytearray(newest.read_bytes())
            pix = self.files / "GBA.pix"
            if damage == "tail":
                newest.write_bytes(data[:len(data) // 2])
            elif damage == "middle":
                data[len(data) // 2] ^= 1
                newest.write_bytes(data)
            elif damage == "empty":
                newest.write_bytes(b"")
            else:
                os.truncate(pix, pix.stat().st_size // 2)
            self.assertEqual(self.run_once()["with"], "300", damage)
            self.assertEqual(self.check_all(), 300, damage)
            newest = self.table("GBA")[1]

    def check_all(self):
        shown = 0
        for i in range(1, 301):
            picture = self.picture("GBA", f"Game Number {i} (USA).gba")
            if picture:
                self.assertColor(picture, f"Game Number {i} (USA)")
                shown += 1
        return shown

    def test_full_card(self):
        self.games({"GBA": {f"Game Number {i} (USA).gba": b"x" for i in range(1, 41)}})

        def small():
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE, (1 << 21, 1 << 21))   # the panel file needs 1.4 MB
        app = self.start(preexec_fn=small)
        self.until(lambda: len(self.server.asked) >= 25)
        time.sleep(1)
        self.assertGreater(int(self.leave(app)["with"]), 10)
        self.assertGreater(self.check_all(), 10)
        self.assertEqual(self.run_once()["with"], "40")

    def test_nothing_to_work_with(self):
        app = self.start()          # no catalogue yet
        time.sleep(0.5)
        self.assertEqual(self.leave(app), {})
        path = self.state / "library.catalog"
        os.mkfifo(path)
        app = self.start()
        self.until(lambda: struct.pack("<I", 0x272727) * 10 in app.pixels(), seconds=6)
        self.assertEqual(self.leave(app), {})
        path.unlink()
        self.games({})
        app = self.start()
        time.sleep(0.5)
        self.assertEqual(self.leave(app)["games"], "0")

    # ---- the reader ----

    def test_reader_needs_nothing(self):
        source = self.folder / "reader.c"
        source.write_text('''#include "bird-art.h"
int use(const void *t, unsigned long long n, unsigned *to, const void *b) {
    const struct art_entry *e = art_check(t, n) ? art_find(t, art_hash("/storage/roms/GBA/x.gba")) : 0;
    if (e) art_draw(to, 720, b, e->width, e->height);
    return e && art_offset(e, 1) > 0;
}
''')
        subprocess.run([CC, "-std=c11", "-Wall", "-Wextra", "-Werror", "-Wno-parentheses", "-ffreestanding", "-nostdlib",
                        "-O2", "-c", "-I", APP, source, "-o", self.folder / "reader.o"], check=True)
        needed = subprocess.run(["nm", "-u", self.folder / "reader.o"], capture_output=True, text=True, check=True).stdout
        self.assertEqual(needed.split(), [])


if __name__ == "__main__":
    host_beside.main()  # Most of it waits for the app, each with a card and a server of its own.
