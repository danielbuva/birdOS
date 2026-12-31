#!/usr/bin/env python3
"""Native ordinary Ask list copy length and successive list raster checks."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
cc = shutil.which("clang") or shutil.which("gcc")
if sys.platform != "linux" or not cc:
    print("SKIP: needs Linux and native C compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-ask-copy-") as tmp:
    at = Path(tmp)
    words = at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n")
    (at/"style").write_text("colour\n")
    env={**os.environ,"KIT_WORDS":str(words),"KIT_LAYOUT":str(at/"layout"),
         "KIT_LAYOUT_STYLE":str(at/"style"),"KIT_LANGUAGE":"en"}
    for device in (None,"rg35xxsp","rgcubexx"):
        flags = [] if device is None else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/{device}/bird-device-contract.h"']
        exe = at/"ask"
        subprocess.run([cc,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections",
                        "-Wl,--gc-sections","-fno-builtin-memmove","-Wl,--wrap=memmove",
                        "-DBIRD_FIRST_PICTURE","-DKIT_FIRST_PICTURE_PIXELS","-DASK_COPY_CHECK",
                        *flags,"-I",KIT,Path(__file__).with_name("ask-first-picture-host.c"),
                        KIT/"bird-kit.c",KIT/"qrcodegen.c","-o",exe],check=True)
        subprocess.run([exe,at/"picture.raw"],env=env,check=True,timeout=20)
print("PASS 3 sizes x 11 ordinary lists: active copy length, row pairs, successive rasters")
