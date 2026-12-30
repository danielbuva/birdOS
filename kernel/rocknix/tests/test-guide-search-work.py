#!/usr/bin/env python3
"""Q6d: local Guide lookup title identity and path-format count."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
CC=shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform!="linux":
    print("SKIP: native guide lookup needs Linux and compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-guide-search-work-") as tmp:
    temp=Path(tmp)
    exe=temp/"guide"
    subprocess.run([CC,"-std=gnu11","-O2","-ffunction-sections","-fdata-sections",
                    "-Wl,--gc-sections","-I",ROOT/"apps/kit","-I",ROOT/"tools/phone",
                    Path(__file__).with_name("guide-search-work-host.c"),"-o",exe],check=True)
    folder=temp/"original"
    folder.mkdir()
    for i in range(10000):
        (folder/f"Other Game {i:05d}.txt").touch()
    (folder/"Original Quest.txt").touch()
    (folder/"Original Quest.md").touch()
    (folder/"Original Quest").mkdir()
    subprocess.run([exe,folder],check=True,timeout=20)

    # At 1008 folder bytes the directory name fits the original PATH
    # limit, while the two extension-bearing names do not.
    folder=temp/"long"
    folder.mkdir()
    while len(str(folder))<1008:
        room=1008-len(str(folder))
        assert room>=2
        size=min(180,room-1)
        if room-size==2:
            size-=1
        folder=folder/("a"*size)
        folder.mkdir()
    assert len(str(folder))==1008
    (folder/"Original Quest.txt").touch()
    (folder/"Original Quest.md").touch()
    (folder/"Original Quest").mkdir()
    subprocess.run([exe,folder,"long"],check=True,timeout=20)

    roms=temp/"roms"/"GB"
    shelf=temp/"media"/"READ"/"Guides"
    (shelf/"GB").mkdir(parents=True)
    roms.mkdir(parents=True)
    game=roms/"Original Quest.gb"
    game.touch()
    game.with_suffix(".txt").write_text("Original beside guide.")
    (shelf/"Original Quest.md").write_text("Original shelf guide.")
    (shelf/"GB"/"Original Quest.txt").write_text("Original system guide.")
    subprocess.run([exe,"local",game,temp/"media"],check=True,timeout=20)
