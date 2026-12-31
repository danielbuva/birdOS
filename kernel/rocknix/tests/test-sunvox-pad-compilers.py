#!/usr/bin/env python3
"""Q10: compile actual SunVox adapter against the pinned SDL 2.30.12 headers.

This uses the SDL source pin also listed in apps/vulkan/upstream.tsv, with its
ordinary source-tree configuration, not the complete Ubuntu SunVox build SDK.
No library link, preload, SDL session or SunVox execution.
"""
import os
from pathlib import Path
import shlex
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
PIN = "8236e01a9f758d15927624925c6043f84d8a261f"
TREE = "8c3028a5e7a5d0f9f3f2dddf9ff38384db0f9ad9"
ccs = [shlex.split(os.environ.get(name, "")) for name in ("BIRD_Q8_CC", "BIRD_ARM64_GCC")]
source = os.environ.get("BIRD_SDL2_SOURCE")
if not source or not all(ccs):
    print("SKIP: pinned SDL2 checkout and matched ARM64 Clang/GCC required (BIRD_SDL2_SOURCE, BIRD_Q8_CC, BIRD_ARM64_GCC)")
    sys.exit(77)
sdk = Path(source).resolve()
def git(*args):
    return subprocess.check_output(["git", "-C", sdk, *args], text=True).strip()
assert git("rev-parse", "HEAD") == PIN
assert git("rev-parse", "HEAD:include") == TREE
assert not git("status", "--porcelain", "--untracked-files=all", "--", "include")
with tempfile.TemporaryDirectory(prefix="bird-sunvox-pad-compile-") as temp:
    for cc, version, name in zip(ccs, ("clang version 19.1.7", "14.2.0"), ("clang", "gcc")):
        assert version in subprocess.check_output([*cc, "--version"], text=True)
        cc = [arg for arg in cc if not arg.startswith("-fuse-ld=")]
        obj = Path(temp) / (name + ".o")
        for mode in ([], ["-DBIRD_PAD_SWITCH"]):
            result = subprocess.run([*cc, *mode, "-mcpu=cortex-a53", "-O2", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                                     "-Wformat=2", "-Wstrict-prototypes", "-fPIC", "-D_REENTRANT",
                                     "-I", sdk/"include", "-c", ROOT/"apps/sunvox/pad.c", "-o", obj],
                                    capture_output=True, text=True, timeout=90)
            assert result.returncode == 0 and not result.stderr, (name, result.returncode)
            elf = obj.read_bytes()[:64]
            assert elf[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<HH", elf, 16) == (1, 183)
            print(f"PASS SunVox pad: ARM64 {name} expanded-warning compile with pinned SDL source headers")
