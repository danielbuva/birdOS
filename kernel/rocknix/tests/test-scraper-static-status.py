#!/usr/bin/env python3
"""Read-only status display with original synthetic counts and stock labels."""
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
    print("SKIP: Scraper static status fixture needs Linux and a compiler")
    sys.exit(77)
FLAGS=["-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
       "-DSCRAPER_REFERENCE","-DKIT_STATUS_SPACING","-I",KIT,"-I",ROOT/"launcher"]
SOURCE=[HERE/"scraper-static-status-host.c",KIT/"bird-kit.c",KIT/"qrcodegen.c"]
CASES=["first","empty","mixed","dynamic","clear",*(f"literal-{i}" for i in range(10))]
with tempfile.TemporaryDirectory(prefix="bird-scraper-static-status-") as tmp:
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
                for mode in ([],["reference"]):
                    out=at/"frame.raw"
                    subprocess.run([exe,case,out,*mode],env={**env,"KIT_LANGUAGE":lang},check=True,timeout=20)
                    pixels=out.read_bytes()
                    assert len(pixels)==w*h*4
                    frames.append(pixels)
                assert frames[0]==frames[1],(w,h,lang,case)
print("Scraper fixed status: 450 exact ordinary display frames")
