"""Shared V4 isolated ARM64 guest preparation, comparison and RSS budget. """
import hashlib
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).parent
KIT=ROOT/"apps/kit"
def guest_tools():
    names=("BIRD_Q8_CC","BIRD_V4_QEMU","BIRD_V4_KERNEL","BIRD_V4_BUSYBOX","BIRD_V4_CPIO","BIRD_V4_QEMU_DATA")
    if not all(os.environ.get(n) for n in names):
        print("SKIP: matched ARM64 compiler, full-system QEMU, kernel/static BusyBox/cpio/data required")
        sys.exit(77)
    cc=shlex.split(os.environ[names[0]])
    qemu,kernel,busybox,cpio,data=(Path(os.environ[n]).resolve() for n in names[1:])
    def digest(path):
        with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
    assert digest(kernel)=="be89d978265aed1d56dc97edb5b42d3a452e6bb3a474ec386b0e3eb76ea4a448"
    assert digest(busybox)=="7d93682be37cf6ed46699f6fff546b80bf133cf8ec342c2d04bc23387f78bc34"
    assert "version 10.0.13" in subprocess.check_output([qemu,"--version"],text=True)
    assert "clang version 19.1.7" in subprocess.check_output([*cc,"--version"],text=True)
    return cc,qemu,kernel,busybox,cpio,data

def prepare_guest(root,busybox):
    for folder in ("bin","proc","dev","fixture/words","out"):
        (root/folder).mkdir(parents=True)
    shutil.copy(busybox,root/"bin/busybox")
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",root/"fixture/words"],check=True)
    (root/"fixture/layout").write_text("normal\n");(root/"fixture/style").write_text("colour\n")

