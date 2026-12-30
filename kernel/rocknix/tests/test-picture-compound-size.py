#!/usr/bin/env python3
"""Actual system list, including the full ARDUBOY name alongside compound values."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from screen_text_results import check_text_audit

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
BEFORE={'de': '90b8c0b15d2821c7afb3056b2de7524be50238bd1057aa93fb3184fb5260b354', 'en': '9bdeac05409e0f44ddd7c816305dfa891b7bf239f369cce3aafec48be5641b34', 'es': 'b47422dfc233cdbd808442791738c5439fdca7b65f4b9a69f1710f1787afe095', 'fr': '9039a3b8b6a65f603da38c5744414989e67069368acc2c697ebd99749e707070', 'it': '45137ec33f67b9510bb2894b9717dd30b3a04805ca4f4af5cf21ec47fb63f49b', 'ja': '251f92c73ec8c98ead3b069608aa530dedc6443c3c2dcdb4255352538e7591cd', 'ko': '9b32cb9f066a465d7c0eca23ca3248688e68cdadd4fa0d091bb295ae271141db', 'pt': 'fd8b752abed1302b2a90f172096942651da216246e74ebaa2bf6fec010db3aa4', 'ru': '52dba7f9b9b0793e05cb44a15dc010dab54875d52333b4bbb1d67f21ef388812', 'zh': '335d1d99ae6668916ba0e64bfa2438b700ef9faed8f4ff2aa80fa461f8182437'}
# All 23 option/game frames captured with the original 720 renderer.
EXTRA_BEFORE={'en': 'c31c2b5eab21cbeed60124012a55f49ed17731bb8584ff6fb7ac1c2e946d1af6', 'es': '08600dfe2db81f6638c216a16de1f97196b07b89da18bd1ea9a963d4766df086', 'pt': '8ccf3a2e2e1f285fe14b0811c7c17154405d87d118698324a50b3bae0c9ca526', 'fr': 'e9c3eea73b9f82362dada5cddfc068925f070e212aa70351e2effb23dc65fdc1', 'de': '4ea67c119db3e39653824fc42f472d4a8b8f45febfe9b37f2338457c8186a0e2', 'it': '4e927c3a3b636cf2cd7b10a0499d54cc3e38083114f094dbbc27ae8f6150ea59', 'ru': '6ab123c20a5ae88b7dcc2f7c3c8d97c85c021a281fb5ff52f74839e45f981d44', 'zh': '72887d51aa4387cbaca8657bd5d460cc4068524ea4b03c0cebefbfec452cbb1e', 'ja': '2dd5eb50723cd3ffe271278c3c507416e12b49761bf908880c1f189daf8c2f08', 'ko': 'a8013a684b2e336419b2f51fed69bba5d6cf1ce04e5aaeea67aef69796f89ba7'}
def ceiling(width,language,state):
    if width==720 and state in (0,1,2):
        return (1,1,0,0,2)
    return (0,0,0,0,1 if state in (20,23,24,25) else 0)

cc=shutil.which("clang") or shutil.which("gcc")
if sys.platform!="linux" or not cc:
    print("SKIP: Picture compound display needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-picture-compound-") as tmp:
    at=Path(tmp); words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n")
    (at/"style").write_text("colour\n")
    default={}
    for w,h in ((720,480),(640,480),(720,720)):
        flags=["-DKIT_PICTURE_LIST"]
        if h==720: flags.append(f'-DBIRD_CONTRACT_HEADER="{Path(__file__).with_name("square-display-contract.h")}"')
        elif w==640: flags.append(f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"')
        subprocess.run([cc,"-DKIT_TEXT_AUDIT","-I",KIT,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",*flags,
                        "-I",KIT,"-o",at/str(w),Path(__file__).with_name("picture-compound-size-host.c"),
                        Path(__file__).with_name("screen-text-audit.c"),KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm"],check=True)
        for lang,digest in BEFORE.items():
            raw=at/"frames.raw"
            audit=subprocess.run([at/str(w),raw],env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},check=True,timeout=20,capture_output=True,text=True)
            check_text_audit(audit,w,lang,"picture",26,ceiling if h==480 else lambda w,l,state: (0,0,0,0,int(state in (20,23,24,25))))
            data=raw.read_bytes();one=w*h*4;assert len(data)==26*one
            if w==720 and h==480:
                assert hashlib.sha256(data[:3*one]).hexdigest()==digest,lang
                assert hashlib.sha256(data[3*one:]).hexdigest()==EXTRA_BEFORE[lang],lang
                default[lang]=data
            if w==640 or h==720:
                assert data[one:2*one]==data[2*one:3*one],lang
            if h==720:
                for f in range(26):
                    assert default[lang][(f*480+435)*720*4:(f*480+465)*720*4]==data[(f*h+675)*720*4:(f*h+705)*720*4],(lang,f,"footer")
print("PASS 260 exact default, 260 narrow and 260 square, full compound row masks and 20 incremental redraw comparisons")
