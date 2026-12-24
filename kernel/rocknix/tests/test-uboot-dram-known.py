#!/usr/bin/env python3
"""Build and emulate the SPL that trains the RAM once (kernel/uboot-fast/check/dram-known.py)."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys

FAST = Path(__file__).resolve().parents[2] / "uboot-fast"
ROCKNIX = Path(os.getenv("ROCKNIX_SOURCE", Path.home() / "rocknix-distribution-20260701"))
ARCHIVE = ROCKNIX / "sources/u-boot-DDR4/u-boot-DDR4-v2026.01.tar.gz"

missing = [tool for tool in (os.getenv("CROSS_COMPILE", "aarch64-linux-gnu-") + "gcc", "fdtget", "swig", "flex",
                             "bison", "make") if not shutil.which(tool)]
missing += [f"Python {name}" for name in ("unicorn", "setuptools") if not importlib.util.find_spec(name)]
if not ARCHIVE.is_file():
    missing.append(str(ARCHIVE))
if missing:
    print("SKIP: need", ", ".join(missing))
    raise SystemExit(77)
raise SystemExit(subprocess.run([sys.executable, "-B", FAST / "check/dram-known.py", ARCHIVE]).returncode)
