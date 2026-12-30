#!/usr/bin/env python3
"""Calculator display and keys on both panel contracts."""
from array import array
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
# Default snapshots collected before the calculator layout change.
BEFORE = {'de': 'f970b7b759da0d8fe0d1b6e74c8f547c16d194995d3eb70f789302b523ff62d6', 'en': '753bc181af22a81e71ec6ada8176f5a9aba44da2f33dcfd044bc6de864b4c9d9', 'es': '5e8bf096c2613fa367901eb7c2547bca388009044f66536bd96e4dd49583db67', 'fr': '29447357c08a102b229f232eef0754c21d7e72a774e4b7b02a5c9e98ef8246db', 'it': 'f8d2f610f657499a3f042fa00359f0f8a0417933438360d55caae00ad6fd83a2', 'ja': '087ea156892eb8cd148cd60b33bbd5a97a3bc1dbb7e31d481097f20db70761d6', 'ko': '7fb9c40c5da1bcea5ce807de607a8b245d9965d418a474e04246af579a489a52', 'pt': 'd2e6b8863e9b1d26037484ca6df392cb5ec567ec9f6852b42ccd90526487d6dd', 'ru': '0f4352ecc5926435c880981403276bb6fb338e346beeeded9f7a44c759c59f87', 'zh': '1f1d4bea2a8a60da6227bf01346ccd5e355eca5dbf6e87a70697b4a901a2078f'}
def ceiling(width,language,state):
    border=int(width==720 and state==2)
    return (border,border,0,0,0)

cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: Calculator needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-calculator-size-") as temp:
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
                        Path(__file__).with_name("calculator-screen-size-host.c"), Path(__file__).with_name("screen-text-audit.c"), KIT / "bird-kit.c",
                        KIT / "qrcodegen.c", "-lm"], check=True)
        for language, digest in BEFORE.items():
            path = at / "frame.raw"
            audit=subprocess.run([at / str(w), path], env={**os.environ, "KIT_WORDS": str(languages),
                           "KIT_LANGUAGE": language, "KIT_LAYOUT": str(at / "layout"),
                           "KIT_LAYOUT_STYLE": str(at / "style")}, check=True, timeout=20,capture_output=True,text=True)
            check_text_audit(audit,w,language,"calculator",3,ceiling if h==480 else lambda *_:(0,0,0,0,0))
            raw = path.read_bytes()
            assert len(raw) == 6 * w * h * 4
            a = array("I")
            a.frombytes(raw)
            if w==720 and h==480:
                assert hashlib.sha256(raw).hexdigest()==digest,language
                default[language]=a
                continue
            if h==720:
                base=default[language]
                def part(frame,height,index,start,end):
                    return frame[(index*height+start)*720:(index*height+end)*720]
                for f in range(0,6,2):
                    assert part(base,480,f,182,414)==part(a,720,f,302,534),(language,f,"keys")
                    assert part(base,480,f,435,465)==part(a,720,f,675,705),(language,f,"footer")
                    if f<4:
                        assert part(base,480,f,70,170)==part(a,720,f,190,290),(language,f,"display")
                    else:
                        assert part(a,720,f,236,290).count(0xf1f1f1)==part(a,720,f+1,116,170).count(0xf1f1f1)
                        assert part(a,720,f,202,236).count(0xa6a6a6)==part(a,720,f+1,82,116).count(0xa6a6a6)
                continue
            for i, scale in enumerate((4, 2, 1)):
                ink = lambda frame, start, end, color: sum(pixel == color for pixel in a[(frame*480+start)*w:(frame*480+end)*w])
                assert ink(2*i, 116, 170, 0xf1f1f1) == scale*scale*ink(2*i+1, 116, 170, 0xf1f1f1), (language,i,"value")
                above_scale = 1 if i == 2 else 2
                assert ink(2*i, 82, 116, 0xa6a6a6) == above_scale**2*ink(2*i+1, 82,116,0xa6a6a6), (language,i,"above")
                # Exact panel edge and each key's full measured width.
                frame = 2*i*480*w
                for r in range(4):
                    for c in range(5):
                        y = 182+r*58
                        x = 40+c*114
                        color = 0xd9d9d9 if (r,c)==(3,4) else 0x272727
                        assert all(pixel==color for pixel in a[frame+y*w+x:frame+y*w+x+104]),(language,i,r,c)
                        assert a[frame+y*w+x+104] == 0x111111
print("PASS 60 default frames, 60 narrow and 60 square frames; centered keys/display and complete expression ink")
