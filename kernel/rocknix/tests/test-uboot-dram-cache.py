#!/usr/bin/env python3

import hashlib
from importlib import import_module
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import mock_open, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "uboot-fast"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trim"))
dram = import_module("bird-dram-cache")
guard = import_module("verify-boot-prefix")
EMPTY = dram.MAGIC + struct.pack("<I", 1) + bytes(28)
RECORD_OFFSET = 1024


def spl(record=b"", offset=RECORD_OFFSET):
    data = bytearray(dram.SPL_SLOT)
    data[4:12] = b"eGON.BT0"
    struct.pack_into("<II", data, 12, dram.EGON_STAMP, len(data))
    data[offset:offset + len(record)] = record
    struct.pack_into("<I", data, 12, dram.word_sum(data))
    return bytes(data)


class DramCacheTest(unittest.TestCase):
    def test_tier1_accepts_only_balanced_records_and_exact_prefix(self):
        kernel = b"fixture"
        prefix = bytes(dram.PRIMARY) + spl(EMPTY, guard.CACHE_OFFSET) + b"pinned FIT"
        start = dram.PRIMARY + guard.CACHE_OFFSET

        def replace(record):
            return prefix[:start] + record + prefix[start + len(record):]

        def sha(data):
            return hashlib.sha256(data).hexdigest()

        with patch.multiple(guard, PREFIX_BYTES=len(prefix), TIER1_KERNEL=sha(kernel),
                            EMPTY_CACHE=sha(prefix)):
            self.assertEqual(guard.verify(prefix, kernel), sha(prefix))
            sid = [1, 2, 3, 4]
            for geometry in [(10, 15, 2, 1), (10, 16, 1, 0)]:
                valid = replace(dram.pack_record(sid, geometry, EMPTY))
                self.assertEqual(guard.verify(valid, kernel), sha(valid))
            for geometry in [(7, 15, 2, 1), (10, 19, 2, 1), (10, 15, 3, 1), (10, 15, 2, 2)]:
                with self.assertRaisesRegex(ValueError, "invalid DRAM"):
                    guard.verify(replace(dram.pack_record(sid, geometry, EMPTY)), kernel)
            # Corrupt the record checksum while preserving the eGON sum.
            bad = bytearray(dram.pack_record(sid, (10, 15, 2, 1), EMPTY))
            check, balance = struct.unpack_from("<II", bad, 32)
            struct.pack_into("<II", bad, 32, check + 1, balance - 1)
            with self.assertRaisesRegex(ValueError, "invalid DRAM"):
                guard.verify(replace(bad), kernel)
            for pos in [0, dram.PRIMARY + 12, start + 39, start + 40, len(prefix) - 1]:
                changed = bytearray(valid)
                changed[pos] ^= 1
                with self.assertRaises(ValueError):
                    guard.verify(changed, kernel)
            with self.assertRaises(ValueError):
                guard.verify(valid[:-1], kernel)
            with self.assertRaises(ValueError):
                guard.verify(valid, kernel + b"x")

    def test_tier1_actual_prefix_and_kernel(self):
        work = Path(__file__).resolve().parents[2] / "work"
        original = work / "bird-fixed-xor-pair/fixed-xor-pair-prefix-16m.bin"
        cache = work / "bird-uboot-one-copy-dram-final/bird-uboot-one-copy-dram.bin"
        kernel = work / "rocknix-source-trim1-prescan-a/build/KERNEL.lz4"
        if not all(p.is_file() for p in (original, cache, kernel)):
            print("skip - pinned Tier 1 card prefix, kernel or one-copy cache image unavailable")
            return
        prefix = original.read_bytes()
        frame = kernel.read_bytes()
        self.assertEqual(guard.verify(prefix, frame), guard.FIXED_XOR)
        image = cache.read_bytes()
        base = prefix[dram.PRIMARY:dram.PRIMARY + len(image)]
        candidate, _ = import_module("build-one-copy").build(base, frame)
        self.assertEqual(candidate[dram.SPL_SLOT:], image[dram.SPL_SLOT:])
        result = prefix[:dram.PRIMARY] + image + prefix[dram.PRIMARY + len(image):]
        self.assertEqual(guard.verify(result, frame), guard.EMPTY_CACHE)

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
