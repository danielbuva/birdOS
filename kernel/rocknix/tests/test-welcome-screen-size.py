#!/usr/bin/env python3
"""Original Welcome card layouts, no voice, player, network or settings actions."""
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
BEFORE={'de': '154debf6ae5ee08b5c320f26de5fb69d89553178b4fe48608c75061643e42c10', 'en': 'ecf6641709e990d23bad39599d530c01834e2c2ed511ea6ef4fe95b1a48555b0', 'es': '3417cf2e4aa3ff75df1efbc30f9d66c668750c693334a6e4c4a89a969491af21', 'fr': '4b0143078a39d3891216ee768553536be8ad91650615fa615e35e56e9be191b9', 'it': 'f324b2691b46baf3bbce4cb0feb0cc0694e8283bb9966ba70b8ef7fd91b5d679', 'ja': 'defb429f6c701d04d01b6da80b7e096ac6c5f6931ad2d29a552108411064123f', 'ko': '9145e6a8ea6aa14d9f54d5b03549f6b41ce01e622947ce7478a524409a0fbb12', 'pt': 'a991de8c81413be233080a8c2495450fe127f789df03bbef5e0cb9aceb18f83f', 'ru': '2ba925063d69a848fe1fb9521cc3a864cae3b7b11c070452b15e5612f1795609', 'zh': '9b7ebcaef88add0af070c1d4234e470b811e9cd9b8b1e6ab7dae4b605b5ddc54'}
cc=shutil.which("clang") or shutil.which("gcc")
if sys.platform!="linux" or not cc:
    print("SKIP: Welcome display needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-welcome-size-") as tmp:
    at=Path(tmp); words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n")
    (at/"style").write_text("colour\n")
    default={}
    for w,h in ((720,480),(640,480),(720,720)):
        flags=([f'-DBIRD_CONTRACT_HEADER="{Path(__file__).with_name("square-display-contract.h")}"']
               if h==720 else [] if w==720 else
               [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"'])
        subprocess.run([cc,"-DKIT_TEXT_AUDIT","-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",*flags,
                        "-I",KIT,"-o",at/str(w),Path(__file__).with_name("welcome-screen-size-host.c"),Path(__file__).with_name("screen-text-audit.c"),
                        KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm","-ldl","-lpthread"],check=True)
        for lang,digest in BEFORE.items():
            raw=at/"frames.raw"
            audit=subprocess.run([at/str(w),raw],env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},check=True,timeout=20,capture_output=True,text=True)
            check_text_audit(audit,w,lang,"welcome",24,lambda *_:(0,0,0,0,0))
            data=raw.read_bytes();assert len(data)==24*w*h*4
            if w==720 and h==480:
                assert hashlib.sha256(data).hexdigest()==digest,lang
                default[lang]=data
            elif h==720:
                def part(raw,height,f,y0,y1):
                    return raw[(f*height+y0)*720*4:(f*height+y1)*720*4]
                for f in range(24):
                    assert part(default[lang],480,f,0,432)==part(data,720,f,120,552),(lang,f,"body")
                    assert part(default[lang],480,f,435,465)==part(data,720,f,675,705),(lang,f,"footer")
print("PASS 240 exact default, 240 narrow and 240 square; exact tall body/footer and no new text findings")
