#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Mesa's own stand-in for the graphics chip, a library that draws nothing, from a Mesa that is already built.

    mesa-stand-in.py MESA BUILD OUT.so [LINKER FLAG ...]

n64-ready.sh needs it to let the driver compile programs where there is no such chip. Mesa builds it with
-Dtools=drm-shim, but that would put another file into the system, and the driver has to stay the one that the
counts fit. So this compiles its three files alone, as the build compiles its own.
"""
import json
from pathlib import Path
import shlex
import subprocess
import sys

mesa, build, out = (Path(p).resolve() for p in sys.argv[1:4])
like = next(e for e in json.loads((build / "compile_commands.json").read_text()) if e["file"].endswith("src/loader/loader.c"))
words = shlex.split(like["command"])
flags = [w for w in words[1:] if w.startswith(("-D", "-I", "-std="))]
sources = [mesa / "src" / f for f in ("drm-shim/device.c", "drm-shim/drm_shim.c", "panfrost/drm-shim/panfrost_noop.c")]
parts = [build / "src" / f for f in ("util/libmesa_util.a", "util/blake3/libblake3.a", "c11/impl/libmesa_util_c11.a")]
subprocess.run([words[0], "-shared", "-fPIC", "-O2", "-w", "-fvisibility=hidden", *flags, *sources, "-Wl,--start-group", *parts, "-Wl,--end-group",
                "-Wl,--no-undefined", *sys.argv[4:], "-ldrm", "-lz", "-lzstd", "-lm", "-o", out], cwd=build, check=True)
