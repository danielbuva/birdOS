#!/usr/bin/env python3

import ctypes as c
import hashlib
from importlib import import_module
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from unittest.mock import mock_open, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "uboot-fast"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trim"))
dram = import_module("bird-dram-cache")
guard = import_module("verify-boot-prefix")
EMPTY = dram.MAGIC + struct.pack("<I", 1) + bytes(28)
RECORD_OFFSET = 1024
BIRD = (0x00, 0x0C, 32768, 262144)
# Bytes 440..511 of the second test unit's 32 GB card (its boot code is zero).
CARD_A_TABLE = (
    "000000000000"
    "80feffff0cfeffff0080000000000400"
    "00feffff07feffff0080040000609f03"
    "00000000000000000000000000000000"
    "00000000000000000000000000000000"
    "55aa"
)


def mbr(*entries, signature=b"\x55\xaa", boot_code=b""):
    """A sector 0 with up to four (status, type, start, count) entries."""
    data = bytearray(512)
    data[:len(boot_code)] = boot_code
    for index, entry in enumerate(entries):
        if entry is not None:
            status, kind, start, count = entry
            struct.pack_into("<B3xB3xII", data, 446 + 16 * index, status, kind, start, count)
    data[510:512] = signature
    return bytes(data)


def repartition(prefix, sector0):
    return sector0 + prefix[512:]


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
        table = mbr(BIRD, None, None, (0x00, 0x0F, 294912, 999849984))
        prefix = table + bytes(dram.PRIMARY - 512) + spl(EMPTY, guard.CACHE_OFFSET) + b"pinned FIT"
        start = dram.PRIMARY + guard.CACHE_OFFSET

        def replace(record):
            return prefix[:start] + record + prefix[start + len(record):]

        def sha(data):
            return hashlib.sha256(data).hexdigest()

        masked = bytes(guard.MBR_MASKED) + prefix[guard.MBR_MASKED:]
        with patch.multiple(guard, PREFIX_BYTES=len(prefix), TIER1_KERNEL=sha(kernel),
                            EMPTY_CACHE_NORMALIZED=sha(masked)):
            self.assertEqual(guard.verify(prefix, kernel), sha(prefix))
            # Another card size and partitioning tool: same pinned bytes.
            other = repartition(prefix, mbr((0x80, 0x0C, 32768, 262144),
                                            (0x00, 0x07, 294912, 60776448)))
            self.assertEqual(guard.verify(other, kernel), sha(other))
            coded = repartition(prefix, mbr(BIRD, (0x00, 0x07, 294912, 1),
                                            boot_code=b"\xfa\xb8" * 40))
            self.assertEqual(guard.verify(coded, kernel), sha(coded))
            for table, message in [
                (mbr(BIRD, (0x00, 0x07, 294912, 1), signature=b"\x55\xab"), "signature"),
                (mbr(BIRD), "no data partition"),
                (mbr(BIRD, (0x00, 0x07, 32767, 300000)), "inside the boot prefix"),
                (mbr(BIRD, (0x00, 0x07, 100000, 300000)), "overlap"),
                (mbr(BIRD, (0x00, 0x07, 294912, 10), (0x00, 0x07, 294915, 10)), "overlap"),
                (mbr(None, BIRD, (0x00, 0x07, 294912, 1)), "BIRD must be"),
                (mbr((0x00, 0x0B, 32768, 262144), (0x00, 0x07, 294912, 1)), "BIRD must be"),
                (mbr((0x00, 0x0C, 65536, 262144), (0x00, 0x07, 327680, 1)), "BIRD must be"),
                (mbr((0x00, 0x0C, 32768, 262145), (0x00, 0x07, 294913, 1)), "BIRD must be"),
                (mbr((0x01, 0x0C, 32768, 262144), (0x00, 0x07, 294912, 1)), "entry 0"),
                (mbr(BIRD, (0x00, 0x07, 294912, 0)), "entry 1"),
            ]:
                with self.assertRaisesRegex(ValueError, message):
                    guard.verify(repartition(prefix, table), kernel)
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
            for pos in [510, 511, 512, dram.PRIMARY - 1, dram.PRIMARY + 12, start + 39,
                        start + 40, len(prefix) - 1]:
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

        def sha(data):
            return hashlib.sha256(data).hexdigest()

        # The original, unmasked pins of the one known-good card still hold.
        self.assertEqual(sha(prefix), "48cc625cb10b4d286937dd9dd856e3a5149cbd2ec4313f699aa5cec052ea9008")
        self.assertEqual(guard.verify(prefix, frame), sha(prefix))
        image = cache.read_bytes()
        base = prefix[dram.PRIMARY:dram.PRIMARY + len(image)]
        candidate, _ = import_module("build-one-copy").build(base, frame)
        self.assertEqual(candidate[dram.SPL_SLOT:], image[dram.SPL_SLOT:])
        result = prefix[:dram.PRIMARY] + image + prefix[dram.PRIMARY + len(image):]
        self.assertEqual(sha(result), "e207d2fac54ca2f662b696d103e317183465490d2f56847dec0d5bb05cdcf18c")
        self.assertEqual(guard.verify(result, frame), sha(result))
        # A 32 GB card partitioned by another tool: zero boot code, active
        # BIRD flag, exFAT data in entry 1.
        other = bytes(440) + bytes.fromhex(CARD_A_TABLE)
        for data in (prefix, result):
            moved = repartition(data, other)
            self.assertEqual(guard.verify(moved, frame), sha(moved))
        # A card that never held a longer U-Boot has zeros after the image.
        window = guard.UBOOT_WINDOW_END - guard.UBOOT_END
        fresh = repartition(result, other)[:guard.UBOOT_END] + bytes(window) + \
            result[guard.UBOOT_WINDOW_END:]
        self.assertEqual(guard.verify(fresh, frame), sha(fresh))
        for data, pos in [(repartition(result, other), guard.UBOOT_END),
                          (fresh, guard.UBOOT_END), (fresh, guard.UBOOT_WINDOW_END - 1),
                          (fresh, guard.UBOOT_WINDOW_END), (fresh, guard.UBOOT_END - 1),
                          (fresh, len(fresh) - 1)]:
            changed = bytearray(data)
            changed[pos] ^= 1
            with self.assertRaises(ValueError):
                guard.verify(bytes(changed), frame)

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


