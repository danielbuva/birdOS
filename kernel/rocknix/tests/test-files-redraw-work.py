#!/usr/bin/env python3
"""Q9b: Files ordinary motion/footer work and exact pixel/state comparison."""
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
    print("SKIP: Files redraw fixture needs Linux and a compiler")
    sys.exit(77)
FLAGS=["-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections","-I",KIT,"-I",ROOT/"tools/phone"]
SOURCE=[HERE/"files-redraw-work-host.c",KIT/"bird-kit.c",KIT/"qrcodegen.c"]
with tempfile.TemporaryDirectory(prefix="bird-files-redraw-") as tmp:
    at=Path(tmp);words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    env={**os.environ,"TZ":"UTC","LC_ALL":"C","KIT_WORDS":str(words),"KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")}
    os.environ.update({"TZ":"UTC","LC_ALL":"C"})
    for w,h in ((720,480),(640,480),(720,720)):
        flags=([f'-DBIRD_CONTRACT_HEADER="{HERE/"square-display-contract.h"}"'] if h==720 else [] if w==720 else
               [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"'])
        exe=at/f"{w}-{h}"
        subprocess.run([CC,*FLAGS,*flags,"-DFILES_REDRAW_COUNT",*SOURCE,"-o",exe],check=True)
        for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
            subprocess.run([exe],env={**env,"KIT_LANGUAGE":lang},check=True,timeout=20)
    check_guest(at,FLAGS,SOURCE,env,(("plain",False),("marked",True),("held",True),("clamp",True)),HERE/"files-redraw-budgets.tsv")
