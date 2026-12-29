#!/usr/bin/env python3
"""Actual frontend settings and the ordinary one-record write on a fake card."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/"apps/kit"))
from try_app import png
p=argparse.ArgumentParser()
p.add_argument("--shots",type=Path)
a=p.parse_args()
with tempfile.TemporaryDirectory(prefix="bird-independent-controls-") as tmp:
    work=Path(tmp);card=work/"card"
    state=card/"storage/bird-data/Bird/state";state.mkdir(parents=True)
    legacy={"button-layout":b"gamecube\n","button-style":b"colour\n","sample-preference":b"original\n"}
    for name,value in legacy.items():(state/name).write_bytes(value)
    languages=card/"storage/bird-data/Bird/languages";languages.mkdir()
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",languages],check=True)
    exe=work/"controls"
    subprocess.run([os.environ.get("CC","clang"),"-std=gnu11","-O1","-w","-o",exe,
                    Path(__file__).with_name("independent-controls-host.c")],check=True)
    result=subprocess.run([exe,card,work],timeout=30)
    if a.shots:
        a.shots.mkdir(parents=True,exist_ok=True)
        for f in work.glob("*.raw"):png(a.shots/(f.stem+".png"),f.read_bytes())
    for name,value in legacy.items():assert (state/name).read_bytes()==value,name
    if not result.returncode:
        assert (state/"button-controls").read_bytes()==b"1 swap-both nes purple\n"
        assert not (state/"button-controls.new").exists()
    sys.exit(result.returncode)
