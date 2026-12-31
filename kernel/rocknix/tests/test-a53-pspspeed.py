#!/usr/bin/env python3
"""O2l: actual numeric-label reader with original constructed counter pixels."""
import gzip
import json
from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/"tools/a53/gaming-trial"))
import pspspeed


def original_counter(text):
    w=sum(pspspeed.FONT[c][1]+2 for c in text)+4
    h=38
    x=2
    pixels=bytearray(w*h*4)
    # Generate a new numeric label with the checked-in recognition glyphs.
    # No screenshot, game or provider execution.
    for c in text:
        glyph,n=pspspeed.FONT[c]
        for y,row in enumerate(glyph):
            for i,value in enumerate(row):
                pixels[((y+15)*w+x+i)*4+1]=value
        x+=n+2
    return json.dumps(dict(w=w,h=h)).encode()+b"\n"+pixels


with tempfile.TemporaryDirectory(prefix="bird-pspspeed-") as temp:
    f=Path(temp)/"original.gz"
    with gzip.open(f,"wb") as out:
        for text in ("60/60(100.0%)","30/60(50.0%)","59/60(98.3%)"):
            out.write(original_counter(text))
    assert pspspeed.read(f)==[(60,60,100.),(30,60,50.),(59,60,98.3)]
print("PASS actual numeric-label reader: three original constructed counter labels")
