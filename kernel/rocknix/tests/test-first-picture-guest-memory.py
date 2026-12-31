#!/usr/bin/env python3
"""V4a: full ARM64 Linux guest peak RSS at first picture; no device or OS startup."""
from pathlib import Path
import subprocess
import sys
import tempfile
from guest_memory_runner import ROOT,HERE,KIT,guest_tools,prepare_guest,run_cases

toolchain=guest_tools()
cc,_,_,busybox,_,_=toolchain
cases=[]
with tempfile.TemporaryDirectory(prefix="bird-v4-memory-") as tmp:
    work=Path(tmp);root=work/"root"
    prepare_guest(root,busybox)
    for app in (("wifi-page",) if "--wifi-page" in sys.argv else ("bluetooth-page",) if "--served-page" in sys.argv else ("menu","calculator")):
        for width,height,device in ((720,480,None),(640,480,"rg35xxsp"),(720,720,"rgcubexx")):
            size=f"{width}x{height}";name=f"{app}-{size}"
            flags=["-O1","-static","-fno-pie","-no-pie"]
            if app in ("menu","bluetooth-page","wifi-page"):
                flags+=["-std=c11","-Wno-unused-function","-Wno-unused-variable"]
                source=[HERE/"launcher-first-picture-host.c"]
                if app=="bluetooth-page":flags+=["-DBIRD_FIRST_SERVED_PAGE"]
                if app=="wifi-page":flags+=["-DBIRD_FIRST_WIFI_PAGE"]
            else:
                flags+=["-std=gnu11","-ffunction-sections","-fdata-sections","-Wl,--gc-sections","-I",KIT,"-DBIRD_FIRST_PICTURE"]
                source=[HERE/"calculator-first-picture-host.c",KIT/"bird-kit.c",KIT/"qrcodegen.c"]
            if device:
                folder=ROOT/"devices"/device
                flags+=[f'-DBIRD_CONTRACT_HEADER="{folder/"bird-device-contract.h"}"']
                if app in ("menu","bluetooth-page","wifi-page"):flags+=[f'-DBIRD_THEME_HEADER="{folder/"theme.generated.h"}"']
            for suffix,extra in (("plain",[]),("observed",["-DBIRD_GUEST_PEAK_RSS"])):
                subprocess.run([*cc,*flags,*extra,*source,"-o",root/"bin"/f"{name}-{suffix}"],check=True)
            cases.append((app,size,name,width*height*4,[]))
    run_cases(work,root,cases,toolchain)
