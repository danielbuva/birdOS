#!/usr/bin/env python3
"""O2f: actual N64 comparison summary with original logical records."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
with tempfile.TemporaryDirectory(prefix="bird-n64sum-") as temp:
    folder = Path(temp)
    row = dict(label="original", game="Original", loaded="core", mC=42000,
               srm="unused", rate=60,
               m=[dict(speed=98,runs=60,pictures=55,repeats=5,idle=20,
                       mem=32,real=10,cpu=[[80,"main"],[0.5,"idle"],[20,"draw"]])],
               stay=[100,10,2,1,0,0,0])
    (folder/"n64cmp.jsonl").write_text(json.dumps(row)+"\n")
    out = subprocess.check_output([sys.executable,"-B",ROOT/"tools/a53/gaming-trial/n64sum.py",folder],
                                  text=True)
    assert out.splitlines() == [
        "== original Original core heat 42000 save unused rate 60",
        "  speed 98%  runs/s 60  pictures/s 55  repeats/s 5  idle 20%  memory 32 MB  over 10 s",
        "  CPU % of one core [('main', 80), ('draw', 20)]",
        "  a picture stayed 1..7+ refreshes: [100, 10, 2, 1, 0, 0, 0]",
    ], out
print("PASS actual N64 summary: presentation, memory, CPU filtering and refresh distribution")
