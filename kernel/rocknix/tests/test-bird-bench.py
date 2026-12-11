#!/usr/bin/env python3
"""Offline tests for the birdOS USB benchmark."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import runpy
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
BENCH = runpy.run_path(str(ROOT / "bird-bench.py"))
SAMPLE_LOG = """\
direct launcher start boot_ms=520
first_frame_visible boot_ms=535 input_ready=1 render=full boot_frame=native-base
first_frame boot_ms=535 input_ready=1 catalog_entries=5986 media_entries=64
input /dev/input/event4 name=H700 Gamepad map=mainline-h700 ready_boot_ms=521
power battery_state=not-charging uevent=ready percent=70 boot_ms=537
storage_signal=ready boot_ms=537
storage_anchor_ready boot_ms=2721
storage_ready boot_ms=2721 path=/storage/roms ui_redraw=deferred
"""
EXPECTED = dict(launcher_start=520, input_ready=521, usable=535, storage_ready=2721)
READ_BOOT_ID = ["ssh", f"cat {BENCH['BOOT_ID']}"]
COLLECT = ["ssh", "LC_ALL=C /usr/bin/python3 -B -"]

# The fake fails on an unexpected command and makes every probe observable.
FAKE_USB = '''
import json
from pathlib import Path
import sys

root = Path(__file__).parent
plan = json.loads((root / "plan.json").read_text())
calls = root / "calls"
index = len(calls.read_text().splitlines()) if calls.exists() else 0
with calls.open("a") as log:
    print(json.dumps(sys.argv[1:]), file=log)
args, status, output, script_prefix = plan[index]
assert sys.argv[1:] == args, sys.argv[1:]
if script_prefix:
    assert sys.stdin.read().startswith(script_prefix)
else:
    assert not sys.stdin.read()
print(output)
sys.exit(status)
'''


class BootParsingTests(unittest.TestCase):
    def test_real_log_and_later_input(self):
        parse = BENCH["parse_boot"]
        self.assertEqual(parse(SAMPLE_LOG), dict(metrics=EXPECTED, valid=True, missing=[]))
        self.assertEqual(parse(SAMPLE_LOG.replace("ready_boot_ms=521", "ready_boot_ms=550"))
                         ["metrics"]["usable"], 550)

    def test_missing_milestones(self):
        parse = BENCH["parse_boot"]
        for prefix, missing in (
            ("direct launcher start", ["launcher_start"]),
            ("input /dev", ["input_ready", "usable"]),
            ("first_frame_visible", ["usable"]),
            ("storage_ready", ["storage_ready"]),
        ):
            with self.subTest(prefix=prefix):
                log = "\n".join(line for line in SAMPLE_LOG.splitlines()
                                if not line.startswith(prefix))
                sample = parse(log)
                self.assertFalse(sample["valid"])
                self.assertEqual(sample["missing"], missing)

    def test_duplicate_milestones_use_first_occurrence(self):
        later = SAMPLE_LOG.replace("520", "7520").replace("521", "7521")
        later = later.replace("535", "7535").replace("2721", "9721")
        self.assertEqual(BENCH["parse_boot"](SAMPLE_LOG + later)["metrics"], EXPECTED)
        for value in ("0", "10"):
            bad = SAMPLE_LOG.replace("input_ready=1 render", f"input_ready={value} render")
            self.assertEqual(BENCH["parse_boot"](bad + later)["missing"], ["usable"])
        bad = SAMPLE_LOG.replace("boot_ms=2721 path", "boot_ms=2721x path")
        self.assertEqual(BENCH["parse_boot"](bad + later)["missing"], ["storage_ready"])


class ReportTests(unittest.TestCase):
    def test_statistics_and_comparison(self):
        self.assertEqual(BENCH["summarize"]([9, 1, 5, 3]),
                         dict(n=4, median=4, min=1, max=9, p25=2.5, p75=6, spread=3.5))
        self.assertEqual(BENCH["summarize"]([8]),
                         dict(n=1, median=8, min=8, max=8, p25=8, p75=8, spread=0))
        with tempfile.TemporaryDirectory() as tmp:
            first, second = (Path(tmp) / name for name in ("first.jsonl", "second.jsonl"))
            for path, values in ((first, [1, 3, 5, 9]), (second, [5, 9])):
                rows = [dict(kind="boot", valid=True, metrics={"usable": v}) for v in values]
                if path == first:
                    rows.append(dict(kind="boot", boot_id="bad-id", valid=False,
                                     missing=["storage_ready"], metrics={"usable": 1000}))
                path.write_text("".join(json.dumps(row) + "\n" for row in rows))
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(BENCH["main"](["report", str(first), str(second)]), 1)
        report = out.getvalue()
        self.assertIn("5 samples, 1 invalid", report)
        self.assertIn("2 samples, 0 invalid", report)
        self.assertIn("n=4 median=4 min=1 max=9 p25=2.5 p75=6 spread=3.5", report)
        self.assertIn("first=4 second=7 difference=+3", report)
        self.assertIn("/run/bird/initramfs-launcher.log across switch_root", report)


class DeviceCollectorTests(unittest.TestCase):
    def test_memory_snapshot_skips_vanished_processes_and_kernel_threads(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            (proc / "meminfo").write_text("MemTotal: 2000 kB\nCached: 25 kB\nSwapTotal: 0 kB\n")
            rollup = ("header\nRss: 100 kB\nPss: 50 kB\nPrivate_Clean: 10 kB\n"
                      "Private_Dirty: 20 kB\nPrivate_Hugetlb: 15 kB\n")
            for pid in ("2", "3", "4", "5", "6"):
                (proc / pid).mkdir()
            (proc / "2/comm").write_text("bird launcher\n")
            (proc / "2/smaps_rollup").write_text(rollup)
            (proc / "3/comm").write_text("kthreadd\n")
            (proc / "3/smaps_rollup").touch()
            # PID 4 vanishes before rollup, PID 5 after rollup, PID 6 during read.
            (proc / "5/smaps_rollup").write_text(rollup)
            (proc / "6/smaps_rollup").write_text(rollup)
            (proc / "6/comm").write_text("exiting\n")
            device = dict(MEMINFO_KEYS=BENCH["MEMINFO_KEYS"])
            exec(BENCH["DEVICE_COLLECTOR"], device)
            read_at = device["read_at"]

            def racy_read_at(fd, name):
                value = read_at(fd, name)
                if name == "comm" and value == "exiting\n":
                    raise ProcessLookupError()
                return value

            device["read_at"] = racy_read_at
            self.assertEqual(device["read_memory"](proc), dict(
                meminfo_kib=dict(MemTotal=2000, Cached=25),
                processes=[dict(pid=2, comm="bird launcher", pss_kib=50, uss_kib=30, rss_kib=100)],
            ))

    def test_settle_and_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            log = proc / "launcher.log"
            log.write_text(SAMPLE_LOG)
            (proc / "sys/kernel/random").mkdir(parents=True)
            (proc / "sys/kernel/random/boot_id").write_text("new-boot\n")
            (proc / "cmdline").write_text("quiet bird_release=dev-current\n")
            uptime = proc / "uptime"
            uptime.write_text("14.75 42.12\n")
            device = dict(KIND="boot", LOG_PATH=str(log), SETTLE=15, EXPECTED_BOOT="new-boot")
            exec(BENCH["DEVICE_COLLECTOR"], device)
            with patch("time.sleep", side_effect=lambda _: uptime.write_text("15.00 43.00\n")) as sleep, \
                    patch("subprocess.run", return_value=subprocess.CompletedProcess(
                        [], 1, stdout="degraded\n")), \
                    patch("subprocess.check_output", return_value="bad.service loaded failed failed\n"):
                sample = device["collect"](proc)
            sleep.assert_called_once_with(0.25)
            self.assertEqual(sample["boot_id"], "new-boot")
            self.assertEqual(sample["release_id"], "dev-current")
            self.assertEqual(sample["systemd_state"], "degraded")
            self.assertEqual(sample["failed_units"], ["bad.service"])
            self.assertEqual(sample["launcher_log"], SAMPLE_LOG)


class TransportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.plan = self.root / "plan.json"
        fake = self.root / "bird-usb.sh"
        runner = self.root / "fake-usb.py"
        runner.write_text(FAKE_USB)
        fake.write_text(f"#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(runner))} \"$@\"\n")
        fake.chmod(0o755)
        env = patch.dict("os.environ", BIRD_BENCH_USB=str(fake))
        env.start()
        self.addCleanup(env.stop)

    def run_bench(self, args, plan):
        self.plan.write_text(json.dumps(plan))
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = BENCH["main"]([*args, "--out", str(self.root)])
        calls = (self.root / "calls").read_text().splitlines()
        self.assertEqual([json.loads(call) for call in calls], [step[0] for step in plan])
        return status, out.getvalue(), err.getvalue()

    def collection(self, boot_id, log=SAMPLE_LOG, expected_boot=None, settle=0):
        reply = dict(boot_id=boot_id, release_id="test", kernel_release="test-kernel",
                     launcher_log=log, systemd_state="running", failed_units=[])
        prefix = f"KIND = 'boot'\nEXPECTED_BOOT = {expected_boot!r}\nSETTLE = {settle!r}\n"
        return (COLLECT, 0, json.dumps(reply), prefix)

    def read_boots(self):
        return BENCH["read_samples"](self.root / "boot.jsonl")

    def test_ctrl_c_keeps_completed_sample(self):
        plan = [
            (READ_BOOT_ID, 0, "old", None), (["reboot"], 0, "", None),
            (READ_BOOT_ID, 0, "new", None), self.collection("new", expected_boot="new", settle=15),
            (READ_BOOT_ID, 0, "new", None), (["reboot"], 0, "", None),
            (READ_BOOT_ID, 0, "new", None),
        ]
        with patch("time.sleep", side_effect=KeyboardInterrupt):
            status, out, err = self.run_bench(["boot", "-n", "2"], plan)
        self.assertEqual(status, 130)
        self.assertIn("interrupted", err)
        self.assertIn("1 samples, 0 invalid", out)
        self.assertEqual([sample["boot_id"] for sample in self.read_boots()], ["new"])

    def test_boot_waits_for_different_id_and_keeps_samples_on_timeout(self):
        plan = [
            (READ_BOOT_ID, 0, "old-boot", None), (["reboot"], 0, "", None),
            (READ_BOOT_ID, 0, "old-boot", None), (READ_BOOT_ID, 255, "", None),
            (READ_BOOT_ID, 0, "new-boot", None),
            self.collection("new-boot", expected_boot="new-boot", settle=15),
            (READ_BOOT_ID, 0, "new-boot", None), (["reboot"], 0, "", None),
            (READ_BOOT_ID, 0, "new-boot", None), (READ_BOOT_ID, 255, "", None),
            (READ_BOOT_ID, 255, "", None),
        ]
        # Leave subprocess's real clock alone and advance the benchmark clock
        # only on its own polling sleeps.
        now = [10]

        class Clock:
            def monotonic(self):
                return now[0]

            def sleep(self, seconds):
                now[0] += seconds

        with patch.dict(BENCH["main"].__globals__, time=Clock()):
            status, out, err = self.run_bench(["boot", "-n", "2", "--timeout", "3"], plan)
        self.assertEqual(status, 1)
        self.assertIn("timed out after 3 s", err)
        self.assertIn("1 samples, 0 invalid", out)
        rows = self.read_boots()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["boot_id"], "new-boot")
        self.assertEqual(rows[0]["metrics"], EXPECTED)
        self.assertEqual(rows[0]["schema_version"], 1)
        self.assertTrue(rows[0]["host_utc"].endswith("+00:00"))

    def test_boot_sample_appends_invalid_record_without_reboot(self):
        first = dict(existing=True)
        (self.root / "boot.jsonl").write_text(json.dumps(first) + "\n")
        status, out, err = self.run_bench(["boot-sample"], [self.collection("current", "")])
        self.assertEqual(status, 1)
        self.assertIn("1 samples, 1 invalid", out)
        self.assertEqual(err, "")
        saved, invalid = self.read_boots()
        self.assertEqual(saved, first)
        self.assertFalse(invalid["valid"])
        self.assertEqual(invalid["missing"], list(BENCH["BOOT_METRICS"]))

    def test_mem_uses_one_connection_and_labels_snapshot(self):
        record = dict(boot_id="current", release_id="test", kernel_release="test-kernel",
                      launcher_log=SAMPLE_LOG, systemd_state="running", failed_units=[],
                      meminfo_kib=dict(MemTotal=2000),
                      processes=[dict(pid=2, comm="bird launcher", pss_kib=50, uss_kib=30, rss_kib=100)])
        plan = [(COLLECT, 0, json.dumps(record), "KIND = 'mem'\n")]
        status, out, err = self.run_bench(["mem", "--label", "playing"], plan)
        self.assertEqual(status, 0, err)
        self.assertIn("MemTotal [KiB] n=1 median=2000", out)
        sample, = BENCH["read_samples"](self.root / "mem.jsonl")
        self.assertEqual(sample["label"], "playing")
        self.assertEqual(sample["metrics"]["total_uss_kib"], 30)
        self.assertEqual(sample["processes"], record["processes"])


if __name__ == "__main__":
    unittest.main()
