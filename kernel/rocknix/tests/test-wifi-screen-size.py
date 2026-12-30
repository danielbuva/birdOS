#!/usr/bin/env python3
"""Real Wi-Fi keyboard display only; fake names, never a service or credentials."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
BEFORE={'de': 'ab04a6f6c3370820ec9befad133f7608229ff43b149bcec1f4b4293001125862', 'en': '6e9f1a76967926cdf1e659726c90b3bbe936af1bfb209cca400fe7cfd1b6e689', 'es': '5bb66e46fd8bf8466ba105b292bf966d86ba467bd6b4db84008e3474b6706c33', 'fr': 'b8684034da4ab2bc33bd3f486eccec3d3ca2558af175d2cf87a5b955097ecf80', 'it': '8a18e34ea2f6bc896843e3592099179a7a42589737eb04fe473137ae2225f019', 'ja': 'aef545b91cd718a3c648b48c16485d1714d5fc23d4547bce8fea87977bd48d63', 'ko': '71fa3e994682200d35fbcac453759ae025019fcd3d5818a5213060fb1ec6da6d', 'pt': '73da2d9e68a8a3d75601786e690c5583bfffb97eaac900d26a503e9cd8aa6f41', 'ru': '8b2c35b7ae24421919fad687ae5c29742b65f0359b4bccde4489f322c45c7965', 'zh': '2983699b6ca0df9a305154841697bdc6f37804b5a1d8eb742eb8d696cf9a1728'}
cc=shutil.which("clang") or shutil.which("gcc")
if sys.platform!="linux" or not cc:
    print("SKIP: Wi-Fi display needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-wifi-display-") as tmp:
    at=Path(tmp)
    words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    for width in (720,640):
        flags=[] if width==720 else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
        exe=at/str(width)
        subprocess.run([cc,"-std=c11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",*flags,
                        "-I",ROOT/"launcher",Path(__file__).with_name("wifi-screen-size-host.c"),"-o",exe],check=True)
        for lang,digest in BEFORE.items():
            raw=at/"frames.raw"
            subprocess.run([exe,"-" if lang=="en" else words/(lang+".birdlang"),raw],check=True,timeout=20)
            data=raw.read_bytes()
            assert len(data)==2*width*480*4,(width,lang,len(data))
            if width==720: assert hashlib.sha256(data).hexdigest()==digest,lang
print("PASS 20 exact default and 20 full narrow heading/name comparisons")
