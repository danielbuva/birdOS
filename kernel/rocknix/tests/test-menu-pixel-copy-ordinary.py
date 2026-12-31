#!/usr/bin/env python3
"""Native menu copy functions, no display hardware or theme changes."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("clang")
if not CC or sys.platform != "linux":
    print("SKIP: menu copy test needs Linux and clang")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-menu-copy-") as tmp:
    exe = Path(tmp) / "copy"
    subprocess.run([CC,"-O1","-std=gnu11","-w","-I",ROOT/"launcher",
                    Path(__file__).with_name("menu-pixel-copy-host.c"),"-o",exe],check=True)
    subprocess.run([exe],check=True,timeout=20)
