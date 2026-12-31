#!/usr/bin/env python3
"""Native clock numeric fields, no clock, alarm, or storage operations."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
CC=shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform!="linux":
    print("SKIP: Clock fields need Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-clock-fields-") as tmp:
    exe=Path(tmp)/"fields"
    subprocess.run([CC,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                    "-I",ROOT/"apps/kit","-I",ROOT/"apps/clock",Path(__file__).with_name("clock-fields-ordinary-host.c"),
                    "-o",exe],check=True)
    subprocess.run([exe],check=True,timeout=20)
