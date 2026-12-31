#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
import runpy
import struct
import unittest
from pathlib import Path

audit = runpy.run_path(str(Path(__file__).with_name("audit-settled.py")))
sites, overlap = audit["sites"], audit["overlap"]


class LinkedRecords(unittest.TestCase):
    def test_guard_available_before_the_card_answers(self):
        def ready(start, op=0xd503201f):
            return audit["available_to_driver"](start, struct.pack("<II", op, 0xd65f03c0), 0x60000, 0x80000)

        self.assertTrue(ready(0x5fff8, 0x97ffffff))    # bl to an earlier routine
        self.assertFalse(ready(0x5fffc))               # crosses the driver's boundary
        self.assertFalse(ready(0x60000))
        self.assertFalse(ready(0x5fff8, 0x94000002))   # bl to the first missing word
        self.assertFalse(ready(0x5fff8, 0x54000040))   # b.eq to the same word

    def test_restart_count_fits_one_publication(self):
        def check(start, op=0x14000001):
            audit["check_count"](start, struct.pack("<II", op, 0xd65f03c0), 0x20000, 0x31000, 0x61000)

        for at in (0x1fff8, 0x31000, 0x3effc, 0x3fff8, 0x60ff8):
            check(at)
        for at in (0x1fffc, 0x30000, 0x3fffc, 0x60ffc, 0x80000):
            with self.assertRaisesRegex(ValueError, "driver"):
                check(at)
        for call in (0x94000002, 0x17ffffff, 0xd61f0200, 0xd63f0020):
            with self.assertRaisesRegex(ValueError, "call out"):
                check(0x35000, call)

    def test_middle_objects(self):
        text = """ .data.driver 0x1080 0x10 vmlinux.o
 .bird_late.m.000010.ro
                0x2000 0x18 vmlinux.o
 .bird_late.m.000011.cold 0x2018 0x10 vmlinux.o
 .bird_late.0.000002.ro 0x3000 0x10 vmlinux.o
"""
        tables, data, cold = audit["linked_ranges"](text, 0x2000, 0x3000, 0x4000)
        self.assertEqual(tables, [(0x2000, 0x2018), (0x3000, 0x3010)])
        self.assertEqual(cold, [(0x2018, 0x2028)])
        refs = [(None, 0x1080), (0x1088, 0x2008), (None, 0x2020)]
        audit["check_tables"](tables, data, refs, cold)
        for target in (0x1080, 0x2008, 0x2020):
            with self.assertRaisesRegex(ValueError, "front"):
                audit["check_tables"](tables, data, refs + [(0x90, target)], cold)
        for old, new in (("0x2000", "0x2ff0"), ("0x3000", "0x2800"), (".m.", ".1.")):
            with self.assertRaisesRegex(ValueError, "misplaced"):
                audit["linked_ranges"](text.replace(old, new), 0x2000, 0x3000, 0x4000)

    def test_cold_code(self):
        def check(refs):
            audit["check_tables"]([], [(0x100, 0x120)], refs, [(0x200, 0x210)])
        check([(None, 0x200), (0x40, 0x210)])
        for source in (0x40, 0x108):
            with self.assertRaisesRegex(ValueError, "cold code"):
                check([(None, 0x100), (source, 0x20c)])

    def test_front_reader(self):
        # A late registration names two linked writable objects. The
        # pointer to the middle of the table is in the second one.
        refs = [(None, 0x1000), (0x1008, 0x1100), (0x1100, 0x1008), (0x1108, 0x2008)]

        def check(edges):
            audit["check_tables"]([(0x2000, 0x2010)], [(0x1000, 0x1010), (0x1100, 0x1110)], edges)

        check(refs + [(0x80, 0x2010)])
        for target in (0x2008, 0x1008, 0x1100):
            with self.assertRaisesRegex(ValueError, "front"):
                check(refs + [(0x80, target)])  # e.g. an early parameter
        with self.assertRaisesRegex(ValueError, "no late user"):
            check(refs[1:])
        with self.assertRaisesRegex(ValueError, "no reader"):
            check([(0x1108, 0x2008)])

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

    def test_alternative_source(self):
        def check(source, length):
            record = struct.pack("<iiHBB", 0x1000, source - 0x1004, 2, 8, length)
            audit["check_source"](record, 0x1000, 0x2000, 0x3000)
        check(0x1ff8, 8)
        for at, size in ((0x1ffc, 8), (0x2000, 0)):
            with self.assertRaisesRegex(ValueError, "late alternative source"):
                check(at, size)

    def test_late_edits(self):
        def check(kind, target, size, record=b"", edited=None, room=4, functions=()):
            audit["check_edit"](kind, target, size, record, 0x1000, (0x2000, 0x3000), 0x1080,
                                functions, set() if edited is None else edited, room)

        def alt(cap, length, replacement, callback=0x7c):
            return struct.pack("<iiHBB", 0x1000, callback, cap, length, replacement)

        for record in (alt(1, 4, 4), alt(0x8001, 4, 0)):
            check("alternatives", 0x2000, 4, record)
        check("alternatives", 0x2000, 8, alt(1, 8, 8))
        for bad in (alt(1, 12, 12), alt(1, 0, 0), alt(0x8001, 4, 0, 0x78), alt(1, 4, 0)):
            with self.assertRaisesRegex(ValueError, "late alternative"):
                check("alternatives", 0x2000, 4, bad)
        check("switches", 0x2000, 4, functions={0x2000})
        for kind, size in (("shift", 4), ("ptr", 16)):
            with self.assertRaisesRegex(ValueError, "recording breakpoint"):
                check(kind, 0x2000, size, functions={0x2000 + size - 4})
        edited = set()
        check("ptr", 0x2ff0, 16, edited=edited)
        self.assertEqual(edited, {0x2ff0, 0x2ff4, 0x2ff8, 0x2ffc})
        with self.assertRaisesRegex(ValueError, "two edits"):
            check("switches", 0x2ffc, 4, edited=edited)
        with self.assertRaisesRegex(ValueError, "boundary"):
            check("ptr", 0x2ff4, 16)
        with self.assertRaisesRegex(ValueError, "too many"):
            check("ptr", 0x2ff0, 16, room=3)

    def test_late_writers(self):
        writers = audit["WRITERS"]
        calls = {(writer, "bird_late_patch"): 1 for writer in writers.values()}
        calls[writers["switches"], "bird_late_patch"] = 2
        calls[writers["alternatives"], "bird_late_patch"] = 2
        calls["bring", "apply_edits"] = 1
        calls["bird_late_patch", "aarch64_insn_patch_text_nosync"] = 1
        audit["check_writers"](writers, lambda a, b: calls[a, b])
        for missing in calls:
            with self.subTest(missing=missing), self.assertRaises(ValueError):
                audit["check_writers"](writers, lambda a, b: calls[a, b] - ((a, b) == missing))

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
