#!/usr/bin/env python3
"""The in-game menu's own program (apps/game-menu): its rows, its answers, the lock and
the way out. A stand-in plays the host. Needs Linux and a compiler."""
import os
import pathlib
import re
import shutil
import signal
import socket
import struct
import subprocess
from host_wait import process_wait
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "apps/kit"))
from try_app import H, KEYS, W, png  # noqa: E402

CC = shutil.which("clang") or shutil.which("gcc")
SAVE = ("save", "SAVE STATE", "0", "k<", "THIS SLOT IS EMPTY")
LOAD = ("load", "LOAD STATE", "0", "k<x", "NOTHING SAVED HERE")
RESET = ("reset", "RESTART GAME", "", "!", "UNSAVED PROGRESS WILL BE LOST")
SETTINGS = ("settings", "ALL SETTINGS", "", "", "EVERYTHING ELSE")
ROWS = [SAVE, LOAD, RESET, SETTINGS]


WHOLE = ["show", "0", "0", "720", "480"]


def scraper_files(folder, system, pictures):
    """The scraper's two files for one system (apps/scraper/bird-art.h). pictures:
    path, width, height and a function giving the colour of a pixel."""
    def bc1(w, h, colour):
        out = bytearray()
        pack = lambda c: (c[0] >> 3) << 11 | (c[1] >> 2) << 5 | c[2] >> 3
        for y in range(0, h, 4):
            for x in range(0, w, 4):
                block = [colour(min(x + c, w - 1), min(y + r, h - 1)) for r in range(4) for c in range(4)]
                low, high = min(block, key=sum), max(block, key=sum)
                a, b = pack(high), pack(low)
                if a < b:
                    a, b, low, high = b, a, high, low
                bits = 0
                for i, c in enumerate(block):
                    far = lambda o: sum((p - q) ** 2 for p, q in zip(c, o))
                    mix = [high, low, [(2 * p + q) // 3 for p, q in zip(high, low)],
                           [(p + 2 * q) // 3 for p, q in zip(high, low)]]
                    bits |= (min(range(4), key=lambda n: far(mix[n])) if a != b else 0) << 2 * i
                out += struct.pack("<HHI", a, b, bits)
        return bytes(out)

    def mixed(value, word):
        value = (value ^ word) * 1099511628211 & (1 << 64) - 1
        return value ^ value >> 32

    entries, pix = [], bytearray(512)
    for path, w, h, colour in pictures:
        game = 14695981039346656037
        for byte in str(path).encode():
            game = (game ^ byte) * 1099511628211 & (1 << 64) - 1
        entries.append((game, struct.pack("<QQIHHB3sI", game, game, len(pix) // 512, w, h, ord("B"), b"", 0)))
        pix += bc1(w, h, colour) + bc1((w + 3) // 4, (h + 3) // 4, lambda x, y: colour(min(x * 4, w - 1), min(y * 4, h - 1)))
        pix += bytes(-len(pix) % 512)
    body = b"".join(entry for _, entry in sorted(entries))
    total = 14695981039346656037 ^ 1 ^ len(entries) << 32
    for i in range(0, len(body), 8):
        total = mixed(total, struct.unpack_from("<Q", body, i)[0])
    pathlib.Path(folder).mkdir(parents=True, exist_ok=True)
    (pathlib.Path(folder) / f"{system}.a").write_bytes(
        struct.pack("<QQQII", 0x3154524144524942, 1, total, len(entries), 0) + body)
    (pathlib.Path(folder) / f"{system}.pix").write_bytes(pix)


def build(work, guide):
    program = work / ("with-guide" if guide else "without-guide")
    more = [ROOT / "apps/guide/guide.c"] if guide else ["-DMENU_NO_GUIDE"]
    subprocess.run([CC, "-O1", "-std=gnu11", "-Wall", "-Wextra", "-Werror", f"-I{ROOT / 'apps/kit'}", "-o", program,
                    ROOT / "apps/game-menu/game-menu.c", f"-I{ROOT}/tools/system", f'-DBIRD_MUSIC_RUN="{work}/run"',
                    f'-DBIRD_PERF_ROOT="{work}/perf"', f'-DBIRD_RUN="{work}/perf/run"', *more, ROOT / "apps/kit/bird-kit.c",
                    ROOT / "apps/kit/qrcodegen.c", ROOT / "apps/notes/notes.c", f"-I{ROOT / 'tools/phone'}",
                    ROOT / "apps/patches/patches.c", "-lm"], check=True)
    return program


class Host:
    """What a program that shows a game does: a picture, a socket, rows."""

    def __init__(self, program, game="", rows=ROWS, straight=False, lock=False, waits=False):
        self.folder = pathlib.Path(tempfile.mkdtemp(prefix="bird-menu-"))
        self.panel = os.memfd_create("panel")
        os.truncate(self.panel, W * H * 4)
        self.socket, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.socket.settimeout(5)
        os.mkfifo(self.folder / "pad")
        self.pad = os.open(self.folder / "pad", os.O_RDWR)
        self.keys = self.folder / "keys"
        self.keys.touch()
        (self.folder / "media/READ/Guides").mkdir(parents=True)
        if lock:
            (self.folder / "lock").write_text("kids\n")
        self.environment = {
            **os.environ, "KIT_PAD": str(self.folder / "pad"), "KIT_RUN": str(self.folder),
            "KIT_LIGHT": str(self.folder / "light"), "KIT_DIMMING": str(self.folder / "dimming"),
            "BIRD_LOCK": str(self.folder / ("lock/mode" if lock == "error" else "lock")), "MENU_KEYS": str(self.keys),
            "BIRD_MEDIA": str(self.folder / "media"), "BIRD_GUIDE_STATE": str(self.folder / "places"),
            "BIRD_GUIDE_SHARE": str(self.folder),
            "MENU_SCOPE": str(self.folder / "scope"), "MENU_ROMS": str(self.folder / "roms"),
            "MENU_ART": str(self.folder / "art")}
        self.switch()
        self.program, self.theirs, self.start = program, theirs, (game, rows, straight, waits)

    def open(self):
        # The two numbers are fixed, so a small step in between puts them there.
        code = ("import os,sys;p,s=int(sys.argv[1]),int(sys.argv[2]);p,s=os.dup(p),os.dup(s);"
                "a=os.dup(p) if p in(3,4) else p;b=os.dup(s) if s in(3,4) else s;"
                "os.dup2(a,3);os.dup2(b,4);os.closerange(5,64);os.execv(sys.argv[3],sys.argv[3:])")
        self.process = subprocess.Popen(
            [sys.executable, "-c", code, str(self.panel), str(self.theirs.fileno()), str(self.program)],
            env=self.environment, pass_fds=(self.panel, self.theirs.fileno()))
        self.theirs.close()
        game, rows, straight, waits = self.start
        if waits:
            self.send("wait")
        if game:
            self.send("game", game)
        if straight:
            self.send("guide")
        self.rows(rows)
        return self

    def switch(self, *names):
        """What bird-scope would answer: the games for the switcher, or a refusal."""
        lines = "".join(f"{name}\\t{self.folder}/roms/GB/{name}.gb\\n" for name in names)
        script = self.folder / "scope"
        if names:
            lines = "a" * 32 + "\\n" + lines
        script.write_text(f'#!/bin/sh\necho "$1 $2" >>{self.folder}/scope.log\n'
                          f'[ "$1" = switch-list ] || exit 0\nprintf "{lines}"\nexit {0 if names else 1}\n')
        script.chmod(0o755)

    def asked(self):
        log = self.folder / "scope.log"
        return log.read_text().split("\n")[:-1] if log.exists() else []

    def picked(self):
        """The path chosen, checking what stands before it."""
        pick = self.folder / "switch-pick"
        if not pick.exists():
            return None
        front, when, path = pick.read_text().split("\n")[:3]
        assert front == "a" * 32 and 0 <= time.clock_gettime(time.CLOCK_BOOTTIME) * 1000 - int(when) < 5000
        return path

    def send(self, *fields):
        self.socket.send("\t".join(fields).encode())

    def rows(self, rows):
        for row in rows:
            self.send("row", *row)
        self.send("go")

    def hear(self):
        """The next answer, [] when the menu is gone."""
        text = self.socket.recv(1024).decode()
        return text.split("\t") if text else []

    def press(self, *names):
        for name in names:
            for value in (1, 0):
                os.write(self.pad, struct.pack("<qqHHi", 0, 0, 1, KEYS[name], value) + bytes(24))
            time.sleep(0.03)

    def pixels(self):
        return os.pread(self.panel, W * H * 4, 0)

    def shot(self, path):
        png(path, self.pixels())

    def injected(self, *held):
        """The keys the menu presses, as others hear them: the kernel passes on
        changes only, so not the press of a button that is down already."""
        down, heard = set(held), []
        for i in range(0, self.keys.stat().st_size, 24):
            kind, code, value = struct.unpack("<qqHHi", self.keys.read_bytes()[i:i + 24])[2:]
            if kind == 1 and (code in down) != bool(value):
                heard.append((code, value))
                (down.add if value else down.discard)(code)
        return heard

    def end(self):
        self.socket.close()
        try:
            return self.process.wait(3)
        except subprocess.TimeoutExpired:
            self.process.kill()
            process_wait(self.process, "killed game menu fixture exit")
            return None
        finally:
            os.close(self.pad)
            os.close(self.panel)
            shutil.rmtree(self.folder)


class Menu(unittest.TestCase):
    guide = False

    def open(self, **options):
        host = Host(PROGRAMS[self.guide], **options).open()
        self.addCleanup(lambda: host.process.poll() is None and host.process.kill())
        return host

    def ready(self, **options):
        host = self.open(**options)
        self.box(host)
        return host

    def box(self, host, width=440):
        """The menu's own box, in the middle of the panel."""
        word, *part = host.hear()
        x, y, w, h = map(int, part)
        self.assertEqual((word, w, x, y), ("show", width, (W - w) // 2, (H - h) // 2))
        self.assertLessEqual(h, H)

    def test_goes_away_without_a_word(self):
        for button in ("b", "menu", "a"):       # a: CONTINUE is the first row
            host = self.ready()
            host.press(button)
            self.assertEqual(host.hear(), [])
            self.assertEqual(host.injected(), [])
            self.assertEqual(host.end(), 0)

    def test_drawn_ahead_it_takes_nothing_before_the_release(self):
        """Menu is still down: the game has the buttons, and may never get this menu."""
        host = self.ready(waits=True)
        picture = host.pixels()
        twice = host.folder / "menu-twice"
        twice.write_text("1")
        host.press("down", "a", "b", "menu")    # for the game
        self.assertEqual(host.pixels(), picture)
        self.assertTrue(twice.exists())
        host.send("now")
        time.sleep(0.05)
        self.assertEqual(host.pixels(), picture)
        self.assertFalse(twice.exists())
        host.press("down", "right")             # and these for the menu, from its first row
        self.assertEqual(host.hear(), ["right", "save"])
        host.rows(ROWS)
        host.press("b")
        self.assertEqual(host.hear(), [])
        self.assertEqual((host.injected(), host.end()), ([], 0))
        host = self.ready(waits=True)           # it was another button's
        host.press("a")
        host.socket.close()
        self.assertEqual((host.process.wait(3), host.injected()), (0, []))
        host.end()

    def test_a_second_tap_after_a_menu_drawn_ahead(self):
        host = self.ready(waits=True)
        host.switch(*self.GAMES)
        time.sleep(0.4)                         # longer than a second tap may take
        host.send("now")
        time.sleep(0.05)
        host.press("menu")
        self.switcher(host)
        host.press("b")
        host.end()

    def test_music_that_plays_on(self):
        """The keeper's status file makes the rows; a press tells it (docs/MUSIC.md)."""
        run = PROGRAMS[self.guide].parent / "run"
        run.mkdir(exist_ok=True)
        now, path = run / "music.now", run / "music.sock"
        now.write_text("playing\nSome song\n40\nquieter\n/x.mp3\n")
        path.unlink(missing_ok=True)
        keeper = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        keeper.bind(str(path))
        keeper.settimeout(5)
        self.addCleanup(lambda: (keeper.close(), now.unlink(), path.unlink()))
        host = self.ready()
        def told(*presses):
            host.press(*presses)
            return keeper.recv(100).decode()
        self.assertEqual(told(*["down"] * (len(ROWS) + 1), "a"), "toggle")
        self.assertEqual(told("down", "a"), "next")
        self.assertEqual(told("down", "right"), "up-volume")
        self.assertEqual(told("left"), "down-volume")
        self.assertEqual(told("down", "right"), "games")
        self.assertEqual(told("left"), "games")     # back is twice forwards
        self.assertEqual(keeper.recv(100).decode(), "games")
        host.press("b")
        self.assertEqual(host.end(), 0)

    def test_picks_and_values(self):
        host = self.ready(game="/storage/roms/GB/Tetris (World).gb")
        host.press("down", "right")
        self.assertEqual(host.hear(), ["right", "save"])
        host.rows([(*SAVE[:2], "1", *SAVE[3:]), LOAD, RESET, SETTINGS])
        host.press("left")
        self.assertEqual(host.hear(), ["left", "save"])
        host.rows(ROWS)
        host.press("a")
        self.assertEqual(host.hear(), ["pick", "save"])
        self.assertEqual(host.hear(), [])
        self.assertEqual(host.end(), 0)

    def test_nothing_there_and_asking_twice(self):
        host = self.ready()
        host.press("down", "down", "a")         # LOAD STATE, with nothing saved
        host.press("down", "a", "down", "up", "a")
        with self.assertRaises(TimeoutError):
            host.socket.settimeout(0.3)
            host.hear()
        host.press("a")
        self.assertEqual(host.hear(), ["pick", "reset"])
        host.end()

    def test_power_mode(self):
        """Changed in the running game at once, and kept in this game's line."""
        root = PROGRAMS[self.guide].parent / "perf"
        shutil.rmtree(root, ignore_errors=True)
        cpu = root / "sys/devices/system/cpu/cpufreq/policy0"
        gpu = root / "sys/devices/platform/soc/1800000.gpu/devfreq/1800000.gpu/governor"
        state = root / "storage/bird-data/Bird/state"
        for folder in (cpu, gpu.parent, state, root / "run"):
            folder.mkdir(parents=True)
        (cpu / "scaling_max_freq").write_text("1416000\n")
        (cpu / "cpuinfo_max_freq").write_text("1416000\n")
        (cpu / "scaling_available_frequencies").write_text("480000 720000 1008000 1104000 1200000 1320000 1416000 \n")
        gpu.write_text("simple_ondemand\n")
        game = "/storage/roms/GB/Tetris.gb"
        choices = state / "play-choices"
        others = "system:GB\t-\tbalanced\n/storage/roms/GB/Other.gb\tmgba\tsaver\textras\n"
        choices.write_text(others + f"{game}\tmgba\t-\tfastest\n")
        host = Host(PROGRAMS[self.guide], game=game)
        host.environment.update(BIRD_PERF_CHOICE="balanced", BIRD_PROVIDER_CORE="gambatte")
        host.open()
        self.addCleanup(lambda: host.process.poll() is None and host.process.kill())
        self.box(host)
        host.press(*["down"] * (len(ROWS) + 1))
        for button, mode, top in (("right", "performance", "1416000"), ("a", "saver", "1008000"),
                                  ("right", "balanced", "1416000"), ("left", "saver", "1008000"),
                                  ("left", "performance", "1416000")):
            before = host.pixels()
            host.press(button)
            want = others + f"{game}\tmgba\t{mode}\tfastest\n"
            for _ in range(100):
                if choices.read_text() == want and host.pixels() != before:
                    break
                time.sleep(0.02)
            self.assertEqual(choices.read_text(), want)
            self.assertEqual((cpu / "scaling_max_freq").read_text().split("\n")[0], top)
            self.assertEqual(gpu.read_text(), "simple_ondemand\n")     # not while the menu is up
            self.assertNotEqual(host.pixels(), before)
        self.assertEqual((root / "run/perf.state").read_text(), "version=1 cpu=1 gpu=simple_ondemand live=1\n")
        host.press("b")
        word = host.hear()
        while word[:1] == ["show"]:
            word = host.hear()
        self.assertEqual(word, [])
        self.assertEqual(host.end(), 0)
        for _ in range(200):    # the game goes on: now the graphics
            if gpu.read_text().startswith("performance"):
                break
            time.sleep(0.02)
        self.assertEqual(gpu.read_text().split("\n")[0], "performance")

        # A game with no line yet, and a heavy one: no Saver to offer.
        choices.unlink()
        host = Host(PROGRAMS[self.guide], game=game)
        host.environment.update(BIRD_PERF_CHOICE="", BIRD_PROVIDER_CORE="mupen64plus_next")
        host.open()
        self.addCleanup(lambda: host.process.poll() is None and host.process.kill())
        self.box(host)
        host.press(*["down"] * (len(ROWS) + 1))
        for button, mode in (("right", "performance"), ("right", "balanced"), ("left", "performance")):
            host.press(button)
            for _ in range(100):
                if choices.exists() and choices.read_text() == f"{game}\t-\t{mode}\n":
                    break
                time.sleep(0.02)
            self.assertEqual(choices.read_text(), f"{game}\t-\t{mode}\n")
        self.assertEqual(host.end(), 0)

    def test_dpad_as_stick(self):
        """The row is ours: it writes the pad's mode itself and the menu stays."""
        host = Host(PROGRAMS[self.guide])
        mode = host.folder / "dpad_stick"
        mode.write_text("0\n")
        host.environment["MENU_DPAD"] = str(mode)
        host.open()
        self.addCleanup(lambda: host.process.poll() is None and host.process.kill())
        self.box(host)
        host.press(*["down"] * (len(ROWS) + 1))
        for button, want in (("a", "1\n"), ("right", "0\n"), ("left", "1\n")):
            before = host.pixels()
            host.press(button)
            for _ in range(100):
                if mode.read_text() == want and host.pixels() != before:
                    break
                time.sleep(0.02)
            self.assertEqual(mode.read_text(), want)
            self.assertNotEqual(host.pixels(), before)
        host.press("b")
        word = host.hear()
        while word[:1] == ["show"]:
            word = host.hear()
        self.assertEqual(word, [])
        self.assertEqual(host.end(), 0)

    def test_no_row_twice(self):
        rows = re.findall(r'menu_row\(m, "([^"]+)"', (ROOT / "tools/system/bird-menu.h").read_text())
        self.assertIn("zoom", rows)
        self.assertEqual(rows.count("zoom"), 1)

    def grabbing(self):
        """The pad here is a pipe, which has no grab. What the kernel says is down stands in a file."""
        host = Host(PROGRAMS[self.guide])
        shim = host.folder / "grab.so"
        shim.with_suffix(".c").write_text(
            "#include <fcntl.h>\n#include <stdarg.h>\n#include <stdlib.h>\n#include <sys/ioctl.h>\n#include <linux/input.h>\n"
            "#include <sys/syscall.h>\n#include <unistd.h>\nint ioctl(int fd, unsigned long what, ...) { va_list a; va_start(a, what);"
            " void *p = va_arg(a, void *); va_end(a); if (what == EVIOCGRAB || what == EVIOCSCLOCKID) return 0;"
            " if ((what >> 8 & 0xff) == 'E' && (what & 0xff) == 0x18) { int f = open(getenv(\"DOWN\"), O_RDONLY);"
            " if (f >= 0) { if (read(f, p, _IOC_SIZE(what)) < 0) {} close(f); } return 0; }"
            " return (int)syscall(SYS_ioctl, fd, what, p); }\n")
        subprocess.run([CC, "-shared", "-fPIC", "-o", shim, shim.with_suffix(".c")], check=True)
        host.environment.update(LD_PRELOAD=str(shim), DOWN=str(host.folder / "down"))
        return host

    def test_a_press_while_it_closes_is_the_games(self):
        """Select + Start in the moment B closes the menu: the menu alone has the buttons
        still, so nobody else heard of them. B itself stays the menu's."""
        for down, asleep, said in (((304, 314, 315), False, [(314, 0), (315, 0), (314, 1), (315, 1)]),
                                   ((304, 305), False, [(305, 0), (305, 1)]),
                                   ((304,), False, []), ((), False, []), ((304, 314, 315), True, [])):
            host = self.grabbing().open()
            self.addCleanup(lambda h=host: h.process.poll() is None and h.process.kill())
            self.box(host)
            bits = bytearray(96)
            for code in down:
                bits[code // 8] |= 1 << code % 8
            (host.folder / "down").write_bytes(bits)
            if asleep:
                (host.folder / "standby.state").touch()
                host.process.terminate()
            else:
                os.write(host.pad, struct.pack("<qqHHi", 0, 0, 1, 304, 1) + bytes(24))
            self.assertEqual(host.hear(), [])
            self.assertEqual(host.injected(*down), said, (down, asleep))
            host.end()

    def test_a_bag_presses_nothing(self):
        """Standby can't take the buttons from a menu that has them alone, and its
        presses arrive at the wake: none may act, whatever was held."""
        host = self.grabbing()
        host.open()
        self.addCleanup(lambda: host.process.poll() is None and host.process.kill())
        self.box(host)
        state = host.folder / "standby.state"
        state.touch()
        host.press("down", "right", "a", "b")
        os.write(host.pad, struct.pack("<qqHHi", 0, 0, 1, 314, 1) + bytes(24))
        host.press("start")
        with self.assertRaises(TimeoutError):
            host.socket.settimeout(0.3)
            host.hear()
        self.assertEqual(host.injected(), [])
        state.unlink()
        host.press("down", "right")             # awake again, and still at the first row
        self.assertEqual(host.hear(), ["right", "save"])
        host.end()

    def test_quit_is_select_and_start(self):
        chord = [(314, 1), (315, 1), (315, 0), (314, 0)]
        host = self.ready()
        host.press("up", "a")
        self.assertEqual(host.hear(), ["quit", ""])
        self.assertEqual(host.hear(), [])
        self.assertEqual(host.injected(), chord)
        host.end()
        host = self.ready()                     # and the buttons themselves
        os.write(host.pad, struct.pack("<qqHHi", 0, 0, 1, 314, 1) + bytes(24))
        host.press("start")
        self.assertEqual(host.hear(), ["quit", ""])
        self.assertEqual(host.hear(), [])
        self.assertEqual(host.injected(314, 315)[-4:], chord)
        host.end()

    def test_a_game_that_ends_is_not_seen_or_heard_again(self):
        """RetroArch's side, with one that only writes down what it is asked."""
        work = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        shutil.copy(ROOT / "tools/system/bird-menu.h", work)        # without its neighbors, whose rows need RetroArch
        shutil.copy(ROOT / "apps/game-menu/game-menu.h", work / "bird-game-menu.h")
        subprocess.run([CC, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
                        f'-DMENU_PROGRAM="{work}/host"', f"-I{work}", "-o", work / "host",
                        ROOT / "kernel/rocknix/tests/check-game-menu-host.c"], check=True)
        def ways(how):
            *steps, took = subprocess.run([work / "host", how], check=True, capture_output=True, text=True).stdout.split()
            self.assertEqual(steps[:3], ["still", "quiet", "show"])
            return steps[3:], int(took)
        self.assertEqual(ways("close")[0], ["hide", "sound"])
        self.assertEqual(ways("save")[0], ["hide", "sound", "save"])
        self.assertEqual(ways("fast")[0], ["hide", "sound", "faster"])      # runloop.c reads it, bird-menu.patch
        self.assertEqual(ways("end")[0], ["over"])          # Select and Start, or a power off
        self.assertEqual(ways("quit")[0], ["over"])         # the menu's own Quit
        steps, took = ways("nothing")                       # nobody ends it: the game goes on
        self.assertEqual(steps, ["hide", "sound"])
        self.assertGreaterEqual(took, 500)
        # ALL SETTINGS, B on its first page: RetroArch's menu closes and ours opens on that row.
        steps, _ = ways("settings")
        steps.remove("settings")            # the row the menu was told to open on
        self.assertEqual(steps, ["hide", "sound", "toggle", "toggle", "deep0", "first1", "again0",
                                 "still", "quiet", "frame", "frame", "show", "hide", "sound"])
        error = subprocess.run([work / "host", "settings"], check=True, capture_output=True, text=True,
                               env={**os.environ, "MENU_TEST_LOCK": str(work / "host/lock")}, timeout=10)
        self.assertNotIn("toggle", error.stdout.split())

    def test_the_menu_is_drawn_before_menu_is_let_go(self):
        work = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        shutil.copy(ROOT / "tools/system/bird-menu.h", work)
        shutil.copy(ROOT / "apps/game-menu/game-menu.h", work / "bird-game-menu.h")
        subprocess.run([CC, "-std=gnu11", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function", "-pthread",
                        "-fsanitize=thread", f'-DMENU_PROGRAM="{work}/host"', f'-DBIRD_MENU_NOW="bird-test-{os.getpid()}"',
                        f"-I{work}", "-o", work / "host", ROOT / "kernel/rocknix/tests/check-game-menu-host.c"], check=True)
        def way(then, what="close"):
            out = subprocess.run([work / "host", then, what], check=True, capture_output=True, text=True, timeout=10)
            self.assertNotIn("WARNING", out.stderr)
            steps = out.stdout.split()
            self.assertEqual(steps.pop(), "heard0")         # nobody waits any more
            self.assertEqual(steps.pop(), "left0")          # and no program is left
            self.assertEqual(steps.pop(0), "up0")           # the game is not stopped, no sound is
            return steps
        # Seen before the main loop hears of it, and it takes the buttons at the same moment.
        steps = way("tap")
        self.assertCountEqual(steps[:3], ["heard1", "now", "show"])
        self.assertEqual(steps[3:], ["loop", "still", "quiet", "hide", "sound"])
        # Another button: nothing was ever seen.
        self.assertEqual(way("no"), ["hide", "loop"])
        self.assertEqual(way("guide"), ["hide", "loop", "still", "quiet", "show", "hide", "sound"])
        # The word to the thread got lost, or the program is still drawing: as before.
        steps = way("lost")
        self.assertEqual([step for step in steps if step != "now"], ["loop", "show", "still", "quiet", "hide", "sound"])
        self.assertIn("now", steps)
        steps = way("tap", "slow")
        self.assertEqual([step for step in steps if step != "now"], ["heard1", "loop", "still", "quiet", "show", "hide", "sound"])
        # It died: a new one.
        self.assertEqual(way("tap", "dies")[-6:], ["hide", "still", "quiet", "show", "hide", "sound"])
        # A frame or the performance display lies on the plane: nothing is drawn ahead.
        self.assertEqual(way("taken"), ["heard0", "loop", "still", "quiet", "show", "hide", "sound"])

    def test_the_game_is_heard_again_however_a_video_window_ends(self):
        work = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in ("bird-menu.h", "bird-pip.h", "bird-player.h"):
            shutil.copy(ROOT / "tools/system" / name, work)
        shutil.copy(ROOT / "apps/game-menu/game-menu.h", work / "bird-game-menu.h")
        def ways(how):
            subprocess.run([CC, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
                            f'-DMENU_PROGRAM="{work}/host"', f'-DBIRD_PIP_PROGRAM="{work}/host"',
                            f'-DBIRD_PIP_FILE="{work}/pip"', f"-I{work}", "-o", work / "host",
                            ROOT / "kernel/rocknix/tests/check-game-menu-host.c"], check=True)
            (work / "pip").unlink(missing_ok=True)
            out = subprocess.run([work / "host", "window", how], check=True, capture_output=True, text=True, timeout=10)
            return [word for word in out.stdout.split() if word[-1].isdigit()]
        self.assertEqual(ways("refuses"), ["mute1", "mute0", "wanted0"])
        self.assertEqual(ways("crashes"), ["mute1", "mute0", "wanted0"])
        # The in-game menu can't open over a window: the video doesn't wait for one.
        self.assertEqual(ways("stays"), ["mute1", "mute1", "covered0", "mute0", "wanted0"])

    GAMES = ("BIRD QUEST (USA)", "TOWER", "MOON GARDEN")
    CHORD = [(316, 1), (314, 1), (314, 0), (316, 0)]  # Menu held, Select tapped

    def switcher(self, host):
        self.box(host, 720)

    def chosen(self, host):
        """After A: the menu says it leaves, the card grows, and the menu is gone."""
        parts = []
        while part := host.hear():
            parts.append(part)
        self.assertEqual(parts, [["leaving", ""], ["show", "0", "0", "720", "480"]])

    def test_a_second_tap_is_the_switcher(self):
        host = self.ready()
        host.switch(*self.GAMES)
        host.press("menu")
        self.switcher(host)
        self.assertEqual(host.asked(), ["switch-list "])
        time.sleep(0.4)                         # resting on a game reads it ahead
        self.assertEqual(host.asked()[1:], [f"switch-warm {host.folder}/roms/GB/{self.GAMES[0]}.gb"])
        host.press("right", "right", "right", "a")           # the third one only gives
        self.chosen(host)
        self.assertEqual(host.picked(), f"{host.folder}/roms/GB/MOON GARDEN.gb")
        self.assertEqual(host.injected(), self.CHORD)
        host.end()

    def test_up_closes_the_game_under_the_menu(self):
        host = Host(PROGRAMS[self.guide], game="/r/GB/Moss.gb").open()
        self.addCleanup(lambda: host.process.poll() is None and host.process.kill())
        self.box(host)
        host.switch(*self.GAMES)
        host.press("menu")
        self.switcher(host)
        host.press("up")                        # an earlier game is not open: nothing
        host.press("left", "up")                # the one under the menu
        self.assertEqual(host.hear(), ["quit", ""])
        self.assertEqual(host.hear(), [])
        self.assertEqual((host.picked(), host.injected()), (None, [(314, 1), (315, 1), (315, 0), (314, 0)]))
        host.end()

    def test_the_game_under_the_menu_is_gone_back_to(self):
        host = Host(PROGRAMS[self.guide], game="/r/GB/Moss.gb").open()
        self.addCleanup(lambda: host.process.poll() is None and host.process.kill())
        self.box(host)
        host.switch(*self.GAMES)
        host.press("menu")
        self.switcher(host)
        host.press("left", "a")
        self.assertEqual(host.hear(), [])
        self.assertEqual((host.picked(), host.injected()), (None, []))
        host.end()

    def music(self):
        """Music that plays on, and the keeper that hears what it is told."""
        run = PROGRAMS[self.guide].parent / "run"
        run.mkdir(exist_ok=True)
        now, path = run / "music.now", run / "music.sock"
        now.write_text("playing\nSome song\n40\nquieter\n/x.mp3\n")
        path.unlink(missing_ok=True)
        keeper = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        keeper.bind(str(path))
        keeper.settimeout(5)
        self.addCleanup(lambda: (keeper.close(), now.unlink(), path.unlink()))
        return keeper

    def test_music_has_a_card_that_up_closes(self):
        keeper = self.music()
        host = self.ready()
        host.switch(*self.GAMES)
        host.press("menu")
        self.switcher(host)
        host.press("left", "a")                 # left of the earlier games
        self.assertEqual(keeper.recv(100), b"toggle")
        host.press("up")
        self.assertEqual(keeper.recv(100), b"stop")
        host.press("a")                         # the earlier game took its place
        self.chosen(host)
        self.assertEqual(host.picked(), f"{host.folder}/roms/GB/{self.GAMES[0]}.gb")
        host.end()

    def test_music_alone_brings_the_switcher(self):
        keeper = self.music()
        host = self.ready()
        (host.folder / "game-switch").touch()
        host.press("menu")
        self.switcher(host)
        host.press("up")
        self.assertEqual(keeper.recv(100), b"stop")
        self.assertEqual(host.hear(), [])       # no card is left
        host.end()

    def test_a_choice_that_can_not_be_asked_for_is_taken_back(self):
        host = self.ready()
        host.switch(*self.GAMES)
        host.keys.unlink()
        host.keys.mkdir()                       # nothing can be written there
        host.press("menu")
        self.switcher(host)
        host.press("a")
        self.assertEqual(host.hear(), [])
        self.assertEqual(host.process.wait(5), 0)
        self.assertEqual((host.picked(), (host.folder / "switch-pick.new").exists()), (None, False))
        host.end()

    def test_a_choice_that_fails_gives_the_game_what_is_held(self):
        host = self.grabbing()
        host.switch(*self.GAMES)
        (host.folder / "switch-pick.new").mkdir()   # the choice can't be written
        host.open()
        self.addCleanup(lambda: host.process.poll() is None and host.process.kill())
        self.box(host)
        host.press("menu")
        self.switcher(host)
        bits = bytearray(96)
        for code in (314, 315):                     # Select and Start went down as it closed
            bits[code // 8] |= 1 << code % 8
        (host.folder / "down").write_bytes(bits)
        host.press("a")
        self.assertEqual(host.hear(), [])
        self.assertEqual(host.injected(314, 315), [(314, 0), (315, 0), (314, 1), (315, 1)])
        self.assertIsNone(host.picked())
        host.end()

    def test_the_word_to_end_stops_the_growing_card(self):
        host = self.ready()
        host.switch(*self.GAMES)
        host.press("menu")
        self.switcher(host)
        host.press("a")
        self.assertEqual(host.hear(), ["leaving", ""])
        start = time.monotonic()
        host.process.terminate()
        self.assertEqual(host.process.wait(5), 0)
        self.assertLess(time.monotonic() - start, 0.1)
        host.end()

    def test_the_grown_card_waits_for_its_games_end(self):
        """A word to end that comes late: the menu is still there, so the old game
        is not seen in between. One that never comes: the game goes on."""
        for late in (True, False):
            host = self.ready()
            host.switch(*self.GAMES)
            host.press("menu")
            self.switcher(host)
            host.press("a")
            start = time.monotonic()
            self.assertEqual(host.hear(), ["leaving", ""])
            self.assertEqual(host.hear(), ["show", "0", "0", "720", "480"])
            time.sleep(0.3)
            self.assertIsNone(host.process.poll())
            still = host.pixels()
            if late:
                time.sleep(0.1)
                self.assertEqual(host.pixels(), still)
                host.process.terminate()
                self.assertEqual(host.process.wait(0.2), 0)
            else:
                self.assertEqual(host.process.wait(3), 0)
                self.assertGreater(time.monotonic() - start, 1)
                self.assertEqual(host.pixels(), still)
            host.end()

    def test_the_switcher_stays(self):
        for button in ("b", "menu"):
            host = self.ready()
            host.switch(*self.GAMES)
            host.press("menu")
            self.switcher(host)
            host.press("right", button)
            self.assertEqual(host.hear(), [])
            self.assertEqual((host.picked(), host.injected()), (None, []))
            host.end()

    def test_a_slow_second_tap_closes_as_before(self):
        host = self.ready()
        host.switch(*self.GAMES)
        time.sleep(0.5)
        host.press("menu")
        self.assertEqual(host.hear(), [])
        self.assertEqual(host.asked(), [])
        host.end()

    def test_a_second_tap_counts_by_when_it_was_pressed(self):
        """A busy handheld gets to a press late. The kernel's stamp on it decides."""
        for pressed, width in ((0.0, 720), (0.45, None)):
            host = self.grabbing()      # its shim also takes the clock that is asked for
            host.switch(*self.GAMES)
            host.open()
            self.addCleanup(lambda h=host: h.process.poll() is None and h.process.kill())
            self.box(host)
            stamp = time.clock_gettime(time.CLOCK_BOOTTIME) + pressed
            time.sleep(0.6)             # seen long after
            for value in (1, 0):
                os.write(host.pad, struct.pack("<qqHHi", int(stamp), int(stamp % 1 * 1e6), 1, KEYS["menu"], value) + bytes(24))
            if width:
                self.switcher(host)
                host.press("b")
            self.assertEqual(host.hear(), [])
            host.end()

    def test_the_word_of_a_busy_button_program_comes_late(self):
        host = self.ready()                     # it has looked for the word already
        host.switch(*self.GAMES)
        (host.folder / "menu-twice").write_text(f"{int(time.clock_gettime(time.CLOCK_BOOTTIME) * 1000)}\n")
        self.switcher(host)
        host.press("b")
        self.assertEqual(host.hear(), [])
        host.end()

    def test_nothing_to_switch_to_closes_as_before(self):
        host = self.ready()                     # kids, no Recent, an app, no trial file
        host.press("menu")
        self.assertEqual(host.hear(), [])
        self.assertEqual((host.picked(), host.injected()), (None, []))
        host.end()

    def test_the_word_of_the_button_program(self):
        for age, width in ((0, 720), (60, 440), (-60, 440)):
            host = Host(PROGRAMS[self.guide])
            host.switch(*self.GAMES)
            word = host.folder / "menu-twice"
            word.write_text(f"{int((time.clock_gettime(time.CLOCK_BOOTTIME) - age) * 1000)}\n")
            host.open()
            self.addCleanup(lambda h=host: h.process.poll() is None and h.process.kill())
            self.box(host, width)
            self.assertFalse(word.exists())
            host.press("b")
            self.assertEqual(host.hear(), [])
            host.end()

    def test_pictures(self):
        host = Host(PROGRAMS[self.guide])
        host.switch(*self.GAMES)
        scraper_files(host.folder / "art", "GB",       # first: it takes longer than a double tap
                      [(host.folder / f"roms/GB/{name}.gb", 288, 216, lambda x, y: (200, 40, 40))
                       for name in self.GAMES[:2]])
        host.open()
        self.addCleanup(lambda: host.process.poll() is None and host.process.kill())
        self.box(host)
        host.press("menu")
        self.switcher(host)
        def colour(x, y):
            at = (y * W + x) * 4
            return tuple(host.pixels()[at + i] for i in (2, 1, 0))
        self.assertEqual(colour(W // 2, H // 2 - 30), (206, 40, 41))    # large, in the middle
        host.press("right", "right")            # MOON GARDEN has none: its name on a tile
        time.sleep(0.2)
        self.assertNotEqual(colour(W // 2 - 130, H // 2 - 60), (206, 40, 41))
        time.sleep(0.5)
        still = host.pixels()
        time.sleep(0.2)                         # settled, so nothing is drawn again
        self.assertEqual(host.pixels(), still)
        host.press("b")
        host.end()

    def test_lock_leaves_only_its_rows(self):
        for lock in (True, "error"):
            host = self.ready(lock=lock)            # CONTINUE, save, load, QUIT GAME
            host.press("down", "down", "down", "a")
            self.assertEqual(host.hear(), ["quit", ""])
            self.assertEqual(host.hear(), [])
            self.assertEqual(len(host.injected()), 4)
            host.end()

    def test_ends_with_its_host(self):
        host = self.ready()
        self.assertEqual(host.end(), 0)
        host = self.ready()
        host.process.send_signal(signal.SIGTERM)
        self.assertEqual(host.hear(), [])
        self.assertEqual(host.end(), 0)

    def test_wakes_the_game_when_its_host_is_gone(self):
        host = self.ready()
        with subprocess.Popen(["sleep", "30"]) as game:
            game.send_signal(signal.SIGSTOP)
            stat = pathlib.Path(f"/proc/{game.pid}/stat")
            host.press("down")
            host.press("right")
            self.assertEqual(host.hear(), ["right", "save"])
            host.send("paused", str(game.pid))
            host.rows(ROWS)
            self.assertIn(") T ", stat.read_text())
            self.assertEqual(host.end(), 0)
            self.assertNotIn(") T ", stat.read_text())
            game.kill()

    def looked(self, look):
        host = Host(PROGRAMS[self.guide])
        self.addCleanup(lambda: host.process.poll() is None and host.process.kill())
        (host.folder / "look").write_text(look)
        host.environment["KIT_LOOK"] = str(host.folder / "look")
        return host.open()

    def color(self, host, x, y):
        return struct.unpack_from("<I", host.pixels(), (y * W + x) * 4)[0]

    def test_a_frontend_gives_it_its_look(self):
        host = self.looked("# ours\nback f0f0f0\ntext 101010\nquiet 404040\npanel e0e0e0\n"
                           "bar 203050\nbar-text ffffff\nbutton 204080\nbutton-text ffffff\n"
                           "active 204080\nactive-text ffffff\nbad a02020\nsomething-new 5\n"
                           "game-menu-place right bottom\ngame-menu-width 400\ngame-menu-rows 4\ngame-menu-border 0\n")
        word, x, y, w, h = host.hear()
        self.assertEqual((int(x) + int(w), int(y) + int(h), w), (W, H, "400"))
        self.assertEqual(self.color(host, int(x) + 2, int(y) + 2), 0xf0f0f0)
        host.press("up", "a")                   # no row is lost: the last one still quits
        self.assertEqual(host.hear(), ["quit", ""])
        self.assertEqual(host.hear(), [])
        self.assertEqual(len(host.injected()), 4)
        host.end()

    def test_a_broken_look_is_ours(self):
        for look in ("back 12345\n", "text 0a0e14\n", "active 101010\n", "game-menu-width 100\n",
                     "game-menu-place nowhere\n", "button 204080\n", "back\n", "# " + "x" * 5000, "\0\1\2"):
            with self.subTest(look=look[:20]):
                host = self.looked(look)
                self.box(host)
                self.assertEqual(self.color(host, (W - 440) // 2, H // 2), 0xffd24a)     # its edge
                host.press("b")
                host.end()

    def test_longest_names(self):
        host = self.ready(game="/storage/roms/" + "x" * 900 + "\t(a).gb",
                          rows=[("i" * 15, "L" * 23, "V" * 23, "<", "N" * 63)] * 40)
        for _ in range(30):
            host.press("down")
        host.press("b")
        self.assertEqual(host.hear(), [])
        self.assertEqual(host.end(), 0)


class WithGuide(Menu):
    guide = True

    def with_guide(self, **options):
        host = Host(PROGRAMS[True], game="/storage/roms/GB/Cave Quest (World).gb", **options)
        (host.folder / "media/READ/Guides/Cave Quest.txt").write_text("The first cave\n" * 200)
        host.open()
        self.addCleanup(lambda: host.process.poll() is None and host.process.kill())
        return host

    def test_guide_and_back(self):
        host = self.with_guide()
        self.box(host)
        host.press("up", "up", "a")             # above QUIT GAME
        self.assertEqual(host.hear(), WHOLE)
        host.press("down", "b")
        self.box(host)
        host.press("a")
        self.assertEqual(host.hear(), WHOLE)
        host.press("menu")                      # to the game
        self.assertEqual(host.hear(), [])
        self.assertEqual(host.end(), 0)

    def test_straight_to_the_guide(self):
        host = self.with_guide(straight=True)
        self.assertEqual(host.hear(), WHOLE)
        host.press("menu")
        self.assertEqual(host.hear(), [])
        self.assertEqual(host.end(), 0)


if __name__ == "__main__":
    if sys.platform != "linux" or not CC:
        print("SKIP: the in-game menu needs Linux and a compiler")
        sys.exit(77)
    with tempfile.TemporaryDirectory(prefix="bird-menu-build-") as work:
        work = pathlib.Path(work)
        PROGRAMS = {guide: build(work, guide) for guide in (False, True)}
        unittest.main()
