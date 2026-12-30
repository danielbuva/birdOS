#!/usr/bin/env python3
"""Actual system list, including the full ARDUBOY name alongside compound values."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
BEFORE={'de': '90b8c0b15d2821c7afb3056b2de7524be50238bd1057aa93fb3184fb5260b354', 'en': '9bdeac05409e0f44ddd7c816305dfa891b7bf239f369cce3aafec48be5641b34', 'es': 'b47422dfc233cdbd808442791738c5439fdca7b65f4b9a69f1710f1787afe095', 'fr': '9039a3b8b6a65f603da38c5744414989e67069368acc2c697ebd99749e707070', 'it': '45137ec33f67b9510bb2894b9717dd30b3a04805ca4f4af5cf21ec47fb63f49b', 'ja': '251f92c73ec8c98ead3b069608aa530dedc6443c3c2dcdb4255352538e7591cd', 'ko': '9b32cb9f066a465d7c0eca23ca3248688e68cdadd4fa0d091bb295ae271141db', 'pt': 'fd8b752abed1302b2a90f172096942651da216246e74ebaa2bf6fec010db3aa4', 'ru': '52dba7f9b9b0793e05cb44a15dc010dab54875d52333b4bbb1d67f21ef388812', 'zh': '335d1d99ae6668916ba0e64bfa2438b700ef9faed8f4ff2aa80fa461f8182437'}
cc=shutil.which("clang") or shutil.which("gcc")
if sys.platform!="linux" or not cc:
    print("SKIP: Picture compound display needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-picture-compound-") as tmp:
    at=Path(tmp); words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n")
    (at/"style").write_text("colour\n")
    for w in (720,640):
        flags=[] if w==720 else ["-DKIT_PICTURE_LIST",f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
        subprocess.run([cc,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",*flags,
                        "-I",KIT,"-o",at/str(w),Path(__file__).with_name("picture-compound-size-host.c"),
                        KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm"],check=True)
        for lang,digest in BEFORE.items():
            raw=at/"frames.raw"
            subprocess.run([at/str(w),raw],env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},check=True,timeout=20)
            data=raw.read_bytes();assert len(data)==3*w*480*4
            if w==720: assert hashlib.sha256(data).hexdigest()==digest,lang
            if w==640:
                one=w*480*4
                assert data[one:2*one]==data[2*one:],lang
print("PASS 30 exact default, 30 narrow, 60 full label/value row masks and ten incremental redraw comparisons")
