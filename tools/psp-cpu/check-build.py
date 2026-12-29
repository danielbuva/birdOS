#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reject stale provider headers and misleading A53 build settings."""
import json
from pathlib import Path
import shlex
import sys

ROOT = Path(__file__).resolve().parents[2]


def check_headers(build):
    cache = build / "CMakeCache.txt"
    key = "CMAKE_HOME_DIRECTORY:INTERNAL="
    roots = [line[len(key):] for line in cache.read_text().splitlines() if line.startswith(key)]
    if len(roots) != 1 or not Path(roots[0]).is_absolute():
        raise SystemExit("missing or ambiguous PPSSPP source directory")
    source = Path(roots[0])
    # prepare.sh copies these into the source tree. Ninja does not know
    # that updating the repository invalidates the copies.
    names = ("save", "close", "psp", "psp-job", "psp-frames", "psp-write", "psp-resume", "pick")
    headers = {f"bird-{n}.h": ROOT / "tools/system" / f"bird-{n}.h" for n in names}
    headers["bird-cheevos.h"] = ROOT / "apps/achievements/emulator/bird-cheevos.h"
    headers["bird-cheevos-store.h"] = ROOT / "apps/achievements/store.h"
    for name, original in headers.items():
        copy = source / name
        if not copy.is_file() or copy.read_bytes() != original.read_bytes():
            raise SystemExit(f"stale or missing provider header {name}, rerun prepare.sh in a fresh tree")


def check_flags(build):
    jit = {"Arm64IRCompALU.cpp", "Arm64IRRegCache.cpp", "Arm64IRAsm.cpp", "Arm64IRCompVec.cpp",
           "Arm64IRJit.cpp", "Arm64IRCompBranch.cpp", "Arm64IRCompSystem.cpp"}
    needed = jit | {"VertexDecoderArm64.cpp", "GPUCommonHW.cpp", "StateMappingGLES.cpp",
                    "DrawEngineCommon.cpp", "DepthRaster.cpp", "TextureCacheCommon.cpp",
                    "SoftwareTransformCommon.cpp", "DrawEngineGLES.cpp", "SasAudio.cpp"}
    for entry in json.loads((build / "compile_commands.json").read_text()):
        file = Path(entry["file"]).name
        if file in needed:
            flags = shlex.split(entry["command"])
            level = [f for f in flags if f.startswith("-O")]
            cpu = [f for f in flags if f.startswith("-mcpu=")]
            if (not level or level[-1] != "-O2" or not cpu or cpu[-1] != "-mcpu=cortex-a53"
                    or not {"-DNDEBUG", "-DUSING_GLES2"} <= set(flags)):
                raise SystemExit(f"unexpected provider flags for {file}")
            if {"-ffast-math", "-Ofast", "-funsafe-math-optimizations", "-ffinite-math-only",
                    "-fassociative-math", "-fno-signed-zeros", "-freciprocal-math"} & set(flags):
                raise SystemExit(f"unsafe FP flags for {file}")
            if file in jit:
                contract = [f for f in flags if f.startswith("-ffp-contract=")]
                if not contract or contract[-1] != "-ffp-contract=off":
                    raise SystemExit(f"expected PPSSPP to disable FP contraction for {file}")
            needed.remove(file)
    if needed:
        raise SystemExit(f"missing translation units {sorted(needed)}")


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    check_flags(directory)
    check_headers(directory)
    print("AArch64 Cortex-A53, GLES, release -O2, provider headers matched")
