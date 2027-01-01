#!/usr/bin/env python3
"""AD4/5: actual Clock paused Timer/stopped Stopwatch, ordinary fake state only."""
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
KIT=ROOT/"apps/kit"
CLOCK=ROOT/"apps/clock"
cc=shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: native Clock test requires Linux and a compiler")
    sys.exit(77)
sys.dont_write_bytecode=True
sys.path.insert(0,str(KIT))
import try_app

settings=b"bird-clock 1\nzone\tUTC\nhours\t24\nsound\t0\nlength\t300\npaused\t123456\n"
watch=struct.pack("@qqi4x99q",0,123456,2,30000,70000,*([0]*97))
with tempfile.TemporaryDirectory(prefix="bird-clock-passive-") as temp:
    at=Path(temp);words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    for w,h,device in ((720,480,None),(640,480,"rg35xxsp"),(720,720,"rgcubexx")):
        try_app.W,try_app.H=w,h
        f=at/f"fixture-{w}x{h}";f.mkdir()
        (f/"clock.tsv").write_bytes(settings)
        (f/"wakealarm").write_bytes(b"0\n")
        (f/"motor").write_bytes(b"")
        (f/"keys").write_bytes(b"")
        log=f/"polls";timers=f/"timers";exe=f/"clock"
        flags=[] if not device else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/{device}/bird-device-contract.h"']
        subprocess.run([cc,"-std=gnu11","-O2",*flags,"-I",KIT,CLOCK/"clock.c",CLOCK/"clock-data.c",
            CLOCK/"ring.c",KIT/"bird-kit.c",KIT/"qrcodegen.c",HERE/"app-idle-poll-host.c",
            HERE/"clock-passive-poll-host.c","-lm","-Wl,--wrap=poll,--wrap=timerfd_create","-o",exe],check=True)
        env={"HOME":str(f),"KIT_WORDS":str(words),"KIT_LANGUAGE":"en","KIT_DIM_AFTER":"300",
             "BIRD_IDLE_POLL_LOG":str(log),"BIRD_CLOCK_TIMER_LOG":str(timers),
             "CLOCK_WAKEALARM":str(f/"wakealarm"),"CLOCK_SOUND_FILE":str(f/"sound"),
             "CLOCK_MOTOR":str(f/"motor"),"CLOCK_KEYS":str(f/"keys"),"CLOCK_PACTL":str(f/"no-audio-program")}
        app=try_app.App([exe,"timer"],env=env)
        # Stopwatch loads on first visit; its entire original synthetic record
        # is present before that visit, and no action changes it.
        record=app.run/"clock-stopwatch";record.write_bytes(watch)
        def waits():
            return [int(x) for x in log.read_bytes().split(b"\n")[:-1]] if log.exists() else []
        def until(check):
            end=time.monotonic()+6
            while time.monotonic()<end:
                if check():return
                assert app.process.poll() is None
                time.sleep(.005)
            raise AssertionError((w,h,waits()))
        def quiet():
            before=(waits(),app.pixels())
            time.sleep(.65)
            assert before==(waits(),app.pixels()) and not timers.exists()
        def press(name,old,expected=None):
            n=len(waits())
            app.send(1,try_app.KEYS[name],1);app.send(1,try_app.KEYS[name],0)
            until(lambda: len(waits())>n and waits()[-1]==-1 and
                  (app.pixels()!=old if expected is None else app.pixels()==expected))
            return app.pixels()
        try:
            until(lambda: waits() and waits()[-1]==-1 and (app.run/"menu-dim").exists())
            timer=app.pixels();quiet()
            stopwatch=press("r1",timer);quiet()
            press("l1",stopwatch,expected=timer);quiet()
            app.send(1,try_app.KEYS["b"],1);app.send(1,try_app.KEYS["b"],0)
            assert app.process.wait(5)==0
            assert record.read_bytes()==watch and (f/"clock.tsv").read_bytes()==settings
            assert (f/"wakealarm").read_bytes()==b"0\n" and not timers.exists() and not (f/"sound").exists()
            print(f"PASS {w}x{h}: three 650ms quiet observations, exact page restoration, no timerfd, unchanged original fixtures")
        finally:
            if app.process.poll() is None:app.process.terminate();app.process.wait(5)
            app.end()
