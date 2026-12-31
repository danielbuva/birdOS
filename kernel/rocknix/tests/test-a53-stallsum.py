#!/usr/bin/env python3
"""O2d: actual offline stall accounting on invented scheduler counters."""
import gzip
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
with tempfile.TemporaryDirectory(prefix="bird-stallsum-") as temp:
    folder = Path(temp)
    with gzip.open(folder / "stall-original.gz", "wt") as trace:
        trace.write("N 1 render\nS 0 0 1 in\nS 20000000 0 1 preempt\n"
                    "S 40000000 0 1 in\nS 70000000 0 1 out\nS 100000000 0 1 out\n")
    # Only original logical delivery timestamps, not audio or a real trace.
    (folder / "snd-original.aud").write_text("B 10000\nB 50000\nB 80000\n")
    (folder / "slow-original.txt").write_text("")
    text = subprocess.check_output([sys.executable, "-B",
                                    ROOT / "tools/a53/gaming-trial/stallsum.py",
                                    folder, "original", "30"], text=True)
    expected = [
        "recorded 0.1 s; threads: share of the time running / ready",
        "1 render 50.0% 20.00%",
        "2 stretches of 30.0 ms or more",
        "at 0.01 s: 40 ms without sound",
        "1 render run 20 ready 20 off 0 waits in []",
        "at 0.05 s: 30 ms without sound",
        "1 render run 20 ready 0 off 10 waits in []",
    ]
    assert [" ".join(line.split()) for line in text.splitlines()] == expected, text
print("PASS actual stall summary: running, ready, off and two ordinary delivery intervals")