def run_cases(work,root,cases,toolchain,*,capacity_mib=None):
    cc,qemu,kernel,busybox,cpio,data=toolchain
    # Capacity observation is a separate opt-in measurement, not a V4
    # ceiling change. Only the ordinary 512 MiB path is a peak-RSS gate.
    assert capacity_mib in (None,1024,2048)
    measure="--measure" in sys.argv
    budget=HERE/"first-picture-guest-memory.tsv"
    expected={} if measure else {
        (app,size):(int(kib),digest) for app,size,kib,digest in
        (s.split("\t") for s in budget.read_text().splitlines() if s and not s.startswith("#"))
    }
    init="""#!/bin/busybox sh
set -eu
/bin/busybox --install -s /bin
export PATH=/bin LC_ALL=C KIT_WORDS=/fixture/words KIT_LAYOUT=/fixture/layout KIT_LAYOUT_STYLE=/fixture/style KIT_LANGUAGE=en
mount -t devtmpfs dev /dev
mount -t proc proc /proc
[ "$(uname -m)" = aarch64 ]
echo "BIRD_V4_KERNEL $(uname -m) $(uname -r)"
"""
    if capacity_mib:
        init += """memory() {
  awk -v stage="$1" '/^(MemTotal|MemAvailable|Cached|Shmem|SReclaimable|Slab):/ {
    sub(/:$/, "", $1); print "capacity", stage, $1, $2
  }' /proc/meminfo
}
"""
    for app,size,name,framebytes,args in cases:
        if capacity_mib:
            init += f'echo "CAPACITY_CASE {app} {size} {capacity_mib}"\nmemory before\n'
        args=shlex.join([str(a) for a in args])
        init+=f"""
/bin/{name}-plain {args} /out/plain.raw >/out/plain.txt
[ "$(wc -c </out/plain.raw)" = {framebytes} ]
sum=$(sha256sum /out/plain.raw | cut -d' ' -f1)
for rep in 1 2 3; do
  /bin/{name}-observed {args} /out/observed.raw >/out/observed.txt
  cmp /out/plain.raw /out/observed.raw
  peak=$(sed -n 's/^peak_kib=//p' /out/observed.txt)
  [ "$peak" -gt 0 ]
  echo "BIRD_V4 {app} {size} $rep $peak $sum"
{ '  grep "^capacity " /out/observed.txt' if capacity_mib else '' }
done
"""
        if capacity_mib:
            init += "rm /out/plain.raw /out/plain.txt /out/observed.raw /out/observed.txt\nmemory after\n"
    # Known original data in the initramfs is read-only for these fixtures.
    manifest=[]
    for path in sorted((root/"fixture").rglob("*")):
        if path.is_file():
            with path.open("rb") as f:
                manifest.append(hashlib.file_digest(f,"sha256").hexdigest()+"  /"+str(path.relative_to(root)))
    (root/"fixture.sha256").write_text("\n".join(manifest)+"\n")
    init+='sha256sum -c /fixture.sha256 >/dev/null\necho BIRD_V4_OK\npoweroff -f\n'

    (root/"init").write_text(init);(root/"init").chmod(0o755)
    initrd=work/"initrd"
    with initrd.open("wb") as out:
        files=subprocess.check_output(["find",".","-print0"],cwd=root)
        subprocess.run([cpio,"-0o","-H","newc","--quiet","--owner=0:0"],cwd=root,input=files,stdout=out,check=True)
    result=subprocess.run([qemu,"-L",data,"-M","virt","-accel","tcg","-cpu","cortex-a53","-smp","1","-m",str(capacity_mib or 512),
                            "-nic","none","-nographic","-no-reboot","-kernel",kernel,"-initrd",initrd,
                            "-append","console=ttyAMA0 quiet panic=-1"],stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=180)
    print(result.stdout,flush=True)
    assert result.returncode==0 and "BIRD_V4_OK" in result.stdout and "BIRD_V4_KERNEL aarch64 6.12.117+deb13-cloud-arm64" in result.stdout
    observed={}
    for app,size,num,kib,sha in re.findall(r"^BIRD_V4 ([a-z-]+) (\d+x\d+) (\d+) (\d+) ([a-f0-9]{64})\r?$",result.stdout,re.M):
        observed.setdefault((app,size),[]).append((int(num),int(kib),sha))
    assert set(observed)=={(app,size) for app,size,*_ in cases}
    for key,rows in observed.items():
        assert [r[0] for r in rows]==[1,2,3] and len({r[2] for r in rows})==1
        peak=max(r[1] for r in rows);sha=rows[0][2]
        print(f"{key[0]}\t{key[1]}\t{peak}\t{sha}",flush=True)
        if not measure:
            limit,want=expected[key]
            assert sha==want,(key,rows,expected[key])
            if capacity_mib is None:
                assert peak<=limit,(key,rows,expected[key])
            else:
                print(f"capacity {key[0]} {key[1]} instrumented peak {peak} KiB; original 512 MiB ceiling {limit} KiB")

    if not measure:assert observed.keys() <= expected.keys()
    return observed, result.stdout


def check_app_memory(app,source,extra=(),prepare=None):
    toolchain=guest_tools()
    cc,_,_,busybox,_,_=toolchain
    with tempfile.TemporaryDirectory(prefix="bird-v4-app-") as tmp:
        work=Path(tmp);root=work/"root"
        prepare_guest(root,busybox)
        at=root/"fixture"
        fixture_flags,fixture_args,verify=prepare(at) if prepare else ([],[],lambda:None)
        guest_args=["/fixture/"+str(Path(a).relative_to(at)) for a in fixture_args]
        cases=[]
        for width,height,device in ((720,480,None),(640,480,"rg35xxsp"),(720,720,"rgcubexx")):
            size=f"{width}x{height}";name=f"{app}-{size}"
            flags=["-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                   "-I",KIT,"-static","-fno-pie","-no-pie","-DBIRD_FIRST_PICTURE",*extra,*fixture_flags]
            if device:
                flags+=[f'-DBIRD_CONTRACT_HEADER="{ROOT/"devices"/device/"bird-device-contract.h"}"']
            for suffix,add in (("plain",[]),("observed",["-DBIRD_GUEST_PEAK_RSS"])):
                subprocess.run([*cc,*flags,*add,*source,KIT/"bird-kit.c",KIT/"qrcodegen.c",
                                "-o",root/"bin"/f"{name}-{suffix}"],check=True)
            cases.append((app,size,name,width*height*4,guest_args))
        run_cases(work,root,cases,toolchain)
        verify()
