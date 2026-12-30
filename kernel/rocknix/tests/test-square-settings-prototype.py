#!/usr/bin/env python3
"""K7: synthetic settings app canvases, no real panel/battery or writes."""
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
    print("SKIP: square settings display needs Linux and a compiler")
    sys.exit(77)

with tempfile.TemporaryDirectory(prefix="bird-square-settings-") as tmp:
    at=Path(tmp);normal,square=contract(at)
    kit,kit_proto=kit_source()
    kit_proto=replace_once(kit_proto,"KIT_W < 720 && l->stack_long_value",
                          "(KIT_W < 720 || KIT_H > 480) && l->stack_long_value")
    words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    battery=(ROOT/"apps/battery/battery.c").read_text().replace('#include "../kit/bird-kit.h"','#include "bird-kit.h"')
    battery_proto=battery
    for old,new in (
        ("kit_text(50, y, 2, KIT_QUIET, name)", "kit_text(50, y + (KIT_H-480)/2, 2, KIT_QUIET, name)"),
        ("kit_text(50, y + 28, 3, KIT_TEXT, text)", "kit_text(50, y + 28 + (KIT_H-480)/2, 3, KIT_TEXT, text)"),
        ("kit_text_wrap(50, KIT_W < 720 ? 354 : 364,", "kit_text_wrap(50, (KIT_W < 720 ? 354 : 364) + (KIT_H-480)/2,"),
        ("LEFT = 72, TOP = 80,", "LEFT = 72, TOP = 80 + (KIT_H-480)/2,"),
    ):
        battery_proto=replace_once(battery_proto,old,new)
    picture=(ROOT/"apps/picture/picture.c").read_text().replace('#include "../kit/bird-kit.h"','#include "bird-kit.h"')
    assert picture.count("stack_long_value = KIT_W < 720")==3
    picture_proto=picture.replace("stack_long_value = KIT_W < 720","stack_long_value = KIT_W < 720 || KIT_H > 480")
    battery_fixture=replace_once((HERE/"battery-screen-size-host.c").read_text(),
        '#include "../../../apps/battery/battery.c"','#include "battery-square.c"')
    (at/"battery-fixture.c").write_text(battery_fixture)
    picture_fixture=replace_once((HERE/"picture-compound-size-host.c").read_text(),
        '#include "../../../apps/picture/picture.c"','#include "picture-square.c"')
    picture_fixture=replace_once(picture_fixture,"if(KIT_W>=720)return;",
        "if(KIT_W>=720 && !(KIT_H>480 && TEST_SQUARE_PROPOSAL))return;")
    picture_fixture=replace_once(picture_fixture,"        int y=80+r*44;",
        "        if(KIT_W==720 && kit_text_width(list_label(NULL,r),3)+kit_text_width(value,3)+18<=KIT_W-124)continue;\n"
        "        int y=80+r*44;")
    picture_fixture=replace_once(picture_fixture,".stack_long_value=KIT_W<720",
        ".stack_long_value=KIT_W<720 || (KIT_H>480 && TEST_SQUARE_PROPOSAL)")
    (at/"picture-fixture.c").write_text(picture_fixture)
    cases={"screen":(19,19),"battery":(6,5),"picture":(26,26)}
    executables={}
    for h,head in ((480,normal),(720,square)):
        for variant in ("baseline","proposal"):
            for name in cases:
                atkit=at/"kit-square.c";atkit.write_text(kit if variant=="baseline" else kit_proto)
                (at/"battery-square.c").write_text(battery if variant=="baseline" else battery_proto)
                (at/"picture-square.c").write_text(picture if variant=="baseline" else picture_proto)
                exe=at/f"{name}-{h}-{variant}"
                fixture=HERE/"screen-size-host.c" if name=="screen" else at/f"{name}-fixture.c"
                subprocess.run([cc,"-std=gnu11","-O1","-DKIT_TEXT_AUDIT","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                    f'-DBIRD_CONTRACT_HEADER="{head}"',f'-DTEST_SQUARE_PROPOSAL={int(variant=="proposal")}',
                    "-I",at,"-I",HERE,"-I",KIT,"-I",ROOT/"apps/battery",
                    fixture,HERE/"screen-text-audit.c",atkit,KIT/"qrcodegen.c","-lm","-o",exe],check=True)
                executables[name,h,variant]=exe
    for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
        for name,(states,frames) in cases.items():
            captures={}
            for h in (480,720):
                for variant in ("baseline","proposal"):
                    raw=at/"frames.raw"
                    result=subprocess.run([executables[name,h,variant],raw],env={**os.environ,
                        "KIT_WORDS":str(words),"KIT_LANGUAGE":lang,"KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},
                        capture_output=True,text=True,check=True,timeout=20)
                    def cap(w,l,state):
                        if name=="battery":
                            return (0,0,0,0,int(state==5))
                        if name=="picture":
                            if state in (0,1,2) and (h==480 or variant=="baseline"):
                                return (1,1,0,0,2)
                            return (0,0,0,0,int(state in (20,23,24,25)))
                        return (0,0,0,0,0)
                    check_text_audit(result,720,lang,name,states,cap)
                    data=raw.read_bytes();assert len(data)==720*h*4*frames
                    captures[h,variant]=data
            base=captures[480,"baseline"]
            assert base==captures[480,"proposal"],(name,lang,"default")
            new=captures[720,"proposal"]
            def part(a,h,f,y0,y1):
                return a[(f*h+y0)*720*4:(f*h+y1)*720*4]
            for f in range(frames):
                assert part(base,480,f,435,465)==part(new,720,f,675,705),(name,lang,f,"footer")
            if name=="screen":
                for f in range(frames):
                    for y in range(80,388):
                        assert part(base,480,f,y,y+1)[50*4:670*4]==part(new,720,f,y,y+1)[50*4:670*4],(name,lang,f,y)
            elif name=="battery":
                for f in (0,1,2):
                    assert part(base,480,f,68,426)==part(new,720,f,188,546),(name,lang,f,"battery body")
            else:
                assert part(new,720,1,0,720)==part(new,720,2,0,720),(lang,"incremental render")
    print("PASS 500 default frame pairs, all ten languages; 190 Screen rows, 30 centered Battery body pairs and 260 Picture frames")
