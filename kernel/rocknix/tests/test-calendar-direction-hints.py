#!/usr/bin/env python3
"""Native calendar key mapping and directional D-pad glyphs in every language."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from host_requirements import require_kit

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
sys.path.insert(0,str(KIT))
from try_app import App, png
p=argparse.ArgumentParser()
p.add_argument("--shots",type=Path)
a=p.parse_args()
if a.shots: a.shots.mkdir(parents=True,exist_ok=True)

def ready(app, old=None):
    end=time.monotonic()+3
    while app.process.poll() is None and time.monotonic()<end:
        try:
            f=(app.run/"centered-hints.frame").read_bytes()
        except FileNotFoundError:
            f=None
        if f is not None:
            assert len(f)==720*480*4
            bg=f[-4:]
            footer=f[435*720*4:469*720*4]
            if f!=old and footer!=bg*(len(footer)//4):
                return f
        time.sleep(.005)
    raise AssertionError("calendar did not draw")

def axes(frame):
    def pixel(x,y): return frame[4*(y*720+x):4*(y*720+x+1)]
    found=[]
    for x in range(3,720-24):
        ink=pixel(x+11,446)
        # Two separate distinguishable arm colours; every cross pixel exact.
        vert=pixel(x+11,439); horiz=pixel(x+4,446)
        if vert==horiz or ink not in (vert,horiz): continue
        if all(pixel(x+4+c,439+r)==(ink if 5<=r<11 and 5<=c<11 else vert if 5<=c<11 else horiz)
               for r in range(16) for c in range(16) if 5<=r<11 or 5<=c<11):
            found.append(("year" if vert==ink else "month", x))
    return found

require_kit(os.environ.get("CC", "cc"))
with tempfile.TemporaryDirectory(prefix="bird-calendar-axis-") as tmp:
    work=Path(tmp); languages=work/"languages"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",languages],check=True)
    fixed=work/"fixed.c"
    fixed.write_text("#include <time.h>\ntime_t __wrap_time(time_t *out){time_t t=1767229323;if(out)*out=t;return t;}\n")
    clock=ROOT/"apps/clock";exe=work/"calendar"
    subprocess.run([os.environ.get("CC","cc"),"-std=gnu11","-O1","-Wall","-Wextra","-Werror",
                    "-o",exe,"-I",KIT,*(clock/f for f in ("clock.c","clock-data.c","ring.c")),
                    Path(__file__).with_name("app-hints-snapshot-host.c"),
                    KIT/"bird-kit.c",KIT/"qrcodegen.c",fixed,"-Wl,--wrap=time,--wrap=kit_open","-lm"],check=True)
    result={}
    for lang in ("","de","es","fr","it","ja","ko","pt","ru","zh"):
        app=App([exe,"calendar"],env={"HOME":str(work),"KIT_LANGUAGE":lang,"KIT_WORDS":str(languages)})
        try:
            first=ready(app)
            if a.shots: png(a.shots/f"calendar-{lang or 'en'}.png",first)
            assert all(first[(y*720+719)*4:(y*720+720)*4]==first[:4] for y in range(435,469)), "clipped footer"
            result[lang or "en"]=axes(first)
            if not lang:
                app.press("up",settle=0); year=ready(app, first)
                app.press("down",settle=0); assert ready(app,year)==first
                app.press("right",settle=0); month=ready(app,first)
                assert month!=year
                app.press("left",settle=0); assert ready(app,month)==first
                frame=first
                for _ in range(12):
                    app.press("right",settle=0);frame=ready(app,frame)
                assert frame==year,"up is exactly twelve months"
                app.press("a",settle=0);assert ready(app,frame)==first
            app.press("b",settle=0)
        finally:
            assert app.end()==0
    print(result)
    assert all([kind for kind,_ in v]==["year","month"] for v in result.values()), result
