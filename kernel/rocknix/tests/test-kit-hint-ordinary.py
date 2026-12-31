#!/usr/bin/env python3
"""Actual button-hint grammar, directional emphasis, and measured spans."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
CC=shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform!="linux":
    print("SKIP: native hint test needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-kit-hint-") as tmp:
    exe=Path(tmp)/"hint"
    subprocess.run([CC,"-std=gnu11","-O1","-I",ROOT/"apps/kit",Path(__file__).with_name("kit-hint-ordinary-host.c"),
                    ROOT/"apps/kit/qrcodegen.c","-lm","-o",exe],check=True)
    subprocess.run([exe],check=True,timeout=20)
