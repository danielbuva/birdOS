#!/usr/bin/env python3

from importlib import import_module
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

KERNEL = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KERNEL / "uboot-fast"))
sys.path.insert(0, str(KERNEL / "rocknix/trim"))
one_copy = import_module("build-one-copy")
guest = import_module("check-release-boot")
import headroom
from check import frame as frame_plan

TEMP = 0x44000000
BOUND = 0x10C014D


def kernel_frame(*, text_offset=0, image_size=0x14F0000, flags=10, magic=b"ARM\x64"):
    image = bytearray(64)
    struct.pack_into("<QQQ", image, 8, text_offset, image_size, flags)
    image[56:60] = magic
    descriptor = b"\x60\x40"
    checksum = (one_copy.lz4.xxh32(descriptor) >> 8) & 0xFF
    return (b"\x04\x22\x4d\x18" + descriptor + bytes([checksum])
            + struct.pack("<I", 0x80000000 | len(image)) + image + bytes(4))


class FramePlanTest(unittest.TestCase):
    def test_model_matches_driver(self):
        fast = KERNEL / "uboot-fast"
        patch = (fast / "jump/patches/stream.patch").read_text()
        values = {words[1]: int(words[2], 0) for words in map(str.split, patch.splitlines())
                  if len(words) >= 3 and words[0] == "+#define" and words[1] in
                  ("BIRD_IDMA_LEN", "BIRD_READ_TICKS_PER_KB", "BIRD_DECODE_TICKS_PER_KB")}
        self.assertEqual(values["BIRD_IDMA_LEN"], frame_plan.DESC)
        self.assertEqual(values["BIRD_READ_TICKS_PER_KB"], frame_plan.READ_TICKS_PER_KIB)
        self.assertEqual(values["BIRD_DECODE_TICKS_PER_KB"], frame_plan.DECODE_TICKS_PER_KIB)
        self.assertIn("CONFIG_SYS_MMC_MAX_BLK_COUNT=65535", (fast / "base.config").read_text().splitlines())

    def raw(self, first=65521, last=6124, descriptor=0x40):
        # Three independent raw blocks, each with a block checksum. Vary
        # the first cut by a byte around the end of a 64 KiB descriptor.
        header = bytes((0x70, descriptor))
        data = bytearray(b"\x04\x22\x4d\x18" + header)
        data.append((one_copy.lz4.xxh32(header) >> 8) & 255)
        image = kernel_frame()[11:75].ljust(first, b"\0")
        blocks = image, bytes(65536), bytes(last)
        for block in blocks:
            data += struct.pack("<I", 0x80000000 | len(block)) + block
            data += struct.pack("<I", one_copy.lz4.xxh32(block))
        return bytes(data) + bytes(4), b"".join(blocks)

    def test_publication_and_nominal_deadline(self):
        data, image = self.raw()
        self.assertEqual(len(data), 2 * 65536 + 6144)
        self.assertEqual(one_copy.lz4.parse_lz4_frame(data).block_ends, ())
        plan = frame_plan.report(data, image, detail=True)
        self.assertEqual(plan["steps"][0], dict(input_end=65536, output_end=65521,
                                               first_closed=131072, fits_budget=True))
        self.assertEqual(plan["required_bytes"], 6144)
        self.assertEqual(plan["remaining_by_budget"], len(image) - 65521)
        self.assertIsNone(plan["steps"][1]["first_closed"])
        later = frame_plan.report(*self.raw(first=65522), detail=True)
        self.assertEqual(later["published_bytes"], 65536)
        self.assertIsNone(later["steps"][0]["first_closed"])
        # Identical output and cuts but a larger advertised maximum.
        large = frame_plan.report(*self.raw(descriptor=0x70))
        self.assertEqual(large["remaining_by_input"], plan["remaining_by_input"])
        self.assertEqual(large["remaining_by_budget"], len(image))
        self.assertGreater(large["required_bytes"], plan["required_bytes"])

    def test_tail_and_limits(self):
        data, image = self.raw(last=6123)
        ordinary = frame_plan.report(data, image)
        joined = frame_plan.report(data, image, joined_tail=True)
        self.assertEqual(ordinary["sectors"], joined["sectors"])
        self.assertEqual(ordinary["bulk_bytes"] + 512, joined["bulk_bytes"])
        self.assertEqual(ordinary["remaining_by_budget"], len(image))
        self.assertEqual(joined["remaining_by_budget"], len(image) - 65521)
        self.assertEqual(frame_plan.bulk_bytes(4095), 0)
        self.assertEqual(frame_plan.bulk_bytes(4095, True), 4096)
        self.assertEqual(frame_plan.bulk_bytes(65535 * 512), 65535 * 512)
        with self.assertRaisesRegex(ValueError, "split command"):
            frame_plan.bulk_bytes(65535 * 512 + 1, True)
        with self.assertRaisesRegex(ValueError, "Image mismatch"):
            frame_plan.report(data, image[:-1])
        with self.assertRaises(one_copy.lz4.VerificationError):
            frame_plan.report(data[:-5], image)


