#!/usr/bin/env python3
"""Actual performance panel raster only, no DRM operations or real readings."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
cc=shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: performance panel display needs Linux and a compiler")
    sys.exit(77)
dev=os.environ.get("BIRD_DRM_DEV_ROOT")
if dev:
    include=Path(dev)/"usr/include"
    flags=["-I",include,"-I",include/"libdrm"] if (include/"xf86drm.h").is_file() and (include/"libdrm/drm_fourcc.h").is_file() else []
else:
    pc=shutil.which("pkg-config")
    result=subprocess.run([pc,"--cflags","libdrm"],capture_output=True,text=True) if pc else None
    flags=result.stdout.split() if result and not result.returncode else []
if not flags:
    print("SKIP: real libdrm development headers unavailable; BIRD_DRM_DEV_ROOT may point to extracted package")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-performance-display-") as tmp:
    at=Path(tmp)
    exe=at/"host"
    subprocess.run([cc,"-std=gnu11","-O1","-w","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                    *flags,"-I",ROOT/"tools/system","-I",ROOT/"launcher",
                    HERE/"performance-display-audit-host.c","-o",exe],check=True)
    # No DRM library: only the actual text and raster functions survive.
    subprocess.run([exe],check=True,timeout=20)
