#!/usr/bin/env python3
"""V3c: actual Free Games entry with original generated metadata only."""
from pathlib import Path
import subprocess
import sys
from app_first_picture_budget import ROOT, check_first_picture

def prepare(at):
    catalog=at/"original.tsv"
    rows=[(system,name,"1","0"*64,"MIT",name,"Original creator","https://example.invalid/original","-")
          for system,name in (("GB","Original One.gb"),("GB","Original Two.gb"),("GBC","Original Three.gbc"))]
    catalog.write_text("".join("\t".join(row)+"\n" for row in rows))
    with (at/"games-catalog.h").open("w") as header:
        subprocess.run([sys.executable,"-B",ROOT/"apps/games/pack.py",catalog],stdout=header,check=True)
    roms=at/"original-roms";roms.mkdir()
    def verify():
        assert not list(roms.iterdir())
    return ["-I",at,"-I",ROOT/"tools/phone"],[roms],verify

check_first_picture("games",[Path(__file__).with_name("games-first-picture-host.c")],prepare=prepare)
