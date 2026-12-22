#!/usr/bin/env python3
"""Offline tests for the navigation latency probe's host side."""

import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import runpy
import shlex
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
NAV = runpy.run_path(str(ROOT / "bird-nav-latency.py"))

LINES = [
    dict(kind="screen", xres=640, yres=480, bpp=32, stride=2560),
    dict(kind="input", node="event1"),
    dict(kind="ready", calibrate=3),
    dict(kind="region", box=[100, 300, 0, 2560], rows=97),
    dict(kind="press", direction="down", woke_ms=0.2, first_pixel_ms=1.5, complete_ms=2.5,
         passes=40, overlapped=0),
    dict(kind="press", direction="up", woke_ms=0.3, first_pixel_ms=None, complete_ms=None,
         passes=900, overlapped=0),
    dict(kind="press", direction="up", woke_ms=0.2, first_pixel_ms=2.5, complete_ms=3.5,
         passes=41, overlapped=0),
    dict(kind="done"),
]


class NavTests(unittest.TestCase):
    def test_device_probe_compiles(self):
        compile(NAV["DEVICE_PROBE"], "probe", "exec")

    def test_run_streams_summary_and_raw_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            canned = root / "canned.jsonl"
            canned.write_text("".join(json.dumps(line) + "\n" for line in LINES))
            fake = root / "bird-usb.sh"
            fake.write_text(f"#!/bin/sh\ncat >/dev/null\nexec cat {shlex.quote(str(canned))}\n")
            fake.chmod(0o755)
            out = io.StringIO()
            with patch.dict("os.environ", BIRD_BENCH_USB=str(fake)), redirect_stdout(out), \
                    redirect_stderr(io.StringIO()):
                status = NAV["main"](["-n", "3", "--out", str(root)])
            self.assertEqual(status, 0)
            summary = json.loads((root / "nav-summary.json").read_text())
            self.assertEqual((summary["presses"], summary["clean"], summary["missed"]), (3, 2, 1))
            self.assertEqual(summary["first_pixel_ms"]["median"], 2.0)
            self.assertEqual(summary["complete_ms"]["max"], 3.5)
            self.assertEqual(len((root / "nav.jsonl").read_text().splitlines()), len(LINES))
            self.assertIn("miss", out.getvalue())

    def test_menu_button(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake = root / "bird-usb.sh"
            fake.write_text(f"#!/bin/sh\ncat >/dev/null\necho \"$*\" >{shlex.quote(str(root / 'args'))}\n"
                            """echo '{"kind": "ready", "calibrate": 3}'\n""")
            fake.chmod(0o755)
            out = io.StringIO()
            with patch.dict("os.environ", BIRD_BENCH_USB=str(fake)), redirect_stdout(out):
                NAV["main"](["-n", "3", "--button", "menu", "--out", str(root)])
            self.assertTrue((root / "args").read_text().endswith("- 3 menu\n"))
            self.assertIn("Tap Menu about", out.getvalue())
        # The probe watches that key and no other.
        line = next(l for l in NAV["DEVICE_PROBE"].splitlines() if l.startswith("WATCHED"))
        for argv, want in ((["-", "3", "menu"], {316: "menu"}), (["-", "3", "dpad"], {544: "up"})):
            scope = {"sys": type("sys", (), {"argv": argv}), "DPAD": {544: "up"}}
            exec(line, scope)
            self.assertEqual(scope["WATCHED"], want)


if __name__ == "__main__":
    unittest.main()
