#!/usr/bin/env python3
"""Actual localized Bluetooth page composition and menu drawing, no services."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
cc=shutil.which("clang")
if sys.platform!="linux" or not cc:
    print("SKIP: Bluetooth page display requires Linux and Clang")
    sys.exit(77)
dev=os.environ.get("BIRD_DBUS_DEV_ROOT")
if dev:
    root=Path(dev)
    common=root/"usr/include/dbus-1.0"
    arch=list((root/"usr/lib").glob("*/dbus-1.0/include"))
    flags=["-I",common,"-I",arch[0]] if (common/"dbus/dbus.h").is_file() and len(arch)==1 else []
else:
    pc=shutil.which("pkg-config")
    result=subprocess.run([pc,"--cflags","dbus-1"],capture_output=True,text=True) if pc else None
    flags=result.stdout.split() if result and not result.returncode else []
if not flags:
    print("SKIP: real DBus development headers unavailable")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-bluetooth-page-") as tmp:
    at=Path(tmp)
    card=at/"card"; page=card/"run/bird/page"
    page.parent.mkdir(parents=True)
    state=card/"storage/bird-data/Bird/state"
    state.mkdir(parents=True)
    (state/"power-mode").write_text("balanced\n")
    (state/"game-language").write_text("on\n")
    langs=card/"storage/bird-data/Bird/languages"
    langs.mkdir(parents=True)
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",langs],check=True)
    producer=at/"producer"
    subprocess.run([cc,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections","-w",
                    *flags,"-I",ROOT/"launcher",HERE/"bluetooth-page-producer-host.c","-o",producer],check=True)
    for width in (720,640):
        extra=[] if width==720 else [
            f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"',
            f'-DBIRD_THEME_HEADER="{ROOT}/devices/rg35xxsp/theme.generated.h"']
        menu=at/f"menu-{width}"
        subprocess.run([cc,"-std=gnu11","-O2","-w",*extra,HERE/"bluetooth-page-menu-host.c","-o",menu],check=True)
        for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
            words="-" if lang=="en" else langs/(lang+".birdlang")
            for on,count,selectable,long_name in ((0,4,3,0),(1,6,4,0),(1,6,4,1)):
                subprocess.run([producer,words,str(on),page,str(long_name)],check=True,timeout=10)
                original=page.read_bytes()
                # When using the film root, a language-file path is presented
                # relative to the synthetic card, never a host data path.
                menuwords="-" if lang=="en" else "/storage/bird-data/Bird/languages/"+lang+".birdlang"
                subprocess.run([menu,card,menuwords,str(count),str(selectable),str(long_name)],check=True,timeout=10)
                assert page.read_bytes()==original
print("PASS three ordinary localized Bluetooth page states at both widths, ten languages")
