#!/usr/bin/env python3
"""The picture app: what it writes into system.cfg, and that it loses nothing else there."""
import fcntl
import os
import pathlib
import re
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
# As in the pinned defaults: most systems have lines of their own.
USUAL = """gba.ratio=3/2
gb.integerscale=0
global.ratio=core
snes.integerscale=0
snes.ratio=4/3
system.autohotkeys=1
"""


class Picture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory(prefix="bird-picture-")
        cls.app = pathlib.Path(cls.folder.name) / "picture"
        subprocess.run([CC, "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-Werror", "-o", cls.app,
                        ROOT / "apps/picture/picture.c", ROOT / "apps/kit/bird-kit.c",
                        ROOT / "apps/kit/qrcodegen.c"], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def setUp(self):
        top = tempfile.TemporaryDirectory(prefix="bird-card-")
        self.addCleanup(top.cleanup)
        self.top = pathlib.Path(top.name)
        (self.top / "configs").mkdir()
        self.config = self.top / "configs/system.cfg"
        self.config.write_text(USUAL + "audio.volume=35\ngb.shader=My & filter\n")
        self.config.chmod(0o640)
        (self.top / "usual.cfg").write_text(USUAL)
        for name in ("GB", "GBA", "SNES", "PSP"):
            (self.top / "roms" / name).mkdir(parents=True)
            (self.top / "roms" / name / "game").touch()
        (self.top / "roms/N64").mkdir()
        (self.top / "roms/N64/.hidden").touch()

    def start(self):
        app = App([str(self.app)], {"BIRD_CONFIG": str(self.config), "BIRD_ROMS": str(self.top / "roms"),
                                    "BIRD_CONFIG_USUAL": str(self.top / "usual.cfg"),
                                    "BIRD_LOOK": str(self.top / "picture-look")})
        app.settle(0.3)
        return app

    def use(self, *buttons, shot=None):
        app = self.start()
        for name in buttons:
            app.press(name)
        if shot and SHOTS:
            app.shot(f"{SHOTS}/{shot}.png")
        for _ in range(4):
            if app.process.poll() is None:
                app.press("b")
        self.assertEqual(app.end(), 0)
        self.assertEqual([p.name for p in self.config.parent.iterdir()], ["system.cfg"])
        self.assertEqual(self.config.stat().st_mode & 0o777, 0o640)
        lines = self.config.read_text().splitlines()
        self.assertIn("audio.volume=35", lines)
        self.assertIn("gb.shader=My & filter", lines)
        self.assertEqual(len({x.split("=")[0] for x in lines}), len(lines), "a setting twice")
        return lines

    def test_looking_changes_nothing(self):
        before = self.config.read_bytes()
        self.use("down", "a", "down", "down", "b", "up", shot="picture")
        self.assertEqual(self.config.read_bytes(), before)

    def first_picture(self):
        app = self.start()
        pixels = app.pixels()
        app.press("b")
        self.assertEqual(app.end(), 0)
        return pixels

    def test_search_only_game_folder(self):
        original = self.first_picture()
        folder = self.top / "roms"
        mode = folder.stat().st_mode
        folder.chmod(0o111)
        try:
            self.assertEqual(self.first_picture(), original)
        finally:
            folder.chmod(mode)

    def test_shared_settings_keep_the_same_order_and_refresh_after_a_write(self):
        self.config.write_text(USUAL + "gb.smooth=1\ngba.smooth=1\nsnes.smooth=1\n")
        explicit = self.first_picture()
        # An empty first match still falls through to system, then bare, then global.
        self.config.write_text(USUAL + "system.smooth=1\nsmooth=0\nglobal.smooth=0\ngb.smooth=\ngb.smooth=0\n")
        self.assertEqual(self.first_picture(), explicit)
        app = self.start()
        app.press("a")
        self.config.write_text(USUAL + "system.smooth=0\n")
        app.press("a")  # change the aspect ratio, keeping the concurrent change
        app.press("b")
        after = app.pixels()
        app.press("b")
        self.assertEqual(app.end(), 0)
        self.assertEqual(after, self.first_picture())

    def test_one_system(self):
        # The list is ALL, GB, GBA, SNES: no PSP, and no folder without games.
        lines = self.use("up", "a", "a", "down", "a", "down", "left", shot="picture-snes")
        self.assertEqual([x for x in lines if x.startswith("snes.")],
                         ["snes.ratio=full", "snes.integerscale=1", "snes.smooth=1"])
        self.assertIn("gba.ratio=3/2", lines)
        # Once round is the usual shape again, by the name it had.
        lines = self.use("up", "a", "a", "a")
        self.assertIn("snes.ratio=4/3", lines)
        lines = self.use("up", "a", "y")
        self.assertEqual(sorted(x for x in lines if x.startswith("snes.")), ["snes.integerscale=0", "snes.ratio=4/3"])

    def test_all_systems_and_back(self):
        lines = self.use("a", "right", shot="picture-all")
        for name in ("gb", "gba", "snes"):
            self.assertIn(f"{name}.ratio=full", lines)
        self.assertFalse([x for x in lines if x.startswith(("n64.", "psp."))])
        lines = self.use("a", "y")
        self.assertEqual(sorted(x for x in lines if not x.startswith(("audio", "gb.shader"))), sorted(USUAL.split()))

    def look(self):
        path = self.top / "picture-look"
        return path.read_text().splitlines() if path.exists() else []

    def test_frame_and_effect(self):
        before = self.config.read_bytes()
        # All games: SHELL frame (down three rows, right twice), LCD GRID.
        self.use("a", "down", "down", "down", "right", "right", "down", "right", "right", shot="picture-look")
        self.assertEqual(self.look(), ["shell grid *"])
        # SNES: no effect of its own, so "scanlines" and nothing about the frame.
        self.use("up", "a", "down", "down", "down", "down", "right", "right", shot="picture-look-snes")
        self.assertEqual(self.look(), ["shell grid *", "- scanlines SNES"])
        # One game of GB: the last row of the page, the only game, frame OFF.
        self.use("down", "a", "up", "a", "a", "right", shot="picture-look-game")
        self.assertEqual(self.look(), ["shell grid *", "- scanlines SNES", "off - GB/game"])
        self.assertEqual(self.config.read_bytes(), before)
        # Y takes a system's and a game's line away again.
        self.use("down", "a", "up", "a", "a", "y")
        self.use("up", "a", "y")
        self.assertEqual(self.look(), ["shell grid *"])
        # Back to nothing: no line at all.
        self.use("a", "y")
        self.assertEqual(self.look(), [])
        self.assertEqual(sorted(p.name for p in self.top.iterdir() if p.name.startswith("picture")),
                         ["picture-look"])

    def test_waits_for_another_writer(self):
        """The volume keys edit the same file. Neither change may get lost."""
        app = self.start()
        for name in ("up", "a"):
            app.press(name)
        lock = os.open(self.config.parent, os.O_RDONLY)
        fcntl.flock(lock, fcntl.LOCK_EX)
        app.press("a")
        app.settle(0.2)
        self.assertNotIn("full", self.config.read_text())
        self.config.write_text(self.config.read_text().replace("audio.volume=35", "audio.volume=40"))
        os.close(lock)
        time.sleep(0.3)
        app.press("b")
        app.press("b")
        self.assertEqual(app.end(), 0)
        self.assertIn("audio.volume=40", self.config.read_text())
        self.assertIn("snes.ratio=full", self.config.read_text())

    def test_stuck_writer_shows_an_error_and_allows_back(self):
        before = self.config.read_bytes()
        look = self.top / "picture-look"
        look.write_text("shell grid *\n")
        app = self.start()
        app.press("a")
        normal = app.pixels()
        lock = os.open(self.config.parent, os.O_RDONLY)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
            app.press("y")
            end = time.monotonic() + 4
            while app.pixels() == normal and time.monotonic() < end:
                time.sleep(0.05)
            self.assertNotEqual(app.pixels()[400 * 720 * 4:], normal[400 * 720 * 4:])
            self.assertEqual(self.config.read_bytes(), before)
            self.assertEqual(look.read_text(), "shell grid *\n")
            app.press("b")
            app.press("b")
            self.assertEqual(app.end(), 0)
        finally:
            os.close(lock)

    def test_unreadable_look_does_not_get_replaced(self):
        look = self.top / "picture-look"
        os.mkfifo(look)
        app = self.start()
        app.press("a")  # dismiss the settings error
        self.assertEqual(app.end(), 0)
        self.assertTrue(look.is_fifo())

    def test_game_names_only_belong_to_the_open_list(self):
        folder = self.top / "roms/GB"
        for n in range(140):
            (folder / f"Example-{n:03}.gb").touch()
        app = self.start()
        for name in ("down", "a", "up", "a"):
            app.press(name)
        games = app.pixels()
        app.press("b")
        (folder / "Another.gb").touch()
        app.press("a")
        self.assertNotEqual(app.pixels(), games)
        for _ in range(3):
            app.press("b")
        self.assertEqual(app.end(), 0)

    def test_files_it_must_not_touch(self):
        other = self.top / "other"
        other.write_text(USUAL)
        self.config.unlink()
        self.config.symlink_to(other)
        app = self.start()
        app.press("a")
        self.assertEqual(app.end(), 0)
        self.assertEqual(other.read_text(), USUAL)

    def test_the_same_systems_as_the_game_start(self):
        out = subprocess.run(["bash", ROOT / "tools/system/content-tuples.sh",
                              ROOT / "kernel/rocknix/stock-root/run-content.sh"],
                             check=True, capture_output=True, text=True).stdout
        starts = re.findall(r'\{ "(\w+)", "([\w-]+)", "[\w-]+", "retroarch"', out)
        table = (ROOT / "apps/picture/picture.c").read_text().split("all[] = {")[1].split("};")[0]
        self.assertGreater(len(starts), 40)
        self.assertEqual(sorted(starts), sorted(re.findall(r'\{"(\w+)", "([\w-]+)"\}', table)))


if __name__ == "__main__":
    unittest.main()
