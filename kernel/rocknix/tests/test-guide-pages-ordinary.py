#!/usr/bin/env python3
"""Native Guide page viewports at three sizes, no decoder or actual document."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
CC=shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform!="linux":
    print("SKIP: Guide viewport needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-guide-pages-") as tmp:
    at=Path(tmp)
    words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n")
    (at/"style").write_text("colour\n")
    env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":"en","KIT_LAYOUT":str(at/"layout"),
         "KIT_LAYOUT_STYLE":str(at/"style")}
    for w,h in ((720,480),(640,480),(720,720)):
        flags=([f'-DBIRD_CONTRACT_HEADER="{Path(__file__).with_name("square-display-contract.h")}"']
               if h==720 else [] if w==720 else
               [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"'])
        exe=at/f"{w}-{h}"
        subprocess.run([CC,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                        *flags,"-I",KIT,"-I",ROOT/"tools/phone",Path(__file__).with_name("guide-pages-ordinary-host.c"),
                        KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm","-o",exe],check=True)
        subprocess.run([exe],env=env,check=True,timeout=20)
