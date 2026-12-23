#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the SPL replay's descriptor checks without an emulator or build."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "uboot-fast/check"))
from spl_idma import chain


class Descriptors(unittest.TestCase):
    base = 0x4ff801c0

    def table(self, dest, size):
        records = []
        for offset in range(0, size, 32768):
            addr = self.base + 16 * len(records)
            last = offset + 32768 >= size
            flags = 0x80000010 | (8 if not offset else 0) | (4 if last else 2)
            records.append([flags, min(size - offset, 32768), (dest + offset) // 4,
                            0 if last else (addr + 16) // 4])
        return records

    def decode(self, records, dest, length, dlba=None):
        def read(addr, n):
            self.assertEqual(n, 16)
            return struct.pack("<4I", *records[(addr - self.base) // 16])

        return chain(read, self.base, self.base // 4 if dlba is None else dlba, dest, length)

    def test_three_windows_and_exact_chunk_end(self):
        for dest, sectors, expected in ((0x40000000, 81, 2), (0x4a000000, 693, 11),
                                        (0x4a056840, 71, 2), (0x4a000000, 768, 12)):
            length = sectors * 512
            entries = self.decode(self.table(dest, length), dest, length)
            self.assertEqual(len(entries), expected)
            self.assertEqual(sum(n for _, _, n in entries), length)

    def test_any_corrupt_field_stops_before_the_write(self):
        dest, length = 0x4a000000, 693 * 512
        for i in range(11):
            for field in range(4):
                records = self.table(dest, length)
                records[i][field] ^= 1
                with self.assertRaises(AssertionError):
                    self.decode(records, dest, length)
        with self.assertRaises(AssertionError):
            self.decode(self.table(dest, length), dest, length, self.base)

    def test_no_stack_allocator_sram_bss_or_crossing_an_end(self):
        for dest, length in ((0x20000, 4096), (0x4fd00000, 4096), (0x4fe00000, 4096),
                             (self.base, 4096), (0x4a07f040, 4096), (0x40000000, 0x40200),
                             (0x4a000004, 4096), (0x4a000000, 0x60200), (0x4a000000, 512)):
            with self.assertRaises(AssertionError):
                self.decode(self.table(dest, length), dest, length)


if __name__ == "__main__":
    unittest.main()
