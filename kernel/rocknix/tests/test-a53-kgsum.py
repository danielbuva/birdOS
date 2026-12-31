#!/usr/bin/env python3
"""O2h: actual offline game presentation summary with invented event records."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
with tempfile.TemporaryDirectory(prefix="bird-kgsum-") as temp:
    path = Path(temp)/"original.jsonl"
    row = dict(game="GBA/Original", arm="ordinary", lead_env="fixed", prio=0,
               trace=["Q 10000000 1","V 12000000 1 1","K 15000000 A",
                      "Q 20000000 2","V 24000000 2 2","K 26000000 A",
                      "Q 30000000 3","V 34000000 3 4"],
               window=[0,40000000], quiet=[0,40000000], presses=[14000000,25000000],
               dry=json.dumps(dict(card_xrun_ms=0,least_left_ms=12,cycle_ms_max=3)),
               idle=.2,khz=1000000,leave_ms=40,menu="ready",heat={"cpu":42000})
    path.write_text(json.dumps(row)+"\n")
    output = subprocess.check_output([sys.executable,"-B",ROOT/"tools/a53/gaming-trial/kgsum.py",path],
                                     text=True)
    assert output.strip() == ("GBA/ arm ordinary fixed 0 | hand-over to screen p50 4.0 p95 4.0 "
                              "| press p50 9.5 p90 10.0 max 10.0 n2 unanswered 0 "
                              "| stays 30 s {1: 1, 2: 1} disc 0 | "
                              "{'card_xrun_ms': 0, 'least_left_ms': 12, 'cycle_ms_max': 3} "
                              "idle 0.20 1000000 leave 40 ready 42000"),output
print("PASS actual game presentation summary: handover, two presses and refresh distribution")
