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
direct = import_module("assemble-direct")
guest = import_module("check-release-boot")
fixture = import_module("limit-fixture")
bench = import_module("bench-decoder")
import headroom
import inline_profile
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

    def test_headroom_boundaries(self):
        image = one_copy.lz4.parse_lz4_frame(kernel_frame(image_size=4096)).output
        for bound in (BOUND, headroom.WINDOW):
            for delta in (-1, 0, 1):
                data, frame = fixture.frame_at_size(image, bound + delta)
                self.assertEqual(len(frame), bound + delta)
                if delta > 0:
                    with self.assertRaisesRegex(ValueError, "compressed kernel"):
                        one_copy.validate_kernel(frame, TEMP, bound)
                else:
                    self.assertEqual(one_copy.validate_kernel(frame, TEMP, bound),
                                     (len(data) + 4095) & ~4095)
                    with self.assertRaisesRegex(ValueError, "end marker"):
                        one_copy.validate_kernel(frame[:-1], TEMP, bound)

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

    def test_only_changes_kernel_address_in_the_accepted_fit(self):
        base_path = KERNEL / "work/bird-fixed-xor-pair/fixed-xor-pair.bin"
        if not base_path.is_file():
            print("skip - accepted fixed-XOR local binary unavailable")
            return
        base = base_path.read_bytes()
        candidate, _ = one_copy.build(base, kernel_frame())
        self.assertEqual(len(base), len(candidate))
        self.assertEqual(
            [(index, bytes([a]), bytes([b])) for index, (a, b) in enumerate(zip(base, candidate)) if a != b],
            [(0x456A6, b"0", b"2"), (0x456A7, b"8", b"0")],
        )


