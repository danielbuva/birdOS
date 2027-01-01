#!/usr/bin/env python3
"""Q9a: actual Picture redraw cost, exact native pixels and optional guest dispatch budget."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from app_redraw_budget import check_guest

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
HERE=Path(__file__).parent
CC=shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform!="linux":
    print("SKIP: Picture redraw fixture needs Linux and a compiler")
    sys.exit(77)
FLAGS=["-std=gnu11","-O1","-DKIT_PICTURE_LIST","-ffunction-sections","-fdata-sections","-Wl,--gc-sections","-I",KIT]
SOURCE=[HERE/"picture-redraw-work-host.c",KIT/"bird-kit.c",KIT/"qrcodegen.c"]

with tempfile.TemporaryDirectory(prefix="bird-picture-redraw-") as tmp:
    at=Path(tmp);words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    env={**os.environ,"KIT_WORDS":str(words),"KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")}
    for w,h in ((720,480),(640,480),(720,720)):
        flags=([f'-DBIRD_CONTRACT_HEADER="{HERE/"square-display-contract.h"}"'] if h==720 else [] if w==720 else
               [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"'])
        exe=at/f"{w}-{h}"
        subprocess.run([CC,*FLAGS,*flags,"-DPICTURE_HINT_ROUTES",*SOURCE,"-o",exe],check=True)
        for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
            subprocess.run([exe],env={**env,"KIT_LANGUAGE":lang},check=True,timeout=20)
    check_guest(at,FLAGS,SOURCE,env,(("page",True),("game",True)),HERE/"picture-redraw-budgets.tsv")
    check_guest(at,FLAGS+["-DPICTURE_HINT_ROUTES"],SOURCE,env,(("hint-enter",None),("hint-leave",None),("hint-clamp",None),("hint-wrap",None),("hint-status",None)),HERE/"picture-hint-redraw-budgets.tsv")
