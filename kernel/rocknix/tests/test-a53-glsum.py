#!/usr/bin/env python3
"""O2a: actual offline GL summary on invented counter records, no GPU."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "tools/a53/gaming-trial/glsum.py"


def row(swap, draw):
    def entry(name, v):
        frames, wall, cpu, wait, waitms, submits, frag = v
        return (f"{name} n/s={frames} wall={wall} cpu={cpu} max=10 "
                f"waitbo={wait}/s {waitms}ms submits={submits}/s frag={frag}/s")
    return entry("eglSwapBuffers", swap) + " " + entry("glDrawElements", draw) + "\n"


def main():
    with tempfile.TemporaryDirectory(prefix="bird-glsum-") as temp:
        trace = Path(temp) / "original.txt"
        # The first two and final samples are outside the interior window.
        settle = row((10, 10, 10, 1, 1, 1, 1), (10, 10, 10, 1, 1, 1, 1))
        a = row((40, 80, 40, 2, 20, 8, 4), (80, 160, 80, 4, 40, 32, 20))
        b = row((60, 120, 60, 3, 30, 12, 6), (120, 240, 120, 6, 60, 48, 30))
        trace.write_text("== original run\n" + settle * 2 + a + b + settle)
        trace.with_suffix(".jsonl").write_text(json.dumps({
            "game": "original", "label": "run", "gpu": {"fragment": 31, "mhz": 100},
            "gpugov": "fixed", "threads2": [["render"], ["main"]],
            "loaded": {"provider": "abcdef123456"},
        }) + "\n")
        output = subprocess.check_output([sys.executable, "-B", TOOL, trace], text=True)
        assert output.splitlines() == [
            "== original run",
            "   pictures/s 50.0  submits/pic 1.0 frag/pic 0.6",
            "   glDrawElements         n/pic 2.0 ms/pic 4.00 cpu 2.00 gpuwait 1.00 submits 0.80 frag 0.50",
            "   eglSwapBuffers         n/pic 1.0 ms/pic 2.00 cpu 1.00 gpuwait 0.50 submits 0.20 frag 0.10",
            "original run 31 100 fixed ['render', 'main'] ['abcdef']",
        ], output
    print("PASS actual GL summary: interior samples, per-picture normalization, ordering and metadata")


if __name__ == "__main__":
    main()
