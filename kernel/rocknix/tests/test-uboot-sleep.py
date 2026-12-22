#!/usr/bin/env python3
"""Build the deep sleep BL31 and run its wake code on a simulated board (kernel/uboot-fast/sleep)."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

FAST = Path(__file__).resolve().parents[2] / "uboot-fast"
# uboot.tgz, atf.tgz and gcc-asm.patch, as sleep/build.sh pins them
INPUTS = Path(os.getenv("SLEEP_INPUTS", "/nonexistent"))
os.environ.setdefault("CROSS_COMPILE", "aarch64-linux-gnu-")

files = [INPUTS / "uboot.tgz", INPUTS / "atf.tgz", FAST / "sleep/stub.tgz", INPUTS / "gcc-asm.patch"]
missing = [tool for tool in (os.environ["CROSS_COMPILE"] + "gcc", "swig", "flex", "bison", "make") if not shutil.which(tool)]
missing += [f"Python {name}" for name in ("unicorn", "setuptools") if not importlib.util.find_spec(name)]
missing += [f"SLEEP_INPUTS/{path.name}" for path in files if not path.is_file()]
if missing:
    print("SKIP: need", ", ".join(missing))
    raise SystemExit(77)
with tempfile.TemporaryDirectory() as work:
    built = Path(work) / "built"
    subprocess.run([FAST / "sleep/build.sh", *files, built], check=True)
    subprocess.run([sys.executable, "-B", FAST / "check/sleep-stub.py", files[0], built], check=True)
