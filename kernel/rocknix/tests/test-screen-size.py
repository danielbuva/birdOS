#!/usr/bin/env python3
"""Screen colors app layout only; no panel registers or settings operations."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from screen_text_results import check_text_audit

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
BEFORE = {'de': 'fb1b7ac1a95ebeefdfae3868c2f508a128b45db5285c92274a0249bae2daf1b4', 'en': 'a9c7b3330132e966e20401369da9d92f9e25cdb5c16d6dc633cddbee2dbf8134', 'es': 'f78e6ad2088c014875c38d43be4f06e74fa1b38b4d6d084610de10e8880de6a7', 'fr': 'bb21f5c8b782b25ac0d5ccd11b417f3acef566f78eb82494c8a2b64f79d645c9', 'it': 'cb4273c46dcf7a36d9445cf818349c4883459c307e922f81c873a29ab66a2109', 'ja': '06cfc70b34ff0d8266e2586fe021449b49ec59edb70a742230200b7854753338', 'ko': 'f40e394593964dcd8cc816cc309f43088bbd136db667d008142f7742dc72841b', 'pt': '6084a31141d034b2da739c18b299337076ce3547cbed3c0d1c388d59f9675e69', 'ru': 'e9b5e61661dff7031606cb5b5cb06a2f3213aee48fefce0949da4fcb10e9fd34', 'zh': 'e64ac8be461248c5d3be8b7f661a37b5e3993d1085784861fea3876706476e2d'}
def ceiling(width,language,state):
    return (0,0,0,0,0)

cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: Screen colors needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-screen-size-") as temp:
    at = Path(temp)
    languages = at / "languages"
    subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", languages], check=True)
    (at / "layout").write_text("normal\n")
    (at / "style").write_text("colour\n")
    default={}
    for w,h in ((720,480),(640,480),(720,720)):
        flags=([f'-DBIRD_CONTRACT_HEADER="{Path(__file__).with_name("square-display-contract.h")}"']
               if h==720 else [] if w==720 else
               [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"'])
        subprocess.run([cc,"-DKIT_TEXT_AUDIT","-I",KIT, "-std=gnu11", "-O1", "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
                        *flags, "-I", KIT, "-o", at / str(w),
                        Path(__file__).with_name("screen-size-host.c"), Path(__file__).with_name("screen-text-audit.c"), KIT / "bird-kit.c", KIT / "qrcodegen.c"], check=True)
        for language, digest in BEFORE.items():
            path = at / "frame.raw"
            audit=subprocess.run([at / str(w), path], env={**os.environ, "KIT_WORDS": str(languages),
                           "KIT_LANGUAGE": language, "KIT_LAYOUT": str(at / "layout"),
                           "KIT_LAYOUT_STYLE": str(at / "style")}, check=True, timeout=20,capture_output=True,text=True)
            check_text_audit(audit,w,language,"screen",19,ceiling)
            raw = path.read_bytes()
            assert len(raw) == 19 * w * h * 4
            if w==720 and h==480:
                assert hashlib.sha256(raw).hexdigest()==digest,language
                default[language]=raw
            elif h==720:
                base=default[language]
                def part(data,height,f,y0,y1):
                    return data[(f*height+y0)*720*4:(f*height+y1)*720*4]
                for f in range(19):
                    assert part(base,480,f,435,465)==part(raw,720,f,675,705),(language,f,"footer")
                for f in range(19):
                    for y in range(80,388):
                        assert part(base,480,f,y,y+1)[50*4:670*4]==part(raw,720,f,y,y+1)[50*4:670*4],(language,f,y)

print("PASS 190 exact default frames, 190 narrow and 190 square; prior rows and footer exact")
