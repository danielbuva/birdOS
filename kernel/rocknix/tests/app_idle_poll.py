#!/usr/bin/env python3
"""Ordinary static app idle poll counts on an original fake panel."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).parent
KIT=ROOT/"apps/kit"
def check_idle(sources,extra=(),prepare=None,arguments=None):
    cc=shutil.which("clang") or shutil.which("gcc")
    if not cc or sys.platform!="linux":
        print("SKIP: app idle poll requires Linux and a compiler")
        sys.exit(77)
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(KIT))
    import try_app

    with tempfile.TemporaryDirectory(prefix="bird-app-idle-") as tmp:
        at=Path(tmp)
        words=at/"words"
        subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
        (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
        app_env,verify=prepare(at) if prepare else ({},lambda:None)
        args=arguments(at) if arguments else []
        for w,h,device in ((720,480,None),(640,480,"rg35xxsp"),(720,720,"rgcubexx")):
            try_app.W,try_app.H=w,h
            flags=[] if not device else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/{device}/bird-device-contract.h"']
            exe=at/"app";log=at/f"polls-{w}x{h}"
            subprocess.run([cc,"-std=gnu11","-O2",*flags,"-I",KIT,*sources,*extra,HERE/"app-idle-poll-host.c",KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm",
                            "-Wl,--wrap=poll","-o",exe],check=True)
            app=try_app.App([exe,*args],env={**app_env,"KIT_DIM_AFTER":"300","BIRD_IDLE_POLL_LOG":str(log),
                                     "KIT_WORDS":str(words),"KIT_LAYOUT":str(at/"layout"),
                                     "KIT_LAYOUT_STYLE":str(at/"style"),"KIT_LANGUAGE":"en"})
            try:
                def polls():
                    # The app flushes each complete record before entering poll.
                    if not log.exists():return []
                    data=log.read_bytes()
                    return [int(n) for n in data.split(b"\n")[:-1]]
                def wait_idle(after=0,picture=None,different=False):
                    end=time.monotonic()+5
                    while time.monotonic()<end:
                        assert app.process.poll() is None
                        seen=polls()
                        if len(seen)>after and seen[-1]==-1 and (app.run/"menu-dim").exists():
                            raw=app.pixels()
                            if picture is None or ((raw!=picture) if different else (raw==picture)):
                                return seen,raw
                        time.sleep(.005)
                    raise AssertionError(("didn't reach idle",w,h,polls()))
                def quiet(seen):
                    # No button, signal or new callback until this quiet observation ends.
                    time.sleep(.65)
                    assert app.process.poll() is None and polls()==seen,(seen,polls())
                initial,picture=wait_idle()
                assert any(0<=n<=300 for n in initial) and any(picture)
                quiet(initial)
                app.send(1,try_app.KEYS["down"],1);app.send(1,try_app.KEYS["down"],0)
                moved,change=wait_idle(len(initial),picture,True)
                quiet(moved)
                app.send(1,try_app.KEYS["up"],1);app.send(1,try_app.KEYS["up"],0)
                restored,again=wait_idle(len(moved),picture)
                assert change!=picture and again==picture
                quiet(restored)
                app.send(1,try_app.KEYS["b"],1);app.send(1,try_app.KEYS["b"],0)
                assert app.process.wait(5)==0
                verify()
                print(f"{w}x{h}: three 650ms quiet periods, zero additional poll calls; exact restored raster")
            finally:
                if app.process.poll() is None:
                    app.process.terminate()
                    app.process.wait(5)
                app.end()
