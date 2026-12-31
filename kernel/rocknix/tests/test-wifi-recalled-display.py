#!/usr/bin/env python3
"""E11: original recalled/current row presentation at three screen sizes."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
cc=shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: native Linux compiler required")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-wifi-recalled-display-") as tmp:
    at=Path(tmp)
    words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    images={}
    for width,height,device in ((720,480,None),(640,480,"rg35xxsp"),(720,720,"rgcubexx")):
        flags=[] if device is None else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/{device}/bird-device-contract.h"']
        exe=at/f"draw-{width}-{height}"
        subprocess.run([cc,"-std=c11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",*flags,
                        "-I",ROOT/"launcher",HERE/"wifi-recalled-display-host.c","-o",exe],check=True)
        for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
            raw=at/"rows.raw"
            subprocess.run([exe,"-" if lang=="en" else words/(lang+".birdlang"),raw],check=True,timeout=30)
            data=raw.read_bytes()
            assert len(data)==8*width*height*4
            if width==720 and height==480:
                images[lang]=data
                continue
            for row in range(8):
                default=images[lang][row*720*480*4:(row+1)*720*480*4]
                got=data[row*width*height*4:(row+1)*width*height*4]
                if width==640:
                    want=b"".join(default[y*720*4+40*4:y*720*4+680*4] for y in range(480))
                else:
                    want=default
                    got=got[:len(default)]
                assert got==want,(width,height,lang,row)
print("PASS 240 real Wi-Fi standalone row frames, ordinary list tags and exact centered crop/top")
