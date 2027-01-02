#!/usr/bin/env python3
"""Q9p: actual Terminal dirty-row work compared to a full redraw reference."""
from pathlib import Path
import os
import runpy
import shutil
import subprocess
import sys
import tempfile

from app_redraw_budget import check_guest

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
KIT=ROOT/"apps/kit"
helpers=runpy.run_path(str(HERE/"test-terminal-native-ordinary.py"))
d=helpers["pinned_sources"]()
cc=shutil.which("cc")
if not cc:
    print("SKIP: native C compiler required")
    sys.exit(77)
scenarios=tuple((f"{size}-{change}",True)
                for size in ("large","small") for change in ("char","line","cursor"))
# Ordinary dense and decorated output plus scrollback; keep the established
# guest budget entrypoints unchanged.
native_scenarios=scenarios+tuple((f"{size}-{change}",None)
                for size in ("large","small") for change in ("dense","decorated","scroll"))
with tempfile.TemporaryDirectory(prefix="bird-terminal-redraw-") as temp:
    work=Path(temp)
    sources=helpers["prepare"](work,d)
    flags=["-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
           "-I",work,"-I",work/"libvterm/include","-I",work/"libvterm/src","-I",KIT,"-lutil"]
    source=[HERE/"terminal-native-ordinary-host.c",KIT/"bird-kit.c",KIT/"qrcodegen.c",*sources]
    words=work/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (work/"layout").write_text("normal\n");(work/"style").write_text("colour\n")
    env={**os.environ,"KIT_WORDS":str(words),"KIT_LAYOUT":str(work/"layout"),
         "KIT_LAYOUT_STYLE":str(work/"style"),"KIT_LANGUAGE":"en"}
    for width,height,device in ((720,480,None),(640,480,"rg35xxsp"),(720,720,"rgcubexx")):
        size=([f'-DBIRD_CONTRACT_HEADER="{ROOT/"devices"/device/"bird-device-contract.h"}"'] if device else [])
        exe=work/f"host-{width}x{height}"
        subprocess.run([cc,*flags,*size,*source,"-o",exe],check=True)
        for kind,_ in native_scenarios:
            old,new=work/"old.raw",work/"new.raw"
            for mode,out in (("old",old),("new",new)):
                subprocess.run([exe,kind,mode,out],env=env,check=True,timeout=30)
            assert new.stat().st_size==width*height*4 and old.read_bytes()==new.read_bytes(),(width,height,kind)
    print("PASS 36 ordinary native full-vs-dirty-row raster comparisons, no shell",flush=True)
    check_guest(work,flags,source,env,scenarios,HERE/"terminal-redraw-budgets.tsv")
