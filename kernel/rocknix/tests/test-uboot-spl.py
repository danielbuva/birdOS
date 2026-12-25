#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise loader replay checks without an emulator or build."""
import hashlib
from pathlib import Path
import runpy
import struct
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "uboot-fast/check"))
import bl31
import bl31_restart
from spl_idma import chain
from spl_waits import READY, Attempt, faults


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


class CardWaits(unittest.TestCase):
    def test_reset_and_ready_sequence(self):
        for full, waits in ((False, [50, 1, 10, 300, 50, 50, 50]),
                            (True, [2000, 1000, 10, 300, 1000, 2000, 1000])):
            pulses = [(0x78, 0, 2), (0x78, 1, 3), (0x100, 0x2000005, 4)]
            trial = Attempt(full, waits=waits, polls=[0, 1], reset=0, pulses=pulses)
            trial.check()
            for i in range(len(waits)):
                waits[i] += 1
                with self.assertRaises(AssertionError):
                    trial.check()
                waits[i] -= 1
            pulses.pop()
            with self.assertRaises(AssertionError):
                trial.check()

    def test_held_reset_cannot_issue_commands(self):
        trial = Attempt(False, waits=[50] + [1] * 1000, reset=0)
        trial.check(1000, reset_failed=True)
        trial.commands.append(0)
        with self.assertRaises(AssertionError):
            trial.check(1000, reset_failed=True)


