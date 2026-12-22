#!/usr/bin/env python3
"""Build the BL31 that lets idle cores lose power and take a core down and up in it (kernel/uboot-fast/idle)."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

FAST = Path(__file__).resolve().parents[2] / "uboot-fast"
# The same pinned files as test-uboot-sleep.py.
INPUTS = Path(os.getenv("SLEEP_INPUTS", "/nonexistent"))
os.environ.setdefault("CROSS_COMPILE", "aarch64-linux-gnu-")

files = [INPUTS / "uboot.tgz", INPUTS / "atf.tgz", FAST / "sleep/stub.tgz", INPUTS / "gcc-asm.patch"]
missing = [tool for tool in (os.environ["CROSS_COMPILE"] + "gcc", "swig", "flex", "bison", "make",
                             os.getenv("QEMU_AARCH64", "qemu-system-aarch64")) if not shutil.which(tool)]
missing += [f"SLEEP_INPUTS/{path.name}" for path in files if not path.is_file()]
if missing:
    print("SKIP: need", ", ".join(missing))
    raise SystemExit(77)
with tempfile.TemporaryDirectory() as work:
    sleep, idle = Path(work) / "sleep", Path(work) / "idle"
    subprocess.run([FAST / "sleep/build.sh", *files, sleep], check=True)
    subprocess.run([FAST / "idle/build.sh", files[1], files[3], sleep, idle], check=True)
    subprocess.run([sys.executable, "-B", FAST / "check/cpu-idle.py", idle], check=True)
    # Yesterday's BL31 must fail the check, or it proves nothing.
    shutil.copy(sleep / "bl31.bin", idle / "bl31-both.bin")
    if not subprocess.run([sys.executable, "-B", FAST / "check/cpu-idle.py", idle],
                          stderr=subprocess.DEVNULL).returncode:
        raise SystemExit("the check passed a BL31 without CPU_SUSPEND")
