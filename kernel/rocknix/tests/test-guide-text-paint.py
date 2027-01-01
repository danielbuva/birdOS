#!/usr/bin/env python3
"""Exact Guide text repaint, both font sizes, full/short/empty, lazy/exposed."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).parent
KIT=ROOT/"apps/kit"
cc=shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: Guide text paint requires Linux and native compiler")
    sys.exit(77)
BEFORE={
    (720,480): "90f8c10bc0ebe72f071a4c1744e4f44cb0d1ce15139ddb24e69b5b906055a226",
    (640,480): "8495e23de55769730050cb05ab305f1d6cadd46a493e2b4b57734f092646b40e",
    (720,720): "dfe18d8e3cdce17e7cb2e3debe7c202928b4aa69effb1fa9e84d9b2309914411",
}
with tempfile.TemporaryDirectory(prefix="bird-guide-paint-") as tmp:
    at=Path(tmp); words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    for w,h,device in ((720,480,None),(640,480,"rg35xxsp"),(720,720,"rgcubexx")):
        flags=[] if not device else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/{device}/bird-device-contract.h"']
        binary=at/"paint"
        subprocess.run([cc,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                        *flags,"-I",KIT,"-I",ROOT/"tools/phone",HERE/"guide-text-paint-host.c",
                        HERE/"guide-redraw-kit.c",KIT/"qrcodegen.c","-o",binary],check=True)
        hashes=[]
        for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
            raw=subprocess.check_output([binary],env={**os.environ,"KIT_WORDS":str(words),
                "KIT_LANGUAGE":lang,"KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},timeout=30)
            assert len(raw)==w*h*4*12
            hashes.append(hashlib.sha256(raw).digest())
        digest=hashlib.sha256(b"".join(hashes)).hexdigest()
        assert digest==BEFORE[w,h], (w,h,digest)
        print(f"{w}x{h}: 120 exact text frames and full damage",flush=True)
