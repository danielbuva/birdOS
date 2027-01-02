#!/usr/bin/env python3
"""Q9s: actual Replay intro ordinary reference-page transitions only."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from app_redraw_budget import check_guest
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
KIT=ROOT/"apps/kit"
cc=shutil.which("cc")
if not cc or sys.platform != "linux":
    print("SKIP: app kit redraw requires a C compiler, Linux input headers and ELF section collection")
    sys.exit(77)
scenarios=tuple((kind,None) for kind in ("next","back","all-next","all-back"))
with tempfile.TemporaryDirectory(prefix="bird-replay-redraw-") as tmp:
    at=Path(tmp);words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    env={**os.environ,"KIT_WORDS":str(words),"KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")}
    flags=["-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections","-I",KIT,"-I",ROOT/"tools/phone"]
    sources=[HERE/"welcome-replay-redraw-host.c",KIT/"bird-kit.c",KIT/"qrcodegen.c"]
    for w,h,device in ((720,480,None),(640,480,"rg35xxsp"),(720,720,"rgcubexx")):
        extra=[] if device is None else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/{device}/bird-device-contract.h"']
        exe=at/f"host-{w}x{h}"
        subprocess.run([cc,*flags,*extra,*sources,"-o",exe],check=True)
        for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
            for mode,_ in scenarios:
                subprocess.run([exe,mode,"new",at/"screen.raw"],env={**env,"KIT_LANGUAGE":lang},check=True,timeout=15)
                assert (at/"screen.raw").stat().st_size==w*h*4
    print("PASS 120 exact native ordinary replay page redraws",flush=True)
    check_guest(at,flags,sources,env,scenarios,HERE/"welcome-replay-redraw-budgets.tsv")
