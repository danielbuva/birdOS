#!/usr/bin/env python3
"""O2g: actual offline multi-arm summary, no game, image or sound input."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
with tempfile.TemporaryDirectory(prefix="bird-manysum-") as temp:
    folder = Path(temp)
    row = dict(game="GB/Original.gb", arm="old", speed=[90,100,110,100],
               pictures=[55,60,60,65], breaks={"n":2,"ms":25,"at":[[50,5],[60,20]]},
               busy=[[30,10,20],[40,50,40]], start=20, leave=5,
               dry=json.dumps({"xrun_ms":0,"quantum":128}), alive=True,resumed=True)
    new=dict(row,arm="new",speed=[100,100,100,100],busy=[[30,0,0],[40,20,10]])
    (folder/"many.jsonl").write_text("\n".join(map(json.dumps,(new,row)))+"\n")
    out=subprocess.check_output([sys.executable,"-B",ROOT/"tools/a53/gaming-trial/manysum.py",folder],
                                text=True)
    assert out.splitlines() == [
        "GB/Original.gb",
        "   old: speed 100.0 low 85 pictures 60.0 breaks 2 of 25 ms, in play 1 of 20 ms, longest 20 card_xrun_ms 0 work 6.0 start 20 leave 5",
        "   new: speed 100.0 low 100 pictures 60.0 breaks 2 of 25 ms, in play 1 of 20 ms, longest 20 card_xrun_ms 0 work 3.0 start 20 leave 5",
        "1 games",
    ],out
print("PASS actual multi-arm summary: baseline ordering, median/low, in-play counters and work")
