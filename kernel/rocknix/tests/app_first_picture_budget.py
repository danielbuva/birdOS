"""V3: actual app entry to first wait, using an embedded canvas fixture.

Uninstrumented marked dispatches and separately instrumented shared kit canvas
pixel writes; explicitly instrumented app-owned direct copies are separate.
No panel copy or physical timing.
"""
import hashlib
import json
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
KIT=ROOT/"apps/kit"

def check_first_picture(app,source,extra=(),prepare=None,*,fixture_timezone=None,fixture_rasters=None):
    if "--guest-memory" in sys.argv:
        from guest_memory_runner import check_app_memory
        return check_app_memory(app,source,extra,prepare)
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
    syscalls="--syscalls" in sys.argv
    if syscalls:
        from app_syscall_counts import syscall_parser
        assert app in {"notes","shortcuts","games","game-menu","licenses","files-scan"}, "no ordinary call-count fixture"
        call_budget=HERE/"first-picture-syscall-budgets.json"
        call_expected={} if measure else json.loads(call_budget.read_text())[app]
        # The full-system V4 inventory already pins these exact original pixels.
        call_hashes={size:digest for key,size,kib,digest in
                     (line.split("\t") for line in (HERE/"first-picture-guest-memory.tsv").read_text().splitlines()
                      if line and not line.startswith("#")) if key==app}
        # Newly acquired views can have a separately reviewed reference hash.
        if not measure and app=="files-scan":
            call_hashes={size:entry["sha256"] for size,entry in call_expected.items()}
    budget=HERE/f"{app}-first-picture-budgets.tsv"
    expected={} if measure or syscalls else {
        name:tuple(map(int,values)) for name,*values in
        (line.split("\t") for line in budget.read_text().splitlines() if line and not line.startswith("#"))
    }
    measured={}
    with tempfile.TemporaryDirectory(prefix="bird-app-first-picture-") as tmp:
        at=Path(tmp);words=at/"words"
        subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
        (at/"layout").write_text("normal\n");(at/"style").write_text("colour\n")
        # The prepared V3 fixture can pin its locale/timezone and bounded guest
        # environment without altering the separate V4/X4 acquisition fixtures.
        env=dict(os.environ)
        if fixture_timezone is not None and not syscalls:
            env={key:os.environ[key] for key in ("PATH","LD_LIBRARY_PATH") if key in os.environ}
            env.update(LC_ALL="C",LANG="C",TZ=fixture_timezone,PYTHONDONTWRITEBYTECODE="1")
        env.update(KIT_WORDS=str(words),KIT_LAYOUT=str(at/"layout"),
                   KIT_LAYOUT_STYLE=str(at/"style"),KIT_LANGUAGE="en")
        # A fixture may prepare its own original read-only data/compiler inputs.
        # These are outside the marked app interval, and checked after all runs.
        fixture_flags,fixture_args,verify = prepare(at) if prepare else ([],[],lambda:None)
        for width,height,device in ((720,480,None),(640,480,"rg35xxsp"),(720,720,"rgcubexx")):
            name=f"{width}x{height}"
            flags=["-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                   "-I",KIT,"-static","-fno-pie","-no-pie","-DBIRD_FIRST_PICTURE",*extra,*fixture_flags]
            if device:
                flags += [f'-DBIRD_CONTRACT_HEADER="{ROOT/"devices"/device/"bird-device-contract.h"}"']
            release=at/"release";profile=at/"profile"
            for binary,profile_flags in ((release,[]),(profile,["-DKIT_FIRST_PICTURE_PIXELS"])):
                subprocess.run([*shlex.split(cc),*flags,*profile_flags,*source,
                                KIT/"bird-kit.c",KIT/"qrcodegen.c","-o",binary],check=True)
            plain=at/"plain.raw";painted=at/"profile.raw";traced=at/"trace.raw"
            a=subprocess.run([qemu,release,*fixture_args,plain],capture_output=True,check=True,timeout=90,env=env)
            p=subprocess.run([qemu,profile,*fixture_args,painted],capture_output=True,check=True,timeout=90,text=True,env=env)
            m=re.fullmatch(r"pixels=(\d+)\n(?:direct_pixels=(\d+)\n)?",p.stdout)
            assert m and plain.stat().st_size==width*height*4
            assert plain.read_bytes()==painted.read_bytes()
            marks=trace.marker_addresses(os.environ.get("BIRD_Q8_NM","nm"),release)
            (count,_),stdout=trace.stream_trace([qemu,"-one-insn-per-tb","-d","exec,nochain",release,*fixture_args,traced],marks,env=env)
            assert stdout==a.stdout and traced.read_bytes()==plain.read_bytes()
            if syscalls:
                (combined,calls),stdout=trace.stream_trace(
                    [qemu,"-one-insn-per-tb","-d","exec,nochain","-strace",release,*fixture_args,traced],
                    marks,env=env,parser=syscall_parser(trace))
                assert combined==count and stdout==a.stdout and traced.read_bytes()==plain.read_bytes()
                print(f"{app} {name} calls "+json.dumps(calls,sort_keys=True),flush=True)
                if name in call_hashes:
                    assert hashlib.sha256(plain.read_bytes()).hexdigest()==call_hashes[name]
                else:
                    assert measure and app=="files-scan"
                if not measure:
                    wanted={k:v for k,v in call_expected[name].items() if k!="sha256"}
                    assert calls==wanted,(app,name,calls,wanted)
            values=(count,int(m[1]))+((int(m[2]),) if m[2] is not None else ())
            measured[name]=values
            digest=hashlib.sha256(plain.read_bytes()).hexdigest()
            print(f"{name}\t"+"\t".join(map(str,values))+f"\t{digest}",flush=True)
            if fixture_rasters is not None and not syscalls and not measure:
                assert digest==fixture_rasters[name],(app,name,digest)
            if not measure and not syscalls:
                assert all(v<=limit for v,limit in zip(values,expected[name],strict=True)),(name,values,expected[name])
        verify()
    if not measure:
        assert (call_expected if syscalls else expected).keys()==measured.keys()
    if syscalls and not (measure and app=="files-scan"):
        assert call_hashes.keys()==measured.keys()
