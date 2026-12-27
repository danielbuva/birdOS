#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reject a misleading host, optimization or floating-point configuration."""
import json
from pathlib import Path
import shlex
import sys

needed = {"Arm64IRCompALU.cpp", "Arm64IRRegCache.cpp", "Arm64IRAsm.cpp",
          "VertexDecoderArm64.cpp", "GPUCommonHW.cpp", "StateMappingGLES.cpp"}
for entry in json.loads((Path(sys.argv[1]) / "compile_commands.json").read_text()):
    file = Path(entry["file"]).name
    if file in needed:
        flags = shlex.split(entry["command"])
        level = [f for f in flags if f.startswith("-O")]
        if not level or level[-1] != "-O2" or not {"-mcpu=cortex-a53", "-DNDEBUG", "-DUSING_GLES2"} <= set(flags):
            raise SystemExit(f"unexpected provider flags for {file}")
        if {"-ffast-math", "-Ofast", "-funsafe-math-optimizations"} & set(flags):
            raise SystemExit(f"unsafe FP flags for {file}")
        needed.remove(file)
if needed:
    raise SystemExit(f"missing translation units {sorted(needed)}")
print("AArch64 Cortex-A53, GLES, release -O2")
