#!/usr/bin/env python3
"""Q6e: actual Calculator's first picture, no direct device or input."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
CC=shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform!="linux":
    print("SKIP: native calculator test needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-calculator-first-") as tmp:
    exe=Path(tmp)/"calc"
    subprocess.run([CC,"-std=gnu11","-O2","-I",KIT,
                    Path(__file__).with_name("calculator-first-picture-host.c"),
                    KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm","-o",exe],check=True)
    subprocess.run([exe],check=True,timeout=10)
