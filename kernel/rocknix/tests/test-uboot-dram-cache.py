#!/usr/bin/env python3

from importlib import import_module
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import mock_open, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "uboot-fast"))
dram = import_module("bird-dram-cache")
EMPTY = dram.MAGIC + struct.pack("<I", 1) + bytes(28)
RECORD_OFFSET = 1024


def spl(record=b""):
    data = bytearray(dram.SPL_SLOT)
    data[4:12] = b"eGON.BT0"
    struct.pack_into("<II", data, 12, dram.EGON_STAMP, len(data))
    data[RECORD_OFFSET:RECORD_OFFSET + len(record)] = record
    struct.pack_into("<I", data, 12, dram.word_sum(data))
    return bytes(data)


class DramCacheTest(unittest.TestCase):
    def test_decode_h700_controller_readback(self):
        registers = [0x16, 0x80808, 0, 0, 0x1F1F, 0x7070707, 0xF070707, 0xF0F, 0x3F3F]
        self.assertEqual(dram.CTL_BASE, 0x047FB000)
        self.assertEqual(dram.decode(0xC3080020, registers), [(10, 15, 2, 1)])
        self.assertEqual(dram.decode(0x9F, registers), [])

    def test_decode_another_geometry(self):
        geometry = (10, 16, 1, 0)
        registers = dram.addrmap(*geometry)
        self.assertEqual(dram.decode(0x01001020, registers), [geometry])
        self.assertEqual(dram.size_mib(*geometry), 1024)

    def test_record_requires_matching_boot_memory_size(self):
        geometry = (10, 16, 1, 0)
        with patch("builtins.open", mock_open(read_data=struct.pack(">QQ", 0x40000000, 1 << 30))):
            dram.check_memory_size(geometry)
        with patch("builtins.open", mock_open(read_data=struct.pack(">QQ", 0x40000000, 2 << 30))):
            with self.assertRaisesRegex(SystemExit, "memory sizes differ"):
                dram.check_memory_size(geometry)

    def test_record_preserves_checksum_and_clears_exactly(self):
        original = spl(EMPTY)
        stored = dram.pack_record([1, 2, 3, 4], (10, 16, 1, 0), EMPTY)
        populated = original[:RECORD_OFFSET] + stored + original[RECORD_OFFSET + dram.RECORD.size:]
        self.assertTrue(dram.egon_valid(populated))
        self.assertEqual(dram.find_record(populated), RECORD_OFFSET)
        self.assertEqual(dram.parse_record(stored),
                         {"valid": True, "sid": [1, 2, 3, 4], "geometry": (10, 16, 1, 0)})
        self.assertEqual(dram.pack_record(None, None, stored), EMPTY)
        self.assertFalse(dram.parse_record(stored[:32] + bytes(8))["valid"])

    def test_assembly_preserves_fit_and_rejects_unexpected_spl(self):
        control = spl()
        fit = b"\xd0\x0d\xfe\xedverified FIT"
        self.assertEqual(dram.assemble(control + fit, control, spl(EMPTY)), spl(EMPTY) + fit)
        with self.assertRaisesRegex(ValueError, "unpatched SPL"):
            dram.assemble(control + fit, spl(EMPTY), spl(EMPTY))
        with self.assertRaisesRegex(ValueError, "empty DRAM cache"):
            dram.assemble(control + fit, control, control)
        with self.assertRaisesRegex(ValueError, "invalid checksum"):
            dram.assemble(control + fit, control, spl(EMPTY)[:-1] + b"\xff")


if __name__ == "__main__":
    unittest.main()
