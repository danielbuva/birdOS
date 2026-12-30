#!/usr/bin/env python3
"""Q6g: actual ordinary Shortcut app opening, read-only original record."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
CC=shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform!="linux":
    print("SKIP: native shortcut entry needs Linux and compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-shortcuts-first-") as tmp:
    temp=Path(tmp)
    state=temp/"state"
    state.mkdir()
    data=b"hold select\nsave r1\n"
    record=state/"shortcuts"
    record.write_bytes(data)
    exe=temp/"shortcut"
    subprocess.run([CC,"-std=gnu11","-O2","-ffunction-sections","-fdata-sections",
                    "-Wl,--gc-sections","-I",KIT,Path(__file__).with_name("shortcuts-first-picture-host.c"),
                    KIT/"bird-kit.c",KIT/"qrcodegen.c","-o",exe],check=True)
    subprocess.run([exe,state],check=True,timeout=10)
    assert record.read_bytes()==data and sorted(p.name for p in state.iterdir())==["shortcuts"]
