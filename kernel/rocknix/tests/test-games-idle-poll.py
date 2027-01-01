#!/usr/bin/env python3
"""X6: ordinary Free Games home idle polls from original generated metadata."""
from pathlib import Path
import subprocess
import sys
import tempfile
from app_idle_poll import ROOT,check_idle

def prepare(at):
    folder=at/"roms";folder.mkdir()
    def verify():
        assert not list(folder.iterdir())
    return {"BIRD_ROMS":str(folder),"BIRD_CHANGED":""},verify

with tempfile.TemporaryDirectory(prefix="bird-games-idle-catalog-") as tmp:
    at=Path(tmp)
    rows=[(system,name,"1","0"*64,"MIT",name,"Original creator","https://example.invalid/original","-")
          for system,name in (("GB","Original One.gb"),("GB","Original Two.gb"),("GBC","Original Three.gbc"))]
    catalog=at/"original.tsv"
    catalog.write_text("".join("\t".join(row)+"\n" for row in rows))
    with (at/"games-catalog.h").open("w") as out:
        subprocess.run([sys.executable,"-B",ROOT/"apps/games/pack.py",catalog],stdout=out,check=True)
    check_idle([Path(__file__).with_name("games-idle-poll-host.c")],
               extra=["-I",at,"-I",ROOT/"tools/phone"],prepare=prepare)
