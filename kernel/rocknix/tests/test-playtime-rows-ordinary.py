#!/usr/bin/env python3
"""Native Playtime screen rows and dates, synthetic totals in memory only."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
CC=shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform!="linux":
    print("SKIP: Playtime rows need Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-playtime-rows-") as tmp:
    exe=Path(tmp)/"rows"
    subprocess.run([CC,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                    "-I",ROOT/"apps/kit",Path(__file__).with_name("playtime-rows-ordinary-host.c"),
                    ROOT/"apps/kit/bird-kit.c",ROOT/"apps/kit/qrcodegen.c","-lm","-o",exe],check=True)
    subprocess.run([exe],check=True,timeout=20)
