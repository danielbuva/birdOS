#!/usr/bin/env python3
"""Ordinary native app hints, actual button geometry and localized counts."""
import argparse
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
sys.path.insert(0,str(KIT))
from try_app import App
p=argparse.ArgumentParser(description=__doc__)
p.add_argument("--before",action="store_true",help="record the old wording and verify the new center gate")
p.add_argument("--shots",type=Path)
args=p.parse_args()
cc=os.environ.get("CC") or shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: actual app hint rendering needs native Linux compiler")
    raise SystemExit(77)
if args.shots: args.shots.mkdir(parents=True,exist_ok=True)

def wait_frame(app):
    end=time.monotonic()+4
    while app.process.poll() is None and time.monotonic()<end:
        pixels=app.pixels()
        if any(pixels[435*720*4:469*720*4]):
            time.sleep(.2);return app.pixels()
        time.sleep(.02)
    raise AssertionError("no actual footer")

def ink(frame):
    bg=struct.unpack_from("<I",frame,(479*720+719)*4)[0]
    xs=[x for y in range(435,469) for x in range(720)
        if struct.unpack_from("<I",frame,(y*720+x)*4)[0]!=bg]
    assert xs
    return min(xs),max(xs)

def gate(name,frame):
    lo,hi=ink(frame)
    print(name,lo,hi, "center offset x2",lo+hi-719)
    assert lo>0 and hi<719 and abs(lo+hi-719)<=8,name

with tempfile.TemporaryDirectory(prefix="bird-centered-hints-") as temp:
    work=Path(temp); languages=work/"languages"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",languages],check=True)
    def build(name,source):
        exe=work/name
        subprocess.run([cc,"-std=gnu11","-O1","-Wall","-Wextra","-Werror","-I",KIT,
                        "-o",exe,source,KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm"],check=True)
        return exe
    calculator=build("calculator",ROOT/"apps/calculator/calculator.c")
    ask=build("bird-ask",KIT/"bird-ask.c")
    refsrc=work/"hint-ref.c"
    refsrc.write_text(r'''#include "bird-kit.h"
int main(int argc,char **argv) {
    if(argc!=2 || !kit_open(0)) return 1;
    kit_page("REFERENCE");kit_help(argv[1]);kit_show();
    return kit_wait_press(-1).code==KIT_B?0:1;
}
''')
    ref=build("hint-ref",refsrc)
    frames=[]
    for lang in ([""] if args.before else ["","de","es","fr","it","ja","ko","pt","ru","zh"]):
        env={"KIT_LOOK":str(work/"no-look"),"KIT_LANGUAGE":lang,
             "KIT_WORDS":str(languages),"HOME":str(work)}
        app=App([calculator],env=env)
        try:
            frame=wait_frame(app)
            if args.shots and not lang: app.shot(args.shots/"calculator.png")
            app.press("b",settle=.1)
        finally:
            assert app.end()==0
        frames.append((f"{lang or 'en'} calculator",frame))
        app=App([ask],env=env,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL)
        try:
            help_line="A CHOOSE   X ADD 2   B BACK" if args.before else "A SELECT   X ADD 2   B BACK"
            app.process.stdin.write(("list\tEMULATORS\t"+help_line+"\t0\tSample A\tON CARD\tSample B\tSELECTED\n").encode())
            app.process.stdin.flush()
            frame=wait_frame(app)
            if args.shots: app.shot(args.shots/f"emulators-{lang or 'en'}.png")
            app.press("b",settle=.1)
            app.process.stdin.close()
        finally:
            assert app.end()==0
        frames.append((f"{lang or 'en'} emulators",frame))
        if not args.before:
            expected="A SELECT   X ADD 2   B BACK"
            if lang:
                rows=dict(l.split("\t",1) for l in (ROOT/"launcher/screen-text"/(lang+".tsv")).read_text().splitlines()
                          if "\t" in l and not l.startswith("#"))
                expected=rows["A SELECT   X ADD #   B BACK"].replace("#","2")
            other=App([ref,expected],env=env)
            try:
                reference=wait_frame(other)
                other.press("b",settle=.1)
            finally:
                assert other.end()==0
            assert frame[435*720*4:469*720*4]==reference[435*720*4:469*720*4],lang
    for name,frame in frames: gate(name,frame)
print("PASS all ordinary localized footer centers and marked-count hints")
