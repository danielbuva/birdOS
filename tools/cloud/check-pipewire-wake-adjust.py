#!/usr/bin/env python3
"""Actual pinned PipeWire quantum-growth adjustment on ARM64.

Use an AArch64 compiler and optionally BIRD_PIPEWIRE_RUNNER for QEMU-user.
No live audio server, devices, or timing claims.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shlex
import subprocess
import tarfile
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
LOCKED="21f8e48f8cd0eaf9ade514c5088c267317d2e99c947277841a8480e721147e23"
BASE="1990b4e9cbee9f4fbe0e922c42c34ea1665ff63cd7476640687d197c497bf4e2"
TRIAL="b9aa5f67d486cfdbab379459b08e122a21502225e6890cd9da1a6f0bbcca4a0c"


def oracle(work,source,cc,expected,candidate):
    data=source.read_bytes()
    if hashlib.sha256(data).hexdigest()!=expected:
        raise ValueError("unexpected prepared ALSA source")
    text=data.decode()
    start=text.index("static int update_time(")
    a=text.index("\tif (diff < 0)\n",start)
    b=text.index("\n\n",a)
    (work/"wake-expression.inc").write_text(text[a:b]+"\n")
    exe=work/"oracle"
    subprocess.run([cc,"-std=c11","-O2","-Wall","-Wextra","-Werror","-static",
                    "-I",str(work),*(["-DBIRD_CANDIDATE"] if candidate else []),
                    str(HERE/"pipewire-wake-adjust-check.c"),"-o",str(exe)],check=True)
    runner=shlex.split(os.environ.get("BIRD_PIPEWIRE_RUNNER",""))
    subprocess.run([*runner,str(exe)],check=True,timeout=30)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("--cc",default="aarch64-linux-gnu-gcc")
    a=p.parse_args()
    with a.archive.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=LOCKED:
            raise ValueError("not locked PipeWire 1.6.12")
    with tempfile.TemporaryDirectory(prefix="bird-pipewire-wake-") as td:
        work=Path(td)
        with tarfile.open(a.archive,"r:bz2") as f:
            f.extractall(work,filter="data")
        tree=work/"pipewire-1.6.12"
        for name in ("pipewire-alloca.patch","pipewire-midi.patch","pipewire-tables.patch"):
            with (ROOT/"tools/system"/name).open("rb") as patch:
                subprocess.run(["patch","-p1","--fuzz=0"],cwd=tree,stdin=patch,check=True)
        source=tree/"spa/plugins/alsa/alsa-pcm.c"
        oracle(work,source,a.cc,BASE,False)
        with (ROOT/"tools/system/pipewire-wake-adjust.patch").open("rb") as patch:
            subprocess.run(["patch","-p1","--fuzz=0"],cwd=tree,stdin=patch,check=True)
        oracle(work,source,a.cc,TRIAL,True)


if __name__=="__main__":
    main()
