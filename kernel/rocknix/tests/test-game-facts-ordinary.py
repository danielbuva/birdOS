#!/usr/bin/env python3
"""Direct real launcher metadata helpers, no card or rendering required."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("clang")
if not CC or sys.platform != "linux":
    print("SKIP: launcher film helper needs Linux and clang")
    sys.exit(77)

with tempfile.TemporaryDirectory(prefix="bird-game-facts-") as tmp:
    exe = Path(tmp) / "facts"
    subprocess.run([CC, "-O1", "-std=gnu11", "-w", "-I", ROOT / "launcher",
                    Path(__file__).with_name("game-facts-host.c"), "-o", exe], check=True)
    subprocess.run([exe], check=True, timeout=20)
