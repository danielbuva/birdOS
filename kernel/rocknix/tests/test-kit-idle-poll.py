#!/usr/bin/env python3
"""Q7: dim deadline followed by an indefinite ordinary idle wait."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
CC=shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform!="linux":
    print("SKIP: native host kit poll requires Linux and compiler")
    sys.exit(77)
sys.dont_write_bytecode=True
sys.path.insert(0,str(KIT))
from try_app import App, KEYS

with tempfile.TemporaryDirectory(prefix="bird-kit-idle-poll-") as tmp:
    temp=Path(tmp)
    exe=temp/"idle"
    log=temp/"polls"
    subprocess.run([CC,"-std=gnu11","-O2","-I",KIT,
                    Path(__file__).with_name("kit-idle-poll-host.c"),
                    KIT/"bird-kit.c",KIT/"qrcodegen.c","-Wl,--wrap=poll","-o",exe],check=True)
    app=App([exe],env={"KIT_DIM_AFTER":"300","BIRD_IDLE_POLL_LOG":str(log)})
    try:
        def polls():
            return [int(n) for n in log.read_text().splitlines()] if log.exists() else []
        end=time.monotonic()+5
        while True:
            seen=polls()
            if app.process.poll() is not None:
                raise AssertionError("fake panel app exited early")
            if seen and seen[-1]==-1 and (app.run/"menu-dim").exists():
                break
            assert time.monotonic()<end,(seen,app.light.read_text())
            time.sleep(.005)
        assert any(0<=n<=300 for n in seen),seen
        # First dim has happened; don't poll procfs or send a button to
        # observe the quiet phase. Read only the test-owned poll trace.
        time.sleep(.65)
        assert polls()==seen,(seen,polls())
        app.send(1,KEYS["b"],1)
        app.send(1,KEYS["b"],0)
        assert app.process.wait(5)==0
        print(f"PASS {len(seen)} poll calls until dim then indefinite wait; no new calls in 650ms")
    finally:
        if app.process.poll() is None:
            app.process.terminate()
            app.process.wait(5)
        app.end()
