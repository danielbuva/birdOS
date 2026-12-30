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
"es":"43ec67128ea1d8ce2c81470ae6874d531af84afdfe909f19520bd21992eb5ed0",
"pt":"c9aca46db931eaa2173dc94452dac036b0a6a358651336f6850848d72cf46e8d",
"fr":"ccc293732b3e94fa7df45fb77be46fdffdd2b966d60226673a1b1f48d6b6d4ac",
"de":"848a5ee8a0c7796361b3cc045bdeb2d4290230d3073d0a86afe241642f3f030e",
"it":"d4e831aa58a649bdbf25cff852fe6865e8ed9b2b8d58346d69db46560121d461",
"ru":"9fb459bd8eb94f29bbdaf09507590aeeb339b5f39678769c79b2156b5a9a80a5",
"zh":"2f55a841d65c930f12ab97c4407c4de13fa3202e817ba3f06e631233a86f32d5",
"ja":"9e2ea1c60f359ad16bd828d7c5f7e1b1562625882b5c3d65de25bb5ecacda377",
"ko":"09c839632245e2419528fbf438ea2965363e669676c0f3197a4407c9eb14f8e7",
}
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
    for w in (720,640):
        flags=[] if w==720 else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
        subprocess.run([cc,"-DKIT_TEXT_AUDIT","-I",KIT,"-std=gnu11","-O1","-Wall","-Wextra",*flags,"-I",CLOCK,"-o",at/str(w),
                        Path(__file__).with_name("clock-screen-size-host.c"),CLOCK/"clock-data.c",CLOCK/"ring.c",
                        Path(__file__).with_name("screen-text-audit.c"),KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm",
                        *["-Wl,--wrap="+n for n in ("clock_gettime","clock_next","clock_saved_as","clock_timer_left","clock_boot_ms","clock_wakes")]],
                       check=True)
    for lang,digest in BEFORE.items():
        frames=[]
        for w in (720,640):
            path=at/"frame.raw"
            audit=subprocess.run([at/str(w),path],env={**os.environ,"TZ":"UTC","KIT_RUN":str(run),
                           "KIT_WORDS":str(languages),"KIT_LANGUAGE":lang,"KIT_LAYOUT":str(at/"layout"),
                           "KIT_LAYOUT_STYLE":str(at/"style")},check=True,timeout=20,capture_output=True,text=True)
            check_text_audit(audit,w,lang,"clock",33,ceiling)
            raw=path.read_bytes();assert len(raw)==w*480*4*9,(lang,w)
            if w==720:assert hashlib.sha256(raw).hexdigest()==digest,lang
            a=array("I");a.frombytes(raw);frames.append(a)
        a,b=frames
        # The ordinary clock (12/24h), timer and short stopwatch preserve all
        # large digit ink. The long stopwatch uses a uniform 10px instead of 12px scale.
        for i in (0,1,4,5,6):
            assert ink(a,720,i,155,285)==ink(b,640,i,155,285),(lang,i)
        assert ink(a,720,7,155,285)*100==ink(b,640,7,155,285)*144,lang
        # Every weekday tile and calendar date is drawn, including the right edge.
        assert ink(a,720,3,296,348)==ink(b,640,3,296,348),lang
        assert ink(a,720,8,116,408)==ink(b,640,8,116,408),lang
    assert not list(run.iterdir()),"display fixture must not save anything"
print("PASS 90 exact default frames; 90 narrow frames, 80 clock/timer/watch/weekday/calendar ink comparisons")
