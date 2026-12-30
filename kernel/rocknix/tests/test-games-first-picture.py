#!/usr/bin/env python3
"""Q6h: actual Free Games entry from harmless generated catalogue metadata."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
CC=shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform!="linux":
    print("SKIP: native catalogue entry needs Linux and compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-games-first-") as tmp:
    temp=Path(tmp)
    catalog=temp/"original.tsv"
    rows=[(system,name,"1","0"*64,"MIT",name,"Original creator","https://example.invalid/original","-")
          for system,name in (("GB","Original One.gb"),("GB","Original Two.gb"),("GBC","Original Three.gbc"))]
    catalog.write_text("".join("\t".join(row)+"\n" for row in rows))
    with (temp/"games-catalog.h").open("w") as header:
        subprocess.run([sys.executable,"-B",ROOT/"apps/games/pack.py",catalog],stdout=header,check=True)
    roms=temp/"original-roms"
    roms.mkdir()
    exe=temp/"games"
    subprocess.run([CC,"-std=gnu11","-O2","-ffunction-sections","-fdata-sections",
                    "-Wl,--gc-sections","-I",KIT,"-I",temp,"-I",ROOT/"tools/phone",
                    Path(__file__).with_name("games-first-picture-host.c"),
                    KIT/"bird-kit.c",KIT/"qrcodegen.c","-o",exe],check=True)
    subprocess.run([exe,roms],check=True,timeout=10)
    assert not list(roms.iterdir())
