#!/usr/bin/env python3
"""The app kit (apps/kit) on a file for a panel and a pipe for buttons."""
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
sys.path.insert(0, str(KIT))
import try_app  # noqa: E402

CC = shutil.which("clang") or shutil.which("gcc")
if sys.platform != "linux" or not CC:
    print("SKIP: the app kit needs Linux input headers and a compiler")
    sys.exit(77)

FLAGS = ["-O1", "-g", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-I", str(KIT)]
KIT_FILES = [str(KIT / "bird-kit.c"), str(KIT / "qrcodegen.c")]
ACTIVE, BACK, PANEL = 0xffd24a, 0x0a0e14, 0x1b2530


def build(folder, name, *sources):
    program = folder / name
    subprocess.run([CC, *FLAGS, "-o", program, *sources, *KIT_FILES], check=True)
    return str(program)


class Kit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = pathlib.Path(tempfile.mkdtemp())
        cls.demo = build(cls.folder, "demo", str(KIT / "demo.c"))
        cls.ask = build(cls.folder, "bird-ask", str(KIT / "bird-ask.c"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder)

    def pixel(self, app, x, y):
        return struct.unpack_from("<I", app.pixels(), (y * 720 + x) * 4)[0]

    def wait_pixel(self, app, x, y, color):
        for _ in range(100):
            if self.pixel(app, x, y) == color:
                return
            time.sleep(0.02)
        self.fail(f"{x},{y} is {self.pixel(app, x, y):06x}, not {color:06x}")

    def test_list_moves_and_leaves(self):
        app = try_app.App([self.demo])
        self.wait_pixel(app, 52, 82, ACTIVE)
        app.press("down")
        self.wait_pixel(app, 52, 82 + 44, ACTIVE)
        self.wait_pixel(app, 52, 82, BACK)
        app.press("stick-down")
        self.wait_pixel(app, 52, 82 + 88, ACTIVE)
        for _ in range(3):
            app.press("up")
        self.wait_pixel(app, 52, 82 + 6 * 44, ACTIVE)   # round to the last one
        app.press("b")
        self.assertEqual(app.end(), 0)

    def test_box_gives_the_screen_back(self):
        app = try_app.App([self.demo])
        self.wait_pixel(app, 52, 82, ACTIVE)
        before = app.pixels()
        app.press("a")
        self.wait_pixel(app, 95, 240, PANEL)
        app.press("b", settle=0.1)
        after = app.pixels()
        self.assertEqual(before[:400 * 2880], after[:400 * 2880])
        app.press("b")
        self.assertEqual(app.end(), 0)

    def test_asked_to_leave(self):
        app = try_app.App([self.demo])
        self.wait_pixel(app, 52, 82, ACTIVE)
        app.press("a")                                  # inside a finished screen
        app.process.terminate()
        self.assertEqual(app.end(), 0)

    def test_standby_stops_the_clock(self):
        source = self.folder / "tick.c"
        source.write_text('#include "bird-kit.h"\n#include <unistd.h>\nint main(void) { if (!kit_open(0)) return 1;'
                          'for (;;) { struct kit_event e = kit_wait(30); if (e.type == KIT_QUIT) return 0;'
                          'if (e.type == KIT_TIME && write(1, ".", 1) != 1) return 2; } }\n')
        app = try_app.App([build(self.folder, "tick", str(source))], stdout=subprocess.PIPE)
        self.assertEqual(app.process.stdout.read(3), b"...")
        (app.run / "standby.state").touch()
        time.sleep(0.2)
        os.set_blocking(app.process.stdout.fileno(), False)
        app.process.stdout.read()
        time.sleep(0.3)
        self.assertFalse(app.process.stdout.read())
        (app.run / "standby.state").unlink()
        time.sleep(0.3)
        self.assertTrue(app.process.stdout.read())
        app.process.terminate()
        app.process.stdout.close()
        self.assertEqual(app.end(), 0)

    def test_ask_types_and_edits(self):
        app = try_app.App([self.ask, "ask", "NAME", "", "b"], stdout=subprocess.PIPE)
        self.wait_pixel(app, 55, 162, ACTIVE)
        app.press("a")                                  # 1, after the b
        app.press("l1")
        app.press("right")
        app.press("a")                                  # 2, before the 1
        app.press("x")
        app.press("y")                                  # capitals
        app.press("down")
        app.press("a")                                  # W
        app.press("start")
        self.assertEqual(app.process.stdout.readline(), b"b2 W1\n")
        app.process.stdout.close()
        self.assertEqual(app.end(), 0)

    def test_script_over_a_pipe(self):
        app = try_app.App([self.ask], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)

        def say(*fields):
            app.process.stdin.write("\t".join(fields) + "\n")
            app.process.stdin.flush()

        say("list", "GAMES", "", "1", "Mario", "3 h", "Zelda", "9 h", "Tetris", "")
        self.wait_pixel(app, 52, 82 + 44, ACTIVE)
        app.press("down")
        app.press("a")
        self.assertEqual(app.process.stdout.readline(), "row\t2\n")
        for done in range(200):                         # faster than it can draw
            say("progress", "COPY", "Mario", str(done), "200")
        self.wait_pixel(app, 50 + 610, 240, ACTIVE)
        app.press("b")
        self.assertEqual(app.process.stdout.readline(), "back\n")
        say("nonsense", "x")
        self.assertEqual(app.process.stdout.readline(), "error\n")
        say("confirm", "Sure?", "Really.", "YES", "NO")
        self.wait_pixel(app, 95, 240, PANEL)
        app.press("a")
        self.assertEqual(app.process.stdout.readline(), "yes\n")
        app.process.stdin.close()
        app.process.stdout.close()
        self.assertEqual(app.end(), 0)

    def test_from_cpp(self):
        subprocess.run([shutil.which("clang++") or "g++", "-x", "c++", "-fsyntax-only", "-Wall", "-Werror",
                        str(KIT / "bird-kit.h")], check=True)


if __name__ == "__main__":
    unittest.main()
