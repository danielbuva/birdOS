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
BEFORE={'de': '6ec467fa45a6e54222c9fcb0240c725595ec847d6369dc890465ee43ef1cff5a', 'en': '0e916adaf890b938d4baf9bfa928d66dc13c5b8e7e7ea89b3083c6e0b0ee86dc', 'es': '357099e074c9626811ec12e049ff77c1272567152ed2be4e39d3349bc02da953', 'fr': '4d119da6f161750fa9dfcb5ee085b65c3376e0a77ca7f4989ea76e22232beaea', 'it': '60617c6d0fca1a4d472698e08148b0b3dcc58d5ade1889bbddad7e8a9abfc5b4', 'ja': '8c2428bbbbae94bc1dad72222c555b7108344e93e4194ea1670dc8b0c03b1363', 'ko': 'a30c123b825889f83923efd6452b01e6e7d1fddd0f4d0e1fd4bba43e6f62de87', 'pt': 'c091493d1006290cd628897a56462721fb39ebf70945d584fb808b51c9ec9dc0', 'ru': '783721eeddcdf7bdfed69e31f54981499d64c77ef6bf118ff86debff646d70d6', 'zh': '454d5def961888f95cd7f595db8e2e48f725350a0b4b01da05c74789039f81d5'}
cc=shutil.which("clang") or shutil.which("gcc")
if sys.platform!="linux" or not cc:
    print("SKIP: External game menu display needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-ext-menu-") as tmp:
    at=Path(tmp); words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n")
    (at/"style").write_text("colour\n")
    for w in (720,640):
        flags=[] if w==720 else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
        subprocess.run([cc,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",*flags,
                        "-I",KIT,"-I",ROOT/"tools/system","-I",ROOT/"tools/phone","-o",at/str(w),Path(__file__).with_name("external-game-menu-size-host.c"),
                        KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm"],check=True)
        for lang,digest in BEFORE.items():
            raw=at/"frames.raw"
            subprocess.run([at/str(w),raw],env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},check=True,timeout=20)
            data=raw.read_bytes();assert len(data)==6*w*480*4
            if w==720: assert hashlib.sha256(data).hexdigest()==digest,lang
print("PASS 60 exact default and 60 narrow external menu box/note checks")
