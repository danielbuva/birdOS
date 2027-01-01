#!/usr/bin/env python3
"""Q9u: actual Browser cached pointer movement vs fresh buffer, no WPE."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from app_redraw_budget import check_guest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
KIT = ROOT / "apps/kit"
cc = shutil.which("cc")
if sys.platform != "linux" or not cc:
    print("SKIP: browser arrow fixture needs Linux input headers and a native compiler")
    sys.exit(77)
scenarios = (("right", True), ("down", True), ("diagonal", True))
with tempfile.TemporaryDirectory(prefix="bird-browser-arrow-") as tmp:
    at = Path(tmp)
    words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n")
    (at/"style").write_text("colour\n")
    env={**os.environ,"KIT_WORDS":str(words),"KIT_LAYOUT":str(at/"layout"),
         "KIT_LAYOUT_STYLE":str(at/"style"),"KIT_LANGUAGE":"en"}
    flags=["-DBIRD_ARROW_REDRAW","-std=gnu11","-O1","-ffunction-sections","-fdata-sections",
           "-Wl,--gc-sections","-I",KIT]
    sources=[HERE/"browser-display-ordinary-host.c",KIT/"bird-kit.c",KIT/"qrcodegen.c"]
    for w,h,device in ((720,480,None),(640,480,"rg35xxsp"),(720,720,"rgcubexx")):
        extra=[] if not device else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/{device}/bird-device-contract.h"']
        exe=at/f"host-{w}x{h}"
        subprocess.run([cc,*flags,*extra,*sources,"-o",exe],check=True)
        for route,_ in scenarios:
            frames=[]
            for mode in ("old","new"):
                out=at/"frame.raw"
                subprocess.run([exe,route,mode,out],env=env,check=True,timeout=15)
                frames.append(out.read_bytes())
            assert len(frames[0])==w*h*4 and frames[0]==frames[1]
    print("PASS 9 exact native pointer comparisons, zero cached-move allocations",flush=True)
    check_guest(at,flags,sources,env,scenarios,HERE/"browser-arrow-redraw-budgets.tsv")
