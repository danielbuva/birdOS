#!/usr/bin/env python3
"""Ordinary bounded transport and marker bookkeeping, no QEMU required."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import unittest

root = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("actions", root / "tools/cloud/check-launcher-actions.py")
actions = importlib.util.module_from_spec(spec)
spec.loader.exec_module(actions)
marks = dict(measure_begin=0x1000, measure_end=0x1008)


def record(pc):
    return f"Trace 0: 0x100 [00000000/{pc:016x}/00000000/00000000]\n".encode()


class TraceTests(unittest.TestCase):
    def setUp(self):
        self.log = b"".join(map(record, (0xffc, 0x1000, 0x1004, 0x2000, 0x1008, 0x100c)))

    def command(self, log=None, status=0):
        data = self.log if log is None else log
        return [sys.executable, "-c",
                "import os, sys; os.write(1, b'normal output\\n'); "
                f"os.write(2, {data!r}); sys.exit({status})"]

    def test_complete(self):
        self.assertEqual(actions.trace_count(self.log.splitlines(keepends=True), marks), (2, None))
        self.assertEqual(actions.stream_trace(self.command(), marks, 0x2000),
                         ((2, 1), b"normal output\n"))

    def test_incomplete(self):
        for log in (self.log[:-1], record(0x1000), self.log + record(0x1008)):
            with self.subTest(log_length=len(log)), self.assertRaises(ValueError):
                actions.stream_trace(self.command(log), marks)

    def test_exit(self):
        with self.assertRaises(subprocess.CalledProcessError) as raised:
            actions.stream_trace(self.command(status=3), marks)
        self.assertEqual(raised.exception.returncode, 3)

    def test_limits(self):
        with self.assertRaisesRegex(RuntimeError, "byte limit"):
            actions.stream_trace(self.command(), marks, max_bytes=len(self.log))
        with self.assertRaisesRegex(RuntimeError, "record limit"):
            actions.stream_trace(self.command(), marks, max_records=6)

    def test_plugin_report(self):
        report = b"bird-action-dispatch: 1 1 2 -\n"
        self.assertEqual(actions.stream_trace(self.command(report), marks,
                         parser=actions.dispatch_count), ((2, None), b"normal output\n"))
        report = b"bird-action-dispatch: 1 1 2 0\n"
        self.assertEqual(actions.stream_trace(self.command(report), marks, 0x2000,
                         parser=actions.dispatch_count), ((2, 0), b"normal output\n"))

    def test_plugin_errors(self):
        valid = b"bird-action-dispatch: 1 1 2 -\n"
        for report in (b"", valid[:-1], valid * 2,
                       b"bird-action-dispatch: invalid\n",
                       b"bird-action-dispatch: 1 0 2 -\n",
                       b"bird-action-dispatch: 1 1 0 -\n",
                       b"bird-action-dispatch: 1 1 10000000 -\n",
                       b"bird-action-dispatch: 1 1 2 2\n",
                       b"bird-action-dispatch: 1 1 2 1\n"):
            with self.subTest(report=report), self.assertRaises(ValueError):
                actions.stream_trace(self.command(report), marks,
                                     parser=actions.dispatch_count)
        with self.assertRaises(ValueError):
            actions.stream_trace(self.command(valid), marks, 0x2000,
                                 parser=actions.dispatch_count)
        with self.assertRaises(subprocess.CalledProcessError):
            actions.stream_trace(self.command(valid, status=3), marks,
                                 parser=actions.dispatch_count)
        with self.assertRaises(RuntimeError):
            actions.stream_trace(self.command(valid), marks, max_bytes=len(valid),
                                 parser=actions.dispatch_count)

    def test_deadline(self):
        command = [sys.executable, "-c", "import time; time.sleep(5)"]
        with self.assertRaises(subprocess.TimeoutExpired):
            actions.stream_trace(command, marks, timeout=0.1)


if __name__ == "__main__":
    unittest.main()
