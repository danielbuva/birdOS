#!/usr/bin/env python3
"""V2: original Photos viewport with opaque info footer, no file or device."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from app_redraw_budget import check_guest

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
KIT=ROOT/"apps/kit"
cc=shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: Photos info viewer needs Linux and compiler")
    sys.exit(77)
flags=["-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections","-I",KIT,"-I",ROOT/"tools/phone"]
source=[HERE/"photos-info-redraw-host.c",KIT/"bird-kit.c",KIT/"qrcodegen.c"]
with tempfile.TemporaryDirectory(prefix="bird-photos-info-redraw-") as tmp:
    at=Path(tmp);words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    env={**os.environ,"KIT_WORDS":str(words),"KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style"),"KIT_LANGUAGE":"en"}
    for w,h in ((720,480),(640,480),(720,720)):
        extra=([f'-DBIRD_CONTRACT_HEADER="{HERE/"square-display-contract.h"}"'] if h==720 else [] if w==720 else
               [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"'])
        exe=at/f"{w}-{h}"
        subprocess.run([cc,*flags,*extra,*source,"-o",exe],check=True)
        for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
            print(lang,flush=True)
            subprocess.run([exe],env={**env,"KIT_LANGUAGE":lang},check=True,timeout=20)
    check_guest(at,flags,source,env,tuple((name,None) for name in ("info-fit","info-pan","info-letterbox","info-waiting")),HERE/"photos-info-redraw-budgets.tsv")
