#!/usr/bin/env python3
"""AB1/AB5: launch-only row existence across ordinary repository app manifests."""
from pathlib import Path
import os
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: native compiler and Linux required")
    sys.exit(77)

with tempfile.TemporaryDirectory(prefix="bird-launch-row-") as temp:
    at = Path(temp)
    # Compile the actual owning TU, but only call the static row helper.
    # Tuple fixture is never executed or accessed.
    (at/"content-tuples.h").write_text('{ "x", "x", "x", "retroarch", "x", "x" },\n'
                                     '{ "Ports", "ports", "portmaster", "bash", "Ports", "Ports" },\n')
    exe = at/"row"
    flags = ["-std=gnu11","-O2","-ffunction-sections","-fdata-sections",
             "-Wl,--gc-sections","-I",at,"-I",ROOT/"tools/system",HERE/"app-launch-row-host.c"]
    subprocess.run([cc,*flags,"-o",exe],check=True,timeout=90)
    compiler = shlex.split(os.environ.get("BIRD_Q8_CC",""))
    qemu = os.environ.get("BIRD_Q8_QEMU")
    guest = at/"row-arm64"
    if compiler and qemu:
        assert "clang version 19.1.7" in subprocess.check_output([*compiler,"--version"],text=True)
        assert "version 10.0.13" in subprocess.check_output([qemu,"--version"],text=True)
        subprocess.run([*compiler,*flags,"-static","-o",guest],check=True,timeout=90)
    def compare(fixture,word):
        out = subprocess.check_output([exe,fixture,word],text=True,timeout=10)
        if compiler and qemu:
            assert subprocess.check_output([qemu,guest,fixture,word],text=True,timeout=10)==out
        return list(map(int,out.split()))
    total = [0]*6
    manifests = routes = 0
    for app in sorted((ROOT/"apps").rglob("app.tsv")):
        lines = app.read_bytes().splitlines()
        if any(x.startswith(b"menu\t") for x in lines):
            continue
        # Ordinary suffix shape produced by app.py; not a package or trust test.
        lines += [b"size\t4096",b"sha256\t"+b"0"*64]
        rows = [x.split(b"\t") for x in lines if x.startswith(b"row\t")]
        if not rows:
            continue
        manifests += 1
        fixture = at/"app.tsv"
        fixture.write_bytes(b"\n".join(lines)+b"\n")
        for row in rows:
            assert len(row) in (3,4)
            word = row[3].decode() if len(row)==4 else ""
            actual = compare(fixture,word)
            assert len(actual)==6
            total = [x+y for x,y in zip(total,actual)]
            routes += 1
    assert manifests and routes and total[1] < total[0] and total[3] < total[2]
    print(f"PASS {routes} ordinary rows in {manifests} manifests: visits {total[0]}->{total[1]}, "
          f"copied+NUL bytes {total[2]}->{total[3]}, matching rows examined {total[4]}->{total[5]}")

    # One original maximal-row shape: first, middle and last all resolve.
    fixture = at/"eight.tsv"
    body = ["birdapp\t1","id\toriginal","number\t1","name\tOriginal","start\tscreen\tbin/original"]
    body += [f"row\ttools\tORIGINAL {i}\titem-{i}" for i in range(8)]
    body += ["size\t4096","sha256\t"+"0"*64]
    fixture.write_text("\n".join(body)+"\n")
    for n in (0,3,7):
        original, observed, _, _, old_matches, match = compare(fixture,f"item-{n}")
        assert original==15 and observed==6+n and old_matches==8 and match==n+1
    print("PASS original eight-row first/middle/last; no actual package launch"+("; ARM64 matches host" if compiler and qemu else ""))
