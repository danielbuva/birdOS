#!/usr/bin/env python3
"""Actual TV channel view, no playback, files, or network."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform != "linux":
    print("SKIP: TV view needs Linux and a compiler")
    sys.exit(77)

with tempfile.TemporaryDirectory(prefix="bird-tv-view-") as tmp:
    exe = Path(tmp) / "view"
    subprocess.run([CC, "-std=gnu11", "-O1", "-ffunction-sections", "-fdata-sections",
                    "-Wl,--gc-sections", "-I", ROOT / "apps/kit", "-I", ROOT / "apps/radio",
                    "-I", ROOT / "tools/phone", Path(__file__).with_name("tv-view-host.c"),
                    ROOT / "apps/tv/list.c", "-o", exe], check=True)
    subprocess.run([exe], check=True, timeout=20)
