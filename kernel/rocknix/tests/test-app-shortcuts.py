#!/usr/bin/env python3
"""The shortcuts app: changing, swapping, refusing, resetting, and what is on the card."""
import os
import pathlib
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


class Shortcuts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory(prefix="bird-shortcuts-")
        cls.app = pathlib.Path(cls.folder.name) / "shortcuts"
        subprocess.run([CC, "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-Werror", "-o", cls.app,
                        ROOT / "apps/shortcuts/shortcuts.c", ROOT / "apps/kit/bird-kit.c",
                        ROOT / "apps/kit/qrcodegen.c"], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def setUp(self):
        state = tempfile.TemporaryDirectory(prefix="bird-state-")
        self.addCleanup(state.cleanup)
        self.state = pathlib.Path(state.name)
        self.file = self.state / "shortcuts"

    def use(self, *buttons, shot=None, damaged=False):
        app = App([str(self.app)], {"BIRD_STATE": str(self.state)})
        app.settle(0.3)
        for name in buttons:
            app.press(name)
        if shot and SHOTS:
            app.shot(f"{SHOTS}/{shot}.png")
        app.press("b")
        self.assertEqual(app.end(), 0)
        self.assertEqual([p.name for p in self.state.iterdir() if p.name != "shortcuts"], ["shortcuts.damaged"] * damaged)
        return self.file.read_text().split("\n")[:-1] if self.file.exists() else None

    def test_nothing_changed_writes_nothing(self):
        self.assertIsNone(self.use("down", "up", shot="shortcuts"))
        self.assertIsNone(self.use("down", "a", "r1"))

    def test_a_pipe_in_place_of_the_settings_stops_the_app(self):
        os.mkfifo(self.file)
        app = App([str(self.app)], {"BIRD_STATE": str(self.state)})
        self.assertEqual(app.end(), 1)  # the launcher shows the app error
        self.assertTrue(self.file.is_fifo())

    def test_an_unwritable_temporary_file_keeps_the_old_button(self):
        os.mkfifo(self.state / "shortcuts.tmp")
        reader = os.open(self.state / "shortcuts.tmp", os.O_RDONLY | os.O_NONBLOCK)
        self.addCleanup(os.close, reader)
        app = App([str(self.app)], {"BIRD_STATE": str(self.state)})
        app.settle(0.3)
        app.press("down")
        before = app.pixels()
        app.press("a")
        app.press("a")
        failed = app.pixels()
        app.press("b")
        self.assertEqual(app.end(), 0)
        self.assertFalse(self.file.exists())
        self.assertTrue((self.state / "shortcuts.tmp").is_fifo())
        self.assertEqual(os.read(reader, 1), b"")
        self.assertEqual(failed[:400 * 720 * 4], before[:400 * 720 * 4])
        self.assertNotEqual(failed[400 * 720 * 4:426 * 720 * 4], before[400 * 720 * 4:426 * 720 * 4])

    def test_change_swap_none_and_reset(self):
        lines = self.use("down", "a", "a")
        self.assertIn("save a", lines)
        self.assertIn("hold select", lines)
        self.assertNotIn("save r1", lines)
        # Load takes the menu's button, and the menu gets L1.
        lines = self.use("down", "down", "a", "x", shot="shortcuts-swap")
        self.assertIn("load x", lines)
        self.assertIn("menu l1", lines)
        self.assertIn("save a", lines)
        lines = self.use("down", "x")
        self.assertFalse([line for line in lines if line.startswith("save ")])
        self.assertIsNone(self.use("y"))

    def test_moving_clears_the_message_once(self):
        app = App([str(self.app)], {"BIRD_STATE": str(self.state)})
        app.settle(0.3)
        first = app.pixels()
        app.press("x")  # HOLD cannot be cleared
        self.assertNotEqual(app.pixels(), first)
        app.press("select")  # ignored, the message is still there
        app.press("down")
        app.press("up")
        self.assertEqual(app.pixels(), first)
        app.press("b")
        self.assertEqual(app.end(), 0)

    def test_refused_buttons(self):
        for row in (["a", "start"], ["a", "r1"], ["x"], ["down", "a", "select"],
                    ["down", "a", "start"], ["down", "a", "menu"]):
            self.assertIsNone(self.use(*row), row)

    def test_the_hold_button(self):
        lines = self.use("a", "l3")
        self.assertIn("hold l3", lines)
        lines = self.use("down", "a", "select", shot="shortcuts-hold")
        self.assertIn("save select", lines)
        # Hold goes back to Select, and saving gets L3.
        lines = self.use("a", "select")
        self.assertIn("hold select", lines)
        self.assertIn("save l3", lines)

    def test_a_damaged_file_counts_as_none(self):
        for text in ("save r1\n", "hold select\nsave r1\nload r1\n", "hold select\njump a\n", "\0\0"):
            self.file.write_text(text)
            self.assertIn("rewind y", self.use(*["down"] * 7, "a", "y", damaged=True))
            self.assertIn("load l1", self.file.read_text().split("\n"))
        self.assertEqual((self.state / "shortcuts.damaged").read_text(), "save r1\n")      # the first one stays

    def test_a_full_card_keeps_the_old_choice(self):
        if os.geteuid() == 0:
            (self.state / "shortcuts.tmp").mkdir()
            app = App([str(self.app)], {"BIRD_STATE": str(self.state)})
            app.settle(0.3)
            for name in ("down", "a", "a", "b"):
                app.press(name)
            self.assertEqual(app.end(), 0)
            self.assertFalse(self.file.exists())

    def test_the_reader_knows_every_word(self):
        """tools/system/bird-session.h reads the file; its words must be the same."""
        reader = (ROOT / "tools/system/bird-session.h").read_text()
        source = (ROOT / "apps/shortcuts/shortcuts.c").read_text()
        def words(text, start):
            import re
            body = text.split(start, 1)[1].split("};", 1)[0]
            return set(re.findall(r'\{"([a-z0-9-]+)"', body))
        if "bird_actions[]" not in reader:
            self.skipTest("this branch has no reader yet")
        self.assertEqual(words(reader, "bird_actions[]"), words(source, "action[] = "))
        self.assertEqual(words(reader, "bird_pads[]"), words(source, "button[] = "))


if __name__ == "__main__":
    unittest.main()
