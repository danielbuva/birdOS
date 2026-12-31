#!/usr/bin/env python3
"""V3a: isolated first Home paint, matched guest dispatches and profile pixels."""
import hashlib
import importlib.util
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).parent
cc=os.environ.get("BIRD_Q8_CC")
qemu=os.environ.get("BIRD_Q8_QEMU")
if not cc or not qemu:
    print("SKIP: first picture needs matched ARM64 Clang/LLD and QEMU-user")
    sys.exit(77)
assert "clang version 19.1.7" in subprocess.check_output([*shlex.split(cc),"--version"],text=True)
assert "version 10.0.13" in subprocess.check_output([qemu,"--version"],text=True)
spec=importlib.util.spec_from_file_location("action_trace",ROOT/"tools/cloud/check-launcher-actions.py")
trace=importlib.util.module_from_spec(spec);spec.loader.exec_module(trace)
measure="--measure" in sys.argv
served="--served-page" in sys.argv
wifi="--wifi-page" in sys.argv
assert not (served and wifi)
budget=HERE/("wifi-page-first-picture-budgets.tsv" if wifi else "bluetooth-page-first-picture-budgets.tsv" if served else "launcher-first-picture-budgets.tsv")
expected={} if measure else {
    name:tuple(map(int,values)) for name,*values in
    (line.split("\t") for line in budget.read_text().splitlines() if line and not line.startswith("#"))
}
observed={}
with tempfile.TemporaryDirectory(prefix="bird-first-picture-") as tmp:
    at=Path(tmp)
    for width,height,device in ((720,480,None),(640,480,"rg35xxsp"),(720,720,"rgcubexx")):
        name=f"{width}x{height}"
        flags=["-std=c11","-O1","-Wno-unused-function","-Wno-unused-variable","-static","-fno-pie","-no-pie"]
        if served:
            flags+=["-DBIRD_FIRST_SERVED_PAGE"]
        if wifi:
            flags+=["-DBIRD_FIRST_WIFI_PAGE"]
        if device:
            folder=ROOT/"devices"/device
            flags += [f'-DBIRD_CONTRACT_HEADER="{folder/"bird-device-contract.h"}"',
                      f'-DBIRD_THEME_HEADER="{folder/"theme.generated.h"}"']
        release=at/"release";profile=at/"profile"
        for binary,extra in ((release,[]),(profile,["-DBIRD_PROFILE"])):
            subprocess.run([*shlex.split(cc),*flags,*extra,HERE/"launcher-first-picture-host.c","-o",binary],check=True)
        plain=at/"plain.raw";painted=at/"profile.raw";traced=at/"trace.raw"
        a=subprocess.run([qemu,release,plain],capture_output=True,check=True,timeout=90)
        p=subprocess.run([qemu,profile,painted],capture_output=True,check=True,timeout=90,text=True)
        m=re.fullmatch(r"pixels=(\d+) visible=(\d+) physical=(\d+) commits=1\n",p.stdout)
        assert m and plain.stat().st_size==width*height*4
        assert plain.read_bytes()==painted.read_bytes()
        marks=trace.marker_addresses(os.environ.get("BIRD_Q8_NM","nm"),release)
        (count,_),stdout=trace.stream_trace([qemu,"-one-insn-per-tb","-d","exec,nochain",release,traced],marks)
        assert stdout==a.stdout and traced.read_bytes()==plain.read_bytes()
        values=(count,*map(int,m.groups()))
        observed[name]=values
        print(f"{name}\t"+"\t".join(map(str,values))+f"\t{hashlib.sha256(plain.read_bytes()).hexdigest()}",flush=True)
        if not measure:
            assert all(v<=limit for v,limit in zip(values,expected[name],strict=True)),(name,values,expected[name])
if not measure:
    assert expected.keys()==observed.keys()