class DecoderBenchTest(unittest.TestCase):
    def test_offsets_are_only_for_the_exact_loader(self):
        self.assertEqual(set(bench.OFFSETS), set(headroom.DIGESTS))
        for mode in bench.OFFSETS:
            with self.assertRaisesRegex(ValueError, "firmware"):
                bench.proper(mode, bytes(411977))

    def test_shifts_preserve_calls_and_keep_constants_fixed(self):
        code = (bytes(range(251)) * 1200)[:292168]
        for mode, shift, limit in bench.cases("layout"):
            self.assertEqual(limit, headroom.WINDOW)
            part = bench.layout(code, shift)
            self.assertEqual(part[shift:shift + 0x4000], code[0x2c000:0x30000])
            self.assertEqual(part[0x5000:], code[0x31000:0x35000])
            entry = bench.OFFSETS[mode][0] - 0x2c000 + shift
            self.assertEqual(entry // 4096, 0)
        for shift in (-4, 2, 32):
            with self.assertRaises(ValueError):
                bench.layout(code, shift)
        with self.assertRaises(ValueError):
            bench.layout(code[:-1], 0)

    def test_limit_comparison_holds_code_location_fixed(self):
        limits = bench.cases("limits")
        self.assertEqual(len(limits), 6)
        for mode in ("control", "wide"):
            for limit in (BOUND, headroom.WINDOW):
                self.assertIn((mode, 0, limit), limits)


class InlineDiagnosticTest(unittest.TestCase):
    def test_recorder_output_needs_pre_relocation_ticks_and_exact_per_file_reads(self):
        recorder = import_module("check-ticks")
        hz = 62_500_000
        unit = hz//1000
        points = [400, 500, 550, 610, 640, 1130, 1160, 1168, 0, 1170, 1400, 1410, 1600]
        detail = [unit*t for t in (560, 570, 1180)]
        for i, ms in enumerate((620, 660, 1140, 1164)):
            sectors = (recorder.LENGTHS[i]+511)//512+i
            detail.extend((ms*unit, unit, 512*sectors, i+1))

        def prop(name, cells):
            return "bird,boot-"+name+" "+"".join(f"{x:016x}" for x in cells)+"\n"

        ticks = prop("ticks", [hz]+[t*unit for t in points])
        sizes = prop("file-bytes", recorder.LENGTHS+[0])
        extra = prop("detail", detail)
        recorder.check(ticks+sizes+extra)
        bounds = (*range(410, 490, 10), *range(551, 557), 580, 590)
        extended = prop("detail", detail+[t*unit for t in bounds])
        recorder.check(ticks+sizes+extended, init=True)
        with self.assertRaises(ValueError):
            recorder.check(ticks+sizes+extended)
        with self.assertRaises(ValueError):
            recorder.check(ticks+sizes+extra, init=True)
        for bad in (ticks+sizes, ticks+sizes+extra*2,
                    prop("ticks", [hz, 0]+[t*unit for t in points[1:]])+sizes+extra,
                    ticks+sizes+prop("detail", detail[:-1]+[3]),
                    ticks+sizes+prop("detail", detail[:-2]+[detail[-2]+512, 4])):
            with self.assertRaises(ValueError):
                recorder.check(bad)

    def test_requires_matched_link_and_preserves_copy_code(self):
        def linked(shift):
            return {name: (idx*256+shift, b"code") for idx, name in enumerate(inline_profile.HOT)}
        baseline = linked(0)
        with patch("builtins.print"):
            inline_profile.compare(baseline, linked(768))
            for name in inline_profile.HOT:
                for offset in (4, 8, 32):
                    moved = linked(768)
                    pc, code = moved[name]
                    moved[name] = (pc+offset, code)
                    with self.assertRaisesRegex(ValueError, "offset"):
                        inline_profile.compare(baseline, moved)
            with self.assertRaisesRegex(ValueError, "copy"):
                inline_profile.compare(baseline, dict(baseline, memcpy=(1024, b"oops")))

    def test_uninstrumented_cache_call_order(self):
        self.assertNotIn("early", headroom.DIGESTS)
        symbols = {name: (i*256, b"") for i, name in enumerate(inline_profile.INIT_SYMBOLS)}

        def linked(*targets):
            code = b"".join(struct.pack("<I", 0x94000000 | (((t-1024)//4-i) & 0x3ffffff))
                            for i, t in enumerate(targets))
            return dict(symbols, board_init_f=(1024, code))

        control = linked(1280, 1536)
        early = linked(512, 1280, 1536, 768, 1024)
        inline_profile.check_window(control, False)
        inline_profile.check_window(early, True)
        for bad in (control, linked(1280, 512, 1536, 768, 1024),
                    linked(512, 1280, 1536, 768), linked(512, 1280, 768, 1536, 1024)):
            with self.assertRaisesRegex(ValueError, "window"):
                inline_profile.check_window(bad, True)

    def test_requires_pinned_diagnostic_and_real_map(self):
        self.assertNotIn("timed", headroom.DIGESTS)
        sha = direct.fit.sha256
        with patch.multiple(inline_profile, FIT_SHA=sha(b"fit"), GUEST_SHA=sha(b"entry"),
                            INIT_FIT=sha(b"init"), INIT_GUEST=sha(b"extended"),
                            CACHE_FIT=sha(b"cache"), CACHE_GUEST=sha(b"cache-guest")):
            self.assertEqual(inline_profile.check_pair(b"fit", b"entry"), "inline")
            self.assertEqual(inline_profile.check_pair(b"init", b"extended"), "init")
            self.assertEqual(inline_profile.check_pair(b"cache", b"cache-guest"), "icache")
            for pair in ((b"bad", b"entry"), (b"fit", b"bad"),
                         (b"fit", b"extended"), (b"init", b"entry"), (b"cache", b"extended")):
                with self.assertRaises(ValueError):
                    inline_profile.check_pair(*pair)
        lines = [f"{0x4a000000+i*4:x} 4 T {name}" for i, name in enumerate(inline_profile.HOT)]
        image = bytes(4*len(lines))
        self.assertEqual(inline_profile.mapped("\n".join(lines), image)["booti_setup"][0], 0)
        for bad in (lines[:-1], lines+lines, ["4a100000 4 T memcpy"]+lines):
            with self.assertRaises(ValueError):
                inline_profile.mapped("\n".join(bad), image)


class DirectLz4Test(unittest.TestCase):
    def test_counter_fit_and_guest_are_a_separate_pinned_pair(self):
        self.assertNotIn("ticks", headroom.DIGESTS)
        sha = direct.fit.sha256
        with patch.multiple(guest, PROFILE_FIT_SHA=sha(b"fit"), PROFILE_GUEST_SHA=sha(b"stub")):
            guest.check_profile_fit(b"fit", b"stub")
            with self.assertRaisesRegex(ValueError, "FIT"):
                guest.check_profile_fit(b"bad", b"stub")
            with self.assertRaisesRegex(ValueError, "guest"):
                guest.check_profile_fit(b"fit", b"bad")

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

    def setUp(self):
        self.env = dict(kernel_comp_addr_r=0x40200000, kernel_addr_r=TEMP,
                        kernel_comp_size=BOUND, fdt_addr_r=0x4fa00000)

    def test_counts_decoded_bytes_and_checks_larger_reservation(self):
        limit = TEMP - 0x40200000
        self.assertEqual(direct.validate_layout(self.env, kernel_frame(image_size=limit)), 64)
        for frame in (kernel_frame(image_size=limit + 1), kernel_frame(flags=2),
                      kernel_frame(text_offset=0x80000), kernel_frame()[:-1]):
            with self.assertRaises(ValueError):
                direct.validate_layout(self.env, frame)

    def test_rejects_old_layout_or_overlap_even_on_short_frames(self):
        for change in (dict(kernel_comp_addr_r=TEMP), dict(kernel_addr_r=0x40200000),
                       dict(kernel_comp_size=BOUND + 1), dict(fdt_addr_r=TEMP + BOUND - 1)):
            with self.assertRaises(ValueError):
                direct.validate_layout(dict(self.env, **change), kernel_frame())
        with self.assertRaisesRegex(ValueError, "control"):
            direct.assemble(b"", b"", kernel_frame())

    def test_local_direct_fit_keeps_screened_boot_components(self):
        out = KERNEL / "work/bird-uboot-direct-lz4"
        if not out.is_dir():
            print("skip - local direct LZ4 build unavailable")
            return
        control = (out / "bird-uboot-one-copy-dram.bin").read_bytes()
        itb = (out / "direct.itb").read_bytes()
        candidate, copied = direct.assemble(control, itb, kernel_frame())
        with self.assertRaisesRegex(ValueError, "inline decoder"):
            direct.assemble(control, itb, kernel_frame(), inline=True)
        self.assertEqual(copied, 64)
        self.assertEqual(candidate, (out / "bird-uboot-direct-lz4.bin").read_bytes())
        self.assertEqual(control[:40960], candidate[:40960])
        for name in ("atf", "fdt-1"):
            data = direct.fit.parse_fit(itb)["/images/" + name]["data"]
            changed = itb.replace(data, bytes(len(data)))
            with self.assertRaises((SystemExit, ValueError)):
                direct.assemble(control, changed, kernel_frame())
        with self.assertRaisesRegex(ValueError, "environment"):
            direct.assemble(control, control[40960:], kernel_frame())
        proper = direct.fit.parse_fit(itb)["/images/uboot"]["data"]
        damaged = itb.replace(proper, bytes([proper[0] ^ 1]) + proper[1:])
        with self.assertRaisesRegex(ValueError, "proper rebuild"):
            direct.assemble(control, damaged, kernel_frame())

    def test_local_inline_build_preserves_the_direct_layout_and_control(self):
        out = KERNEL / "work/bird-uboot-inline-lz4"
        if not out.is_dir():
            print("skip - local inline LZ4 build unavailable")
            return
        control = (out / "bird-uboot-one-copy-dram.bin").read_bytes()
        reference = (out / "direct.itb").read_bytes()
        itb = (out / "inline.itb").read_bytes()
        frame = kernel_frame()
        baseline, _ = direct.assemble(control, reference, frame)
        candidate, copied = direct.assemble(control, itb, frame, inline=True)
        self.assertEqual(copied, 64)
        self.assertEqual(candidate, (out / "bird-uboot-inline-lz4.bin").read_bytes())
        self.assertEqual(baseline[:direct.SLOT], candidate[:direct.SLOT])
        before, after = (direct.fit.parse_fit(data) for data in (reference, itb))
        proper = after["/images/uboot"].pop("data")
        self.assertNotEqual(before["/images/uboot"].pop("data"), proper)
        self.assertEqual(before, after)
        with self.assertRaises(ValueError):
            direct.assemble(control, itb, frame)
        damaged = itb.replace(proper, bytes([proper[0] ^ 1]) + proper[1:])
        with self.assertRaisesRegex(ValueError, "inline decoder"):
            direct.assemble(control, damaged, frame, inline=True)


if __name__ == "__main__":
    unittest.main()
