#!/usr/bin/env python3
"""The screen colours app: what reaches the registers, and that a restart finds it again."""
import os
import pathlib
import struct
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps/kit"))
sys.dont_write_bytecode = True
from try_app import App  # noqa: E402

if sys.platform != "linux":
    print("SKIP: the app kit needs Linux")
    sys.exit(77)
CC = os.environ.get("CC", "cc")
SHOTS = os.environ.get("SHOTS")


class Screen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory(prefix="bird-screen-")
        here = pathlib.Path(cls.folder.name)
        cls.app, cls.apply = here / "screen", here / "screen-apply"
        flags = [CC, "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-Werror"]
        subprocess.run(flags + ["-o", cls.app, ROOT / "apps/screen/screen.c", ROOT / "apps/kit/bird-kit.c",
                                ROOT / "apps/kit/qrcodegen.c"], check=True)
        subprocess.run(flags + ["-o", cls.apply, ROOT / "apps/screen/apply.c"], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def setUp(self):
        top = tempfile.TemporaryDirectory(prefix="bird-home-")
        self.addCleanup(top.cleanup)
        self.home = pathlib.Path(top.name)
        self.regs = self.home / "regs"
        self.regs.write_bytes(bytes(4096))
        self.env = {"HOME": str(self.home), "BIRD_SCREEN_REGS": str(self.regs), "TZ": "UTC"}

    def words(self, at, count):
        return struct.unpack_from(f"<{count}I", self.regs.read_bytes(), at)

    def matrix(self):
        """The factors in 1/256, without the constants."""
        all_ = self.words(0x110, 12)
        self.assertEqual(all_[3::4], (0, 0, 0))
        return [-(w & 0xfff) if w & 0x1000 else w for i, w in enumerate(all_) if i % 4 != 3]

    def run_app(self, *presses):
        app = App([str(self.app)], env=self.env)
        time.sleep(0.3)
        for press in presses:
            app.press(press)
        time.sleep(0.2)
        if SHOTS:
            app.shot(f"{SHOTS}/screen.png")
        app.press("b")
        self.assertEqual(app.process.wait(5), 0)

    def test_plain_leaves_the_unit_off(self):
        self.run_app()
        self.assertEqual(self.words(0x100, 1), (0,))
        self.assertFalse((self.home / "on").exists())

    def test_missing_registers_show_an_error(self):
        def picture():
            app = App([str(self.app)], env=self.env)
            time.sleep(0.3)
            pixels = app.pixels()
            app.press("b")
            self.assertEqual(app.end(), 0)
            return pixels
        normal = picture()
        self.regs.unlink()
        failed = picture()
        self.assertEqual(failed[:400 * 720 * 4], normal[:400 * 720 * 4])
        self.assertNotEqual(failed[400 * 720 * 4:426 * 720 * 4], normal[400 * 720 * 4:426 * 720 * 4])

    def test_night_light_and_back(self):
        self.run_app("a", "a", "a")  # HIGH
        self.assertEqual(self.words(0x100, 1), (0x80000000,))
        self.assertEqual(self.matrix(), [256, 0, 0, 0, 195, 0, 0, 0, 118])
        self.assertEqual(self.words(0x140, 3), (0x3ff, 0x3ff, 0x3ff))
        self.assertIn("night=3\n", (self.home / "screen").read_text())
        self.assertTrue((self.home / "on").exists())
        self.run_app("y")
        self.assertEqual(self.words(0x100, 1), (0,))
        self.assertFalse((self.home / "on").exists())

    def test_saturation_keeps_white_white(self):
        (self.home / "screen").write_text("style=1\n")  # VIVID
        subprocess.run([self.apply], env=self.env, check=True, timeout=5)
        m = self.matrix()
        for row in range(3):
            self.assertAlmostEqual(sum(m[row * 3:row * 3 + 3]), 256, delta=1)
        self.assertGreater(m[0], 256)
        self.assertLess(m[1], 0)

    def test_green_is_one_tint_of_grey(self):
        (self.home / "screen").write_text("style=5\ndim=2\nnight=9\nnonsense\n")
        subprocess.run([self.apply], env=self.env, check=True, timeout=5)
        m = self.matrix()
        self.assertEqual(self.words(0x100, 1), (0x80000000,))
        self.assertTrue(all(v >= 0 for v in m))
        self.assertGreater(sum(m[3:6]), sum(m[0:3]))
        self.assertLessEqual(sum(m[3:6]), 103)  # 40 percent of white

    def test_colour_blind_moves_colours_and_keeps_grey(self):
        for choice in (1, 2, 3):
            (self.home / "screen").write_text(f"vision={choice}\n")
            subprocess.run([self.apply], env=self.env, check=True, timeout=5)
            m = self.matrix()
            self.assertEqual(self.words(0x100, 1), (0x80000000,))
            self.assertNotEqual(m, [256, 0, 0, 0, 256, 0, 0, 0, 256])
            for row in range(3):
                self.assertAlmostEqual(sum(m[row * 3:row * 3 + 3]), 256, delta=1)

    def test_night_hours_stay_and_wait(self):
        (self.home / "screen").write_text("night=2\nwhen=1\n")
        waiting = subprocess.Popen([self.apply], env=self.env)
        time.sleep(0.3)
        self.assertIsNone(waiting.poll())
        hour = time.gmtime().tm_hour
        self.assertEqual(self.words(0x100, 1), (0x80000000 if hour >= 21 or hour < 7 else 0,))
        waiting.terminate()
        waiting.wait(5)


if __name__ == "__main__":
    unittest.main()
