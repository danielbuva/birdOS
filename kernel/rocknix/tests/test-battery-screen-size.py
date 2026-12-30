#!/usr/bin/env python3
"""Battery display with generated positive marks, no real power or journal."""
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
BEFORE = {'de': 'f90745fa1abbf978a3574a5c20bcc3b178ebb87293be7dc1c5ca2d66599edc20', 'en': '29de54ddf5ae64428ebdc69a050ad608b3ae0d16ac5c5ff8f737e96c475d52dc', 'es': '9016fa1ca0692417711beddf034495ab92f1251db8fec477ed5bd0d03e9f0cc8', 'fr': '40ffafa9c3e01d81f92c73d381e4d7d91966ba3253410d9c9253612f0639a77b', 'it': '167ff5c650b241d5508ad117f0e630d348faea003545b1e86142b904a06e3af5', 'ja': '18b0276f559829cae0766fbe5dc502bcf570ca9384673af82cb60d63be28d904', 'ko': 'a51987089b8b278dfcc377011675b81ce9ffaca6696f72dfda5271e15a4a0a7c', 'pt': 'fa187e8b5831e25476d799b23dfc60f7ecbbf5a8dd436b2467b986a690fe8942', 'ru': '4f1f3fdcc10ac3e223df61a09ec9365c1a4df2359a4f11aab0aa780754912a0d', 'zh': 'f98d2ed572331f74d230b7eed262aacb324ff6fe28e56a4ffe018b58fe6d22ac'}
def ceiling(width,language,state):
    return (0,0,0,0,1 if state==5 else 0)

cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: Battery needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-battery-size-") as temp:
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
                        Path(__file__).with_name("battery-screen-size-host.c"), Path(__file__).with_name("screen-text-audit.c"), KIT / "bird-kit.c", KIT / "qrcodegen.c"], check=True)
        for language, digest in BEFORE.items():
            path = at / "frame.raw"
            audit=subprocess.run([at / str(w), path], env={**os.environ, "KIT_WORDS": str(languages),
                           "KIT_LANGUAGE": language, "KIT_LAYOUT": str(at / "layout"),
                           "KIT_LAYOUT_STYLE": str(at / "style")}, check=True, timeout=20,capture_output=True,text=True)
            check_text_audit(audit,w,language,"battery",6,ceiling)
            raw = path.read_bytes()
            assert len(raw) == 5 * w * h * 4
            if w==720 and h==480:
                assert hashlib.sha256(raw).hexdigest()==digest,language
                default[language]=raw
            elif h==720:
                base=default[language]
                def part(data,height,f,y0,y1):
                    return data[(f*height+y0)*720*4:(f*height+y1)*720*4]
                for f in range(5):
                    assert part(base,480,f,435,465)==part(raw,720,f,675,705),(language,f,"footer")
                for f in (0,1,2):
                    assert part(base,480,f,68,426)==part(raw,720,f,188,546),(language,f,"body")

print("PASS 50 exact default frames, 50 narrow and 50 square; 30 exact square body/graph comparisons")
