#!/usr/bin/env python3
"""Actual launcher keyboard with original in-memory collection name."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("clang")
if sys.platform != "linux" or not CC:
    print("SKIP: keyboard native fixture requires Linux and Clang")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-keyboard-ordinary-") as tmp:
    exe = Path(tmp) / "keyboard"
    subprocess.run([CC, "-std=c11", "-O1", "-Wall", "-Wextra", "-Werror",
                    "-Wno-unused-function", "-Wno-unused-variable", "-Wno-macro-redefined",
                    "-I", ROOT / "launcher", Path(__file__).with_name("keyboard-ordinary-host.c"),
                    "-o", exe], check=True)
    subprocess.run([exe], check=True, timeout=10)
