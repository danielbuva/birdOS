#!/usr/bin/env python3
"""Actual performance panel raster only, no DRM operations or real readings."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from drm_host_headers import HEADERS

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
cc=shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: performance panel display needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-performance-display-") as tmp:
    at=Path(tmp)
    for name,text in HEADERS.items():
        (at/name).write_text(text)
    exe=at/"host"
    subprocess.run([cc,"-std=gnu11","-O1","-w","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                    "-I",at,"-I",ROOT/"tools/system","-I",ROOT/"launcher",
                    HERE/"performance-display-audit-host.c","-o",exe],check=True)
    # No DRM library: only the actual text and raster functions survive.
    subprocess.run([exe],check=True,timeout=20)
