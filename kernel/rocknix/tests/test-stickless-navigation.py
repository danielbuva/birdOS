#!/usr/bin/env python3
"""H2: positive standalone shared list renderer/dispatch, no actual pad."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
CC = shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform != "linux":
    print("SKIP: native kit test needs Linux headers and compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-stickless-") as tmp:
    exe = Path(tmp) / "navigation"
    subprocess.run([CC, "-std=gnu11", "-O1", "-ffunction-sections",
                    "-fdata-sections", "-Wl,--gc-sections", "-I", KIT,
                    "-o", exe, Path(__file__).with_name("stickless-navigation-host.c"),
                    KIT / "bird-kit.c", KIT / "qrcodegen.c"], check=True)
    subprocess.run([exe], check=True, timeout=20)
