#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reject a misleading host, optimization or floating-point configuration."""
import json
from pathlib import Path
import shlex
import sys

jit = {"Arm64IRCompALU.cpp", "Arm64IRRegCache.cpp", "Arm64IRAsm.cpp", "Arm64IRCompVec.cpp",
       "Arm64IRJit.cpp", "Arm64IRCompBranch.cpp", "Arm64IRCompSystem.cpp"}
needed = jit | {"VertexDecoderArm64.cpp", "GPUCommonHW.cpp", "StateMappingGLES.cpp",
                "DrawEngineCommon.cpp", "DepthRaster.cpp", "TextureCacheCommon.cpp",
                "SoftwareTransformCommon.cpp", "DrawEngineGLES.cpp", "SasAudio.cpp"}
for entry in json.loads((Path(sys.argv[1]) / "compile_commands.json").read_text()):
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
print("AArch64 Cortex-A53, GLES, release -O2")
