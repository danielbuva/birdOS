#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CA9b: original WonderSwan PSG audio and independent period/routing checks."""
import argparse
import concurrent.futures
import hashlib
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

FIX=Path(__file__).resolve().parent/"conformance"/"ca9-audio"
sys.path.insert(0,str(FIX))
from build import CASES, make, name
from oracle import check,expected_period

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--assembler",default="as");ap.add_argument("--objcopy",default="objcopy")
    ap.add_argument("--mednafen",type=Path);ap.add_argument("--exe-sha256")
    ap.add_argument("--fixture-only",action="store_true");ap.add_argument("--out",type=Path)
    ap.add_argument("--jobs",type=int,choices=(1,2,3,4),default=1)
    ns=ap.parse_args()
    tools=[shutil.which(ns.assembler),shutil.which(ns.objcopy)]
    if not all(tools): print("SKIP: GNU assembler and objcopy unavailable");return 77
    assembler,objcopy=map(lambda p:str(Path(p).resolve()),tools)
    for tool in (assembler,objcopy):
        version=subprocess.check_output([tool,"--version"],text=True).splitlines()[0]
        if "2.44" not in version: print("SKIP: GNU binutils 2.44 requested;",version);return 77
    exe=None
    if ns.mednafen or ns.exe_sha256:
        if not ns.mednafen or not ns.exe_sha256:ap.error("provide executable and its exact SHA-256")
        exe=ns.mednafen.resolve(strict=True)
        assert hashlib.sha256(exe.read_bytes()).hexdigest()==ns.exe_sha256
    if ns.out:ns.out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="bird-ca9-audio-") as tmp:
        work=Path(tmp);inputs=[]
        for case in CASES:
            stem=name(case)
            a=make(case,work/(stem+"-a"),assembler,objcopy)
            b=make(case,work/(stem+"-b"),assembler,objcopy)
            assert a==b and len(a)==131072
            rom=work/(stem+(".wsc" if case[0] else ".ws"));rom.write_bytes(a)
            if ns.out:(ns.out/rom.name).write_bytes(a)
            print(stem,hashlib.sha256(a).hexdigest(),"expected lag",expected_period(case,48000))
            inputs.append((case,rom))
        print("HOST PASS:",len(inputs),"original independent two-folder cartridge builds")
        if ns.fixture_only:return 0
        if exe is None:print("SKIP: SHA-pinned native Mednafen unavailable");return 77
        # Reuse CA6's public CLI WAV reader rather than duplicate it.
        spec=importlib.util.spec_from_file_location("mednafen_capture",FIX.parent/"ca6-audio"/"adapter.py")
        adapter=importlib.util.module_from_spec(spec);spec.loader.exec_module(adapter)
        def run(item):
            case,rom=item
            folder=work/(name(case)+"-capture");folder.mkdir()
            rate,channels,pcm=adapter.capture(exe,rom,folder)
            return name(case),check(case,rate,channels,pcm)
        count=0
        with concurrent.futures.ThreadPoolExecutor(max_workers=ns.jobs) as pool:
            for scene,(n,stats) in pool.map(run,inputs):
                count+=n
                print("NATIVE",scene,n,"frames",stats,flush=True)
        print(f"PASS native stand-in: {len(inputs)} fresh processes, {count} recorded frames, {len(inputs)*24000} checked steady stereo frames")
    return 0

if __name__=="__main__":raise SystemExit(main())
