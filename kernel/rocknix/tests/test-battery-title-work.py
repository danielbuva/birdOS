#!/usr/bin/env python3
"""Q6a: actual battery title accounting and comparison count on ordinary data."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform != "linux":
    print("SKIP: native battery accounting needs Linux and compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-battery-title-work-") as tmp:
    exe = Path(tmp) / "titles"
    subprocess.run([CC, "-std=gnu11", "-O2", "-ffunction-sections",
                    "-fdata-sections", "-Wl,--gc-sections", "-I", ROOT / "apps/battery",
                    "-o", exe, Path(__file__).with_name("battery-title-work-host.c")], check=True)
    subprocess.run([exe], check=True, timeout=10)
