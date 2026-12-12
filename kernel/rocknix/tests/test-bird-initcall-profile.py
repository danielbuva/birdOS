#!/usr/bin/env python3
"""Offline tests for the kernel initcall profiler."""

import hashlib
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[3]
PROFILE = runpy.run_path(str(ROOT / "bird-initcall-profile.py"))

DMESG = """\
[    0.000000] Booting Linux on physical CPU 0x0000000000 [0x410fd034]
[    0.010000] calling  init_mmap_min_addr+0x0/0x48 @ 1
[    0.010010] initcall init_mmap_min_addr+0x0/0x48 returned 0 after 10 usecs
[    0.020000] calling  sun4i_drv_init+0x0/0x40 @ 1
[    0.040000] probe of 6000000.display-engine returned 0 after 19500 usecs
[    0.041000] initcall sun4i_drv_init+0x0/0x40 returned 0 after 21000 usecs
[    0.050000] calling  snd_soc_init+0x0/0x80 @ 1
[    0.090000] initcall snd_soc_init+0x0/0x80 returned 0 after 40000 usecs
[    0.091000] calling  musb_driver_init+0x0/0x30 @ 85
[    0.100000] calling  sunxi_mmc_driver_init+0x0/0x30 @ 1
[    0.112000] probe of 4020000.mmc returned -517 after 300 usecs
[    0.113000] initcall sunxi_mmc_driver_init+0x0/0x30 returned 0 after 13000 usecs
[    0.120000] initcall musb_driver_init+0x0/0x30 returned 0 after 29000 usecs
[    0.200000] Freeing unused kernel memory: 2048K
[    0.201000] Run /init as init process
"""
KALLSYMS = """\
ffff800081234560 d __initcall__kmod_drm__305_120_sun4i_drv_init6
ffff800081234568 d __initcall__kmod_soc_core__410_3400_snd_soc_init4
ffff800081234570 d __initcall_init_mmap_min_addr0
"""
LAUNCHER = "direct launcher start boot_ms=480\nfirst_frame_visible boot_ms=520 input_ready=1\n"


class ParseTests(unittest.TestCase):
    def test_pairs_calls_probes_and_async(self):
        parsed = PROFILE["parse_dmesg"](DMESG)
        names = {call["name"]: call for call in parsed["initcalls"]}
        self.assertEqual(names["sun4i_drv_init"]["usecs"], 21000)
        self.assertEqual(names["sun4i_drv_init"]["start_ms"], 20.0)
        self.assertEqual(names["musb_driver_init"]["pid"], 85)
        self.assertEqual([p["result"] for p in parsed["probes"]], [0, -517])
        self.assertEqual(parsed["unfinished"], [])

    def test_levels_from_initcall_symbols(self):
        levels = PROFILE["parse_levels"](KALLSYMS)
        self.assertEqual(levels, dict(sun4i_drv_init="device", snd_soc_init="subsys",
                                      init_mmap_min_addr="pure"))

    def test_report_ranks_and_marks_defer_candidates(self):
        report = PROFILE["build_report"](DMESG, PROFILE["parse_levels"](KALLSYMS), LAUNCHER,
                                         dict(boot_id="abc", release_id="v6.23"))
        self.assertIn("add up to **74.0 ms**", report)
        self.assertIn("29.0 ms but overlap boot", report)
        first = report.index("`snd_soc_init`")
        self.assertLess(first, report.index("`sun4i_drv_init`"))
        self.assertIn("| 1 | `snd_soc_init` | subsys | 40.00 | 50.0 | sync | audio | defer candidate |",
                      report)
        self.assertIn("| 2 | `musb_driver_init` | ? | 29.00 | 91.0 | async | USB | defer candidate |",
                      report)
        self.assertIn("| First usable menu frame | 520.0 |", report)
        self.assertIn("| `/init` starts (initramfs) | 201.0 |", report)
        self.assertIn("-517 is EPROBE_DEFER", report)
        # audio (40) + storage (13) are synchronous and not needed for the frame.
        self.assertIn("**53.0 ms** (2 calls)", report)
        self.assertIn("## Longest silent gaps", report)

    def test_userspace_modules_and_unmatched_returns_do_not_inflate_pid1(self):
        early = "[    0.009000] initcall orphan+0x0/0x20 returned 0 after 8000 usecs\n"
        late = """\
[    0.900000] calling  late_radio+0x0/0x20 [wifi] @ 1
[    1.000000] probe of late.device returned 0 after 100000 usecs
[    1.100000] initcall late_radio+0x0/0x20 [wifi] returned 0 after 200000 usecs
"""
        report = PROFILE["build_report"](early + DMESG + late)
        self.assertIn("add up to **74.0 ms**", report)
        self.assertIn("| unknown |", report)
        self.assertIn("Last initcall returns | 120.0", report)
        self.assertNotIn("late_radio", report)
        self.assertNotIn("late.device", report)
        self.assertIn("late_radio", PROFILE["build_report"](late))
        self.assertEqual(PROFILE["classify"]("slab_sysfs_init")[1], False)
        with self.assertRaisesRegex(ValueError, "no completed initcalls"):
            PROFILE["build_report"]("[    0.201000] Run /init as init process\n" + late)

    def test_report_refuses_a_boot_without_initcall_debug(self):
        with self.assertRaisesRegex(ValueError, "no initcall records"):
            PROFILE["build_report"]("[    0.000000] Booting Linux\n")


