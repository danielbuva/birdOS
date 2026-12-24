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


if __name__ == "__main__":
    unittest.main()
