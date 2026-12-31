#!/usr/bin/env python3
"""Nine original Clock render states in ten languages, no real clock/actions."""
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
CLOCK=ROOT/"apps/clock"
# Owner port 42d2016e + main e02fd018 + the B1 hint reconciliation.
BEFORE={
"en":"9648bebadce27c6cb57c1407fdcebd54736a722e9dced9dccad62ef84b824ad8",
"es":"45b18d1f9717fde9aa92561ff84daed72ce30bbe6fcd7657fd7b887edf532f23",
"pt":"aea924dd54ec7c0c357980b456010b9b0a1d80003f9c64eec03f3b4e40ae85a1",
"fr":"bdaea26cb930d2b1fe439ea69c431790157de9e230fc789089239714abdffb97",
"de":"4e5337cecaa75b430fc7bdc2b9da4c605d092f9da98f6abdf8af5c5f56476a39",
"it":"82274ed9ffa179e519c57497ac5dfb9901c6502aad0b7fbd1ef363fafe24c8c7",
"ru":"9fb459bd8eb94f29bbdaf09507590aeeb339b5f39678769c79b2156b5a9a80a5",
"zh":"2f55a841d65c930f12ab97c4407c4de13fa3202e817ba3f06e631233a86f32d5",
"ja":"743eafec2efcfee7e26800dd09991d5a938925295c64d7cc395a695d18280d22",
"ko":"6bdf30d5829699dc937234e68502cf57397a4c0e794f73c720c1ffd64a1e5174",
}
# Lap frame captured from actual pre-K4 source under the same UTC/C locale.
LAPS_BEFORE={'en': 'c45c58c54315a7d2d19885e61d087c66eac743736bdf5ccdd75cfd9af28f281b', 'es': '7cea20b56717b16c545f2e9e8f2346b9c5a6e9dbb8977dc0e9a34ad62105ba0b', 'pt': '0f3153f7e9fbf7e2bac3aeae7d5121172c81baa9b9e0974279ee5e33f0a75c97', 'fr': 'a2fd3eb8611eead8f0e2244a91188664322933de2f6307d46ae8c4f29b7d38fe', 'de': '7e2b2e50a2cbe438f5fcb7621d47ab7f9555ef69fa351bc1cc28546946056e9b', 'it': '02f00b4667e97a6ff1c2cd4f2aa3ad62a1c9a7ec4e444433547f276903c25089', 'ru': 'ad03b8fe74401d82bd583e6c42455c72c565da5918ec3ad66340ef256edc9d02', 'zh': 'a0328a6c2d5ada25bc6793cf5337907bf3760fcb9d737d6ba66fea1be611d371', 'ja': '32d396234e59f715a384b44534dda42876ab85514aece57902061ff1ec852d0b', 'ko': '51b7438e8a098dccc02f462aeed48e76a04e1f2f1d4311bae5f91dfc8a93432c'}
def ink(a,w,i,y0,y1):
    return sum(p!=0x111111 for p in a[(i*480+y0)*w:(i*480+y1)*w])

def ceiling(width,language,state):
    return (0,0,0,0,0)

cc=shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: Clock needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-clock-size-") as temp:
    at=Path(temp); languages=at/"languages";run=at/"run";run.mkdir()
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",languages],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    shapes=((720,480),(640,480),(720,720))
    for w,h in shapes:
        flags=([f'-DBIRD_CONTRACT_HEADER="{Path(__file__).with_name("square-display-contract.h")}"']
               if h==720 else [] if w==720 else
               [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"'])
        subprocess.run([cc,"-DKIT_TEXT_AUDIT","-I",KIT,"-std=gnu11","-O1","-Wall","-Wextra",*flags,"-I",CLOCK,"-o",at/f"{w}-{h}",
                        Path(__file__).with_name("clock-screen-size-host.c"),CLOCK/"clock-data.c",
                        Path(__file__).with_name("screen-text-audit.c"),KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm",
                        *["-Wl,--wrap="+n for n in ("clock_gettime","clock_next","clock_saved_as","clock_timer_left","clock_boot_ms","clock_wakes")]],
                       check=True)
    for lang,digest in BEFORE.items():
        frames=[]
        for w,h in shapes:
            path=at/"frame.raw"
            audit=subprocess.run([at/f"{w}-{h}",path],env={**os.environ,"TZ":"UTC","KIT_RUN":str(run),
                           "KIT_WORDS":str(languages),"KIT_LANGUAGE":lang,"KIT_LAYOUT":str(at/"layout"),
                           "KIT_LAYOUT_STYLE":str(at/"style")},check=True,timeout=20,capture_output=True,text=True)
            check_text_audit(audit,w,lang,"clock",34,ceiling)
            raw=path.read_bytes();assert len(raw)==w*h*4*10,(lang,w)
            if w==720 and h==480:
                split=9*w*h*4
                assert hashlib.sha256(raw[:split]).hexdigest()==digest,lang
                assert hashlib.sha256(raw[split:]).hexdigest()==LAPS_BEFORE[lang],lang
            a=array("I");a.frombytes(raw);frames.append(a)
        a,b,c=frames
        # The ordinary clock (12/24h), timer and short stopwatch preserve all
        # large digit ink. The long stopwatch uses a uniform 10px instead of 12px scale.
        for i in (0,1,4,5,6):
            assert ink(a,720,i,155,285)==ink(b,640,i,155,285),(lang,i)
        assert ink(a,720,7,155,285)*100==ink(b,640,7,155,285)*144,lang
        # Every weekday tile and calendar date is drawn, including the right edge.
        assert ink(a,720,3,296,348)==ink(b,640,3,296,348),lang
        assert ink(a,720,8,116,408)==ink(b,640,8,116,408),lang
        def part(frame,height,index,start,end):
            return frame[(index*height+start)*720:(index*height+end)*720]
        for f,y0,y1 in ((0,150,382),(1,150,382),(3,100,365),(4,150,285),
                         (5,150,385),(6,150,285),(7,150,285),(8,68,414),(9,150,426)):
            assert part(a,480,f,y0,y1)==part(c,720,f,y0+120,y1+120),(lang,f,"square body")
        for f in range(10):
            assert part(a,480,f,435,465)==part(c,720,f,675,705),(lang,f,"square footer")
    assert not list(run.iterdir()),"display fixture must not save anything"
print("PASS 100 exact default frames; 100 narrow and 100 square frames, 90 centered square body and 100 footer comparisons")
