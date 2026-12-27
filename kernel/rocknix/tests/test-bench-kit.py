#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""tools/bench/kit.sh on a made-up /proc and /sys: memory sums and the bytes it sends a pad."""
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

KIT = Path("tools/bench/kit.sh").resolve()


class Kit(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        proc = self.root / "proc"
        (proc / "12").mkdir(parents=True)
        (proc / "uptime").write_text("41.50 100.00\n")
        (proc / "meminfo").write_text("MemTotal: 1000 kB\nMemFree: 100 kB\nMemAvailable: 640 kB\n")
        (proc / "12" / "smaps_rollup").write_text("Rss: 90 kB\nPss: 70 kB\nPss_Anon: 5 kB\n")
        (proc / "12" / "comm").write_text("menu\n")
        self.env = dict(os.environ, KIT_PROC=str(proc), KIT_SYS=str(self.root / "sys"),
                        TMPDIR=str(self.root), KIT_BITS="64")
        self.shells = [["sh"]] + [["busybox", "sh"]] * bool(subprocess.run(
            "command -v busybox", shell=True, capture_output=True).returncode == 0)

    def tearDown(self):
        self.dir.cleanup()

    def kit(self, shell, *args, **env):
        return subprocess.run([*shell, str(KIT), *args], env=dict(self.env, **env), check=True,
                              capture_output=True, text=True).stdout

    def test_memory(self):
        for shell in self.shells:
            out = self.kit(shell, "mem")
            self.assertIn("in_use_kb 360", out)
            self.assertIn("70 12 menu", out)
            self.assertIn("pss_total_kb 70", out)

    def test_press(self):
        for shell in self.shells:
            for bits, layout in (("64", "<qqHHi"), ("32", "<iiHHi")):
                pad = self.root / "event0"
                pad.write_bytes(b"")
                self.kit(shell, "press", str(pad), "304", "1", KIT_BITS=bits)
                events = [e[2:] for e in struct.iter_unpack(layout, pad.read_bytes())]
                self.assertEqual(events, [(1, 304, 1), (0, 0, 0), (1, 304, 0), (0, 0, 0)])

    def test_script(self):
        pad, steps = self.root / "event0", self.root / "steps"
        pad.write_bytes(b"")
        steps.write_text("# a tap\nwait 1\ntap 545\n")
        self.assertIn("41.50 tap 545", self.kit(["sh"], "script", str(pad), str(steps)))
        self.assertEqual(len(pad.read_bytes()), 4 * 24)


if __name__ == "__main__":
    unittest.main()
