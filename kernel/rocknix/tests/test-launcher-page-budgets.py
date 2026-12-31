#!/usr/bin/env python3
"""Q8: matched ARM64 guest instruction-dispatch ceilings, not hardware timing.

Set BIRD_Q8_CC to the Clang 19.1.7 ARM64 cross command with the Debian
2.41-11cross1 sysroot and LLD, and BIRD_Q8_QEMU to QEMU-user 10.0.13.
See tools/cloud/launcher-action-measurement.md. No automatic downloads.
"""
import os
from pathlib import Path
import shlex
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[3]
cc=os.environ.get("BIRD_Q8_CC")
qemu=os.environ.get("BIRD_Q8_QEMU")
nm=os.environ.get("BIRD_Q8_NM","nm")
if not cc or not qemu:
    print("SKIP: Q8 needs matched ARM64 Clang/LLD and QEMU-user (BIRD_Q8_CC/BIRD_Q8_QEMU)")
    sys.exit(77)
assert "clang version 19.1.7" in subprocess.check_output([*shlex.split(cc),"--version"],text=True)
assert "version 10.0.13" in subprocess.check_output([qemu,"--version"],text=True)
subprocess.run([sys.executable,"-B",ROOT/"tools/cloud/check-launcher-actions.py","--cc",cc,"--qemu",qemu,
                "--nm",nm,"--page-moves","--budget-file",Path(__file__).with_name("launcher-page-budgets.tsv")],check=True)