class OneCopyTest(unittest.TestCase):
    def test_aligned_image_preserves_linux_entry(self):
        self.assertEqual(one_copy.validate_kernel(kernel_frame(), TEMP, BOUND), 0x14F0000)

    def test_rejects_images_that_require_relocation(self):
        for frame in (kernel_frame(text_offset=0x80000), kernel_frame(flags=2)):
            with self.assertRaisesRegex(ValueError, "existing aligned entry"):
                one_copy.validate_kernel(frame, TEMP, BOUND)

    def test_rejects_invalid_images_and_overlap(self):
        frame = kernel_frame()
        with self.assertRaisesRegex(ValueError, "compressed kernel"):
            one_copy.validate_kernel(frame, TEMP, len(frame) - 1)
        with self.assertRaisesRegex(ValueError, "compressed kernel"):
            one_copy.validate_kernel(frame, one_copy.LINUX_LOAD + BOUND - 1, BOUND)
        with self.assertRaisesRegex(ValueError, "uncompressed kernel"):
            one_copy.validate_kernel(kernel_frame(image_size=TEMP - one_copy.LINUX_LOAD + 1), TEMP, BOUND)
        with self.assertRaisesRegex(ValueError, "ARM64 Image"):
            one_copy.validate_kernel(kernel_frame(magic=b"oops"), TEMP, BOUND)
        with self.assertRaisesRegex(ValueError, "LZ4"):
            one_copy.validate_kernel(frame[:-1], TEMP, BOUND)

    def test_all_ram_maps_reject_overlapping_reservations(self):
        env = dict(kernel_comp_size=headroom.WINDOW, fdt_addr_r=0x4fa00000,
                   scriptaddr=0x4fc00000, pxefile_addr_r=0x4fd00000,
                   fdtoverlay_addr_r=0x4fe00000, ramdisk_addr_r=0x4ff00000)
        sizes = dict(dtb=49090, initrd=445157, selector=318)
        for capacity in (512, 1024, 2048):
            for src, dst in ((TEMP, one_copy.LINUX_LOAD), (one_copy.LINUX_LOAD, TEMP)):
                env.update(kernel_addr_r=src, kernel_comp_addr_r=dst)
                headroom.check_map(env, capacity, **sizes)
                for start in (src, dst, 0x40000000, 0x4fa00000, 0x4ff00000,
                              0x40000000 + (capacity << 20) - 4096):
                    with self.assertRaisesRegex(ValueError, "overlap"):
                        headroom.check_map(env, capacity, **sizes,
                                           reserved=[(start, start + 4096, "collision")])
                with self.assertRaises(ValueError):
                    headroom.check_map(dict(env, kernel_comp_size=headroom.WINDOW+1),
                                       capacity, **sizes)

    def test_reservation_and_decoder_capacity_are_independent(self):
        with self.assertRaisesRegex(ValueError, "uncompressed kernel"):
            one_copy.validate_kernel(kernel_frame(image_size=63), TEMP, BOUND)
        with self.assertRaisesRegex(ValueError, "output exceeds"):
            one_copy.lz4.parse_lz4_frame(kernel_frame(), output_limit=63)
        frame = bytearray(kernel_frame())
        frame[4] &= ~0x20
        with self.assertRaisesRegex(ValueError, "independent"):
            one_copy.validate_kernel(frame, TEMP, BOUND)

    def test_rejects_unrecognized_base(self):
        with self.assertRaisesRegex(ValueError, "accepted fixed-XOR"):
            one_copy.build(bytes(one_copy.fixed_xor.EXPECTED["combined"][0]), kernel_frame())


class GuestCounterTest(unittest.TestCase):
    def test_guest_counter_requires_one_valid_sample_and_uses_its_frequency(self):
        sample = b"bird-lz4 0000000000000020 0000000003b9aca0\n"
        self.assertEqual(guest.decoder_instructions(sample), 512)
        pair = sample + b"bird-placement 0000000000000002 0000000003b9aca0\n"
        self.assertEqual(guest.decoder_instructions(pair), 512)
        self.assertEqual(guest.decoder_instructions(pair, placement=True), 32)
        with self.assertRaises(ValueError):
            guest.decoder_instructions(pair * 2, placement=True)
        self.assertEqual(guest.decoder_instructions(sample.replace(b"03b9aca0", b"3b9aca00")), 32)
        for invalid in (b"", sample * 2, sample[:20], sample.replace(b"0020", b"0000"),
                        sample.replace(b"03b9aca0", b"00000000")):
            with self.assertRaises(ValueError):
                guest.decoder_instructions(invalid)


if __name__ == "__main__":
    unittest.main()
