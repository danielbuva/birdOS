#!/usr/bin/env python3
"""Actual default menu footer geometry and badge work, on an original card."""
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
with tempfile.TemporaryDirectory(prefix="bird-default-footer-") as tmp:
    work=Path(tmp);card=work/"card"
    languages=card/"storage/bird-data/Bird/languages"
    languages.mkdir(parents=True)
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",languages],check=True)
    exe=work/"footer"
    subprocess.run([os.environ.get("CC","clang"),"-std=gnu11","-O1","-w","-o",exe,
                    Path(__file__).with_name("default-footer-host.c")],check=True)
    result=subprocess.run([exe,card,work])
    if a.shots:
        a.shots.mkdir(parents=True,exist_ok=True)
        for f in work.glob("*.raw"):png(a.shots/(f.stem+".png"),f.read_bytes())
    sys.exit(result.returncode)