class Notices(unittest.TestCase):
    def test_tree_fixup_preserves_firmware_reservation_and_other_properties(self):
        path = "/reserved-memory/secmon@40000000"
        cache = "/cpus/l2-cache"
        reserved = {"reg": struct.pack(">QQ", 0x40000000, 0x40000), "no-map": b""}
        before = {path: reserved, cache: {"phandle": b"test"}, "/chosen": {"a": b"b"}}
        after = {**before, cache: {**before[cache], "cache-sets": struct.pack(">I", 512),
                                  "cache-line-size": struct.pack(">I", 64),
                                  "cache-size": struct.pack(">I", 524288)}}
        bl31.check_tree(before, after)
        for key, change in ((path, {"reg": reserved["reg"]}), (cache, before[cache]),
                            (cache, {**after[cache], "phandle": b"bad"}), ("/chosen", {})):
            with self.assertRaises(AssertionError):
                bl31.check_tree(before, {**after, key: change})
        wrong = {**before, path: {**reserved, "reg": bytes(16)}}
        with self.assertRaises(AssertionError):
            bl31.check_tree(wrong, {**after, path: wrong[path]})
        # bird-boot's small tree has neither node. BL31 adds its reserved memory.
        small = {"": {}, "/soc": {"a": b"b"}}
        added = {**small, "/reserved-memory": {}, "/reserved-memory/tf-a@40000000": reserved}
        bl31.check_tree(small, added)
        for bad in (small, {**added, "/soc": {}}, {**added, "/reserved-memory/tf-a@40000000": {**reserved, "reg": bytes(16)}}):
            with self.assertRaises((AssertionError, ValueError)):
                bl31.check_tree(small, bad)

    def test_only_calls_to_the_logger_can_change(self):
        reference = bytearray(0x8101)
        trial = bytearray(len(reference))
        sites = [0x1548, 0x155c, 0x1658, 0x16cc]
        for i in sites:
            struct.pack_into("<I", reference, i, 0x94000000 + (0x7d40 - i) // 4)
            struct.pack_into("<I", trial, i, 0xd503201f)
        with self.assertRaises(ValueError):
            bl31.PATCH["quiet"](reference)  # unpinned input
        log = bl31.BASE + 0x7d40
        with patch.dict(bl31.PATCH, REFERENCE=hashlib.sha256(reference).hexdigest(),
                        QUIET=hashlib.sha256(trial).hexdigest()):
            self.assertEqual(bl31.compare(reference, trial, log), sites)
            with self.assertRaises(ValueError):
                bl31.compare(reference, trial, log + 4)
            for i in [*sites, 0x177c, 0x7d40, -1]:
                bad = trial.copy()
                bad[i] ^= 1
                with self.assertRaises(ValueError):
                    bl31.compare(reference, bad, log)
            with self.assertRaises(ValueError):
                bl31.compare(reference, trial[:-1], log)

    def test_restart_patch_keeps_to_its_five_words(self):
        code = bl31_restart.PATCH
        with self.assertRaises(ValueError):
            code["restart"](bytes(0x8101))    # unpinned input
        image = bytearray(0x8101)
        struct.pack_into("<5I", image, code["SITE"], *code["BEFORE"])
        sha = lambda data: hashlib.sha256(data).hexdigest()
        after = code["swap"](image, sha(image), code["BEFORE"], code["AFTER"])
        self.assertEqual(code["swap"](after, sha(after), code["AFTER"], code["BEFORE"]), image)
        self.assertEqual({i & ~3 for i in range(len(image)) if image[i] != after[i]},
                         set(range(code["SITE"], code["SITE"] + 20, 4)))
        with self.assertRaises(ValueError):
            code["swap"](after, sha(after), code["BEFORE"], code["AFTER"])

    def test_every_answer_at_25_mhz_has_its_faults(self):
        slow, fast = faults(False), faults(True)
        self.assertEqual(max(fast.values()), len(READY))
        self.assertEqual({n for name, n in fast.items() if name.startswith("none@")}, set(range(7, 15)))
        self.assertEqual({READY[n - 1] for name, n in fast.items() if name.startswith("data-crc@")}, {51, 6})
        self.assertFalse([name for name in slow if "@" in name])


class RomLength(unittest.TestCase):
    """A first stage of another length: two header words, and the package behind it."""
    tool = runpy.run_path(str(Path(bl31.__file__).with_name("rom-length.py")))

    def loader(self, used, proper=b""):
        spl = bytearray(range(1, 256)) * 160
        spl = spl[:used].ljust(40960, b"\0")
        spl[4:12], spl[0x14:0x18] = b"eGON.BT0", bytes(4)
        struct.pack_into("<2I", spl, 12, 0x5f0a6c39, 40960)
        struct.pack_into("<I", spl, 12, sum(struct.unpack("<10240I", spl)) & 0xffffffff)
        names = b"data-offset\0data-size\0"
        cell = lambda name, value: struct.pack(">4I", 3, 4, name, value)
        tree = (struct.pack(">I4x", 1) + struct.pack(">I", 1) + b"images\0\0" + struct.pack(">I", 1) + b"atf\0" +
                cell(0, 0) + cell(12, 700) + struct.pack(">4I", 2, 2, 2, 9))
        head = struct.pack(">10I", 0xd00dfeed, 40 + len(tree) + 24, 40, 40 + len(tree), 0, 17, 16, 0, 24, len(tree))
        fit = (head + tree + names.ljust(24, b"\0"))
        fit = (fit + b"\x5a" * 700).ljust(1024, b"\0")
        return bytes(spl) + (fit.ljust(20480, b"\0") + proper if proper else fit)

    def test_only_the_header_changes_and_u_boot_stays(self):
        for proper in (b"", b"U-Boot" * 100):
            old = self.loader(37800, proper)
            for length in (37888, 38400, 45056, 49152):
                new = self.tool["resize"](old, length)
                self.assertEqual({i & ~3 for i in range(37800) if new[i] != old[i]}, {12, 16})
                self.assertFalse(any(new[37800:length]))
                self.assertEqual(new[length:length + 1024], old[40960:41984])
                self.assertEqual(self.tool["FEL"]["spl_header"](new)[0], length)
                if proper:
                    self.assertEqual(new[61440:], old[61440:])
                else:
                    self.assertEqual(len(new) - length, 1024)

    def test_refusals(self):
        for length in (0, 32768, 37376, 40000, 49664):
            with self.assertRaises(ValueError):
                self.tool["resize"](self.loader(37800), length)
        full = self.loader(37800, b"U-Boot")
        near = full[:40960 + 1024] + bytes(4096) + b"U-Boot"
        with self.assertRaises(ValueError):
            self.tool["resize"](near, 49152)
        with self.assertRaises(ValueError):
            self.tool["resize"](self.tool["resize"](full, 45056), 49152)


if __name__ == "__main__":
    unittest.main()