# Separate record experiment. No disk access or real training.
SOURCE = Path(__file__).resolve().parents[2]/"uboot-fast/optional/dram-record.c"
SID = (1, 2, 3, 4)
GEOMETRY = (10, 15, 2, 1)
U32 = c.c_uint32
TRAIN = c.CFUNCTYPE(U32, U32, U32, U32, U32)


def sector(geometry=GEOMETRY, sid=SID, version=1):
    block = struct.pack("<8sI4I4B", b"BIRDRAM1", version, *sid, *geometry).ljust(508, b"\0")
    return block + struct.pack("<I", zlib.crc32(block))


class SeparateRecord(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        library = Path(tmp.name)/"gate.so"
        subprocess.run(["clang", "-O2", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC",
                        SOURCE, "-o", library], check=True)
        cls.gate = c.CDLL(str(library)).bird_try_record
        cls.gate.restype = U32
        cls.gate.argtypes = [c.c_char_p, c.c_ulong, c.POINTER(U32), TRAIN]

    def attempt(self, block, expected=0, *, live=SID, measured=2048, trained=False):
        calls = []
        def train(*geometry):
            calls.append(geometry)
            return measured
        actual = self.gate(block, len(block), (U32*4)(*live), TRAIN(train))
        self.assertEqual(actual, expected)
        self.assertEqual(calls, [tuple(block[28:32])] if trained else [])

    def test_capacity_and_training(self):
        for mib, geometry in ((512, (10, 14, 1, 1)), (1024, (10, 15, 1, 1)), (2048, GEOMETRY)):
            block = sector(geometry)
            self.attempt(block, mib, measured=mib, trained=True)
            self.attempt(block, measured=0, trained=True)
            self.attempt(block, measured=mib//2, trained=True)

    def test_invalid_or_transferred(self):
        for i in range(4):
            live = list(SID)
            live[i] ^= 0x80000000
            self.attempt(sector(), live=live)
        for sid in ((0,)*4, (0xffffffff,)*4):
            self.attempt(sector(sid=sid), live=sid)
        self.attempt(sector(version=2))
        for geometry in ((7, 15, 2, 1), (10, 19, 2, 1), (10, 15, 0, 1),
                         (10, 15, 2, 2), (10, 16, 2, 1), (10, 13, 1, 1)):
            self.attempt(sector(geometry))

    def test_corruption_and_interruption(self):
        good = sector()
        self.attempt(bytes(512))
        self.attempt(good+b"x")
        for n in range(512):
            self.attempt(good[:n])
            torn = good[:n] + b"\xff"*(512-n)
            if torn != good:
                self.attempt(torn)
            for bit in range(8):
                changed = bytearray(good)
                changed[n] ^= 1 << bit
                self.attempt(bytes(changed))


if __name__ == "__main__":
    unittest.main()
