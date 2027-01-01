#!/usr/bin/env python3
"""X1: ordinary Choices movements versus established repaint in every language."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).parent
cc=shutil.which(os.environ.get("CC","clang"))
if not cc or sys.platform!="linux":
    print("SKIP: native Choices needs Linux/clang")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-choices-sized-") as tmp:
    work=Path(tmp);card=work/"card"
    languages=card/"storage/bird-data/Bird/languages"
    languages.mkdir(parents=True)
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",languages],check=True)
    catalog=work/"catalog.h"
    subprocess.run([sys.executable,"-B",HERE/"made-up-library.py",catalog],check=True)
    before={p.relative_to(card):p.read_bytes() for p in card.rglob("*") if p.is_file()}
    for name in ("default","rg35xxsp","rgcubexx"):
        folder=ROOT/"devices"/name
        extra=[] if name=="default" else [f'-DBIRD_CONTRACT_HEADER="{folder/"bird-device-contract.h"}"',
                                             f'-DBIRD_THEME_HEADER="{folder/"theme.generated.h"}"']
        exe=work/f"choices-{name}"
        subprocess.run([cc,"-std=gnu11","-O1","-w",f'-DBIRD_CATALOG_HEADER="{catalog}"',
                        *extra,HERE/"choices-tall-move-host.c","-o",exe],check=True)
        subprocess.run([exe,card],check=True,timeout=180)
        assert {p.relative_to(card):p.read_bytes() for p in card.rglob("*") if p.is_file()}==before
