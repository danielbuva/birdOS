#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure a press through the kit on a file panel with no physical buttons."""
import os
from pathlib import Path
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
sys.path[:0] = [str(ROOT / "tools/apps/timing"), str(KIT)]
import mark
import press
from try_app import App

SOURCE = (KIT / "bird-kit.c").read_text()
CC = shutil.which(os.getenv("CC", "cc"))


class Timing(unittest.TestCase):
    def test_insertion(self):
        self.assertRaises(ValueError, mark.marked, mark.marked(SOURCE))
        self.assertRaises(ValueError, mark.marked, SOURCE.replace("void kit_show(", "void show("))
        self.assertRaises(ValueError, mark.marked, SOURCE + SOURCE)

    def test_order(self):
        ready = (2, 3, 4, 5, 6, 7, 0, 0, 100, 0)
        answer = (*ready[:6], 9, 10, 100, 2)
        for bad in [(*answer[:8], 99, 2), (*answer[:6], 9, 8, 100, 2),
                    (3, *answer[1:]), (*answer[:6], 6, 7, 100, 2)]:
            self.assertRaises(RuntimeError, press.timings, 1, ready, 8, bad, 11, 12)
        self.assertRaises(RuntimeError, press.timings, 1, ready, 8, answer, 11, 10)

    def test_button(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            pipe = folder / "reports"
            os.mkfifo(pipe)
            fd = os.open(pipe, os.O_RDWR | os.O_NONBLOCK)
            self.addCleanup(os.close, fd)

            def report():
                self.assertTrue(select.select([fd], [], [], 3)[0], "missing kit marker")
                return press.REPORT.unpack(os.read(fd, press.REPORT.size))

            def wait_for(app, expected):
                stop = time.monotonic() + 3
                while app.pixels() != expected:
                    self.assertLess(time.monotonic(), stop, "timing changed a screen")
                    time.sleep(.01)

            def run(expected=None):
                marked = expected is None
                source = folder / "kit.c"
                source.write_text(mark.marked(SOURCE).replace(str(press.PIPE), str(pipe)) if marked else SOURCE)
                exe = folder / "calculator"
                subprocess.run([CC, "-std=gnu11", "-I", KIT, ROOT / "apps/calculator/calculator.c",
                                source, KIT / "qrcodegen.c", "-lm", "-o", exe], check=True)
                start = time.monotonic_ns()
                app = App([exe])
                try:
                    if marked:
                        ready = report()
                        self.assertEqual(ready[8], app.process.pid)
                    else:
                        wait_for(app, expected[0])
                    initial = app.pixels()
                    before = time.monotonic_ns()
                    app.press("down")
                    if marked:
                        answer = report()
                        self.assertEqual(answer[9], press.BUTTON["calculator"][1])
                        times = press.timings(start, ready, before, answer, time.monotonic_ns(), time.monotonic_ns())
                        self.assertGreaterEqual(times["ready"], times["first"])
                        self.assertGreaterEqual(times["response"], 0)
                    else:
                        wait_for(app, expected[1])
                    moved = app.pixels()
                    self.assertTrue(initial != moved)
                    app.press("b")
                finally:
                    status = app.end(1)
                self.assertEqual(status, 0)
                self.assertFalse(select.select([fd], [], [], 0)[0])
                return initial, moved

            reference = run()
            run(reference)


if __name__ == "__main__":
    if not sys.platform.startswith("linux") or not CC:
        print("SKIP: the kit needs Linux and a compiler")
        sys.exit(77)
    unittest.main()
