#!/usr/bin/env python3
"""V2: ordinary Choices movements versus full repaint in every language."""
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
with tempfile.TemporaryDirectory(prefix="bird-choices-tall-") as tmp:
    work=Path(tmp);card=work/"card"
    languages=card/"storage/bird-data/Bird/languages"
    languages.mkdir(parents=True)
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",languages],check=True)
    catalog=work/"catalog.h"
    subprocess.run([sys.executable,"-B",HERE/"made-up-library.py",catalog],check=True)
    folder=ROOT/"devices/rgcubexx"
    before={p.relative_to(card):p.read_bytes() for p in card.rglob("*") if p.is_file()}
    exe=work/"choices"
    subprocess.run([cc,"-std=gnu11","-O1","-w",f'-DBIRD_CATALOG_HEADER="{catalog}"',
                    f'-DBIRD_CONTRACT_HEADER="{folder/"bird-device-contract.h"}"',
                    f'-DBIRD_THEME_HEADER="{folder/"theme.generated.h"}"',
                    HERE/"choices-tall-move-host.c","-o",exe],check=True)
    subprocess.run([exe,card],check=True,timeout=180)
    assert {p.relative_to(card):p.read_bytes() for p in card.rglob("*") if p.is_file()}==before
