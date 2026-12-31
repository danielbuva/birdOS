#!/usr/bin/env python3
"""Actual Battery estimate text and sort, no gauge or journal."""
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
    print("SKIP: Battery estimates need Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-battery-estimates-") as tmp:
    at=Path(tmp);exe=at/"battery"
    words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    subprocess.run([CC,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                    "-I",KIT,Path(__file__).with_name("battery-estimates-ordinary-host.c"),
                    KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm","-o",exe],check=True)
    subprocess.run([exe],env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":"en","KIT_LAYOUT":str(at/"layout"),
                              "KIT_LAYOUT_STYLE":str(at/"style")},check=True,timeout=20)
