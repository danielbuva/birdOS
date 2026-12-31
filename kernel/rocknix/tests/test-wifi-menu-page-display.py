#!/usr/bin/env python3
"""E11b: real Wi-Fi display composition and native menu, no transport."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
cc=os.environ.get("CC") or shutil.which("clang") or shutil.which("cc")
if sys.platform!="linux" or not cc:
    print("SKIP: native Linux C compiler required")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-wifi-menu-display-") as tmp:
    at=Path(tmp);card=at/"card";page=card/"run/bird/page"
    page.parent.mkdir(parents=True)
    state=card/"storage/bird-data/Bird/state";state.mkdir(parents=True)
    (state/"power-mode").write_text("balanced\n")
    (state/"game-language").write_text("on\n")
    langs=card/"storage/bird-data/Bird/languages";langs.mkdir(parents=True)
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",langs],check=True)
    producer=at/"producer"
    subprocess.run([cc,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections","-w",
                    "-I",ROOT/"launcher",HERE/"wifi-page-producer-host.c","-o",producer],check=True)
    for w,h,device in ((720,480,None),(640,480,"rg35xxsp"),(720,720,"rgcubexx")):
        flags=[] if device is None else [
            f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/{device}/bird-device-contract.h"',
            f'-DBIRD_THEME_HEADER="{ROOT}/devices/{device}/theme.generated.h"']
        menu=at/f"menu-{w}x{h}"
        subprocess.run([cc,"-std=gnu11","-O2","-w",*flags,HERE/"wifi-page-menu-host.c","-o",menu],check=True)
        for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
            words="-" if lang=="en" else langs/(lang+".birdlang")
            for kind,count in (("saved",6),("heard",6),("current",5)):
                subprocess.run([producer,words,kind,page],check=True,timeout=10)
                original=page.read_bytes()
                menuwords="-" if lang=="en" else "/storage/bird-data/Bird/languages/"+lang+".birdlang"
                subprocess.run([menu,card,menuwords,str(count),kind],check=True,timeout=10)
                assert page.read_bytes()==original
print("PASS 90 ordinary localized real Wi-Fi menu presentations, three sizes, no transport")
