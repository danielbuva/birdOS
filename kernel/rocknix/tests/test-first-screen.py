#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Negative controls and small examples for the first screen measurements."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/apps/first-screen"))
import check


class Probe(unittest.TestCase):
    def test_every_pixel(self):
        old = bytes(check.PANEL - 4) + b"\x01\0\0\0"
        new = bytes(check.PANEL - 4) + b"\x02\0\0\0"
        check.check_panel(old)
        check.compare("sample", "P", old, old)
        with self.assertRaisesRegex(ValueError, "1 pixel differs, starting at 719,479"):
            check.compare("sample", "P", old, new)

    def test_incomplete_or_blank(self):
        for image in (bytes(check.PANEL), bytes(check.PANEL - 1), bytes(check.PANEL - 1) + b"\xa5"):
            with self.assertRaises(ValueError):
                check.check_panel(image)

    def test_screen_and_helper(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "trace.2").write_text('1.4 read(3</file>, "a", 8) = 1\n')
            screen = folder / "trace.1"
            screen.write_text(
                '1.0 openat(AT_FDCWD, "missing", O_RDONLY) = -1 ENOENT (No such file or directory)\n'
                '1.1 read(3</file>, "ab", 4) = 2\n'
                '1.2 clone(child_stack=NULL) = 2\n'
                '1.3 write(10<UNIX-STREAM:[4->5]>, "P", 1) = 1\n'
                '1.4 read(3</file>, "", 4) = 0\n'
                '1.5 getdents64(4</folder>, 0x8000, 32768) = 80\n'
                '1.6 mmap(NULL, 4096, PROT_READ, MAP_PRIVATE, 3</file>, 0) = 0x10000\n'
                '1.7 pread64(3</file>, "abc", 4, 0) = 3\n'
                '1.8 read(10<UNIX-STREAM:[4->5]>, "+", 1) = 1\n')
            with self.assertRaisesRegex(ValueError, "missing input"):
                check.reads(folder)
            with screen.open("a") as f:
                f.write('1.9 write(10<UNIX-STREAM:[4->5]>, "I", 1) = 1\n'
                        '2.0 read(3</file>, "a", 2) = 1\n')
            self.assertEqual(check.reads(folder), {
                "P": dict(reads=1, bytes=2, dirs=0, opens=1, maps=0, spawns=1, other_reads=0),
                "I": dict(reads=2, bytes=5, dirs=1, opens=1, maps=1, spawns=1, other_reads=1)})

    def test_instructions(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for n, name in enumerate(("panel", "input"), 1):
                (folder / f"cg.{n}").write_text(f"Client Request: {name}\nevents: Ir\nsummary: {10*n}\n")
            self.assertEqual(check.instructions(folder), {"P": {"ir": 10}, "I": {"ir": 30}})
            (folder / "cg.2").write_text("Client Request: panel\nevents: Ir\nsummary: 20\n")
            with self.assertRaisesRegex(ValueError, "unexpected Callgrind"):
                check.instructions(folder)

    def test_no_scheduler_stats(self):
        with patch.object(check, "proc", side_effect=FileNotFoundError):
            self.assertFalse(check.wake_control())

    def test_missing_wake_counter(self):
        self.assertEqual(check.wake_count({"nr_voluntary_switches": "4"}), -1)
        self.assertEqual(check.wake_count({"se.statistics.nr_wakeups": "12"}), 12)


if __name__ == "__main__":
    unittest.main()
