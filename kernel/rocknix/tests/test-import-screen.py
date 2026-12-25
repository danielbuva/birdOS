#!/usr/bin/env python3
"""Tools > Import saves: find the old card, ask, copy, report, unmount."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PROVISION = HERE.parent/"provision"
sys.path.insert(0, str(PROVISION))
import import_screen as screen
spec = importlib.util.spec_from_file_location("import_fixture", HERE/"test-import-os-saves.py")
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class FakeConsole:
    def __init__(self, answers):
        self.answers, self.screens = list(answers), []

    def show(self, *lines):
        self.screens.append(lines)

    def ask(self, *lines, seconds=120):
        self.screens.append(lines)
        return self.answers.pop(0) if self.answers else False

    def tell(self, *lines):
        self.ask(*lines)


class Screen(unittest.TestCase):
    setUp = fixture.Import.setUp

    def session(self, answers, *sources):
        console = FakeConsole(answers)
        routes = screen.ios.read_routes(self.routes)
        report = screen.session(console, self.data, [(s, screen.ios.detect(s)) for s in sources],
                                routes, screen.ios.load_index())
        return console, report

    def test_asks_for_an_unrecorded_core_then_copies(self):
        console, report = self.session([True, True], self.knulli)
        self.assertEqual(console.screens[0][:2], ("WHICH snes CORE WROTE", "1 SAVE ON THE OLD CARD?"))
        self.assertIn("2 SAVES TO COPY", console.screens[1])
        self.assertEqual(console.screens[-1][0], "COPIED 2 SAVES")
        self.assertEqual(self.dest(fixture.SNES9X, "SNES/Chrono.sfc", "Chrono.srm").read_bytes(), b"chrono")
        log = (self.data/screen.REPORT).read_text()
        self.assertIn("copied", log)
        self.assertIn("save states stay on the old card", log)

    def test_no_keeps_it_for_review_and_b_copies_nothing(self):
        console, report = self.session([False, False], self.knulli)
        self.assertIn("1 SAVE TO COPY", console.screens[1])
        self.assertIn("1 NEED A CHECK", console.screens[1])
        self.assertFalse(any((self.data/"Saves").iterdir()))
        self.assertTrue((self.data/screen.REPORT).is_file())

    def test_nothing_new(self):
        self.session([True], self.muos)
        console, _ = self.session([], self.muos)
        self.assertEqual(console.screens[-1][0], "NOTHING NEW TO COPY")
        self.assertIn("3 ALREADY HERE", console.screens[-1])

    def test_finds_and_mounts_tf2_read_only(self):
        block = self.data.parent/"sys/block"
        for name, parent in (("mmcblk0", "4020000.mmc"), ("mmcblk0p1", "4020000.mmc"),
                             ("mmcblk1", "4022000.mmc"), ("mmcblk1p1", "4022000.mmc"),
                             ("mmcblk1p2", "4022000.mmc")):
            real = self.data.parent/"sys/devices"/parent/name
            real.mkdir(parents=True)
            if "p" in name[6:]:
                (real/"partition").write_text("1")
            block.mkdir(parents=True, exist_ok=True)
            (block/name).symlink_to(real)
        self.assertEqual(screen.partitions(block), ["/dev/mmcblk1p1", "/dev/mmcblk1p2"])
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            if cmd[0] == "mount" and cmd[-2] == "/dev/mmcblk1p2" and cmd[2] == "ext4":
                (Path(cmd[-1])/"MUOS/save/file").mkdir(parents=True)
                return subprocess.CompletedProcess(cmd, 0)
            return subprocess.CompletedProcess(cmd, 0 if cmd[0] == "umount" else 32)

        with patch.object(screen, "MOUNTS", self.data.parent/"mnt"):
            found = screen.mount_old_card(run, ["/dev/mmcblk1p1", "/dev/mmcblk1p2"])
            self.assertEqual([k for _, k in found], ["muos"])
            ext4 = [c for c in calls if c[2] == "ext4"]
            self.assertTrue(all("ro," in c[4] and "noload" in c[4] for c in ext4))
            self.assertTrue(all(c[4].startswith("ro,") for c in calls if c[0] == "mount"))
            screen.unmount_all(run)
            self.assertEqual([c for c in calls if c[0] == "umount"], [["umount", str(found[0][0])]])

    def test_a_one_piece_build_reads_its_launcher_script(self):
        """Build 12 had no core-routes.tsv, so the tool always stopped with ERRNO 2."""
        script = HERE.parent/"stock-root/run-content.sh"
        routes = screen.ios.read_routes(script)
        self.assertEqual(len(routes), 68)
        for folder, core in (("A2600", "stella"), ("GBA", "mgba"), ("DREAMCAST", "flycast2021"),
                             ("SGB", "mgba"), ("SUPERVISION", "potator")):
            self.assertEqual(routes[folder], (core, core+"_p2"))
        self.assertNotIn("NDS", routes)
        (self.data/"Bird/library").mkdir(parents=True, exist_ok=True)
        console = FakeConsole([])
        with (patch.object(screen, "Console", lambda: console), patch.object(screen, "DATA", self.data),
              patch.object(screen, "ROUTES", (self.data/"no-such-file", script)),
              patch.object(screen, "mount_old_card", lambda: []), patch.object(screen, "unmount_all")):
            self.assertEqual(screen.main(), 0)
        self.assertEqual(console.screens[-1][0], "NO OLD CARD FOUND")

    def test_frame_fits_the_panel(self):
        self.assertEqual(len(screen.frame(["X"*60]*12)), 720*480*4)
        # A long message is broken at spaces, not cut off.
        long = "installed files differ from their signed description: repair the build first"
        shown = screen.wrapped([long])
        self.assertEqual(" ".join(shown), long)
        self.assertTrue(all(len(line) <= 40 for line in shown))
        self.assertEqual(screen.wrapped(["A"*90, ""]), ["A"*40, "A"*40, "A"*10, ""])


if __name__ == "__main__":
    unittest.main()
