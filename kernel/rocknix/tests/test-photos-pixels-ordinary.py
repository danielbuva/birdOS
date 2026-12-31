#!/usr/bin/env python3
"""Real Photos pixel scaling, original in-memory image at three sizes."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
CC=shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform!="linux":
    print("SKIP: Photos pixel test needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-photos-pixels-") as tmp:
    at=Path(tmp)
    for w,h in ((720,480),(640,480),(720,720)):
        flags=([f'-DBIRD_CONTRACT_HEADER="{Path(__file__).with_name("square-display-contract.h")}"']
               if h==720 else [] if w==720 else
               [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"'])
        exe=at/f"{w}-{h}"
        subprocess.run([CC,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                        *flags,"-I",KIT,Path(__file__).with_name("photos-pixels-ordinary-host.c"),
                        KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm","-o",exe],check=True)
        subprocess.run([exe],check=True,timeout=20)
