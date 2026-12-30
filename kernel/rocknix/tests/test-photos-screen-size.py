#!/usr/bin/env python3
"""Original generated grid and viewer frames on both screen contracts."""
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
# Original default frames from owner port 42d2016e + main e02fd018.
BEFORE={
"en":"872f1e3e70411c2d9b5077709010d3861b471b014aa12378e25708bd6e3f2041",
"es":"098e56937e494cfd9eaf14a13f7c3fe5ee4d217e7435126bfd610b511e6425d0",
"pt":"4a9e599d0c25c22ab11c98086f0981378dfdad46c37565f75caa4c6e088c2fa3",
"fr":"52ac63b46626bac44699493289469665ae0e9af6230c1b4734a622e1f5915336",
"de":"b0c50326339524439bce042c32f569a80c5dea26fee85b89939bee38c65c6f53",
"it":"2cfd4fb6d29254fb97aeb7addbceb82d3f5e1e9afc35a73979c6882cf4afdb07",
"ru":"1b724c83d5c21508becfdc8e49c405313576afe913c7d1ee8f8f8825ea439512",
"zh":"6ec48d2750adefb844cd7dfc33e020bb4bf2b1a95a5e6e6f000f67f2d4362bfb",
"ja":"a1a7022d43f54e43ed9198540f755efef907329d9cf57d611a7303f71ce0f95c",
"ko":"c87550b27e637e2bb4dd6a1a8b678490c7fbcc2c581031f693232c089b654f9c",
}
def ceiling(width,lang,state):
    # Preserve 720's historical bottom clip; 640 must fit the complete hint.
    off=5 if width==720 and lang in ("zh","ja","ko") and state in (1,2,5) else 0
    return (off,off,0,0,1 if state in (4,5) else 0)

cc=shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: Photos needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-photos-size-") as temp:
    at=Path(temp); languages=at/"languages"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",languages],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    for w in (720,640):
        flags=[] if w==720 else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
        # Only the display routes are linked; no decoder, worker or real media needed.
        subprocess.run([cc,"-DKIT_TEXT_AUDIT","-I",KIT,"-std=gnu11","-O1","-Wall","-Wextra","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                        *flags,"-o",at/str(w),Path(__file__).with_name("photos-screen-size-host.c"),
                        Path(__file__).with_name("screen-text-audit.c"),KIT/"bird-kit.c",KIT/"qrcodegen.c"],check=True)
    for lang,digest in BEFORE.items():
        frames=[]
        for w in (720,640):
            path=at/"frame.raw"
            audit=subprocess.run([at/str(w),path],env={**os.environ,"KIT_WORDS":str(languages),"KIT_LANGUAGE":lang,
                           "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},check=True,timeout=20,capture_output=True,text=True)
            check_text_audit(audit,w,lang,"photos",6,ceiling)
            raw=path.read_bytes();assert len(raw)==w*480*4*4,(lang,w)
            if w==720: assert hashlib.sha256(raw).hexdigest()==digest,lang
            a=array("I");a.frombytes(raw);frames.append(a)
        a,b=frames
        # Every one of twelve original swatches is complete; the selected
        # last tile's border must not run off the right side.
        for i in range(12):
            color=0x223344+i*0x080400
            assert sum(p==color for p in a[:720*480])==sum(p==color for p in b[:640*480])==80*60,(lang,i)
        assert not any(b[y*640+x]==0xd9d9d9 for y in range(74,422) for x in range(600,640)),lang
        # The C fixture compares every actual narrow hint stroke with a
        # full independent, unclipped reference. The original 720 default
        # frames are still byte-exact (including their historical bottom clip).

print("PASS 40 exact default frames; 40 narrow frames, 120 swatches, 10 grid edges, 20 viewer hints")
