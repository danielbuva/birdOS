#!/usr/bin/env python3
"""X2: actual compiled artwork versus the established kit image renderer."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
KIT=ROOT/"apps/kit"
cc=shutil.which(os.environ.get("CC","clang"))
if not cc or sys.platform!="linux":
    print("SKIP: native Welcome artwork needs Linux and a compiler")
    sys.exit(77)
guest=os.environ.get("BIRD_Q8_CC")
qemu=os.environ.get("BIRD_Q8_QEMU")
if not (guest and qemu):
    print("Guest comparisons skipped: ARM64 compiler and QEMU not configured")
flags=["-std=gnu11","-O1","-ffunction-sections","-fdata-sections",
       "-Wl,--gc-sections","-I",KIT,"-I",ROOT/"tools/phone"]
sources=[HERE/"welcome-quail-paint-host.c",HERE/"welcome-quail-paint-kit.c",KIT/"qrcodegen.c"]
with tempfile.TemporaryDirectory(prefix="bird-quail-paint-") as tmp:
    for device in (None,"rg35xxsp","rgcubexx"):
        extra=[] if device is None else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/{device}/bird-device-contract.h"']
        exe=Path(tmp)/"paint"
        subprocess.run([cc,*flags,*extra,*sources,"-o",exe],check=True)
        subprocess.run([exe],check=True,timeout=60)
        if guest and qemu:
            subprocess.run([*shlex.split(guest),*flags,*extra,"-static","-fno-pie","-no-pie",*sources,"-o",exe],check=True)
            subprocess.run([qemu,exe],check=True,timeout=90)
