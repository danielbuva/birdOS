#!/usr/bin/env python3
"""Q6f: local Notes entry's required ordinary read-only preparation."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
CC=shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform!="linux":
    print("SKIP: native Notes entry needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-notes-first-") as tmp:
    temp=Path(tmp)
    folder=temp/"notes"/"GB"
    folder.mkdir(parents=True)
    original=b"First original note.\nSecond original note.\n"
    p=folder/"Original.txt"
    p.write_bytes(original)
    exe=temp/"notes-host"
    subprocess.run([CC,"-std=gnu11","-O2","-ffunction-sections","-fdata-sections",
                    "-Wl,--gc-sections","-I",KIT,"-I",ROOT/"tools/phone",
                    Path(__file__).with_name("notes-first-picture-host.c"),
                    KIT/"bird-kit.c",KIT/"qrcodegen.c","-o",exe],check=True)
    subprocess.run([exe,folder.parent],check=True,timeout=10)
    assert p.read_bytes()==original and sorted(x.name for x in folder.iterdir())==["Original.txt"]
