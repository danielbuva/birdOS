#!/usr/bin/env python3
"""Actual hosted Add to page on a fictional catalog, no editor or game launched."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
p=argparse.ArgumentParser()
p.add_argument("--shots",type=Path)
a=p.parse_args()
with tempfile.TemporaryDirectory(prefix="bird-add-to-first-") as tmp:
    work=Path(tmp)
    header=work/"made-up.h"
    subprocess.run([sys.executable,"-B",Path(__file__).with_name("made-up-library.py"),
                    header,work/"same.catalog"],check=True)
    langs=work/"languages"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",langs],check=True)
    binary=work/"host"
    subprocess.run([os.environ.get("CC","clang"),"-std=gnu11","-O1","-Wall","-Wextra","-Werror",
                    "-Wno-unused-function","-Wno-unused-variable",f'-DBIRD_CATALOG_HEADER="{header}"',f'-DBIRD_TEST_LANGUAGES="{langs}"',
                    "-o",binary,Path(__file__).with_name("add-to-first-host.c")],check=True)
    env=dict(os.environ)
    if a.shots:
        a.shots.mkdir(parents=True,exist_ok=True)
        env["BIRD_SHOTS"]=str(a.shots.resolve())
    sys.exit(subprocess.run([binary],env=env,timeout=60).returncode)
