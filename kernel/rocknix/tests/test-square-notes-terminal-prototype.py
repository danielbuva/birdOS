#!/usr/bin/env python3
"""K3: ordinary Notes and Terminal help in a synthetic square host canvas.

The terminal executable is never built or run. Only the existing draw-only
help fixture is compiled. The terminal's visible-row capacity must be
reviewed for the taller panel before enabling the complete app there. No
shell, PTY, card, real note or device.
"""
from array import array
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from square_fixture import ROOT,KIT,contract,kit_source,replace_once
from screen_text_results import check_text_audit

HERE=Path(__file__).resolve().parent
cc=shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: square Notes/Terminal displays need Linux and a compiler")
    sys.exit(77)


def old_terminal_ceiling(width,lang,state):
    # Same historical default-width findings as test-terminal-screen-size.py.
    if lang in ("zh","ja","ko"):
        screen=4 if state in (1,4) else 0
        return (screen,(5,4,4,2,4)[state],0,0,0)
    screen=int((state==0 and lang in ("de","es","fr","it","pt","ru")) or (state==1 and lang=="fr"))
    return (screen,screen,0,0,0)


with tempfile.TemporaryDirectory(prefix="bird-square-notes-terminal-") as tmp:
    at=Path(tmp);normal,square=contract(at)
    kit,kit_proto=kit_source()
    words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    header=(ROOT/"apps/terminal/terminal-help.h").read_text()
    # Reuse the existing narrow-panel two-line help for tall screens. The
    # default condition stays false at 720x480, preserving all existing ink.
    assert header.count("#if KIT_NARROW")==2
    proposal=header.replace("#if KIT_NARROW","#if KIT_NARROW || BIRD_DEVICE_FB_HEIGHT > 480U")
    proposal=replace_once(proposal,"#include <stdio.h>","#include <stdio.h>\n"
        "bool kit_hint_two_lines_gap(int,int,int,int,uint32_t,uint32_t,const char *);")
    kit_proto=replace_once(kit_proto,"#if KIT_NARROW\n/* Draw in two rows",
        "#if KIT_NARROW || BIRD_DEVICE_FB_HEIGHT > 480U\n/* Draw in two rows")
    fixture=(HERE/"terminal-screen-size-host.c").read_text()
    fixture=replace_once(fixture,'#include "../../../apps/terminal/terminal-help.h"','#include "terminal-square-help.h"')
    fixture=replace_once(fixture,"if(KIT_W<720){","if(KIT_W<720 || (KIT_H>480 && HELP_H==54)){")
    (at/"terminal-square-host.c").write_text(fixture)
    executables={}
    for h,head in ((480,normal),(720,square)):
        for variant in ("baseline","proposal"):
            for name in ("notes","terminal"):
                atkit=at/"kit-square.c";atkit.write_text(kit if variant=="baseline" else kit_proto)
                actual_header=header if variant=="baseline" else proposal
                (at/"terminal-square-help.h").write_text(replace_once(actual_header,'#include "../kit/bird-kit-layout.h"','#include "bird-kit-layout.h"'))
                source=HERE/"notes-screen-size-host.c" if name=="notes" else at/"terminal-square-host.c"
                exe=at/f"{name}-{h}-{variant}"
                subprocess.run([cc,"-std=gnu11","-O1","-DKIT_TEXT_AUDIT",
                    "-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                    f'-DBIRD_CONTRACT_HEADER="{head}"',"-I",at,"-I",HERE,"-I",KIT,"-I",ROOT/"tools/phone",
                    source,HERE/"screen-text-audit.c",atkit,KIT/"qrcodegen.c","-lm","-o",exe],check=True)
                executables[name,h,variant]=exe
    for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
        captures={}
        for (name,h,variant),exe in executables.items():
            raw=at/"frames.raw"
            run=subprocess.run([exe,raw],env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},
                capture_output=True,text=True,check=True,timeout=20)
            cap=(lambda *_:(0,0,0,0,0)) if name=="notes" or (h==720 and variant=="proposal") else old_terminal_ceiling
            check_text_audit(run,720,lang,name,3 if name=="notes" else 5,cap)
            a=array("I");a.frombytes(raw.read_bytes())
            assert len(a)==720*h*(6 if name=="notes" else 4)
            captures[name,h,variant]=a
        for name in ("notes","terminal"):
            base=captures[name,480,"baseline"]
            assert base==captures[name,480,"proposal"],(lang,name,"default differs")
            old=captures[name,720,"baseline"];new=captures[name,720,"proposal"]
            if name=="notes":
                # Read-note frames and independent unscaled reference.
                for i,scale in enumerate((3,3,2)):
                    frame=2*i
                    pixels=lambda a,h,y0,y1:a[(frame*h+y0)*720:(frame*h+y1)*720]
                    assert pixels(base,480,80,426)==pixels(new,720,80,426),(lang,i,"note body")
                    assert pixels(base,480,435,465)==pixels(new,720,675,705),(lang,i,"footer")
                    ink=lambda f:sum(p==0xf1f1f1 for p in new[(f*720+80)*720:(f*720+666)*720])
                    assert ink(frame)==scale*scale*ink(frame+1),(lang,i,"note ink")
            else:
                # A square baseline help moves down by exactly 240, but
                # retains old clipping. Proposal must keep all uncropped ink
                # (the native fixture checks a separate centered reference).
                for frame in range(4):
                    y0=0;y1=480
                    assert base[(frame*480+y0)*720:(frame*480+y1)*720]==old[(frame*720+y0+240)*720:(frame*720+y1+240)*720],(lang,frame,"base help shift")
    print("PASS 100 default frame pairs, 30 square note body/footer pairs, 40 complete square terminal help ink checks")
