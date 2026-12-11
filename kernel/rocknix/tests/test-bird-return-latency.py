#!/usr/bin/env python3
"""Offline tests for the exit-to-menu latency probe's host side."""

import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import runpy
import shlex
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
RETURN = runpy.run_path(str(ROOT / "bird-return-latency.py"))
LINES = [
    dict(kind="ready", auto=8.0),
    dict(kind="session", index=0),
    dict(kind="return", index=0, helper=12.0, provider=180.0, cleanup=240.0, supervisor=250.0,
         menu=320.0, session_log="a.log", auto=True),
    dict(kind="session", index=1),
    dict(kind="return", index=1, helper=10.0, provider=None, cleanup=230.0, supervisor=245.0,
         menu=300.0, session_log="b.log", auto=True),
    dict(kind="done"),
]


class ReturnTests(unittest.TestCase):
    def test_device_probe_compiles(self):
        compile(RETURN["DEVICE_PROBE"], "probe", "exec")

    def test_run_summarizes_each_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            canned = root / "canned.jsonl"
            canned.write_text("".join(json.dumps(line) + "\n" for line in LINES))
            fake = root / "bird-usb.sh"
            fake.write_text(f"#!/bin/sh\ncat >/dev/null\nexec cat {shlex.quote(str(canned))}\n")
            fake.chmod(0o755)
            with patch.dict("os.environ", BIRD_BENCH_USB=str(fake)), \
                    redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                status = RETURN["main"](["-n", "2", "--auto-exit", "8", "--out", str(root)])
            self.assertEqual(status, 0)
            summary = json.loads((root / "return-summary.json").read_text())
            self.assertEqual(summary["menu"]["median"], 310.0)
            self.assertEqual(summary["provider"]["n"], 1)
            self.assertEqual(summary["returns"], 2)


if __name__ == "__main__":
    unittest.main()
