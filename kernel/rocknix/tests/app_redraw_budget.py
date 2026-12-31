"""Matched ordinary app redraw budget support, using the existing bounded trace runner."""
import hashlib
import importlib.util
import os
from pathlib import Path
import shlex
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[3]

def check_guest(at,flags,source,env,scenarios,budget):
    cc=os.environ.get("BIRD_Q8_CC");qemu=os.environ.get("BIRD_Q8_QEMU")
    if not cc or not qemu:
        print("SKIP: optional matched ARM64 dispatch budget needs BIRD_Q8_CC/BIRD_Q8_QEMU")
        return
    assert "clang version 19.1.7" in subprocess.check_output([*shlex.split(cc),"--version"],text=True)
    assert "version 10.0.13" in subprocess.check_output([qemu,"--version"],text=True)
    spec=importlib.util.spec_from_file_location("action_trace",ROOT/"tools/cloud/check-launcher-actions.py")
    trace=importlib.util.module_from_spec(spec);spec.loader.exec_module(trace)
    guest=at/"guest"
    subprocess.run([*shlex.split(cc),*flags,"-static","-fno-pie","-no-pie",*source,"-o",guest],check=True)
    marks=trace.marker_addresses(os.environ.get("BIRD_Q8_NM","nm"),guest)
    # Existing trace runner inherits these explicit original fixture paths.
    env={**env,"KIT_LANGUAGE":"en"}
    os.environ.update({k:env[k] for k in ("KIT_WORDS","KIT_LAYOUT","KIT_LAYOUT_STYLE","KIT_LANGUAGE")})
    measured={}
    for kind,strict_cut in scenarios:
        rows=[]
        # None measures the same actual route twice, with no invented
        # old implementation or required optimization.
        modes=("new","new") if strict_cut is None else ("old","new")
        for run, mode in enumerate(modes):
            raw=at/f"{kind}-{run}.raw";traced=at/f"{kind}-{run}-trace.raw"
            plain=subprocess.run([qemu,guest,kind,mode,raw],capture_output=True,check=True,timeout=90)
            (count,_),stdout=trace.stream_trace([qemu,"-one-insn-per-tb","-d","exec,nochain",guest,kind,mode,traced],marks)
            assert stdout==plain.stdout and traced.read_bytes()==raw.read_bytes()
            rows.append((count,raw.read_bytes()))
        assert rows[0][1]==rows[1][1]
        print(f"{kind}: guest dispatches {rows[0][0]} -> {rows[1][0]}, pixels_sha256={hashlib.sha256(rows[1][1]).hexdigest()}",flush=True)
        if strict_cut is None:
            assert rows[1][0]==rows[0][0]
        elif strict_cut:
            assert rows[1][0]<rows[0][0]
        else:
            assert rows[1][0]<=rows[0][0]
        measured[kind]=rows[1][0]
    if "--measure" not in sys.argv:
        expected={key:int(n) for key,n in (line.split("\t") for line in budget.read_text().splitlines() if line and not line.startswith("#"))}
        assert expected.keys()==measured.keys() and all(measured[k]<=expected[k] for k in expected)
