#!/usr/bin/env python3
"""tools/system/card-pause.py: a pause counts only while a request waits and none finishes."""
# SPDX-License-Identifier: GPL-2.0-or-later
import runpy
import tempfile
from pathlib import Path

watch = runpy.run_path(str(Path(__file__).resolve().parents[3] / "tools/system/card-pause.py"))["watch"]
with tempfile.TemporaryDirectory() as tmp:
    stat = Path(tmp) / "stat"
    now = [0.0]

    def show():
        t = now[0]
        # Idle to 1 s, one finished every 0.1 s to 2 s, stuck to 5 s, idle after.
        done, waiting = (0, 0) if t < 1 else (int((t - 1) * 10 + 1e-6), 1) if t < 2 else (10, 1) if t < 5 else (11, 0)
        stat.write_text(f"3 0 0 0 {done} 0 0 0 {waiting} 0 0 0 0 0 0 2 0\n")

    def sleep(s):
        now[0] += s
        show()

    show()
    longest, finished, gap = watch([str(stat)], 8, lambda: now[0], sleep)[str(stat)]
assert finished == 11, finished
assert 2.95 < longest[0] < 3.15 and longest[1] < 0.15, longest
assert gap < 0.02, gap
print("ok - the card's longest pause")
