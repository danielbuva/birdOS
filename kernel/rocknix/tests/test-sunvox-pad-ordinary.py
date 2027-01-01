#!/usr/bin/env python3
"""T3: actual SunVox adapter mapping with a local fake SDL event sink."""
import os
from pathlib import Path
import shutil
import shlex
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
source = os.environ.get("BIRD_SDL2_SOURCE")
cc = shutil.which("clang") or shutil.which("gcc")
if not source or not cc or sys.platform != "linux":
    print("SKIP: pinned SDL2 checkout and Linux compiler required (BIRD_SDL2_SOURCE)")
    sys.exit(77)
sdk = Path(source).resolve()
def git(*args):
    return subprocess.check_output(["git", "-C", sdk, *args], text=True).strip()
assert git("rev-parse", "HEAD") == "8236e01a9f758d15927624925c6043f84d8a261f"
assert git("rev-parse", "HEAD:include") == "8c3028a5e7a5d0f9f3f2dddf9ff38384db0f9ad9"
assert not git("status", "--porcelain", "--untracked-files=all", "--", "include")
with tempfile.TemporaryDirectory(prefix="bird-sunvox-pad-ordinary-") as temp:
    exe = Path(temp)/"pad"
    flags = ["-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror", "-ffunction-sections",
             "-fdata-sections", "-Wl,--gc-sections", "-I", sdk/"include", HERE/"sunvox-pad-ordinary-host.c"]
    for mode in ([], ["-DBIRD_PAD_SWITCH"]):
        subprocess.run([cc, *mode, *flags, "-o", exe], check=True, timeout=90)
        host = subprocess.check_output([exe], text=True, timeout=10)
        print("host:", host.strip())
        cross, qemu = os.environ.get("BIRD_Q8_CC"), os.environ.get("BIRD_Q8_QEMU")
        if cross and qemu:
            compiler = [arg.replace("-fuse-ld=", "--ld-path=", 1) if arg.startswith("-fuse-ld=/") else arg
                        for arg in shlex.split(cross)]
            assert "clang version 19.1.7" in subprocess.check_output([*compiler, "--version"], text=True)
            assert "version 10.0.13" in subprocess.check_output([qemu, "--version"], text=True)
            guest = Path(temp)/"guest"
            subprocess.run([*compiler, *mode, *flags, "-static", "-o", guest], check=True, timeout=90)
            observed = subprocess.check_output([qemu, guest], text=True, timeout=20)
            assert observed == host
            print("ARM64 guest:", observed.strip())
