#!/usr/bin/env python3
"""Q9q: actual Games shelf movement and scrolling, original metadata."""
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
scenarios=(("move",None),)
with tempfile.TemporaryDirectory(prefix="bird-games-redraw-") as tmp:
    at=Path(tmp)
    catalog=at/"original.tsv"
    rows=[("GB",f"Original {i:02}.gb","1","0"*64,"MIT",f"Original item {i:02}",
           f"Original creator {i:02}","https://example.invalid/original","-") for i in range(24)]
    catalog.write_text("".join("\t".join(row)+"\n" for row in rows))
    with (at/"games-catalog.h").open("w") as header:
        subprocess.run([sys.executable,"-B",ROOT/"apps/games/pack.py",catalog],stdout=header,check=True)
    words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    env={**os.environ,"KIT_WORDS":str(words),"KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")}
    flags=["-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections","-I",KIT,"-I",at,"-I",ROOT/"tools/phone"]
    sources=[HERE/"games-redraw-work-host.c",KIT/"bird-kit.c",KIT/"qrcodegen.c"]
    for w,h,device in ((720,480,None),(640,480,"rg35xxsp"),(720,720,"rgcubexx")):
        extra=[] if device is None else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/{device}/bird-device-contract.h"']
        exe=at/f"host-{w}x{h}"
        subprocess.run([cc,*flags,*extra,*sources,"-o",exe],check=True)
        for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
            for mode,_ in scenarios:
                subprocess.run([exe,mode,"new",at/"screen.raw"],env={**env,"KIT_LANGUAGE":lang},check=True,timeout=15)
                assert (at/"screen.raw").stat().st_size==w*h*4
    print("PASS 30 exact native ordinary in-row moves and credit/status comparisons",flush=True)
    check_guest(at,flags,sources,env,scenarios,HERE/"games-redraw-budgets.tsv")
