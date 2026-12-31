#!/usr/bin/env python3
"""Q9a: actual Picture redraw cost, exact native pixels and optional guest dispatch budget."""
import importlib.util
import hashlib
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
HERE=Path(__file__).parent
CC=shutil.which("clang") or shutil.which("gcc")
if not CC or sys.platform!="linux":
    print("SKIP: Picture redraw fixture needs Linux and a compiler")
    sys.exit(77)
FLAGS=["-std=gnu11","-O1","-DKIT_PICTURE_LIST","-ffunction-sections","-fdata-sections","-Wl,--gc-sections","-I",KIT]
SOURCE=[HERE/"picture-redraw-work-host.c",KIT/"bird-kit.c",KIT/"qrcodegen.c"]

with tempfile.TemporaryDirectory(prefix="bird-picture-redraw-") as tmp:
    at=Path(tmp);words=at/"words"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
    env={**os.environ,"KIT_WORDS":str(words),"KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")}
    for w,h in ((720,480),(640,480),(720,720)):
        flags=([f'-DBIRD_CONTRACT_HEADER="{HERE/"square-display-contract.h"}"'] if h==720 else [] if w==720 else
               [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"'])
        exe=at/f"{w}-{h}"
        subprocess.run([CC,*FLAGS,*flags,*SOURCE,"-o",exe],check=True)
        for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
            subprocess.run([exe],env={**env,"KIT_LANGUAGE":lang},check=True,timeout=20)
    cc=os.environ.get("BIRD_Q8_CC");qemu=os.environ.get("BIRD_Q8_QEMU")
    if not cc or not qemu:
        print("SKIP: optional matched ARM64 dispatch budget needs BIRD_Q8_CC/BIRD_Q8_QEMU")
        sys.exit(0)
    assert "clang version 19.1.7" in subprocess.check_output([*shlex.split(cc),"--version"],text=True)
    assert "version 10.0.13" in subprocess.check_output([qemu,"--version"],text=True)
    spec=importlib.util.spec_from_file_location("action_trace",ROOT/"tools/cloud/check-launcher-actions.py")
    trace=importlib.util.module_from_spec(spec);spec.loader.exec_module(trace)
    guest=at/"guest"
    subprocess.run([*shlex.split(cc),*FLAGS,"-static","-fno-pie","-no-pie",*SOURCE,"-o",guest],check=True)
    marks=trace.marker_addresses(os.environ.get("BIRD_Q8_NM","nm"),guest)
    env["KIT_LANGUAGE"]="en"
    # trace runner inherits the environment; set only the explicit synthetic paths.
    os.environ.update({k:env[k] for k in ("KIT_WORDS","KIT_LAYOUT","KIT_LAYOUT_STYLE","KIT_LANGUAGE")})
    measured={}
    for kind in ("page","game"):
        rows=[]
        for mode in ("old","new"):
            raw=at/f"{kind}-{mode}.raw";traced=at/f"{kind}-{mode}-trace.raw"
            plain=subprocess.run([qemu,guest,kind,mode,raw],capture_output=True,check=True,timeout=90)
            (count,_),stdout=trace.stream_trace([qemu,"-one-insn-per-tb","-d","exec,nochain",guest,kind,mode,traced],marks)
            assert stdout==plain.stdout and traced.read_bytes()==raw.read_bytes()
            rows.append((count,raw.read_bytes()))
        assert rows[0][1]==rows[1][1] and rows[1][0]<rows[0][0]
        measured[kind]=rows[1][0]
        print(f"{kind}: guest dispatches {rows[0][0]} -> {rows[1][0]}, pixels_sha256={hashlib.sha256(rows[1][1]).hexdigest()}")
    budget=HERE/"picture-redraw-budgets.tsv"
    if "--measure" not in sys.argv:
        expected={key:int(n) for key,n in (line.split("\t") for line in budget.read_text().splitlines() if line and not line.startswith("#"))}
        assert expected.keys()==measured.keys() and all(measured[k]<=expected[k] for k in expected)
