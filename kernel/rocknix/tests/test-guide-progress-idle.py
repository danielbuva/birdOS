#!/usr/bin/env python3
"""Actual Guide progress on a fake panel, local original child and no network."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
KIT = ROOT / "apps/kit"
cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: Guide progress requires a native compiler and Linux")
    sys.exit(77)
sys.dont_write_bytecode = True
sys.path.insert(0, str(KIT))
import try_app

# Each stage waits for a test-owned command file. Children do not access a service.
script = '''import os, sys, time
from pathlib import Path
assert sys.argv[1:] == ["original", "guide", "fixture"]
folder = Path(os.environ["GUIDE_FIXTURE"])
for stage, output in enumerate((b"pag", b"es 1 4\\n", b"pages 2 4\\n", b"pages 4 4\\n")):
    end = time.monotonic() + 10
    while not (folder / str(stage)).exists():
        assert time.monotonic() < end
        time.sleep(.005)
    sys.stdout.buffer.write(output)
    sys.stdout.buffer.flush()
    (folder / ("sent-" + str(stage))).touch()
(folder / "result").write_bytes(b"Original local guide\\n")
'''

with tempfile.TemporaryDirectory(prefix="bird-guide-progress-") as temp:
    at = Path(temp)
    (at / "get.py").write_text(script)
    words = at / "words"
    subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", words], check=True)
    for w, h, device in ((720,480,None), (640,480,"rg35xxsp"), (720,720,"rgcubexx")):
        try_app.W, try_app.H = w, h
        fixture = at / f"fixture-{w}x{h}"
        fixture.mkdir()
        log = fixture / "polls"
        exe = fixture / "app"
        flags = [] if not device else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/{device}/bird-device-contract.h"']
        subprocess.run([cc,"-std=gnu11","-O2","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                        *flags,"-I",KIT,HERE/"guide-progress-idle-host.c",HERE/"app-idle-poll-host.c",
                        KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm","-Wl,--wrap=poll","-o",exe],check=True)
        app = try_app.App([exe], env={"BIRD_GUIDE_SHARE":str(at),"BIRD_PYTHON":sys.executable,
            "GUIDE_FIXTURE":str(fixture),"KIT_DIM_AFTER":"300","BIRD_IDLE_POLL_LOG":str(log),
            "KIT_WORDS":str(words),"KIT_LANGUAGE":"en"})
        def polls():
            if not log.exists():
                return []
            return [int(n) for n in log.read_bytes().split(b"\n")[:-1]]
        def until(check):
            end = time.monotonic() + 6
            while time.monotonic() < end:
                if check():
                    return
                assert app.process.poll() is None
                time.sleep(.005)
            raise AssertionError((w,h,polls()))
        def quiet():
            seen = polls()
            assert seen and seen[-1] == -1
            time.sleep(.65)
            assert polls() == seen,(seen,polls())
        def send(stage):
            (fixture / str(stage)).touch()
            until(lambda: (fixture / ("sent-" + str(stage))).exists())
        try:
            until(lambda: polls() and polls()[-1] == -1 and (app.run / "menu-dim").exists())
            initial = app.pixels()
            quiet()
            send(0)
            until(lambda: polls()[-1] == -1 and len(polls()) >= 4)
            assert app.pixels() == initial
            quiet()
            def bar(done):
                picture = app.pixels()
                at = (260*w + 50)*4
                active, panel = picture[at:at+4], picture[at+(w-101)*4:at+(w-100)*4]
                if active == panel:
                    return False
                filled = (w-100)*done//4
                expect = active*filled + panel*(w-100-filled)
                return all(picture[(y*w+50)*4:(y*w+w-50)*4] == expect for y in range(260,280))
            send(1)
            until(lambda: bar(1) and polls()[-1] == -1)
            quiet()
            before = app.pixels()
            standby = app.run / "standby.state"
            standby.touch()
            count = len(polls())
            send(2)
            until(lambda: len(polls()) > count and polls()[-1] == -1)
            assert app.pixels() == before
            quiet()
            standby.unlink()
            until(lambda: bar(2) and polls()[-1] == -1)
            quiet()
            send(3)
            assert app.process.wait(5) == 0
            assert (fixture/"result").read_bytes() == b"Original local guide\n"
            print(f"PASS {w}x{h}: five 650ms quiet windows, split line, exact quarter/half bars, simulated standby and complete child")
        finally:
            if app.process.poll() is None:
                app.process.terminate()
                app.process.wait(5)
            app.end()
