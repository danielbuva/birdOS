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
            self.assertIn("70 5 12 menu", out)
            self.assertIn("pss_total_kb 70", out)

    def test_memory_without_the_kit(self):
        proc = self.root / "proc"
        (proc / "12" / "stat").write_text("12 (menu) S 1 12 12 0\n")
        (proc / "13").mkdir()
        (proc / "13" / "smaps_rollup").write_text("Pss: 900 kB\n")
        (proc / "13" / "stat").write_text("13 (sort) S 1 55 55 0\n")
        for shell in self.shells:
            # exec keeps the shell's number, so it finds itself in the made-up /proc.
            start = f'mkdir -p {proc}/$$; echo "$$ (sh) S 1 55 55 0" > {proc}/$$/stat; exec "$@"'
            out = subprocess.run(["sh", "-c", start, "-", *shell, str(KIT), "mem"], env=self.env,
                                 check=True, capture_output=True, text=True).stdout
            self.assertIn("pss_total_kb 70", out)
            self.assertNotIn("900", out)

    def test_processor_time(self):
        proc = self.root / "proc"
        (self.root / "sys/devices/system/cpu/cpu0/cpufreq").mkdir(parents=True)
        (self.root / "sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq").write_text("1000000\n")
        (proc / "stat").write_text("cpu  100 0 50 900 0 0 0 0\n")
        (proc / "12" / "task" / "13").mkdir(parents=True)
        def stat(path, pid, ticks):
            path.write_text(f"{pid} (my (game)) S 1 1 1 0 -1 0 0 0 0 0 {ticks} 10 0 0\n")
        stat(proc / "12" / "stat", 12, 100)
        stat(proc / "12" / "task" / "13" / "stat", 13, 40)
        tools = self.root / "bin"
        tools.mkdir()
        # The kit's one sleep is where the second passes.
        (tools / "sleep").write_text(
            "#!/bin/sh\n"
            f"sed -i.was 's/ 100 10 0 0$/ 150 10 0 0/' {proc}/12/stat\n"
            f"sed -i.was 's/ 40 10 0 0$/ 70 10 0 0/' {proc}/12/task/13/stat\n"
            f"echo 'cpu  160 0 60 970 0 0 0 0' > {proc}/stat\n")
        (tools / "sleep").chmod(0o755)
        (tools / "getconf").write_text("#!/bin/sh\necho 100\n")
        (tools / "getconf").chmod(0o755)
        out = self.kit(["sh"], "cpu", "1", PATH=f"{tools}:{os.environ['PATH']}")
        self.assertIn("all_busy_ms 700", out)
        self.assertIn("500 500 12 my (game)", out)
        self.assertIn("300 300 13 my (game)", out)

    def test_clocks(self):
        sys_ = self.root / "sys"
        for path, text in (("devices/system/cpu/cpu0/cpufreq/scaling_cur_freq", "1008000"),
                           ("devices/system/cpu/cpu0/cpufreq/scaling_governor", "ondemand"),
                           ("devices/system/cpu/cpu0/cpufreq/scaling_max_freq", "1416000"),
                           ("class/devfreq/x.gpu/cur_freq", "432000000"),
                           ("class/power_supply/b/type", "Battery"), ("class/power_supply/b/status", "Discharging"),
                           ("class/power_supply/b/voltage_now", "4000000"),
                           ("class/power_supply/b/current_now", "-250000"),
                           ("class/regulator/regulator.1/name", "vdd-cpu"),
                           ("class/regulator/regulator.1/microvolts", "1150000")):
            (sys_ / path).parent.mkdir(parents=True, exist_ok=True)
            (sys_ / path).write_text(text + "\n")
        for shell in self.shells:
            out = self.kit(shell, "clocks", "1")
            for line in ("governor ondemand", "cpu_max_khz 1416000", "cpu_khz_sampled 1008000",
                         "gpu_hz_mean 432000000", "cpu_uv_mean 1150000", "battery_mw 1000"):
                self.assertIn(line, out)

    def test_boot_marks(self):
        proc = self.root / "proc"
        mark = proc / "device-tree/bootstage/3"
        mark.mkdir(parents=True)
        (mark / "name").write_bytes(b"main_loop\0")
        (mark / "mark").write_bytes(struct.pack(">I", 366000))
        fields = " ".join(["0"] * 18)
        (proc / "12" / "stat").write_text(f"12 (the menu) S {fields} 77 0\n")
        out = self.root / "out"
        self.kit(["sh"], "boot", str(out))
        self.assertEqual((out / "bootstage").read_text().split(), ["3", "main_loop", "366000"])
        self.assertEqual((out / "started").read_text(), "77 12 the menu\n")
        self.assertEqual((out / "uptime").read_text(), "41.50 100.00\n")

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
