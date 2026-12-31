#!/usr/bin/env python3
"""O2e: actual Dreamcast summary on invented counters, no content execution."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
with tempfile.TemporaryDirectory(prefix="bird-dcsum-") as temp:
    folder = Path(temp)
    # Five samples per ten seconds: the first window averages 90%, second 100%.
    row = dict(game="DC/Original", arm="ordinary", speed=[90]*5+[100]*5,
               busy=[[24+i*2,0,0] for i in range(10)], breaks={"ms":100,"n":2},
               start=20, leave=5, again=25, leave2=6, heat=42000,
               threads=[[0,{"1":["main",0],"2":["draw",0]}],
                        [10,{"1":["main",960],"2":["draw",500]}],
                        [20,{"1":["main",1860],"2":["draw",1000]}]])
    (folder/"many.jsonl").write_text(json.dumps(row)+"\n")
    out = subprocess.check_output([sys.executable,"-B",ROOT/"tools/a53/gaming-trial/dcsum.py",folder],
                                  text=True)
    assert out.splitlines() == [
        "",
        "Original",
        "  ordinary: speed 95.0 %, slowest ten seconds 90 %, silent 0.1 s in 2 breaks, first picture 20 ms, leaving 5 ms, start again 25 ms, leaving 6 ms, heat 42",
        "    22-32 s 90 % (96+50)!, 32-42 s 100 % (90+50)",
    ], out
print("PASS actual Dreamcast summary: matched sample windows and busy-thread attribution")
