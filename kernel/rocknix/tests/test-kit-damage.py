#!/usr/bin/env python3
"""Check incremental app kit draws and full page transitions on each canvas."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
KIT = ROOT / "apps/kit"
cc = os.environ.get("CC") or shutil.which("clang") or shutil.which("gcc")
if sys.platform != "linux" or not cc:
    print("SKIP: kit panel test needs Linux and a C compiler")
    sys.exit(77)

with tempfile.TemporaryDirectory(prefix="bird-kit-damage-") as tmp:
    for device in ("rg34xxsp", "rg35xxsp", "rgcubexx"):
        flags = [] if device == "rg34xxsp" else [
            f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/{device}/bird-device-contract.h"'
        ]
        binary = Path(tmp) / device
        subprocess.run([cc, "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-I", KIT, *flags, HERE / "kit-damage-host.c", KIT / "qrcodegen.c",
                        "-lm", "-o", binary], check=True)
        subprocess.run([binary], check=True, timeout=5)
