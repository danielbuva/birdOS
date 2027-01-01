#!/usr/bin/env python3
"""AD4/5: real Battery's ordinary passive pages, fake gauge/journals/panel."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
KIT = ROOT/"apps/kit"
cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: native Battery test requires Linux and a compiler")
    sys.exit(77)
sys.dont_write_bytecode=True
sys.path.insert(0,str(KIT))
import try_app

T=1760000000
boot="0a1b2c3d"
battery="".join(f"a {boot} {i*300} {T+i*300} {90-i} d\n" for i in range(25))
titles=("Original Alpha","Original Beta")
plays="".join(f"g {boot} {i*3600} {T+i*3600} /storage/roms/GB/{title}.gb\n"
              f"e {boot} {(i+1)*3600} {T+(i+1)*3600} 0\n" for i,title in enumerate(titles))
with tempfile.TemporaryDirectory(prefix="bird-battery-idle-") as temp:
    at=Path(temp)
    words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    for w,h,device in ((720,480,None),(640,480,"rg35xxsp"),(720,720,"rgcubexx")):
        try_app.W,try_app.H=w,h
        f=at/f"fixture-{w}x{h}";f.mkdir()
        (f/"battery-log").write_text(battery);(f/"play-log").write_text(plays)
        (f/"capacity").write_text("63\n");(f/"status").write_text("Discharging\n")
        exe=f/"battery"
        flags=[] if not device else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/{device}/bird-device-contract.h"']
        subprocess.run([cc,"-std=gnu11","-O2",*flags,"-I",KIT,ROOT/"apps/battery/battery.c",
                        KIT/"bird-kit.c",KIT/"qrcodegen.c",HERE/"battery-idle-poll-host.c",
                        HERE/"app-idle-poll-host.c","-Wl,--wrap=poll,--wrap=open","-o",exe],check=True)
        env={"BIRD_BATTERY_SYS":str(f),"BIRD_BATTERY_STATE":str(f),"BIRD_BATTERY_EPOCH":str(T+7200),
             "KIT_DIM_AFTER":"300","KIT_WORDS":str(words),"KIT_LANGUAGE":"en","HOME":str(f)}
        qlog=f/"queries";plog=f/"polls"
        report=subprocess.check_output([exe,"report"],env={**os.environ,**env,
                "BIRD_BATTERY_QUERY_LOG":str(f/"report-queries")},text=True,timeout=5)
        for title in titles:
            assert f"title\t3600\t12\t/storage/roms/GB/{title}.gb" in report,report
        app=try_app.App([exe],env={**env,"BIRD_BATTERY_QUERY_LOG":str(qlog),"BIRD_IDLE_POLL_LOG":str(plog)})
        def lines(path):
            return path.read_bytes().split(b"\n")[:-1] if path.exists() else []
        def waits():
            return [int(n) for n in lines(plog)]
        def queries():
            return lines(qlog)
        def until(check, app=app):
            end=time.monotonic()+6
            while time.monotonic()<end:
                if check():return
                assert app.process.poll() is None
                time.sleep(.005)
            raise AssertionError((w,h,waits(),queries()))
        def quiet():
            old=(waits(),queries(),app.pixels())
            time.sleep(.65)
            assert (waits(),queries(),app.pixels())==old
        def press(name, before, finite=False, expected=None):
            n=len(waits())
            app.send(1,try_app.KEYS[name],1);app.send(1,try_app.KEYS[name],0)
            until(lambda: len(waits())>n and (waits()[-1]>1000 if finite else waits()[-1]==-1)
                  and (app.pixels()!=before if expected is None else app.pixels()==expected))
            return app.pixels()
        initial_queries=[b"battery-log",b"play-log",b"capacity",b"status"]
        try:
            until(lambda: waits() and waits()[-1]>1000 and (app.run/"menu-dim").exists())
            assert queries()==initial_queries,queries()
            now=app.pixels()
            day=press("r1",now)
            quiet()
            (f/"capacity").write_text("62\n");(f/"status").write_text("Charging\n")
            quiet()
            assert app.pixels()==day and queries()==initial_queries
            games=press("r1",day)
            quiet()
            moved=press("down",games)
            press("up",moved,expected=games)
            quiet()
            assert queries()==initial_queries
            returned=press("r1",games,finite=True)
            assert returned!=now and queries()==initial_queries+[b"capacity",b"status"],queries()
            fresh=try_app.App([exe],env={**env,"BIRD_BATTERY_QUERY_LOG":str(f/"fresh-queries"),
                                       "BIRD_IDLE_POLL_LOG":str(f/"fresh-polls")})
            try:
                until(lambda: fresh.pixels()==returned,app=fresh)
                fresh.send(1,try_app.KEYS["b"],1);fresh.send(1,try_app.KEYS["b"],0)
                assert fresh.process.wait(5)==0
            finally:
                if fresh.process.poll() is None:fresh.process.terminate();fresh.process.wait(5)
                fresh.end()
            app.send(1,try_app.KEYS["b"],1);app.send(1,try_app.KEYS["b"],0)
            assert app.process.wait(5)==0
            assert (f/"battery-log").read_text()==battery and (f/"play-log").read_text()==plays
            print(f"PASS {w}x{h}: four 650ms quiet observations, exact list/refresh pictures, only one gauge read pair on return")
        finally:
            if app.process.poll() is None:app.process.terminate();app.process.wait(5)
            app.end()
