#!/usr/bin/env python3
"""Ordinary emulator list words through the real screen with a made-up card."""
import argparse
import json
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
from try_app import App
p=argparse.ArgumentParser()
p.add_argument("--shots",type=Path)
a=p.parse_args()
if a.shots: a.shots.mkdir(parents=True,exist_ok=True)
def ready(app,old=None):
    end=time.monotonic()+4
    while app.process.poll() is None and time.monotonic()<end:
        f=app.pixels()
        if any(f[435*720*4:469*720*4]) and f!=old:
            time.sleep(.15)
            return app.pixels()
        time.sleep(.03)
    raise AssertionError("list did not draw")

require_kit(os.environ.get("CC", "cc"))
with tempfile.TemporaryDirectory(prefix="bird-emulator-words-") as tmp:
    work=Path(tmp); langs=work/"languages"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",langs],check=True)
    exe=work/"bird-ask"
    subprocess.run([os.environ.get("CC","cc"),"-std=gnu11","-O1","-Wall","-Wextra","-Werror",
                    "-o",exe,KIT/"bird-ask.c",KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm"],check=True)
    data=work/"data"; release=work/"release"
    packs=data/"Bird/runtime/v1/packs"; packs.mkdir(parents=True)
    (packs/"arcade.birdpack").write_bytes(b"original sample")
    (packs.parent.parent/"v1.build.json").write_text(json.dumps({"packs":{"arcade":[],"ds":[],"portmaster-runtime":[]}}))
    (release/"update").mkdir(parents=True)
    (release/"update/parts.tsv").write_text("arcade\tSample A\nds\tSample B\nportmaster-runtime\tSample C\n")
    cmdline=work/"cmdline";cmdline.write_text("bird_release=v1\n")
    def snapshot():
        return {str(f.relative_to(data)):f.read_bytes() for f in data.rglob("*") if f.is_file()}
    original=snapshot()
    # Compare the real screen's row region with a separately rendered full
    # label via the same installed helper, with no updater invocation.
    failures=[]
    for lang in ("","de","es","fr","it","ja","ko","pt","ru","zh"):
        env={"HOME":str(work),"KIT_WORDS":str(langs),"KIT_LANGUAGE":lang,"BIRD_DATA":str(data),
             "BIRD_REAL_DATA":str(data),"BIRD_CMDLINE":str(cmdline),"BIRD_ASK":str(exe)}
        app=App([sys.executable,"-B",ROOT/"tools/system/emulators.py",release],env=env)
        try:
            first=ready(app)
            if a.shots: app.shot(a.shots/f"initial-{lang or 'en'}.png")
            app.press("down")
            selected=ready(app,first)
            app.press("a")
            marked=ready(app,selected)
            if a.shots: app.shot(a.shots/f"marked-{lang or 'en'}.png")
            app.press("b")
        finally:
            assert app.end()==0
        ref=App([exe],env=env,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL)
        try:
            ref.process.stdin.write(b"list\tADD OR DELETE EMULATORS\tA CHOOSE   X ADD 1   B BACK\t1\tSample A\tON CARD\tSample B\tSELECTED\tSample C\tNOT INSTALLED\n")
            ref.process.stdin.flush();expected=ready(ref)
            ref.press("b");ref.process.stdin.close()
        finally:
            assert ref.end()==0
        # Three list rows only; hints are independent U2 work.
        if marked[80*720*4:212*720*4]!=expected[80*720*4:212*720*4]:
            failures.append(lang or "en")
        assert snapshot()==original
    print("actual status rows checked: 10; mismatches:",failures)
    assert not failures
