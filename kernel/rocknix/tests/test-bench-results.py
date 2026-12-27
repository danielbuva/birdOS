#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""From a film reading and the kit's output to a results file that the graphs take."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

BENCH = Path("tools/bench").resolve()


class Results(unittest.TestCase):
    def test_memory_parts_add_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            info = {"MemTotal": 2048000, "MemFree": 1800000, "MemAvailable": 1900000, "Active(file)": 100000,
                    "Inactive(file)": 50000, "KReclaimable": 10000, "AnonPages": 30000, "Shmem": 1000,
                    "SUnreclaim": 12000, "KernelStack": 2000, "PageTables": 1000}
            (tmp / "mem.txt").write_text(
                "".join(f"{k}: {v} kB\n" for k, v in info.items())
                + "in_use_kb 148000\n-- pss_kb anon_kb pid name\n12000 10000 5 pipewire\n"
                "4000 3000 6 sshd-session\n3000 2000 7 bird-launcher\n2000 1500 8 udhcpd\n"
                "1000 500 9 mystery\npss_total_kb 22000\n")
            out = tmp / "one.json"
            subprocess.run([sys.executable, "-B", BENCH / "results.py", out, "--system", "One", "--version",
                            "1", "--unit", "C", "--mem", tmp / "mem.txt"], check=True, capture_output=True)
            rows = {r["metric"]: r["value"] for r in json.loads(out.read_text())["rows"]}
            parts = sum(v for k, v in rows.items() if k.startswith("mem_part_"))
            # Everything in use but our own connection, to the rounding of each part.
            self.assertAlmostEqual(parts, rows["mem_in_use"], delta=0.5)
            self.assertAlmostEqual(rows["mem_in_use"], (148000 - 3000) / 1024, delta=0.1)
            self.assertEqual(rows["mem_part_reserve"], round(60000 / 1024, 1))
            self.assertEqual(rows["mem_part_sound"], round(10000 / 1024, 1))
            self.assertEqual(rows["mem_part_network"], round(1500 / 1024, 1))
            self.assertEqual(rows["mem_link"], round(3000 / 1024, 1))
            self.assertEqual(rows["mem_fixed"], round((2048 * 1024 - 2048000) / 1024, 1))
            subprocess.run([sys.executable, "-B", BENCH / "chart.py", "--join", tmp / "bench.json", out],
                           check=True, capture_output=True)
            subprocess.run([sys.executable, "-B", BENCH / "chart.py", tmp / "bench.json", "-o", tmp / "g"],
                           check=True, capture_output=True)
            self.assertIn("Kept free on purpose", (tmp / "g/memory-light.svg").read_text())

    def test_clocks_beside_the_speed(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "c.txt").write_text("governor ondemand\ncpu_max_khz 1416000\ncpu_khz_sampled 600000\n"
                                       "cpu_khz_resident 480000\ngpu_hz_mean 432000000\nbattery_mw 900\n")
            out = tmp / "one.json"
            subprocess.run([sys.executable, "-B", BENCH / "results.py", out, "--system", "One", "--version",
                            "1", "--unit", "C", "--clocks", tmp / "c.txt"], check=True, capture_output=True)
            data = json.loads(out.read_text())
            rows = {r["metric"]: r["value"] for r in data["rows"]}
            self.assertEqual(data["governor"], "ondemand")
            self.assertEqual(rows, {"menu_cpu_khz": 480000, "menu_gpu_mhz": 432, "menu_power_mw": 900,
                                    "cpu_max_khz": 1416000})
            subprocess.run([sys.executable, "-B", BENCH / "chart.py", "--join", tmp / "b.json", out],
                           check=True, capture_output=True)
            subprocess.run([sys.executable, "-B", BENCH / "chart.py", tmp / "b.json", "-o", tmp / "g"],
                           check=True, capture_output=True)
            self.assertIn("One: ondemand", (tmp / "g/clocks-light.svg").read_text())

    def test_from_measurements_to_graphs(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            spans = [{"metric": name, "status": "ok", "ms": ms, "uncertainty_ms": 8.3}
                     for name, ms in (("start_light", 500), ("start_first_picture", 900),
                                      ("start", 1500), ("start_usable", 1600))]
            spans.append({"metric": "game_first", "status": "review", "reason": "two clicks"})
            (tmp / "take1.json").write_text(json.dumps({"film": "IMG_1.MOV", "measures": spans}))
            (tmp / "mem.txt").write_text("total_kb 1000000\nin_use_kb 102400\npss_total_kb 20480\n")
            (tmp / "cpu.txt").write_text(
                "seconds 60.00\ncpu_khz_mean 1416000\nall_busy_ms 9000\n-- process: ms mcycles pid name\n"
                "7200 10195 12 retroarch\n60 84 13 pipewire\n-- threads of 12: ms\n7000 9912 12 retroarch\n")
            out = tmp / "results/one.json"

            def add(*args):
                subprocess.run([sys.executable, "-B", BENCH / "results.py", out, *args], check=True,
                               capture_output=True)
            add("--system", "One", "--version", "1", "--unit", "C")
            for _ in range(2):  # the same film again adds nothing
                add("--film", tmp / "take1.json")
            add("--mem", tmp / "mem.txt", "--cpu", tmp / "cpu.txt", "--process", "retroarch",
                "--pictures", "60", "--console", "GB", "--game", "2048", "--emulator", "x 1")
            add("--row", "start.stage.linux=900", "--method", "dmesg")
            rows = {r["metric"]: r for r in json.loads(out.read_text())["rows"]}
            self.assertEqual(len(json.loads(out.read_text())["rows"]), 9)
            self.assertEqual(rows["mem_in_use"]["value"], 100.0)
            self.assertEqual(rows["mem_processes"]["value"], 20.0)
            self.assertEqual(rows["emu_cpu_ms_per_picture"]["value"], 2.0)
            self.assertEqual(rows["emu_cpu_ms_per_picture"]["console"], "GB")
            self.assertNotIn("console", rows["start"])
            joined = tmp / "bench.json"
            chart = [sys.executable, "-B", BENCH / "chart.py"]
            subprocess.run([*chart, "--join", joined, out], check=True, capture_output=True)
            subprocess.run([*chart, joined, "-o", tmp / "graphs"], check=True, capture_output=True)
            svg = (tmp / "graphs/start-light.svg").read_text()
            self.assertIn("One", svg)
            # No logo seen: no logo part, and no part called unsplit for want of it.
            self.assertNotIn("To logo", svg)


if __name__ == "__main__":
    unittest.main()
