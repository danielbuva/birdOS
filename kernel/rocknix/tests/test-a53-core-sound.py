#!/usr/bin/env python3
"""O2o: actual offline numerical sample accounting, no recording or playback."""
import contextlib
import io
import math
from pathlib import Path
import runpy
import struct
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
with tempfile.TemporaryDirectory(prefix="bird-core-sound-") as temp:
    # Twenty invented integer pairs with two logical recording timestamps.
    data=(struct.pack("<QII",0,10,100)+struct.pack("<20h",*[16384,16384]*10)
          +struct.pack("<QII",100000000,10,100)+struct.pack("<20h",*[8192,8192]*10))
    a,b=(Path(temp)/n for n in ("original-a.pcm","original-b.pcm"))
    a.write_bytes(data)
    b.write_bytes(data)
    saved=sys.argv
    capture=io.StringIO()
    try:
        sys.argv=["core-sound.py",str(a),str(b)]
        with contextlib.redirect_stdout(capture):
            module=runpy.run_path(str(ROOT/"tools/a53/gaming-trial/core-sound.py"))
    finally:
        sys.argv=saved
    rate,samples,clock,loud=module["read"](str(a))
    assert rate==100 and list(samples)==[16384]*10+[8192]*10
    assert clock==[(0,0.),(10,.1)]
    assert math.isclose(loud[0],20*math.log10(.5)) and math.isclose(loud[1],20*math.log10(.25))
    assert all(abs(a-b)<1e-9 for a,b in zip(module["fft"]([1,0,1,0]),[2,0,2,0]))
    assert "0.2 s in 0.1 s (100 Hz, 0 of 2 steps below -60 dB)" in capture.getvalue()
print("PASS actual offline numerical accounting: two sample windows, timestamps, dB and FFT")
