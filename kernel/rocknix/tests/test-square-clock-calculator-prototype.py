#!/usr/bin/env python3
"""K4: native Clock/Calculator draw-only square geometry; no device actions."""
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
CLOCK=ROOT/"apps/clock"
cc=shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: square Clock and Calculator need Linux and a compiler")
    sys.exit(77)

with tempfile.TemporaryDirectory(prefix="bird-square-clock-calc-") as tmp:
    at=Path(tmp);normal,square=contract(at)
    kit,kit_proto=kit_source()
    words=at/"words";run_dir=at/"run";run_dir.mkdir()
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    clock=(CLOCK/"clock.c").read_text().replace('#include "../kit/bird-kit-layout.h"','#include "bird-kit-layout.h"').replace('#include "../kit/bird-write.h"','#include "bird-write.h"')
    clock_proto=clock
    # Center the complete fixed-size body of the relevant pages, including
    # date and city captions, weekdays, calendar and stopwatch laps.
    for old,new in (
        ("kit_fill(0, 300, KIT_W, 80, KIT_BACK)", "kit_fill(0, 300 + (KIT_H - 480)/2, KIT_W, 80, KIT_BACK)"),
        ("kit_text_center(306, 3, KIT_TEXT, text)", "kit_text_center(306 + (KIT_H - 480)/2, 3, KIT_TEXT, text)"),
        ("kit_text_center(348, 2, KIT_QUIET, text)", "kit_text_center(348 + (KIT_H - 480)/2, 2, KIT_QUIET, text)"),
        ("fields_draw(f, 2, at < 2 ? at : -1, 130, 12)", "fields_draw(f, 2, at < 2 ? at : -1, 130 + (KIT_H - 480)/2, 12)"),
        ("kit_fill(x - 4, 296, 82, 52", "kit_fill(x - 4, 296 + (KIT_H - 480)/2, 82, 52"),
        ("kit_fill(x, 300, 74, 44", "kit_fill(x, 300 + (KIT_H - 480)/2, 74, 44"),
        ("kit_text(x + 10, 309, 3", "kit_text(x + 10, 309 + (KIT_H - 480)/2, 3"),
        (".y = 294, .rows = 3", ".y = 294 + (KIT_H - 480)/2, .rows = 3"),
        ("kit_text_center(70, 3, KIT_TEXT, text)", "kit_text_center(70 + (KIT_H - 480)/2, 3, KIT_TEXT, text)"),
        ("cell_w + offset, 116, 2", "cell_w + offset, 116 + (KIT_H - 480)/2, 2"),
        ("y = 144 + cell / 7 * 44", "y = 144 + (KIT_H - 480)/2 + cell / 7 * 44"),
    ):
        clock_proto=replace_once(clock_proto,old,new)
    calc=(ROOT/"apps/calculator/calculator.c").read_text()
    calc_proto=calc
    for old,new in (
        ("kit_fill(40, 70, KIT_W - 80", "kit_fill(40, 70 + (KIT_H - 480)/2, KIT_W - 80"),
        ("kit_text_right(right, 82,", "kit_text_right(right, 82 + (KIT_H - 480)/2,"),
        ("kit_text_right(right, 116,", "kit_text_right(right, 116 + (KIT_H - 480)/2,"),
        ("y = 182 + r * 58", "y = 182 + (KIT_H - 480)/2 + r * 58"),
        ("KIT_W < 720 && kit_text_width(above, 2)", "(KIT_W < 720 || KIT_H > 480) && kit_text_width(above, 2)"),
        ("if (KIT_W < 720) {", "if (KIT_W < 720 || KIT_H > 480) {"),
    ):
        calc_proto=replace_once(calc_proto,old,new)
    clock_fixture=replace_once((HERE/"clock-screen-size-host.c").read_text(),
        '#include "../../../apps/clock/clock.c"','#include "clock-square.c"')
    clock_fixture=replace_once(clock_fixture,"    quit=false;struct tm today=",
        "    quit=false;watch.laps=3;watch.lap[0]=5000;watch.lap[1]=10000;watch.lap[2]=20000;\n"
        "    screen_text_frame(\"stopwatch laps\");stopwatch_page(&p);\n"
        "    quit=false;struct tm today=")
    (at/"clock-fixture.c").write_text(clock_fixture)
    calc_fixture=replace_once((HERE/"calculator-screen-size-host.c").read_text(),
        '#include "../../../apps/calculator/calculator.c"','#include "calculator-square.c"')
    (at/"calculator-fixture.c").write_text(calc_fixture)
    # No actual ringing/audio implementation in this fixture.
    (at/"no-ring.c").write_text('#include "ring.h"\n#include <stdlib.h>\n'
        'pid_t sound_start(int a,bool b){(void)a;(void)b;abort();}\n'
        'void sound_stop(pid_t a){(void)a;abort();}\n'
        'int ring_away(const char *a){(void)a;abort();}\n')
    executables={}
    for h,head in ((480,normal),(720,square)):
        for variant in ("baseline","proposal"):
            for name in ("clock","calculator"):
                atkit=at/"kit-square.c";atkit.write_text(kit if variant=="baseline" else kit_proto)
                (at/"clock-square.c").write_text(clock if variant=="baseline" else clock_proto)
                (at/"calculator-square.c").write_text(calc if variant=="baseline" else calc_proto)
                exe=at/f"{name}-{h}-{variant}"
                source=at/f"{name}-fixture.c"
                extra=[] if name=="calculator" else [CLOCK/"clock-data.c",at/"no-ring.c",
                    *["-Wl,--wrap="+n for n in ("clock_gettime","clock_next","clock_saved_as","clock_timer_left","clock_boot_ms","clock_wakes")]]
                subprocess.run([cc,"-std=gnu11","-O1","-DKIT_TEXT_AUDIT","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                    f'-DBIRD_CONTRACT_HEADER="{head}"',"-I",at,"-I",HERE,"-I",KIT,"-I",CLOCK,
                    source,HERE/"screen-text-audit.c",atkit,KIT/"qrcodegen.c","-lm",*extra,"-o",exe],check=True)
                executables[name,h,variant]=exe
    for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
        captures={}
        for (name,h,variant),exe in executables.items():
            raw=at/"frames.raw"
            result=subprocess.run([exe,raw],env={**os.environ,"TZ":"UTC","KIT_RUN":str(run_dir),
                "KIT_WORDS":str(words),"KIT_LANGUAGE":lang,"KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},
                capture_output=True,text=True,check=True,timeout=20)
            def cap(w,l,state):
                if name=="calculator":
                    border=int(state==2 and (h==480 or variant=="baseline"))
                    return (border,border,0,0,0)
                if h==720 and variant=="baseline":
                    # Date/city and lap rows were at the old height, while
                    # digits center on the taller canvas. Exact known marks.
                    overlaps={0:2,1:1,5:int(l in ("ja","ko","zh")),
                              8:{"en":4,"pt":4,"zh":4,"ko":3}.get(l,5)}.get(state,0)
                    return (0,0,overlaps,0,0)
                return (0,0,0,0,0)
            check_text_audit(result,720,lang,name,34 if name=="clock" else 3,cap)
            a=array("I");a.frombytes(raw.read_bytes())
            assert len(a)==720*h*(10 if name=="clock" else 6)
            captures[name,h,variant]=a
        for name in ("clock","calculator"):
            base=captures[name,480,"baseline"]
            assert base==captures[name,480,"proposal"],(lang,name,"default changes")
            new=captures[name,720,"proposal"]
            def part(a,h,f,y0,y1):
                return a[(f*h+y0)*720:(f*h+y1)*720]
            if name=="clock":
                for f,y0,y1 in ((0,150,382),(1,150,382),(3,100,365),(4,150,285),
                                 (5,150,385),(6,150,285),(7,150,285),(8,150,426),(9,68,414)):
                    assert part(base,480,f,y0,y1)==part(new,720,f,y0+120,y1+120),(lang,f,"body")
                for f in range(10):
                    assert part(base,480,f,435,465)==part(new,720,f,675,705),(lang,f,"footer")
            else:
                for f in range(0,6,2):
                    assert part(base,480,f,182,414)==part(new,720,f,302,534),(lang,f,"keys")
                    assert part(base,480,f,435,465)==part(new,720,f,675,705),(lang,f,"footer")
                    if f<4:
                        assert part(base,480,f,70,170)==part(new,720,f,190,290),(lang,f,"display")
                    else:
                        assert part(new,720,f,236,290).count(0xf1f1f1)==part(new,720,f+1,116,170).count(0xf1f1f1)
                        assert part(new,720,f,202,236).count(0xa6a6a6)==part(new,720,f+1,82,116).count(0xa6a6a6)
    assert not list(run_dir.iterdir())
    print("PASS 160 default frame pairs; square centered body, date, lap, calendar and complete calculator ink")
