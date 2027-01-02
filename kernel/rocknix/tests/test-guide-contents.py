#!/usr/bin/env python3
"""Ordinary original Guide Contents and Jump list, exact native rasters."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
HERE=Path(__file__).parent
CC=shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform!="linux":
    print("SKIP: Guide contents fixture needs Linux and a compiler")
    sys.exit(77)
FLAGS=["-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
       "-DGUIDE_REFERENCE","-I",KIT,"-I",ROOT/"launcher","-I",ROOT/"tools/phone"]
SOURCE=[HERE/"guide-contents-host.c",KIT/"bird-kit.c",KIT/"qrcodegen.c"]
CASES=[f"{prefix}-{mode}" for prefix in ("heading","percent") for mode in ("first","move","scroll")]
with tempfile.TemporaryDirectory(prefix="bird-guide-contents-") as tmp:
    at=Path(tmp);words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    env={**os.environ,"KIT_WORDS":str(words),"KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")}
    for w,h in ((720,480),(640,480),(720,720)):
        flags=[f'-DBIRD_CONTRACT_HEADER="{ROOT/"devices"/("rgcubexx" if h==720 else "rg35xxsp")/"bird-device-contract.h"}"'] if (w,h)!=(720,480) else []
        exe=at/f"{w}-{h}"
        subprocess.run([CC,*FLAGS,*flags,*SOURCE,"-o",exe],check=True)
        for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
            for case in CASES:
                frames=[]
                for name in (case,case+"-reference"):
                    out=at/"frame.raw"
                    result=subprocess.check_output([exe,name,out],env={**env,"KIT_LANGUAGE":lang},text=True,timeout=20)
                    pixels=out.read_bytes()
                    assert len(pixels)==w*h*4
                    frames.append((result,pixels))
                assert frames[0]==frames[1],(w,h,lang,case)
print("Guide contents: 180 exact ordinary selection and raster comparisons")
