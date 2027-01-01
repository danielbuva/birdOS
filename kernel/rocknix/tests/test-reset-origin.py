#!/usr/bin/env python3
"""Run the reset probe against simulated mounts and a fake SysRq file."""

from contextlib import redirect_stdout
import io
import itertools
from pathlib import Path
import runpy
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[3]
TIMER = runpy.run_path(str(ROOT / "bird-reset-origin.py"))
TEMP = b"14 1 0:17 / /run rw - tmpfs tmpfs rw,size=1234k\n"
IMAGE = b"15 1 7:0 / / ro - squashfs /dev/loop0 ro\n"
RAM = TEMP + IMAGE
BIND = b"16 1 179:2 /roms /mnt ro,nosuid shared:2 - exfat /dev/mmcblk0p2 rw,noatime\n"


class ResetTest(unittest.TestCase):
    def simulate(self, *tables, refused=True):
        sync = Mock()
        clock = SimpleNamespace(CLOCK_BOOTTIME=7, clock_gettime_ns=lambda _: 42,
                                monotonic=itertools.count().__next__, sleep=lambda _: None)
        tables = iter(tables)
        writes = []
        output = io.StringIO()

        def fixture(path, mode):
            if (path, mode) == ("/proc/1/mountinfo", "rb"):
                table = next(tables)
                if isinstance(table, Exception):
                    raise table
                return io.BytesIO(table)
            self.assertEqual((path, mode), ("/proc/sysrq-trigger", "w"))
            handle = io.StringIO()
            handle.write = writes.append
            return handle

        with patch.dict(sys.modules, os=SimpleNamespace(sync=sync), time=clock), redirect_stdout(output):
            if refused:
                with self.assertRaises(SystemExit) as stop:
                    exec(TIMER["HEARTBEAT"], {"open": fixture})
                self.assertEqual(stop.exception.code, 1)
                self.assertIn("REFUSED", output.getvalue())
                self.assertNotIn("RESET", output.getvalue())
                self.assertEqual(writes, [])
            else:
                exec(TIMER["HEARTBEAT"], {"open": fixture})
                self.assertIn("RESET 42", output.getvalue())
                self.assertEqual(writes, ["b"])
        return sync.call_count

    def test_check_before_timing(self):
        for row in (BIND, BIND.replace(b"ro,", b"rw,"), IMAGE.replace(b" ro\n", b" rw\n"),
                    b"17 1 0:1 / / rw - overlay overlay rw\n",
                    b"18 1 0:2 / /card rw - exfat /dev/sda rw\n"):
            with self.subTest(row=row):
                self.assertEqual(self.simulate(RAM + row), 0)

    def test_unreadable_or_invalid_mounts(self):
        for table in (b"", PermissionError(), RAM + b"truncated\n", RAM + TEMP.replace(b"0:", b"xx:"),
                      RAM + IMAGE.replace(b" ro\n", b" unknown\n")):
            with self.subTest(table=table):
                self.assertEqual(self.simulate(table), 0)

    def test_check_again_after_sync(self):
        self.assertEqual(self.simulate(RAM, RAM + BIND), 1)
        self.assertEqual(self.simulate(RAM, OSError()), 1)

    def test_read_only_image_needs_no_emergency_remount(self):
        self.assertEqual(self.simulate(RAM, RAM, refused=False), 1)

    def test_explain_stop_without_waiting_for_reboot(self):
        bench = TIMER["bench"]
        ok = subprocess.CompletedProcess([], 0, stdout=b"boot\n", stderr=b"")
        lines = [(0, ["REFUSED", "writable", "disk"])]
        with patch.object(bench, "usb", return_value=ok), patch.object(bench, "wait_for_boot") as wait:
            with patch.dict(TIMER["one_round"].__globals__, stream=lambda *_: lines):
                with self.assertRaisesRegex(RuntimeError, "reset refused: writable disk"):
                    TIMER["one_round"](1)
            wait.assert_not_called()


if __name__ == "__main__":
    unittest.main()
