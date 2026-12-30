#!/usr/bin/env python3
"""DS and port common menu display with original in-memory rows."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
BEFORE={'de': '61da8bc41b13564e63c4c5288af6a01225f2232733319b7b18c0576d5528c180', 'en': '0e916adaf890b938d4baf9bfa928d66dc13c5b8e7e7ea89b3083c6e0b0ee86dc', 'es': 'eef51673f8ce5e9c57ead3d7923d95324015324135709859956c34453b596720', 'fr': 'c65a176e220bde36c5e45b622057796728c6735ae9d93fb84db7c1577354f8e5', 'it': '32be8b7ae0da08dc4c4b63830a95bf29d4e2282a5fedf78078869ba9a434a73e', 'ja': '2cc8d071830e66f8db2c3c97959ebf82682b6da2f0e8ea37dba0611a9a8abb75', 'ko': '31e382997d0d718ce455d3a2bf0577d1d02062ba3a33726582e14e59c29d019a', 'pt': 'dd01a28ed9a6f063f2ac2ec726d64501b5bf4e147edb652566e6b3b0b8fb687b', 'ru': 'e3a07e0276cf5bd07645084458e0745cbcb09a8cefb1c9ea42faccfd1752ef01', 'zh': 'ff9e72111f959debe96ae5c8ec5e93d3075e2761f5f8b281e7f9680e4980ff76'}
cc=shutil.which("clang") or shutil.which("gcc")
if sys.platform!="linux" or not cc:
    print("SKIP: External game menu display needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-ext-menu-") as tmp:
    at=Path(tmp); words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n")
    (at/"style").write_text("colour\n")
    default={}
    for w,h in ((720,480),(640,480),(720,720)):
        flags=([f'-DBIRD_CONTRACT_HEADER="{Path(__file__).with_name("square-display-contract.h")}"']
               if h==720 else [] if w==720 else
               [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"'])
        subprocess.run([cc,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",*flags,
                        "-I",KIT,"-I",ROOT/"tools/system","-I",ROOT/"tools/phone","-o",at/str(w),Path(__file__).with_name("external-game-menu-size-host.c"),
                        KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm"],check=True)
        for lang,digest in BEFORE.items():
            raw=at/"frames.raw"
            subprocess.run([at/str(w),raw],env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},check=True,timeout=20)
            data=raw.read_bytes();assert len(data)==6*w*h*4
            if w==720 and h==480:
                assert hashlib.sha256(data).hexdigest()==digest,lang
                default[lang]=data
            elif h==720:
                for f in range(6):
                    assert default[lang][f*720*480*4:(f+1)*720*480*4]==data[(f*720+120)*720*4:(f*720+600)*720*4],(lang,f)
print("PASS 60 exact default and 60 narrow external menu box/note checks and 60 square full-frame translations")