class SelectorTests(unittest.TestCase):
    SELECTOR = ("LABEL BIRD\n  LINUX /bird-releases/v6.23/KERNEL\n"
                "  APPEND boot=LABEL=BIRD quiet panic=5\n")

    def test_adds_arguments_once_and_keeps_other_bytes(self):
        profiled = PROFILE["add_profile_args"](self.SELECTOR)
        self.assertEqual(profiled, self.SELECTOR.replace(
            "panic=5\n", "panic=5 initcall_debug log_buf_len=4M\n"))
        with self.assertRaisesRegex(ValueError, "already has initcall_debug"):
            PROFILE["add_profile_args"](profiled)
        with self.assertRaisesRegex(ValueError, "exactly one APPEND"):
            PROFILE["add_profile_args"]("LABEL BIRD\n")

    def test_device_write_verifies_read_back(self):
        calls = []

        class Bench:
            @staticmethod
            def usb(*args, script=None):
                calls.append((args, script))
                digest = hashlib.sha256(script.encode()).hexdigest()
                return subprocess.CompletedProcess(args, 0, stdout=f"{digest}  /flash/x\n")

            @staticmethod
            def require_success(result):
                return result.stdout

        PROFILE["device_write"](Bench, "/flash/x", "data\n",
                                hashlib.sha256(b"data\n").hexdigest())
        (args, script), = calls
        self.assertEqual(args[0], "run")
        self.assertIn('libc.mount(None, b"/flash", None, 1056, None)', args[1])
        self.assertIn("mv -f /flash/x.bird-new /flash/x", args[1])
        with self.assertRaisesRegex(RuntimeError, "does not read back"):
            PROFILE["device_write"](Bench, "/flash/x", "data\n", "0" * 64)

    def test_offline_report_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "dmesg.txt").write_text(DMESG)
            (directory / "initcall-symbols.txt").write_text(KALLSYMS)
            self.assertEqual(PROFILE["main"](["report", str(directory)]), 0)
            self.assertIn("Kernel boot initcall profile", (directory / "report.md").read_text())

    def test_local_levels_require_selected_kernel_and_matching_map(self):
        def sha(data):
            return hashlib.sha256(data).hexdigest()

        bench = Mock()
        read = PROFILE["build_symbols"]
        with tempfile.TemporaryDirectory() as tmp, patch("subprocess.check_output", return_value=b"image"):
            build = Path(tmp)
            for selector in ("", self.SELECTOR + self.SELECTOR):
                with self.assertRaisesRegex(ValueError, "single versioned"):
                    read(bench, selector, build)
            bench.usb.assert_not_called()
            (build / "KERNEL.lz4").write_bytes(b"frame")
            (build / "System.map").write_text("0 T unrelated\n" + KALLSYMS)
            (build / "sha256sums.txt").write_text(
                f"{sha(b'image')}  Image\n{sha((build / 'System.map').read_bytes())}  System.map\n")
            bench.require_success.return_value = sha(b"other")
            with self.assertRaisesRegex(ValueError, "selected release"):
                read(bench, self.SELECTOR, build)
            bench.require_success.return_value = sha(b"frame") + "  /flash/bird-releases/v6.23/KERNEL"
            labels = read(bench, self.SELECTOR, build)
            self.assertNotIn("unrelated", labels)
            self.assertEqual(PROFILE["parse_levels"](labels), PROFILE["parse_levels"](KALLSYMS))
            (build / "System.map").write_text("changed")
            with self.assertRaisesRegex(ValueError, "System.map"):
                read(bench, self.SELECTOR, build)


if __name__ == "__main__":
    unittest.main()
