#!/usr/bin/env python3
"""Normal TV group selection through the actual parser and read-only screen loop."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
HERE=Path(__file__).parent
CC=shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform!="linux":
    print("SKIP: TV group selection fixture needs Linux and a compiler")
    sys.exit(77)
FLAGS=["-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections","-I",KIT,"-I",ROOT/"tools/phone","-I",ROOT/"apps/radio","-I",ROOT/"launcher"]
SOURCE=[HERE/"tv-group-select-host.c",KIT/"bird-kit.c",KIT/"qrcodegen.c",ROOT/"apps/tv/list.c",ROOT/"apps/tv/guide.c",ROOT/"apps/radio/radio-player.c",ROOT/"apps/radio/radio-data.c"]
with tempfile.TemporaryDirectory(prefix="bird-tv-group-select-") as tmp:
    at=Path(tmp);words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    (at/"empty").mkdir()
    env={**os.environ,"KIT_WORDS":str(words),"KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")}
    for w,h in ((720,480),(640,480),(720,720)):
        flags=[f'-DBIRD_CONTRACT_HEADER="{HERE/"square-display-contract.h"}"'] if h==720 else [] if w==720 else [f'-DBIRD_CONTRACT_HEADER="{ROOT/"devices/rg35xxsp/bird-device-contract.h"}"']
        exe=at/f"{w}-{h}"
        subprocess.run([CC,*FLAGS,*flags,*SOURCE,"-o",exe],check=True)
        for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
            subprocess.run([exe,at/"raster",at/"empty"],env={**env,"KIT_LANGUAGE":lang},check=True,timeout=20)
    assert not list((at/"empty").iterdir())
print("TV group selection: 360 exact order checks and 510 exact channel-screen frames")
