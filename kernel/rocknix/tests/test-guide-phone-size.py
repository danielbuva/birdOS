#!/usr/bin/env python3
"""Guide's native phone instructions with original fictional text and URL."""
from array import array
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
BEFORE={'de': '9b914bee0e9db2a7024611f637fa6f3e4c9fdd977fcbfb3207eb7a9464a2a963', 'en': 'e5310a8396aa06ecf7e1ed8d015031664c086abddd5df96effef4df8edcaa741', 'es': '94c5547b8b3acd378e5d40d36942ede497b8bab7a1c3729fb930328bb978b49e', 'fr': '03db87b8ca62e150fa7b99151aec2cad730d147e3195b95a4ac874493e5fcd22', 'it': 'a0cfa40a6a524a3da99b1c9059b7d8daa0f5705e33e8538a9ee9fe9a015f049e', 'ja': '9b326b85e0e7fe80d0cd3558ad6d9640f6eaee0404d43c9d950cf7dcf60a90f8', 'ko': '8c94930f407b625cafd3a853c9b67eb024722ac1aa75fd3fd1e34b785d73673e', 'pt': '5e5abc36e73f6c0737e890e6c5f40d8904d39112540824c31148c4061f6745fd', 'ru': '86b863222604659297d8fca09145dd818ce3561233cc8e3849c03769633f1932', 'zh': '1a13ce3da29bfc17b8efc7ef83736a6876c2b20b0957edc7b4909bc390970c08'}
cc=shutil.which("clang") or shutil.which("gcc")
if sys.platform!="linux" or not cc:
    print("SKIP: Guide phone display needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-guide-phone-") as tmp:
    at=Path(tmp); words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n")
    (at/"style").write_text("colour\n")
    shapes=((720,480),(640,480),(720,720))
    for w,h in shapes:
        flags=([f'-DBIRD_CONTRACT_HEADER="{Path(__file__).with_name("square-display-contract.h")}"']
               if h==720 else [] if w==720 else
               [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"'])
        subprocess.run([cc,"-DKIT_TEXT_AUDIT","-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",*flags,
                        "-I",KIT,"-I",ROOT/"tools/phone","-o",at/f"{w}-{h}",Path(__file__).with_name("guide-phone-size-host.c"),Path(__file__).with_name("screen-text-audit.c"),
                        KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm"],check=True)
    for lang,digest in BEFORE.items():
        frames=[]
        for w,h in shapes:
            raw=at/"frames.raw"
            audit=subprocess.run([at/f"{w}-{h}",raw],env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},check=True,timeout=20,capture_output=True,text=True)
            check_text_audit(audit,w,lang,"guide",4,lambda *_:(0,0,0,0,0))
            data=raw.read_bytes();assert len(data)==4*w*h*4
            if w==720 and h==480: assert hashlib.sha256(data[:2*w*h*4]).hexdigest()==digest,lang
            frames.append(data)
        # The exact 280px QR is unchanged at both screen widths.
        for frame in range(2):
            def qr(data,w):
                return b"".join(data[((frame*480+y)*w+50)*4:((frame*480+y)*w+330)*4] for y in range(84,364))
            assert qr(frames[0],720)==qr(frames[1],640), (lang,frame)
        def part(data,h,f,y0,y1):
            return data[(f*h+y0)*720*4:(f*h+y1)*720*4]
        for f in range(2):
            assert part(frames[0],480,f,80,425)==part(frames[2],720,f,200,545),(lang,f,"phone body")
            assert part(frames[0],480,f,435,465)==part(frames[2],720,f,675,705),(lang,f,"phone footer")
        for f,old_rows,height in ((2,28,16),(3,18,24)):
            assert part(frames[0],480,f,2,2+old_rows*height)==part(frames[2],720,f,2,2+old_rows*height),(lang,f,"reader")
            for row in range(old_rows,(720-28)//height):
                ink=array("I")
                ink.frombytes(part(frames[2],720,f,2+row*height,2+(row+1)*height))
                assert 0xf1f1f1 in ink,(lang,f,row,"extra line ink")
            assert part(frames[0],480,f,456,480)==part(frames[2],720,f,696,720),(lang,f,"status")
print("PASS 20 exact default phone frames; 20 square QR/body/footer and 20 reader height comparisons")
