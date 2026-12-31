#!/usr/bin/env python3
"""T3: actual Guide text reading/navigation, ordinary original in-memory text."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: Guide text requires Linux and a compiler")
    sys.exit(77)
cross, qemu = os.environ.get("BIRD_Q8_CC"), os.environ.get("BIRD_Q8_QEMU")
compiler = [arg.replace("-fuse-ld=", "--ld-path=", 1) if arg.startswith("-fuse-ld=/") else arg
            for arg in shlex.split(cross or "")]
if compiler and qemu:
    assert "clang version 19.1.7" in subprocess.check_output([*compiler, "--version"], text=True)
    assert "version 10.0.13" in subprocess.check_output([qemu, "--version"], text=True)
with tempfile.TemporaryDirectory(prefix="bird-guide-text-ordinary-") as temp:
    at=Path(temp)
    for w,h in ((720,480),(640,480),(720,720)):
        flags = ["-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                 "-I",ROOT/"apps/kit","-I",ROOT/"tools/phone"]
        if (w,h)!=(720,480):
            contract=HERE/"square-display-contract.h" if h==720 else ROOT/"devices/rg35xxsp/bird-device-contract.h"
            flags += [f'-DBIRD_CONTRACT_HEADER="{contract}"']
        flags += [HERE/"guide-text-ordinary-host.c"]
        host=at/"host"
        subprocess.run([cc,*flags,"-o",host],check=True,timeout=90)
        expected=subprocess.check_output([host],text=True,timeout=10)
        print("host:",expected.strip())
        if compiler and qemu:
            guest=at/"guest"
            subprocess.run([*compiler,*flags,"-static","-o",guest],check=True,timeout=90)
            observed=subprocess.check_output([qemu,guest],text=True,timeout=20)
            assert observed==expected
            print("ARM64 guest:",observed.strip())
