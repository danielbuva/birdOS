#!/usr/bin/env python3
"""Native ordinary editable quick panel test with disposable fake card files."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
p=argparse.ArgumentParser()
p.add_argument("--shots",type=Path)
p.add_argument("--off",action="store_true")
p.add_argument("--look",choices=["fantail"])
a=p.parse_args()
with tempfile.TemporaryDirectory(prefix="bird-quick-edit-") as tmp:
    work=Path(tmp);header=work/"made-up.h";langs=work/"languages"
    subprocess.run([sys.executable,"-B",Path(__file__).with_name("made-up-library.py"),header,work/"same.catalog"],check=True)
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",langs],check=True)
    exe=work/"host"
    subprocess.run([os.environ.get("CC","clang"),"-std=gnu11","-O1","-Wall","-Wextra","-Werror",
                    "-Wno-unused-function","-Wno-unused-variable",f'-DBIRD_CATALOG_HEADER="{header}"',
                    f'-DBIRD_TEST_LANGUAGES="{langs}"',
                    *([] if a.off else ["-DBIRD_EDITABLE_QUICK_PANEL=1"]),
                    *([f'-DBIRD_LOOK="{a.look}/look.h"'] if a.look else []),
                    "-o",exe,Path(__file__).with_name("quick-edit-host.c")],check=True)
    env=dict(os.environ)
    if a.shots:
        a.shots.mkdir(parents=True,exist_ok=True);env["BIRD_SHOTS"]=str(a.shots.resolve())
    subprocess.run([exe],env=env,check=True,timeout=120)
