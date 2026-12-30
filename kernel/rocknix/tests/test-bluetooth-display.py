#!/usr/bin/env python3
"""The actual standalone Bluetooth drawing code without any service."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
cc=shutil.which("clang") or shutil.which("gcc")
if sys.platform!="linux" or not cc:
    print("SKIP: native Bluetooth display requires Linux and a compiler")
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
    print("SKIP: DBus development headers unavailable; BIRD_DBUS_DEV_ROOT may name their extracted package")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-bluetooth-display-") as tmp:
    narrow=ROOT/"devices/rg35xxsp/bird-device-contract.h"
    contracts=[(720,[])]
    if narrow.is_file():
        contracts.append((640,[f'-DBIRD_CONTRACT_HEADER="{narrow}"']))
    for width,extra in contracts:
        exe=Path(tmp)/f"host-{width}"
        subprocess.run([cc,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections","-w",
                        *flags,*extra,"-I",ROOT/"launcher",Path(__file__).with_name("bluetooth-display-host.c"),"-o",exe],check=True)
        # Deliberately no DBus linker library: the program cannot reference a bus function.
        subprocess.run([exe],check=True,timeout=20)
