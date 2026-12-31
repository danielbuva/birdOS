#!/usr/bin/env python3
"""PiP native hints within the contract-derived bar; no video/plane/actual input."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
BEFORE={'de': '43bf4199759d0d07d690273d64c477e56c55f712bae75de74376a6d646850a08', 'en': '6cf1a63cd3546e064f8879c39adc429adf9a9b85c024a3f23984a2da576802e6', 'es': '8f9c4ae0a71185391b106187614191699852fb036a783c71bedcac0f0f1cce91', 'fr': 'cefe694306355b6c8c516a27dd4ed468b667ecd6cfbaccbe8b98f32977f6cfe3', 'it': '5534d6da87149f530143ad9cc1477b97122b267651d96a8524229a49dfa6bba6', 'ja': '835fe6a0dee11e7fd3b4593a93df2e15e43d0babeecb94889723d0306ad3bad5', 'ko': 'b20100189cd89730cd187b67beb185a150dda3177cf7fbb25b6f91644d2b53a0', 'pt': 'f75db9d751a236f555f5e20923c8a408e1f957db14e16b24cc6b68a45828505d', 'ru': '25d08009f0adc875111fcf3ffde16045d97e39e0a914cf3092cc275e29d028dc', 'zh': 'a48e58699bb0e4c581938a6f2e2760ccd4574467a91cc8d68dbaa38ab280623f'}
cc=shutil.which("clang") or shutil.which("gcc")
if sys.platform!="linux" or not cc:
    print("SKIP: PiP display needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-pip-size-") as tmp:
    at=Path(tmp); words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n")
    (at/"style").write_text("colour\n")
    shapes=((720,480),(640,480),(720,720))
    for w,h in shapes:
        flags=(["-DKIT_COMPACT_HINTS",f'-DBIRD_CONTRACT_HEADER="{Path(__file__).with_name("square-display-contract.h")}"']
               if h==720 else [] if w==720 else
               ["-DKIT_COMPACT_HINTS",f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"'])
        subprocess.run([cc,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",*flags,
                        "-I",KIT,"-o",at/f"{w}-{h}",Path(__file__).with_name("pip-hint-size-host.c"),
                        KIT/"bird-kit.c",KIT/"qrcodegen.c"],check=True)
    for lang,digest in BEFORE.items():
        counts=[]
        for w,h in shapes:
            raw=at/"frames.raw"
            p=subprocess.run([at/f"{w}-{h}",raw],env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},check=True,timeout=20,capture_output=True,text=True)
            data=raw.read_bytes();assert len(data)==w*h*4
            if w==720 and h==480: assert hashlib.sha256(data).hexdigest()==digest,lang
            counts.append(int(p.stdout))
        assert counts[0]==counts[1]==counts[2],(lang,counts)
print("PASS ten exact default PiP frames and ten narrow and ten square complete two-row ink/height checks in unchanged 52px bar")
