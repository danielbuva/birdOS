#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
import runpy
import struct
import unittest
from pathlib import Path

audit = runpy.run_path(str(Path(__file__).with_name("audit-settled.py")))
sites, overlap = audit["sites"], audit["overlap"]


class LinkedRecords(unittest.TestCase):
    def test_alt_original_not_replacement(self):
        entry = struct.pack("<iiHBB", -32, 48, 2, 8, 8)
        self.assertEqual(list(sites(entry, 0x1000, "alternatives")), [(0xfe0, 8)])

    def test_zero_length_alternative_keeps_address(self):
        entry = struct.pack("<iiHBB", -4, 48, 2, 0, 0)
        self.assertEqual(list(sites(entry, 0x1000, "alternatives")), [(0xffc, 4)])
        with self.assertRaises(ValueError):
            list(sites(struct.pack("<iiHBB", -4, 48, 2, 0, 4), 0x1000, "alternatives"))

    def test_relative_from_each_entry(self):
        entry = struct.pack("<iiq", 0x20, 8, 0)
        self.assertEqual(list(sites(entry * 2, 0x1000, "switches")),
                         [(0x1020, 4), (0x1030, 4)])

    def test_constant_patch_spans(self):
        record = struct.pack("<i", -4)
        self.assertEqual(list(sites(record, 0x1000, "ptr")), [(0xffc, 16)])
        self.assertEqual(list(sites(record, 0x1000, "shift")), [(0xffc, 4)])
        self.assertTrue(overlap(0xffc, 16, 0x1000, 0x2000))
        self.assertFalse(overlap(0xffc, 4, 0x1000, 0x2000))
        self.assertFalse(overlap(0x2000, 4, 0x1000, 0x2000))

    def test_reject_malformed(self):
        for raw in (b"", b"x"*5, struct.pack("<i", 1)):
            with self.assertRaises(ValueError):
                list(sites(raw, 0x1000, "shift"))

    def test_start_calls(self):
        self.assertEqual(audit["called"](struct.pack("<2i", 0x100, -8), 0x1000), [0x1100, 0xffc])
        for raw in b"", b"x" * 5:
            with self.assertRaises(ValueError):
                audit["called"](raw, 0x1000)

    def test_calls_are_followed(self):
        def word(kind, far):
            return {"bl": 0x94000000 | far & 0x3ffffff, "b": 0x14000000 | far & 0x3ffffff, "b.ne": 0x54000001 | (far & 0x7ffff) << 5,
                    "cbnz": 0xb5000003 | (far & 0x7ffff) << 5, "tbz": 0x36080004 | (far & 0x3fff) << 5, "nop": 0xd503201f}[kind]
        for kind in "bl", "b", "b.ne", "cbnz", "tbz":
            for far in 3, -3:
                self.assertEqual(list(audit["branches"](struct.pack("<2I", word("nop", 0), word(kind, far)), 0x1000)), [0x1004 + 4 * far])
        # one -> two -> late, and nobody follows what a message calls
        functions = [(0x1000, "one"), (0x1008, "two"), (0x1010, "_printk"), (0x1018, "alone"), (0x1020, "late"), (0x1028, "end")]
        code = struct.pack("<10I", word("bl", 2), word("bl", 3), word("nop", 0), word("b", 5), word("bl", 2), *[word("nop", 0)] * 5)
        found = audit["reached"]([0x1000], functions, lambda a, b: code[a - 0x1000:b - 0x1000])
        self.assertEqual({name for _, name in found}, {"one", "two", "_printk", "late"})


if __name__ == "__main__":
    unittest.main()
