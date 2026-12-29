#!/usr/bin/env python3
"""Ordinary standalone apps don't inherit the menu theme or a title bar."""
import argparse
import json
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
p.add_argument("--shots",type=Path)
args=p.parse_args()
cc=os.environ.get("CC") or shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: app look needs native Linux compiler")
    raise SystemExit(77)
if args.shots: args.shots.mkdir(parents=True,exist_ok=True)

def render(command,env,name):
    app=App(command,env=env)
    try:
        end=time.monotonic()+3
        while app.process.poll() is None and time.monotonic()<end:
            pixels=app.pixels()
            if any(pixels): break
            time.sleep(.02)
        time.sleep(.15)
        data=app.pixels()
        assert any(data) and app.process.poll() is None
        if args.shots: app.shot(args.shots/(name+".png"))
        app.press("b",settle=.1)
    finally:
        assert app.end()==0
    return data

with tempfile.TemporaryDirectory(prefix="bird-plain-app-") as temp:
    work=Path(temp)
    def build(name,source):
        out=work/name
        subprocess.run([cc,"-O1","-std=gnu11","-Wall","-Wextra","-Werror","-I",KIT,
                        "-o",out,source,KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm"],check=True)
        return out
    calculator=build("calculator",ROOT/"apps/calculator/calculator.c")
    ask=build("bird-ask",KIT/"bird-ask.c")
    look=work/"look"
    look.write_text("back 101216\n")
    env={"KIT_LOOK":str(work/"nonexistent"),"KIT_LANGUAGE":"","HOME":str(work)}
    plain=render([calculator],env,"calculator")
    custom=render([calculator],{**env,"KIT_LOOK":str(look)},"calculator-custom")
    data=work/"data"; release=work/"release"
    (data/"Bird/runtime/v1/packs").mkdir(parents=True)
    (data/"Bird/runtime/v1.build.json").write_text(json.dumps({"packs":{"arcade":[],"ds":[]}}))
    (data/"Bird/runtime/v1/packs/arcade.birdpack").write_text("original synthetic marker")
    (release/"update").mkdir(parents=True)
    (release/"update/parts.tsv").write_text("arcade\tArcade\nds\tDS\n")
    cmdline=work/"cmdline";cmdline.write_text("quiet bird_release=v1\n")
    emulators=render([sys.executable,ROOT/"tools/system/emulators.py",release],
                     {**env,"BIRD_ASK":str(ask),"BIRD_DATA":str(data),"BIRD_REAL_DATA":str(data),
                      "BIRD_CMDLINE":str(cmdline)},"emulators")
    def pixel(frame,x,y): return struct.unpack_from("<I",frame,(y*720+x)*4)[0]
    assert plain==custom,"ordinary app must be independent of menu theme"
    for frame in (plain,emulators):
        assert pixel(frame,719,479)==0x111111
        assert pixel(frame,50,18)==pixel(frame,669,63)==0x111111,"old title bar remains"
        assert any(pixel(frame,x,y)==0xf1f1f1 for y in range(26,47) for x in range(66,656)),"title ink missing"
    # The game-menu overlay explicitly requests its own theme, unlike an app.
    # Exercise that flag against the real kit without a game or socket.
    themed_source=work/"themed.c"
    themed_source.write_text(r"""
#include "bird-kit.h"
int main(void) {
    if (!kit_open(KIT_THEMED)) return 1;
    kit_page("CONTROL"); kit_show();
    return kit_wait_press(-1).code == KIT_B ? 0 : 1;
}
""")
    themed=render([build("themed",themed_source)],{**env,"KIT_LOOK":str(look)},"themed-control")
    assert pixel(themed,719,479)==0x101216
    assert pixel(themed,50,18)==0xefe2d9
    print("PASS actual Calculator and Emulators plain headers; explicit themed control retained")
