#!/usr/bin/env python3
"""Q8: ordinary catalog-backed plain-menu guest dispatch budgets.

Requires the same explicit matched toolchain as test-launcher-page-budgets.py.
The catalogue is authored fictional metadata, generated in a temporary directory.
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
                "--nm",nm,"--library-moves","--budget-file",Path(__file__).with_name("launcher-library-budgets.tsv")],check=True)
