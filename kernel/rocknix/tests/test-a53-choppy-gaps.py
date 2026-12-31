#!/usr/bin/env python3
"""O2k: actual constant-run counter with tiny invented numeric stereo pairs."""
import array
from pathlib import Path
import runpy
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
with tempfile.TemporaryDirectory(prefix="bird-choppy-") as temp:
    # No captured audio: load the existing helper with an empty run inventory.
    (Path(temp)/"choppy.jsonl").write_text("")
    old=sys.argv
    try:
        sys.argv=["choppy-sum.py",temp]
        gaps=runpy.run_path(str(ROOT/"tools/a53/gaming-trial/choppy-sum.py"))["gaps"]
    finally:
        sys.argv=old
    # 95 unchanged pairs are below threshold, 96 qualify, 100 qualify,
    # then three different values. A change in only one channel breaks a run.
    pair=[(1.,2.)]*95+[(1.,3.)]*96+[(4.,3.)]*100+[(5.,3.),(5.,4.),(6.,4.)]
    data=array.array("f",(v for p in pair for v in p))
    result,left,right=gaps(data)
    assert result==[(95,96),(191,100)],result
    assert list(zip(left,right))==pair
print("PASS actual constant-run counter: threshold and independent left/right changes")
