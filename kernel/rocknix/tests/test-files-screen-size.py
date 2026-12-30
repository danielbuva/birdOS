#!/usr/bin/env python3
"""Files' ordinary display on the two screen contracts, without file jobs."""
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
KIT = ROOT/"apps/kit"
# Original 720 frames at the owner port 42d2016e plus main e02fd018.
BEFORE = {
    "en":"c1d29945e36f3330507f79ffa42c7138a676f16e3f905ba7766e5df42ee8b054",
    "es":"68519162b53b74409e28ec4c82b68b300cf8f8ae78c4a7ad1952228f24281eef",
    "pt":"ca6d553e939519bb177290058b55a48095801548d766c2c4d7a7f31d47b23410",
    "fr":"d577a037981efd4afdc2ea9e98332a52ce4775b983983c6aeac28d219cbb44cb",
    "de":"52065d9b56199860c44a815c36f963746706f2358b5f811367e3e7f292f43243",
    "it":"ffbd8e4800e4b74e324fa07e044d84087294642ed2bd00480a6d912e9739045d",
    "ru":"1ee331302194ce28c8c7ef0f504eb615e4506bafc642acdafe38914e0cfe76cc",
    "zh":"1c613a1cc99f16f10625ce72333ce6a229d590bfa1a7f5f7030ccbcc13a69430",
    "ja":"135e5cf078c16c9b50c6457fc79963ce77737eb60877e267225427f3b8ac88ba",
    "ko":"f33b1689bd7a64b90d768a091622cc1f2069b9f6402b2c17ec865a09e2c41919",
}


def crop(a,w,i,x,y,ww,hh):
    return b"".join(a[(i*480+y+k)*w+x:(i*480+y+k)*w+x+ww].tobytes() for k in range(hh))


def ceiling(width,lang,state):
    # Original 200-byte file name, path and status are intentionally shortened.
    return (0,0,0,0,3 if state==3 else 0)

cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: Files needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-files-size-") as temp:
    at=Path(temp)
    languages=at/"languages"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",languages],check=True)
    (at/"layout").write_text("normal\n")
    (at/"style").write_text("colour\n")
    for w in (720,640):
        flags=[] if w==720 else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
        subprocess.run([cc,"-DKIT_TEXT_AUDIT","-I",KIT,"-std=gnu17","-O1","-Wall","-Wextra","-Werror","-Wno-unused-function",
                        "-I",KIT,"-I",ROOT/"tools/phone",*flags,"-o",at/str(w),
                        Path(__file__).with_name("files-screen-size-host.c"),
                        Path(__file__).with_name("screen-text-audit.c"),KIT/"bird-kit.c",KIT/"qrcodegen.c"],check=True)
    for lang,digest in BEFORE.items():
        frames=[]
        for w in (720,640):
            path=at/"frame.raw"
            audit=subprocess.run([at/str(w),path],env={**os.environ,"TZ":"UTC","KIT_WORDS":str(languages),
                           "KIT_LANGUAGE":lang,"KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},
                           check=True,timeout=20,capture_output=True,text=True)
            check_text_audit(audit,w,lang,"files",4,ceiling)
            raw=path.read_bytes()
            assert len(raw)==w*480*4*3,(lang,w)
            if w==720:
                assert hashlib.sha256(raw).hexdigest()==digest,lang
            a=array("I");a.frombytes(raw);frames.append(a)
        a,b=frames
        # The whole free-space readout, including its trailing ink, moves left
        # by exactly the change in width. Before the fix, it was clipped off.
        for i in range(3):
            assert crop(a,720,i,560,26,100,34)==crop(b,640,i,480,26,100,34),(lang,i)
print("PASS 30 exact default frames and 30 whole narrow free-space readouts")
