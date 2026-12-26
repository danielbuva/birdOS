#!/usr/bin/env python3
"""The in-game menu's own program (apps/game-menu): its rows, its answers, the lock and
the way out. A stand-in plays the host. Needs Linux and a compiler; the guide's letters
come from the network once, without them the menu is tried without its guide row."""
import os
import pathlib
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT / "apps/kit"), str(ROOT / "tools/apps")]
import app as birdapp  # noqa: E402
from try_app import H, KEYS, W, png  # noqa: E402

CC = shutil.which("clang") or shutil.which("gcc")
SAVE = ("save", "SAVE STATE", "0", "k<", "THIS PLACE IS FREE")
LOAD = ("load", "LOAD STATE", "0", "k<x", "NOTHING SAVED HERE")
RESET = ("reset", "RESTART GAME", "", "!", "WHAT ISN'T SAVED IN THE GAME IS LOST")
SETTINGS = ("settings", "ALL SETTINGS", "", "", "EVERYTHING ELSE")
ROWS = [SAVE, LOAD, RESET, SETTINGS]


WHOLE = ["show", "0", "0", "720", "480"]


def letters(work):
    """The guide's font header, or None. SPLEEN names a copy of its source."""
    spleen = pathlib.Path(os.environ.get("SPLEEN", work / "spleen"))
    if not spleen.is_dir():
        try:
            for source in birdapp.upstream("guide"):
                if source["name"] == "spleen":
                    birdapp.fetch(source, spleen)
        except (OSError, subprocess.CalledProcessError):
            return None
    header = work / "guide-font.h"
    header.write_bytes(subprocess.run([sys.executable, "-B", ROOT / "apps/terminal/font.py", spleen],
                                      check=True, stdout=subprocess.PIPE).stdout)
    return header


def build(work, guide):
    program = work / ("with-guide" if guide else "without-guide")
    more = [f"-I{work}", ROOT / "apps/guide/guide.c"] if guide else ["-DMENU_NO_GUIDE"]
    subprocess.run([CC, "-O1", "-std=gnu11", "-Wall", "-Wextra", "-Werror", f"-I{ROOT / 'apps/kit'}", "-o", program,
                    ROOT / "apps/game-menu/game-menu.c", *more, ROOT / "apps/kit/bird-kit.c",
                    ROOT / "apps/kit/qrcodegen.c", ROOT / "apps/notes/notes.c", f"-I{ROOT / 'tools/phone'}",
                    ROOT / "apps/patches/patches.c", "-lm"], check=True)
    return program


class Host:
    """What a program that shows a game does: a picture, a socket, rows."""

    def __init__(self, program, game="", rows=ROWS, straight=False, lock=False):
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
            "BIRD_LOCK": str(self.folder / "lock"), "MENU_KEYS": str(self.keys),
            "BIRD_MEDIA": str(self.folder / "media"), "BIRD_GUIDE_STATE": str(self.folder / "places"),
            "BIRD_GUIDE_SHARE": str(self.folder)}
        self.program, self.theirs, self.start = program, theirs, (game, rows, straight)

    def open(self):
        # The two numbers are fixed, so a small step in between puts them there.
        code = ("import os,sys;p,s=int(sys.argv[1]),int(sys.argv[2]);p,s=os.dup(p),os.dup(s);"
                "a=os.dup(p) if p in(3,4) else p;b=os.dup(s) if s in(3,4) else s;"
                "os.dup2(a,3);os.dup2(b,4);os.closerange(5,64);os.execv(sys.argv[3],sys.argv[3:])")
        self.process = subprocess.Popen(
            [sys.executable, "-c", code, str(self.panel), str(self.theirs.fileno()), str(self.program)],
            env=self.environment, pass_fds=(self.panel, self.theirs.fileno()))
        self.theirs.close()
        game, rows, straight = self.start
        if game:
            self.send("game", game)
        if straight:
            self.send("guide")
        self.rows(rows)
        return self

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
            self.process.wait()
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
            " void *p = va_arg(a, void *); va_end(a); if (what == EVIOCGRAB) return 0;"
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
        self.assertEqual(ways("end")[0], ["over"])          # Select and Start, or a power off
        self.assertEqual(ways("quit")[0], ["over"])         # the menu's own Quit
        steps, took = ways("nothing")                       # nobody ends it: the game goes on
        self.assertEqual(steps, ["hide", "sound"])
        self.assertGreaterEqual(took, 500)

    def test_lock_leaves_only_its_rows(self):
        host = self.ready(lock=True)            # CONTINUE, save, load, QUIT GAME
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


def load_tests(loader, tests, pattern):
    suite = loader.loadTestsFromTestCase(Menu)
    if PROGRAMS.get(True):
        suite.addTests(loader.loadTestsFromTestCase(WithGuide))
    else:
        print("skip - the guide row: could not fetch Spleen")
    return suite


if __name__ == "__main__":
    if sys.platform != "linux" or not CC:
        print("SKIP: the in-game menu needs Linux and a compiler")
        sys.exit(77)
    with tempfile.TemporaryDirectory(prefix="bird-menu-build-") as work:
        work = pathlib.Path(work)
        PROGRAMS = {False: build(work, False)}
        if letters(work):
            PROGRAMS[True] = build(work, True)
        unittest.main()
