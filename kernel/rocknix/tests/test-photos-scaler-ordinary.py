#!/usr/bin/env python3
"""AC2/3/5: actual Photos scaler, exact positive RGB/rotation and matched budgets."""
from pathlib import Path
import importlib.util
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
PHOTOS = ROOT/"apps/photos"
SOURCE = HERE/"photos-scaler-ordinary-host.c"
common = ["-std=gnu11","-O2","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
          "-Wl,--wrap=malloc,--wrap=calloc"]
cc = shutil.which("clang") or shutil.which("gcc")
cross = shlex.split(os.environ.get("BIRD_Q8_CC",""))
qemu = os.environ.get("BIRD_Q8_QEMU")
guest_memory = "--guest-memory" in sys.argv
if guest_memory:
    from guest_memory_runner import guest_tools, prepare_guest
    toolchain = guest_tools()
    cross, system_qemu, kernel, busybox, cpio, data = toolchain
elif not cc or sys.platform!="linux":
    print("SKIP: Linux and native compiler required")
    sys.exit(77)

budget = []
for line in (HERE/"photos-scaler-dispatch-budgets.tsv").read_text().splitlines():
    if line and not line.startswith("#"):
        args, limit, *result = line.split("\t")
        budget.append((args.split(),int(limit),result))

def check_result(out,args,expected=None):
    fields = out.split() if isinstance(out,str) else out.decode().split()
    assert len(fields)==8,fields
    if expected is not None:
        assert fields[:5]==expected,(args,fields,expected)
    w,h,bw,bh,orientation,turn=map(int,args[:6])
    side=(orientation>4)^(turn&1)
    ow,oh=map(int,fields[:2])
    if side:ow,oh=oh,ow
    expected_allocations = (0,0) if (w,h)==(ow,oh) else (2,18*ow)
    assert (int(fields[5]),int(fields[6]))==expected_allocations,(args,fields,expected_allocations)
    return fields

def cross_build(exe):
    subprocess.run([*cross,*common,"-I",PHOTOS,"-static","-fno-pie","-no-pie",
                    f"-fmacro-prefix-map={ROOT}=/birdos-test-fixture-checkout/calibrated-root",
                    f"-fmacro-prefix-map={PHOTOS}=/birdos-test-fixture-checkout/calibrated-root/apps/photos",
                    SOURCE,PHOTOS/"scale.c","-o",exe],check=True,timeout=90)

def capacity(work,exe):
    # Reuse the V4 verified guest inputs. Same original process fixture, not
    # a project boot or a device, and no new workflow or existing ceiling change.
    root=work/"root";prepare_guest(root,busybox)
    shutil.copy(exe,root/"bin/scaler")
    cases=[("720 480 720 480 1 0",2896),("720 480 360 240 1 0",1872),
           ("1 720 1 480 1 0",788),("360 240 640 480 1 0 720 480",1744)]
    init="""#!/bin/busybox sh
set -eu
/bin/busybox --install -s /bin
export PATH=/bin LC_ALL=C
mount -t devtmpfs dev /dev
mount -t proc proc /proc
[ "$(uname -m)" = aarch64 ]
"""
    for i,(args,_) in enumerate(cases):
        init+=f'for n in 1 2 3; do\n  echo "SCALE_RSS {i} $n $(/bin/scaler {args})"\ndone\n'
    init+="echo SCALE_OK\npoweroff -f\n"
    (root/"init").write_text(init);(root/"init").chmod(0o755)
    initrd=work/"initrd"
    with initrd.open("wb") as out:
        subprocess.run([cpio,"-0o","-H","newc","--quiet","--owner=0:0"],cwd=root,
                       input=subprocess.check_output(["find",".","-print0"],cwd=root),stdout=out,check=True)
    r=subprocess.run([system_qemu,"-L",data,"-M","virt","-accel","tcg","-cpu","cortex-a53","-smp","1",
        "-m","512","-nic","none","-nographic","-no-reboot","-kernel",kernel,"-initrd",initrd,
        "-append","console=ttyAMA0 quiet panic=-1"],stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=180)
    print(r.stdout,flush=True)
    assert r.returncode==0 and "SCALE_OK" in r.stdout
    rows={}
    for index,rep,result in re.findall(r"^SCALE_RSS (\d+) (\d+) (.*?)\r?$",r.stdout,re.M):
        rows.setdefault(int(index),[]).append(check_result(result,cases[int(index)][0].split()))
    assert set(rows)==set(range(len(cases)))
    for i,(args,limit) in enumerate(cases):
        assert len(rows[i])==3 and len({tuple(x[:5]) for x in rows[i]})==1
        peak=max(int(x[-1]) for x in rows[i])
        assert 0<peak<=limit,(args,peak,limit)
        print(f"{args}: guest peak {peak} KiB <= original {limit} KiB")

with tempfile.TemporaryDirectory(prefix="bird-scaler-ordinary-") as temp:
    work=Path(temp);native=work/"native";arm=work/"arm64"
    if guest_memory:
        cross_build(arm)
        capacity(work,arm)
    else:
        subprocess.run([cc,*common,"-I",PHOTOS,SOURCE,PHOTOS/"scale.c","-o",native],check=True,timeout=90)
        for args,_,expected in budget:
            check_result(subprocess.check_output([native,*args],text=True,timeout=10),args,expected)
        # Every identity orientation x quarter turn, with non-square original
        # data. Also cover each actual screen-sized plane in all orientations.
        count=0
        for w,h,turns in ((17,13,range(4)),(720,480,(0,)),(640,480,(0,)),(720,720,(0,))):
            for o in range(1,9):
                for turn in turns:
                    bw,bh=(h,w) if (o>4)^(turn&1) else (w,h)
                    args=list(map(str,(w,h,bw,bh,o,turn)))
                    check_result(subprocess.check_output([native,*args],text=True,timeout=20),args)
                    count+=1
        print(f"PASS {len(budget)} reference cases and {count} identity EXIF/turn/size exact rasters; scratch allocation counts")
        if cross and qemu:
            assert "clang version 19.1.7" in subprocess.check_output([*cross,"--version"],text=True)
            assert "version 10.0.13" in subprocess.check_output([qemu,"--version"],text=True)
            cross_build(arm)
            spec=importlib.util.spec_from_file_location("trace",ROOT/"tools/cloud/check-launcher-actions.py")
            trace=importlib.util.module_from_spec(spec);spec.loader.exec_module(trace)
            marks=trace.marker_addresses("nm",arm)
            for args,limit,expected in budget:
                (count,_),stdout=trace.stream_trace([qemu,"-one-insn-per-tb","-d","exec,nochain",arm,*args],marks,env=os.environ)
                check_result(stdout,args,expected)
                assert count<=limit,(args,count,limit)
                print(f"{' '.join(args)}: {limit}->{count} dispatches")
            print(f"PASS {len(budget)} actual ARM64 dispatch/raster gates")
