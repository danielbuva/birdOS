#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A PSP resume point's frames (tools/system/bird-psp-frames.h): unpacked side by side as zstd reads them,
and a damaged one is never taken for whole. The emulator itself: tools/cloud/check-psp-resume.py."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SYSTEM = Path(__file__).resolve().parents[3] / "tools/system"
CXX = shutil.which("clang++") or shutil.which("c++")
probe = CXX and subprocess.run([CXX, "-E", "-xc++", "-"], input="#include <zstd.h>\n", text=True, capture_output=True)
if sys.platform != "linux" or not probe or probe.returncode:
    print("SKIP: needs Linux, a C++ compiler and libzstd-dev")
    sys.exit(77)
with tempfile.TemporaryDirectory() as tmp:
    program = Path(tmp) / "frames"
    subprocess.run([CXX, "-std=gnu++17", "-O2", "-g", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined",
                    "-pthread", "-I", SYSTEM, "-o", program, SYSTEM / "check-psp-frames.cpp", "-lzstd"], check=True)
    subprocess.run([program], check=True, timeout=120)
