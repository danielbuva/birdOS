#!/usr/bin/env python3
"""O2c: actual kiosk summary from original synthetic counter records."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
with tempfile.TemporaryDirectory(prefix="bird-kiosksum-") as temp:
    path = Path(temp)/"original.jsonl"
    fields = dict(commit_to_presented_ms=dict(p50=2.5,p95=4,max=6),
                  refreshes_without_new_frame=3, discarded=1)
    row = dict(load="original", lead=4, work=10, round=2, bar=True,
               heat=[{"mC": 40000,"khz": 1000000},{"mC": 42000,"khz": 800000}],
               out="original recorder\n"+json.dumps(fields))
    other = dict(row, round=3, bar=False, heat=[],mC=41000)
    path.write_text("\n".join(map(json.dumps,(row,other)))+"\n")
    out = subprocess.check_output([sys.executable,"-B",ROOT/"tools/a53/gaming-trial/kiosksum.py",path],
                                  text=True)
    assert out.splitlines() == [
        "load original lead 4 work 10 r 2 repeats 3 disc 1 p50 2.5 p95 4 max 6 bar [42000, 800000]",
        "load original lead 4 work 10 r 3 repeats 3 disc 1 p50 2.5 p95 4 max 6  41000",
    ], out
print("PASS actual kiosk summary: presentation counters, temperature maximum and minimum clock")
