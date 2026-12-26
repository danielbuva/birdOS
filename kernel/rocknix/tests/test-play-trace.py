#!/usr/bin/env python3
"""tools/a53/play-trace: its arithmetic on known events, a live run against
known work where the host allows it, and the offline reader."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
from host_wait import process_read
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
TESTS = ROOT / "kernel/rocknix/tests"
A53 = ROOT / "tools/a53"
CC = os.getenv("CC", "cc")
FLAGS = ["-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror"]

spec = importlib.util.spec_from_file_location("play_trace", A53 / "play_trace.py")
play_trace = importlib.util.module_from_spec(spec)
spec.loader.exec_module(play_trace)


def run_row(**changes):
    thread = {"name": "retroarch", "process": "retroarch", "tid": 9, "class": "normal:0", "cpus": "f",
              "cpu_pct": 23.0, "on_cpu_pct": [10, 30, 30, 30], "wakes_per_s": 121.0, "every_ms": 8.3,
              "burst_us_p50": 1900, "burst_us_p99": 2400, "burst_us_max": 3000, "moves_per_s": 30.0,
              "preempted_per_s": 2.0, "wait_us_max": 90, "mcycles": 3300.0, "ipc": 0.8, "energy_index": .23}
    row = {"play_trace": 1, "label": "gb", "kernel": "7.0.11", "seconds": 10.0, "place": [],
           "pictures": {"client": "retroarch", "mode_hz": 60.0006, "refreshes": 600, "shown": 598,
                        "per_second": 59.8, "usual_stay": 1, "late": 2, "longest_stay": 2},
           "cpu": {"busy_pct": [9, 8, 7, 6], "idle_exits_per_s": [900, 100, 90, 80],
                   "all_idle_exits_per_s": 800, "switches_per_s": 2800, "waiting_pct": .3},
           "energy_model": {"index": .31}, "threads": [thread],
           "gpu": {}, "battery": {"status": "Discharging", "mv_mean": 3800.0}, "celsius_mean": 36.0,
           "trace": {"cpu_pct": .8, "lost": 0, "out_of_order": 0, "threads_dropped": 0}}
    for key, value in changes.items():
        if isinstance(value, dict):
            row[key] = {**row.get(key, {}), **value}
        else:
            row[key] = value
    return row


class Reader(unittest.TestCase):
    def text(self, *found):
        return "noise\n" + "\n".join(json.dumps(r) for r in found)

    def test_report(self):
        spinner = {**run_row()["threads"][0], "name": "scsp", "cpu_pct": 97.0, "wakes_per_s": 1.0, "ipc": None}
        out = play_trace.report(play_trace.rows(self.text(run_row(), run_row(threads=[spinner], pictures=None,
                                                                             energy_model=None))))
        self.assertIn("59.8 a second, 2 late", out)
        self.assertIn("never sleeps", out)
        self.assertEqual(out.count("model"), 1)

    def test_compare_pairs_rounds(self):
        placed = {"place": ["retroarch=e"]}
        found = [run_row(), run_row(**placed, pictures={"late": 0}, battery={"mv_mean": 3801.0}),
                 run_row(**placed, pictures={"late": 1}, battery={"mv_mean": 3800.5}),
                 run_row(pictures={"late": 4}, battery={"mv_mean": 3799.0})]
        out = play_trace.compare(play_trace.rows(self.text(*found)))
        self.assertEqual(out["retroarch=e"]["late a minute"]["over_control"], [-18, -15, -12])
        self.assertEqual(out["retroarch=e"]["battery mV"]["over_control"], [1, 1.25, 1.5])

    def test_compare_settings(self):
        """A build, a setting or a refresh is an arm like a placement."""
        fast = {"arm": "plane-120", "pictures": {"mode_hz": 120.0012, "longest_stay": 3},
                "gpu": {"awake_pct": 0.0}}
        found = [run_row(gpu={"awake_pct": 31.0}), run_row(**fast), run_row(**fast), run_row(gpu={"awake_pct": 33.0})]
        out = play_trace.compare(play_trace.rows(self.text(*found)))["plane-120"]
        self.assertEqual(out["GPU awake %"]["over_control"], [-33, -32, -31])
        self.assertAlmostEqual(out["longest stay ms"]["over_control"][1], 3000 / 120.0012 - 2000 / 60.0006, 2)
        both = [run_row(**fast), run_row(**fast, place=["retroarch=e"])]
        out = play_trace.compare(both, "plane-120")
        self.assertEqual(out["plane-120 retroarch=e"]["late a minute"]["over_control"], [0, 0, 0])
        self.assertIn("gb, 10 s, plane-120 retroarch=e", play_trace.report(both))
        with self.assertRaises(ValueError):
            play_trace.compare(both)

    def test_cores_without_power(self):
        """Runs from before the reader, or without the state, have no such line."""
        rest = {"arm": "rest", "cpu": {"powered_down_pct": [0.0, 80.0, 70.0, 90.0], "power_downs_per_s": [0, 9, 8, 7]}}
        old, none = run_row(), run_row(cpu={"powered_down_pct": None})
        self.assertIn("off % [0.0, 80.0, 70.0, 90.0], times a second [0, 9, 8, 7]", play_trace.report([run_row(**rest)]))
        for row in (old, none):
            self.assertNotIn("off %", play_trace.report([row]))
            self.assertNotIn("cores without power %", play_trace.metrics(row))
        self.assertEqual(play_trace.metrics(run_row(**rest))["cores without power %"], 60)

    def test_page_tables(self):
        """A kernel with shorter page walks: fewer table pages, same misses."""
        def tlb(kb, bits, rate):
            thread = {**run_row()["threads"][0], "dtlb_miss_per_kinst": rate, "itlb_miss_per_kinst": 1.0}
            return run_row(threads=[thread], arm="va39" if bits == 39 else "",
                           page_tables={"address_bits": bits, "kb": kb, "busiest_kb": kb / 2})
        found = [tlb(1800, 48, 4.0), tlb(1600, 39, 4.0), tlb(1604, 39, 3.0), tlb(1796, 48, 4.0)]
        out = play_trace.compare(play_trace.rows(self.text(*found)))
        self.assertEqual(out["va39"]["page tables KiB"]["over_control"], [-200, -196, -192])
        # 3300 million cycles at 0.8 in 10 s, 5 misses in a thousand instructions.
        self.assertEqual(out["none"]["TLB misses, thousand a second"]["median"], 1320)
        self.assertEqual(out["va39"]["TLB misses, thousand a second"]["over_control"][0], -264)
        self.assertIn("39-bit addresses", play_trace.report(found))
        self.assertNotIn("TLB misses, thousand a second", play_trace.metrics(run_row()))

    def test_refusals(self):
        placed = run_row(place=["retroarch=e"])
        charging = run_row(battery={"status": "Charging"})
        self.assertNotIn("battery mV", play_trace.metrics(charging))
        for bad in ([run_row(trace={"lost": 3})], [run_row(stopped_early=1)], []):
            with self.assertRaises(ValueError):
                play_trace.rows(self.text(*bad))
        for bad in ([run_row()], [placed], [run_row(), run_row(), placed], [run_row(label="snes"), placed]):
            with self.assertRaises(ValueError):
                play_trace.compare(bad)


@unittest.skipUnless(shutil.which(CC), "no C compiler")
class Arithmetic(unittest.TestCase):
    def test_known_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            program = Path(tmp, "host")
            subprocess.run([CC, *FLAGS, '-DBIRD_RUN="/run/bird"', "-I", ROOT / "tools/system", "-o", program,
                            TESTS / "play-trace-host.c"], check=True)
            done = subprocess.run([program], text=True, stdout=subprocess.PIPE)
            self.assertEqual(done.returncode, 0, done.stdout)


@unittest.skipUnless(sys.platform == "linux" and shutil.which(CC), "live runs need Linux")
class Live(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.trace, cls.load = Path(cls.tmp.name, "trace"), Path(cls.tmp.name, "load")
        subprocess.run([CC, *FLAGS, "-o", cls.trace, A53 / "play-trace.c"], check=True)
        subprocess.run([CC, *FLAGS, "-pthread", "-o", cls.load, TESTS / "play-trace-load.c"], check=True)

    def record(self, *args):
        done = subprocess.run([self.trace, *args], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if done.returncode == 1 and ("root needed" in done.stderr or "all online" in done.stderr):
            self.skipTest(done.stderr.strip())
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_known_work(self):
        load = subprocess.Popen([self.load], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(process_read(load, load.stdout.readline, "trace load ready"), "ready\n")
            plain = self.record("--seconds", "2", "--warm", "400", "--top", "60")
            placed = self.record("--seconds", "1", "--warm", "400", "--arm", "trial", "--place", "load-beat=1,nice:5",
                                 "--place", "load-*=2")
            after = self.record("--seconds", "1", "--warm", "400", "--tlb")
        finally:
            load.stdin.close()
            load.wait(10)
        t = {x["name"]: x for x in plain["threads"]}
        self.assertGreater(t["load-spin"]["cpu_pct"], 60)  # the host may be busy
        self.assertAlmostEqual(t["load-beat"]["wakes_per_s"], 200, delta=30)
        self.assertGreater(t["load-beat"]["burst_us_p50"], 900)
        self.assertGreater(t["load-left"]["wakes_per_s"], 200)
        self.assertIn("load-right", t)
        self.assertEqual((plain["trace"]["lost"], plain["trace"]["out_of_order"]), (0, 0))
        busy = sum(plain["cpu"]["busy_pct"])
        together = sum(i * share for i, share in enumerate(plain["cpu"]["cpus_busy_pct"]))
        self.assertAlmostEqual(busy, together, delta=3)
        self.assertAlmostEqual(sum(plain["cpu"]["cpus_busy_pct"]), 100, delta=1)
        moved = {x["name"]: x for x in placed["threads"]}
        self.assertEqual((moved["load-beat"]["cpus"], moved["load-beat"]["class"]), ("1", "normal:5"))
        self.assertEqual(moved["load-spin"]["cpus"], "2")
        self.assertEqual((plain["arm"], placed["arm"]), ("", "trial"))
        tables = plain["page_tables"]
        self.assertGreater(tables["address_bits"], 32)
        self.assertGreater(tables["kb"], tables["busiest_kb"])
        self.assertEqual(placed["place"], ["load-beat=1,nice:5", "load-*=2"])
        back = {x["name"]: x for x in after["threads"]}
        for t_ in after["threads"]:
            self.assertNotIn("l1d_miss_per_kinst", t_)
        for name in ("load-spin", "load-beat"):
            self.assertEqual((back[name]["cpus"], back[name]["class"]), (t[name]["cpus"], t[name]["class"]))

    def test_stop_puts_threads_back(self):
        load = subprocess.Popen([self.load], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            process_read(load, load.stdout.readline, "trace load ready")
            tasks = [int(p) for p in os.listdir(f"/proc/{load.pid}/task")]
            before = [os.sched_getaffinity(x) for x in tasks]
            trace = subprocess.Popen([self.trace, "--seconds", "60", "--place", "load*=1"],
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                trace.wait(1.6)
            except subprocess.TimeoutExpired:
                self.assertEqual(os.sched_getaffinity(tasks[0]), {0})
            else:
                self.skipTest(process_read(trace, trace.stderr.read, "early trace stderr EOF").strip())
            trace.terminate()
            out, _ = trace.communicate(timeout=10)
            self.assertEqual(json.loads(out)["stopped_early"], 1)
            self.assertEqual([os.sched_getaffinity(x) for x in tasks], before)
        finally:
            load.stdin.close()
            load.wait(10)

    def test_bad_arguments(self):
        for bad in (["--place", "x=0"], ["--place", "=1"], ["--place", "x=1,fifo:60"], ["--place", "x=f00"],
                    ["--seconds", "0"], ["--nonsense"]):
            done = subprocess.run([self.trace, *bad], stderr=subprocess.PIPE)
            if b"all online" in done.stderr:
                self.skipTest("this host has more CPUs than a unit")
            self.assertEqual(done.returncode, 2, bad)

    def test_never_shipped(self):
        for recipe in (ROOT / "tools/system").iterdir():
            if recipe.is_file():
                self.assertNotIn(b"play-trace", recipe.read_bytes(), recipe.name)


if __name__ == "__main__":
    unittest.main()
