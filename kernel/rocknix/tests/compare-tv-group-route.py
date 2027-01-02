#!/usr/bin/env python3
"""Matched positive ARM64 TV group selection first-picture comparison.
Run with pinned Clang/LLD 19.1.7 and QEMU user 10.0.13.
Pass two app.c versions; all other inputs are from the same checkout.
"""
import argparse
import hashlib
import importlib.util
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

parser=argparse.ArgumentParser()
parser.add_argument("--repo",type=Path,required=True)
parser.add_argument("--baseline-app",type=Path,required=True)
parser.add_argument("--candidate-app",type=Path,required=True)
parser.add_argument("--fixture",type=Path,required=True)
parser.add_argument("--cc",default=os.environ.get("BIRD_Q8_CC"),required=not os.environ.get("BIRD_Q8_CC"))
parser.add_argument("--qemu",default=os.environ.get("BIRD_Q8_QEMU"),required=not os.environ.get("BIRD_Q8_QEMU"))
parser.add_argument("--nm",default="nm")
args=parser.parse_args()
root=args.repo.resolve()
fixture=args.fixture.resolve()
cc=shlex.split(args.cc)
qemu=str(Path(args.qemu).resolve())
assert "clang version 19.1.7" in subprocess.check_output([*cc,"--version"],text=True)
assert "version 10.0.13" in subprocess.check_output([qemu,"--version"],text=True)
kit=root/"apps/kit"
spec=importlib.util.spec_from_file_location("trace",root/"tools/cloud/check-launcher-actions.py")
trace=importlib.util.module_from_spec(spec);spec.loader.exec_module(trace)
with tempfile.TemporaryDirectory(prefix="bird-tv-group-route-") as tmp:
    work=Path(tmp)
    words=work/"words"
    subprocess.run(["python3","-B",root/"generate-launcher-menu.py","--languages",words],check=True)
    (work/"layout").write_text("normal\n");(work/"style").write_text("colour\n")
    (work/"empty").mkdir()
    raw=work/"route.raw"
    matched={}
    for kind,src in (("base",args.baseline_app),("candidate",args.candidate_app)):
        exe=work/"route"
        cmd=[*cc,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
             f'-DTV_APP_SOURCE="{src.resolve()}"',"-static","-fno-pie","-no-pie","-fuse-ld=lld"]
        for d in (kit,root/"apps/tv",root/"apps/radio",root/"launcher",root/"tools/phone"):
            cmd.extend(("-I",str(d)))
        cmd.extend(map(str,(fixture,kit/"bird-kit.c",kit/"qrcodegen.c",root/"apps/tv/list.c",root/"apps/tv/guide.c",root/"apps/radio/radio-player.c",root/"apps/radio/radio-data.c")))
        subprocess.run([*cmd,"-o",exe],check=True)
        marks=trace.marker_addresses(args.nm,exe)
        cases={str(g):[str(g)] for g in (1,2,3,4,5,8)}
        cases.update(all=["-1"],search=["-1","Original"])
        for key,case in cases.items():
            run=["./route",*case]
            env={"LC_ALL":"C","TZ":"UTC0","KIT_WORDS":"words","KIT_LAYOUT":"layout",
                 "KIT_LAYOUT_STYLE":"style","KIT_LANGUAGE":"en"}
            raw.unlink(missing_ok=True)
            plain=subprocess.check_output([qemu,*run],env=env,cwd=work)
            pixels=raw.read_bytes();assert len(pixels)==720*480*4
            raw.unlink()
            (count,_),stdout=trace.stream_trace([qemu,"-one-insn-per-tb","-d","exec,nochain",*run],marks,env=env,cwd=work)
            assert plain==stdout and raw.read_bytes()==pixels
            digest=hashlib.sha256(pixels).hexdigest()
            if kind=="base":
                matched[key]=(count,pixels)
            else:
                base,past=matched[key]
                assert past==pixels
                print(f"{key}: {base} -> {count}, pixels_sha256={digest}",flush=True)
