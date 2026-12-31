#!/usr/bin/env python3
"""O2n: actual offline opening split with invented trace lines only."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
with tempfile.TemporaryDirectory(prefix="bird-open-split-") as temp:
    d=Path(temp)
    row=dict(trace=False,asleep="PREPARED",request=10,retroarch=20,core=30,picture=40,frame=50,sound=60)
    (d/"split-original.jsonl").write_text("\n".join(map(json.dumps,[
        dict(row,way="warm"),
        dict(row,way="cold"),
        dict(row,way="packed",picture=30,frame=40,sound=50),
        dict(row,way="warm",picture=20,frame=30,sound=40),
        dict(row,way="ready",picture=10,frame=20,sound=30),
    ]))+"\n")
    # Textual counter lines only; the paths are never opened or connected.
    (d/"steps-original.txt").write_text(
        '0 123 original execve "/usr/bin/retroarch" = 0 took 1\n'
        '10 123 original openat "/dev/dri/card0" = 3 took 1\n'
        '12 999 worker read 3 = 10 took 99\n'
        '15 123 original read 3 = 10 took 2\n'
        '20 123 original connect "pipewire" = 0 took 1\n'
        '30 123 original openat "/fixture/original_libretro.so" = 4 took 1\n'
        '40 123 original openat "/fixture/roms/original.gb" = 5 took 1\n'
        '50 123 original ioctl 3 d 0xb0 = 0 took 1\n')
    out=subprocess.check_output([sys.executable,"-B",ROOT/"tools/a53/gaming-trial/opening/split.py",d],text=True)
    lines=[" ".join(x.split()) for x in out.splitlines() if x.strip()]
    assert "to picture: cold minus packed 10, packed minus warm 10, warm 20" in lines,out
    assert "to frame: cold minus packed 10, packed minus warm 10, warm 30" in lines,out
    assert "to PCM: cold minus packed 10, packed minus warm 10, warm 40" in lines,out
    assert "first DRI open 10 ms in read calls 2" in lines,out
    assert "accepted flip request at 50.00 ms on trace clock (entry, visibility unknown)" in lines,out
print("PASS actual opening split: matched arm differences, main-thread read share and flip label")
