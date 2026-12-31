#!/usr/bin/env python3
"""Compile exact local display helpers, not the browser engine or transport."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
CC = shutil.which("clang") or shutil.which("gcc")
if sys.platform != "linux" or not CC:
    print("SKIP: browser display fixture requires Linux and compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-browser-display-") as name:
    tmp = Path(name)
    exe = tmp / "display"
    subprocess.run([CC, "-std=gnu11", "-O2", "-I", KIT,
                    Path(__file__).with_name("browser-display-ordinary-host.c"),
                    KIT / "bird-kit.c", KIT / "qrcodegen.c", "-lm", "-o", exe], check=True)
    subprocess.run([exe], check=True, timeout=10)
