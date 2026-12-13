#!/usr/bin/env python3

from importlib import import_module
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

KERNEL = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KERNEL / "uboot-fast"))
quiet = import_module("assemble-quiet")
fixture = import_module("test-uboot-dram-cache")
dram = quiet.dram


class QuietBootTest(unittest.TestCase):
    def test_live_comparison_keeps_cache_out_and_detects_changed_rebuild(self):
        import headroom
        control = fixture.spl()
        quiet_spl = fixture.spl(b"quiet")
        fit = b"original verbose"
        base = control + fit
        sha = quiet.fit.sha256
        nodes = {"/images/uboot": {"data": b"loader"}, "/images/fdt-1": {"data": b"dtb"}}
        with patch.object(headroom, "CONTROL", sha(base)), \
                patch.multiple(quiet, LIVE_SPL_SHA=sha(quiet_spl), QUIET_BL31_SHA=sha(b"reduced")), \
                patch.object(quiet.fit, "parse_fit", return_value=nodes), \
                patch.object(quiet.fit, "verify_fit"):
            images = quiet.assemble(base, quiet_spl, b"verbose", b"reduced", live_spl=control)
            self.assertEqual(images["spl"], quiet_spl + fit)
            self.assertEqual(images["bl31"], control + b"original reduced")
            for rebuilt, reduced in ((control, fixture.spl(fixture.EMPTY)),
                                     (control, quiet_spl[:-1]+b"x"), (quiet_spl, quiet_spl)):
                with self.assertRaisesRegex(ValueError, "live-probe"):
                    quiet.assemble(base, reduced, b"verbose", b"reduced", live_spl=rebuilt)

    def test_rejects_unknown_control_and_lost_cache(self):
        control = fixture.spl(fixture.EMPTY)
        base = control + b"\xd0\x0d\xfe\xedFIT"
        with self.assertRaisesRegex(ValueError, "control image"):
            quiet.assemble(base, control, b"", b"")
        with patch.object(quiet, "CONTROL_SHA", quiet.fit.sha256(base)):
            for invalid in (control, control[:-1], fixture.spl(fixture.EMPTY, 2048)):
                with self.assertRaisesRegex(ValueError, "quiet SPL"):
                    quiet.assemble(base, invalid, b"", b"")
            for record in (b"", dram.pack_record([1, 2, 3, 4], (10, 16, 1, 0), fixture.EMPTY)):
                with self.assertRaisesRegex(ValueError, "empty DRAM cache"):
                    quiet.assemble(base, fixture.spl(record), b"", b"")

    def test_independent_stage_replacements_without_local_artifacts(self):
        control = fixture.spl(fixture.EMPTY)
        spl = fixture.spl(fixture.EMPTY, 2048)
        original = b"\xd0\x0d\xfe\xedloader:verbose:dtb"
        modified = b"\xd0\x0d\xfe\xedloader:reduced:dtb"
        base = control + original
        sha = quiet.fit.sha256
        nodes = {"/images/uboot": {"data": b"loader"}, "/images/fdt-1": {"data": b"dtb"}}
        with patch.multiple(quiet, CONTROL_SHA=sha(base), QUIET_SPL_SHA=sha(spl),
                            QUIET_BL31_SHA=sha(b"reduced")), \
                patch.object(quiet.fit, "parse_fit", return_value=nodes), \
                patch.object(quiet.fit, "verify_fit"):
            self.assertEqual(quiet.assemble(base, spl, b"verbose", b"reduced"),
                             {"spl": spl + original, "bl31": control + modified,
                              "both": spl + modified})
            for invalid in (b"verbose", b"reduced!", b"corrupt"):
                with self.assertRaisesRegex(ValueError, "BL31"):
                    quiet.assemble(base, spl, b"verbose", invalid)

    def test_local_images_isolate_changes_and_support_record_then_clear(self):
        out = KERNEL / "work/bird-uboot-quiet"
        if not out.is_dir():
            print("skip - build-one-copy-dram.sh --quiet-set outputs unavailable")
            return
        base = (out / "bird-uboot-one-copy-dram.bin").read_bytes()
        spl = (out / "quiet-spl.bin").read_bytes()
        verbose = (out / "bl31-20.bin").read_bytes()
        low = (out / "bl31-10.bin").read_bytes()
        images = quiet.assemble(base, spl, verbose, low)
        self.assertEqual(images["spl"], spl + base[dram.SPL_SLOT:])
        self.assertEqual(images["bl31"], base.replace(verbose, low))
        self.assertEqual(images["both"], images["spl"].replace(verbose, low))
        for name, image in images.items():
            self.assertEqual(image, (out / f"bird-uboot-quiet-{name}.bin").read_bytes())
            self.assertEqual(len(image), len(base))
            offset = dram.find_record(image)
            self.assertEqual(image[offset:offset + dram.RECORD.size], fixture.EMPTY)
            cached = dram.pack_record([1, 2, 3, 4], (10, 16, 1, 0), fixture.EMPTY)
            populated = image.replace(fixture.EMPTY, cached, 1)
            self.assertTrue(dram.egon_valid(populated))
            self.assertEqual(populated.replace(cached, dram.pack_record(None, None, cached)), image)
        for message in (b"U-Boot SPL ", b"DRAM:", b"Trying to boot from"):
            self.assertIn(message, base[:dram.SPL_SLOT])
            self.assertNotIn(message, spl)
        for message in (b"BL31: %s", b"BL31: Detected", b"BL31: Found U-Boot"):
            self.assertIn(message, verbose)
            self.assertNotIn(message, low)
        self.assertIn(b"Failed to set core voltage!", spl)
        self.assertIn(b"PMIC: Cannot read", low)
        with self.assertRaisesRegex(SystemExit, "pinned BL31"):
            quiet.assemble(base, spl, low, low)


if __name__ == "__main__":
    unittest.main()
