#!/usr/bin/env python3
"""O2i: actual offline latency summary on original complete logical records."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
with tempfile.TemporaryDirectory(prefix="bird-latesum-") as temp:
    path = Path(temp)/"original.jsonl"
    trace = ["Q 0", "V 1000000", "I 6000000 315", "Q 10000000", "V 11000000",
             "I 16000000 315", "Q 20000000", "V 21000000", "Q 30000000", "V 31000000"]
    row = dict(kind="late", game="Original", mode="off", trace=trace+[f"end {len(trace)}"],
               presses=[[5000000,"move"],[15000000,"move"]], watch=[],
               run=[0,40000000],spike=[40000000,50000000],
               sound={"gaps":0,"card_xrun_ms":0},exec=[],idle=.2,mC=42000)
    path.write_text(json.dumps(row)+"\n")
    result = subprocess.check_output([sys.executable,"-B",ROOT/"tools/a53/gaming-trial/latesum.py",path],
                                     text=True)
    lines=[" ".join(line.split()) for line in result.splitlines() if line.strip()]
    assert lines == [
        "Original off press 6.0 6.0 6.0 n2 | change - - - n0 | late 0 of 3 shown for 1x3 refreshes p99 10.0 burst 0 | gaps 0 dry 0 | - idle 20% 42C",
        "ready after, median and p99: at the presses 9.0 9.0, in play 9.0 9.0",
    ],result
print("PASS actual latency summary: two complete press samples, cadence and ready-work intervals")
