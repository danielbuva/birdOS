#!/usr/bin/env python3
"""Explanatory screens and dispatch order only. Never starts an updater/theme writer."""
import argparse
import ast
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import time
from host_requirements import kit_requirement

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
sys.path.insert(0,str(KIT))
from try_app import App,png
p=argparse.ArgumentParser()
p.add_argument("--shots",type=Path)
a=p.parse_args()
if a.shots:a.shots.mkdir(parents=True,exist_ok=True)

def old_screens(folder):
    # Only the original pure pixel renderer, not the updater classes/imports.
    parsed=ast.parse((ROOT/"kernel/rocknix/provision/handheld.py").read_text())
    names={"FONT","WIDTH","HEIGHT","SCALE","BACKGROUND","TEXT"}
    keep=[]
    for n in parsed.body:
        if isinstance(n,ast.Assign):
            target={child.id for t in n.targets for child in ast.walk(t) if isinstance(child,ast.Name)}
            if target and target<=names:keep.append(n)
        elif isinstance(n,ast.FunctionDef) and n.name in ("wrapped","frame"):keep.append(n)
    namespace={"struct":struct}
    exec(compile(ast.Module(body=keep,type_ignores=[]),"<old pure renderer>","exec"),namespace)
    png(folder/"old-update.png",namespace["frame"](("KEEP THIS NEW VERSION?","","A  KEEP IT","B  NOT YET")))
    png(folder/"old-background.png",namespace["frame"](("USE DARK BLUE BEHIND THE MENU?","","FOR YOUR OWN: OPEN IT IN PHOTOS, PRESS SELECT","","A  USE IT","B  SHOW ANOTHER")))

def ready(app):
    end=time.monotonic()+3
    while app.process.poll() is None and time.monotonic()<end:
        f=app.pixels()
        if any(f[110*720*4:400*720*4]) and any(f[435*720*4:469*720*4]):
            time.sleep(.12)
            return app.pixels()
        time.sleep(.03)
    raise AssertionError("preview did not draw")

def dispatch(work):
    # Execute only the three extracted menu dispatch functions. Every
    # consequential downstream operation is a logging shell function.
    source=(ROOT/"kernel/rocknix/stock-root/supervisor.sh").read_text()
    def function(name):
        m=re.search(r"^"+name+r"\(\) \{\n.*?^\}",source,re.M|re.S)
        assert m,name
        return m.group()
    helper=work/"preview"
    helper.write_text('#!/bin/sh\nprintf "preview %s %s\\n" "$1" "$2" >>"$CALLS"\nexit "$ANSWER"\n')
    helper.chmod(0o755)
    log=work/"calls"
    harness="\n".join(function(n) for n in ("preview_open","run_update","run_theme"))+r'''
jobs_stop() { echo jobs >>"$CALLS"; }
python3() { echo "python $*" >>"$CALLS"; return 0; }
uptime_now() { :; }
request_reboot() { echo reboot >>"$CALLS"; }
switch_menu() { echo switch >>"$CALLS"; }
own_look() { echo own >>"$CALLS"; }
RELEASE_ID=fixture
THEMES=/fixture/themes.py
case "$CASE" in update) run_update;; background) run_theme picture;; theme) run_theme original;; esac
'''
    for action,answer,expected in (
        ("update",1,["preview preview update"]),
        ("background",1,["preview preview background"]),
        ("update",0,["preview preview update","jobs","python -B /flash/bird-releases/fixture/update/handheld.py"]),
        ("background",0,["preview preview background","python -B /fixture/themes.py picture"]),
        ("theme",0,["python -B /fixture/themes.py original"]),
    ):
        log.write_text("")
        subprocess.run(["bash","-e","-c",harness],env=dict(os.environ,CASE=action,ANSWER=str(answer),
                       CALLS=str(log),BIRD_PREVIEW_PROGRAM=str(helper)),check=True,stdout=subprocess.DEVNULL)
        assert log.read_text().splitlines()==expected,(action,answer,log.read_text())
    # Only Back (1) ends it. A screen that can't be shown goes on as before.
    onward={"update":["jobs","python -B /flash/bird-releases/fixture/update/handheld.py"],
            "background":["python -B /fixture/themes.py picture"]}
    for action,expected in onward.items():
        for answer,program in ((2,helper),(3,helper),(139,helper),(143,helper),(0,work/"missing")):
            log.write_text("")
            subprocess.run(["bash","-e","-c",harness],env=dict(os.environ,CASE=action,ANSWER=str(answer),
                           CALLS=str(log),BIRD_PREVIEW_PROGRAM=str(program)),check=True,stdout=subprocess.DEVNULL)
            seen=[line for line in log.read_text().splitlines() if not line.startswith("preview ")]
            assert seen==expected,(action,answer,log.read_text())
    print("fifteen dispatch cases: only Back keeps the downstream stand-ins away")

with tempfile.TemporaryDirectory(prefix="bird-menu-preview-") as tmp:
    work=Path(tmp);langs=work/"languages"
    if a.shots:old_screens(a.shots)
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",langs],check=True)
    dispatch(work)
    missing = kit_requirement(os.environ.get("CC", "clang"))
    if missing:
        print(f"skip - app kit {missing}")
        raise SystemExit(0)
    binary=work/"bird-ask"
    subprocess.run([os.environ.get("CC","clang"),"-std=gnu11","-O1","-Wall","-Wextra","-Werror",
                    "-o",binary,KIT/"bird-ask.c",KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm"],check=True)
    for lang in ("","de","es","fr","it","ja","ko","pt","ru","zh"):
        for mode in ("update","background"):
            seen=None
            for button,status,reply in (("b",1,b"no\n"),("a",0,b"yes\n")):
                app=App([binary,"preview",mode],env={"HOME":str(work),"KIT_WORDS":str(langs),"KIT_LANGUAGE":lang},
                        stdout=subprocess.PIPE)
                try:
                    pixels=ready(app)
                    if seen is None:
                        seen=pixels
                        if a.shots:app.shot(a.shots/f"{mode}-{lang or 'en'}.png")
                    else:assert pixels==seen
                    bg=pixels[:4]
                    ink=[(x,y) for y in range(100,410) for x in range(720)
                         if pixels[4*(y*720+x):4*(y*720+x+1)]!=bg]
                    assert ink and min(x for x,y in ink)>20 and max(x for x,y in ink)<700 and max(y for x,y in ink)<400
                    app.press(button)
                finally:
                    actual=app.end()
                assert actual==status and app.process.stdout.read()==reply,(mode,lang,button,actual)
    app=App([binary,"preview","update"],env={"HOME":str(work),"KIT_WORDS":str(langs),"KIT_LANGUAGE":""},
            stdout=subprocess.PIPE)
    try:
        ready(app)
        app.process.terminate()
        app.process.wait(timeout=3)
    finally:
        actual=app.end()
    assert actual==3,("a signal is not Back",actual)
    print("40 actual native localized preview choices with no updater/theme program run")
