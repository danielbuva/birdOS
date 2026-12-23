#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""card_map.py on small exFAT volumes written here, byte by byte."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"provision"))
import card_map as m

COUNT, SECTOR, HEAP = 200, 512, 16  # one sector a cluster


def entry(name, first, size, folder=False, contiguous=True):
    names = [name[i:i + 15] for i in range(0, len(name), 15)]
    out = bytearray(struct.pack("<BBHH26x", 0x85, 1 + len(names), 0, 16 if folder else 32))
    out += struct.pack("<BBxB4xQ4xIQ", 0xC0, 3 if contiguous else 1, len(name), size, first, size)
    for part in names:
        out += b"\xc1\0" + part.encode("utf-16-le").ljust(30, b"\0")
    return bytes(out)


class Card(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.fat = [0] * (COUNT + 2)
        self.data, self.used = {}, set()
        self.top = []
        self.used |= {2, 3}  # the record and the root folder
        self.fat[2] = self.fat[3] = 0xFFFFFFFF

    def add(self, name, runs, into=None, contiguous=None, folder=False):
        """runs: [(first, last)]; into: the list the entry goes to."""
        blocks = [c for a, b in runs for c in range(a, b + 1)]
        contiguous = len(runs) == 1 if contiguous is None else contiguous
        self.used |= set(blocks)
        if not contiguous:
            for a, b in zip(blocks, [*blocks[1:], 0xFFFFFFFF]):
                self.fat[a] = b
        (self.top if into is None else into).append(
            entry(name, blocks[0], len(blocks) * SECTOR, folder, contiguous))

    def faults(self):
        bits = bytearray((COUNT + 7) // 8)
        for c in self.used:
            bits[(c - 2) >> 3] |= 1 << ((c - 2) & 7)
        root = struct.pack("<BB18xIQ", 0x81, 0, 2, len(bits)) + b"".join(self.top)
        self.assertLessEqual(len(root), SECTOR)
        image = bytearray((HEAP + COUNT) * SECTOR)
        image[3:11] = b"EXFAT   "
        struct.pack_into("<IIIII", image, 80, 4, 4, HEAP, COUNT, 3)
        image[108], image[109] = 9, 0
        struct.pack_into(f"<{COUNT + 2}I", image, 4 * SECTOR, *self.fat)
        for cluster, body in {2: bytes(bits), 3: root, **self.data}.items():
            at = (HEAP + cluster - 2) * SECTOR
            image[at:at + len(body)] = body
        path = self.root/"image"
        path.write_bytes(image)
        return m.look(path)

    def test_a_clean_card(self):
        inner = []
        self.add("a folder with a long name", [(10, 10)], folder=True)
        self.add("save.srm", [(11, 11)], inner)
        self.data[10] = b"".join(inner)
        self.add("game", [(20, 90)])
        self.add("pieces", [(12, 14), (100, 130), (8, 9)])
        self.assertEqual(self.faults(), [])

    def test_what_happened_on_c(self):
        """A log without its mark, a system file on the same block, the log
        deleted, and an update file that takes the block and its chain."""
        self.add("old.log", [(30, 30)])
        self.used.discard(30)
        self.assertEqual(self.faults(), [("free", "/old.log")])
        self.top.clear()
        self.add("SYSTEM", [(20, 40)], contiguous=False)
        self.add("old.log", [(30, 30)], contiguous=True)
        self.assertEqual(self.faults(), [("shared", "/SYSTEM", "/old.log")])
        self.top.pop()
        self.used.discard(30)
        self.assertEqual(self.faults(), [("free", "/SYSTEM")])
        self.add("update", [(50, 52), (30, 30), (60, 69)])
        self.assertEqual(self.faults(), [("shared", "/SYSTEM", "/update")])

    def test_one_missing_mark_anywhere_in_a_run(self):
        self.add("game", [(17, 77)])
        for block in range(17, 78):
            self.used.discard(block)
            self.assertEqual(self.faults(), [("free", "/game")], block)
            self.used.add(block)
        self.assertEqual(self.faults(), [])

    def test_a_short_file_inside_a_long_one(self):
        self.add("long", [(20, 60)])
        self.add("inside", [(25, 26)])
        self.add("later", [(50, 51)])
        self.assertEqual(self.faults(), [("shared", "/inside", "/long"), ("shared", "/later", "/long")])

    def test_a_file_on_the_card_s_own_tables(self):
        self.add("bad", [(3, 3)])
        self.assertEqual(self.faults(), [("shared", "", "/bad")])

    def test_unreadable_volumes_are_not_called_clean(self):
        self.add("cut", [(20, 22)], contiguous=False)
        self.fat[21] = 0
        with self.assertRaises(ValueError):
            self.faults()
        self.top = [entry("outside", COUNT, 9 * SECTOR)]
        with self.assertRaises(ValueError):
            self.faults()
        (self.root/"fat").write_bytes(bytes(4096))
        with self.assertRaises(ValueError):
            m.look(self.root/"fat")


class Heal(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.keep = Path(folder.name)/"card", Path(folder.name)/"keep"
        (self.root/"Saves").mkdir(parents=True)
        self.save = self.root/"Saves/a.srm"
        self.save.write_bytes(b"progress")

    def test_only_small_files_that_share_nothing(self):
        (self.root/"b").write_bytes(b"b")
        with (self.root/"big").open("wb") as f:
            f.truncate(m.HEAL_BYTES + 1)
        before = self.save.stat()
        done = m.heal([("free", "/Saves/a.srm"), ("free", "/b"), ("free", "/big"), ("free", "/gone"),
                       ("free", "/Saves"), ("shared", "/b", "/c")], self.root, self.keep)
        self.assertEqual(done, ["/Saves/a.srm"])
        self.assertEqual(self.save.read_bytes(), b"progress")
        self.assertEqual(self.save.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertEqual(list(self.keep.iterdir()), [])

    def test_power_lost_at_any_step(self):
        """The next pass puts the file back, and never over a newer one."""
        real = m.put
        for stop in range(1, 4):
            self.save.write_bytes(b"progress")
            calls = []

            def put(path, data):
                calls.append(path)
                if len(calls) == stop:
                    if path.name == ".bird-heal":
                        path.write_bytes(data[:3])
                    raise OSError("power")
                real(path, data)
            m.put = put
            try:
                with self.assertRaises(OSError):
                    m.heal([("free", "/Saves/a.srm")], self.root, self.keep)
            finally:
                m.put = real
            m.restore(self.root, self.keep)
            self.assertEqual(self.save.read_bytes(), b"progress", stop)
            self.assertFalse((self.keep/"name").exists())
            self.assertEqual([p.name for p in self.save.parent.iterdir()], ["a.srm"])
        real(self.keep/"file", b"older")
        real(self.keep/"name", b"Saves/a.srm")
        m.restore(self.root, self.keep)
        self.assertEqual(self.save.read_bytes(), b"progress")


if __name__ == "__main__":
    unittest.main()
