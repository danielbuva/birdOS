#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""waits.py on a start of six switches: the menu waits for a helper, whose core somebody else keeps for 4 ms."""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
LOOKS, NAMES = 16, 64
MS = 24000
WAITS = 0x100                       # menu_waits() in the map below
FIRST, MENU, HELPER, WRITER = 1, 5, 6, 7


def event(ms, what, state, one, two, more, *who):
    return struct.pack("<IBBHHH5I", int(ms * MS) + 1000, ord(what), state, one, two, more, *who, *[0] * (5 - len(who)))


def look():
    cores = [[] for _ in range(4)]
    # Core 0: the first task, then the menu's, which waits for the helper from 2 ms to 7 ms, and runs again.
    cores[0] += [event(0, "s", 0, 0, FIRST, 0), event(1, "s", 1, FIRST, MENU, 0), event(2, "w", 0, HELPER, MENU, 1),
                 event(2, "s", 1, MENU, 0, 0, WAITS),
                 event(7.005, "w", 2, MENU, 0, 0), event(7.01, "s", 0, 0, MENU, 0), event(9, "s", 1, MENU, 0, 0, WAITS)]
    # Core 1: the writer keeps it until 6 ms. Only then the helper runs, and wakes the menu's task at 7, through core 0.
    cores[1] += [event(1, "s", 0, 0, WRITER, 0), event(6, "s", 0, WRITER, HELPER, 0), event(7, "q", 0, MENU, HELPER, 0),
                 event(7.1, "s", 1, HELPER, WRITER, 0, WAITS)]
    # The helper and the writer ask for two pieces of the card that lie together, and it gets them as one.
    card, ahead = 179 << 8, 1 << 19
    cores[2] += [event(3, "b", 0, HELPER, 0, card, 100, 4096, ahead), event(3.1, "b", 0, WRITER, 0, card, 108, 8192, ahead),
                 event(3.2, "r", 0, 9, 0, card, 100, 12288, ahead), event(5.2, "d", 0, 9, 0, card, 100, 12288, ahead)]
    names = {FIRST: b"init", MENU: b"menu", HELPER: b"helper", WRITER: b"writer"}
    return struct.pack("<8Q", 0, 0, LOOKS, NAMES, *map(len, cores)) + b"".join(names.get(n, b"").ljust(16, b"\0") for n in range(NAMES)) + \
        b"".join(b"".join(core).ljust(LOOKS * 32, b"\0") for core in cores)


class Waits(unittest.TestCase):
    def said(self, *words):
        with tempfile.TemporaryDirectory(prefix="bird-waits.") as folder:
            symbols, data = Path(folder) / "System.map", Path(folder) / "look"
            symbols.write_text("ffff800080000000 T _text\nffff800080000100 T menu_waits\nffff800080000200 T other\n")
            data.write_bytes(look())
            return subprocess.run([sys.executable, "-B", HERE / "waits.py", symbols, data, *words], capture_output=True, text=True, check=True).stdout

    def test_the_chain_names_who_had_the_core(self):
        lines = [" ".join(x.split()) for x in self.said("--to=menu@8").splitlines()]
        at = [n for n, x in enumerate(lines) if x.startswith("2.00 4.00 ready helper:6 core 1 behind writer:7 4.00")]
        self.assertEqual(len(at), 1, lines)
        self.assertTrue(lines[at[0] + 1].startswith("6.00 1.00 run helper:6"), lines)
        self.assertTrue(lines[at[0] + 2].startswith("7.00 0.00 wakes helper:6 core 1 menu:5, which waited 5.00 in menu_waits"), lines)

    def test_who_got_no_core(self):
        lines = self.said("--ready=1").splitlines()
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("helper:6 core 1, woken by menu:5, behind writer:7 4.00", lines[0])

    def test_what_the_card_did(self):
        lines = [" ".join(x.split()) for x in self.said("--disk").splitlines()]
        self.assertEqual(lines, ["3.20 2.00 card read ahead 12 KB at 100 helper:6 0.20 before, writer:7 0.10 before"])
        self.assertEqual(self.said("--disk=4,9"), "")


if __name__ == "__main__":
    unittest.main()
