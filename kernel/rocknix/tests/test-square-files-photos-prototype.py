#!/usr/bin/env python3
"""K2: original render-only Files/Photos, temporary square-height proposal."""
from array import array
from collections import Counter
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from square_fixture import ROOT,KIT,contract,kit_source,replace_once

HERE=Path(__file__).resolve().parent
cc=shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: square Files/Photos needs Linux and a compiler")
    sys.exit(77)

with tempfile.TemporaryDirectory(prefix="bird-square-files-photos-") as tmp:
    at=Path(tmp);normal,square=contract(at)
    kit,kit_proto=kit_source()
    photos=(ROOT/"apps/photos/photos.c").read_text()
    photo_proto=replace_once(photos,"#define DOWN 3","#define DOWN (3 + (KIT_H - 480) / (CELL_H + 8))")
    # This is a temporary source copy; resolve only the original includes.
    words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    executables={}
    for h,head in ((480,normal),(720,square)):
        for variant in ("baseline","proposal"):
            for name in ("files","photos"):
                atkit=at/"kit-square.c";atkit.write_text(kit if variant=="baseline" else kit_proto)
                source=photos if variant=="baseline" else photo_proto
                (at/"photos-square.c").write_text(source.replace('#include "../kit/bird-kit-layout.h"','#include "bird-kit-layout.h"'))
                exe=at/f"{name}-{h}-{variant}"
                subprocess.run([cc,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                    f'-DBIRD_CONTRACT_HEADER="{head}"',"-I",at,"-I",KIT,"-I",ROOT/"apps/photos","-I",ROOT/"tools/phone",
                    HERE/f"square-{name}-prototype-host.c",atkit,KIT/"qrcodegen.c","-lm","-o",exe],check=True)
                executables[name,h,variant]=exe
    for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
        captures={}
        for (name,h,variant),exe in executables.items():
            raw=at/"frame.raw"
            result=subprocess.run([exe,raw],env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},
                capture_output=True,text=True,check=True,timeout=20)
            a=array("I");a.frombytes(raw.read_bytes())
            assert len(a)==720*h*(1 if name=="files" else 3)
            captures[name,h,variant,lang]=(a,result.stdout)
        for name in ("files","photos"):
            base,desc=captures[name,480,"baseline",lang]
            assert (base,desc)==captures[name,480,"proposal",lang],(name,lang,"default changed")
            old,old_desc=captures[name,720,"baseline",lang]
            new,new_desc=captures[name,720,"proposal",lang]
            # Existing grid/list pixels stay identical; list scrollbar differs,
            # so exclude it. The footer goes down by 240 without rescaling.
            start,end=(80,388) if name=="files" else (74,422)
            for y in range(start,end):
                assert base[y*720+50:y*720+670]==new[y*720+50:y*720+670],(name,lang,y)
            assert base[435*720:465*720]==new[675*720:705*720],(name,lang,"footer")
            if name=="files":
                assert "rows=7" in old_desc and "rows=12" in new_desc
                assert len(set(old[480*720:608*720]))==1 and len(set(new[480*720:608*720]))>1
            else:
                assert "cells=12" in old_desc and "cells=20" in new_desc
                older=Counter(old[:720*720]);newer=Counter(new[:720*720])
                for i in range(24):
                    color=0x223344+i*0x040300
                    assert older[color]==(4800 if i<12 else 0),(lang,i,"baseline")
                    assert newer[color]==(4800 if i<20 else 0),(lang,i,"proposal")
                # Full viewer preserves aspect, enlarges in exact integer steps
                # and centers the generated original; viewer itself unmodified.
                assert "fit=40,0,640,480" in desc
                assert "fit=0,90,720,540" in new_desc
                assert base[720*480:2*720*480].count(0x223344)==640*480
                assert new[720*720:2*720*720].count(0x223344)==720*540
    print("PASS 80 default exact frames, 10 square Files 7→12 rows, 10 Photos 12→20 grid cells, 20 exact-aspect viewer comparisons")
