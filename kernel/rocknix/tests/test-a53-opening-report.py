#!/usr/bin/env python3
"""O2m: actual offline opening report using original logical timing samples."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
with tempfile.TemporaryDirectory(prefix="bird-open-report-") as temp:
    d=Path(temp)
    def write(name,rows):
        (d/name).write_text("\n".join(map(json.dumps,rows))+"\n")
    write("build20.jsonl",[
        dict(label="original-warm-1",sound=900,picture=800),
        dict(label="original-warm-2",sound=20,picture=30),
        dict(label="original-warm-3",sound=40,picture=50)])
    write("exits.jsonl",[dict(label="original",black=10,picture=20,menu=30),
                         dict(label="original",black=20,picture=30,menu=40)])
    write("button.jsonl",[dict(label="original",press=[x for x in range(1,11)],release=[x for x in range(11,21)])])
    (d/"run.log").write_text("ordinary note\nPASS original\n")
    text=subprocess.check_output([sys.executable,"-B",ROOT/"tools/a53/gaming-trial/opening/report.py",d],text=True)
    assert text.splitlines()==[
        "build 20 | original | warm | sound 30 | picture 40 | n=2",
        "exit | original | black 15 (10 to 20) | picture 25 (20 to 30) | menu 35 (30 to 40) | n=2",
        "button | original | press 5.5, slowest tenth from 10.0 | release 15.5, slowest tenth from 20.0 | n=10",
        "PASS original",
    ],text
print("PASS actual opening report: warmup excluded, medians/ranges, slowest tenth and log selection")
