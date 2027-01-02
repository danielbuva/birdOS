#!/usr/bin/env python3
"""Original GBA audio channels with independent timing and route witnesses."""
import argparse
import hashlib
import math
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

FIX = Path(__file__).resolve().parent / "conformance/gba-audio"
sys.path.insert(0, str(FIX))
from adapter import run

# (name, audible side, exact period in seconds); no dependency on emulator constants.
# PSG pulse: 131072/(2048-N), wave: 65536/(2048-N).
# 7-bit noise: 127 feedback steps at 524288/(2*2**(3+1)).
# Direct Sound: 4 signed bytes at 2**24/(65536-reload) samples/s.
CASES = (("silent", "none", 0), ("pulse1", "left", 1/512),
         ("pulse2", "right", 1/1024), ("wave", "both", 1/512),
         ("noise-short", "left", 127/16384),
         ("fifo-a", "left", 4/4096), ("fifo-b", "right", 4/8192), ("fifo-stereo", "split", (4/4096,4/8192)))


def cmd(args, folder):
    return subprocess.check_output([str(x) for x in args], cwd=folder, timeout=60)


def build(clang, lld, folder, mode):
    for n in ("sound.c", "start.S", "rom.ld"):
        shutil.copyfile(FIX/n, folder/n)
    flags = ["--target=armv4t-none-eabi", "-mcpu=arm7tdmi", "-marm"]
    cmd([clang,*flags,"-std=c11","-O2","-ffreestanding","-fno-builtin",f"-DTONE={mode}","-c","sound.c","-o","sound.o"],folder)
    cmd([clang,*flags,"-c","start.S","-o","start.o"],folder)
    cmd([lld,"--oformat=binary","-T","rom.ld","start.o","sound.o","-o","raw.gba"],folder)
    raw=bytearray((folder/"raw.gba").read_bytes())
    assert len(raw)>=192 and raw[0xb2]==0x96 and raw[4:0xa0]==bytes(156)
    raw[0xbd]=(-0x19-sum(raw[0xa0:0xbd]))&255
    assert (sum(raw[0xa0:0xbe])+0x19)&255==0
    raw+=bytes(-len(raw)%0x10000)
    return bytes(raw)


def ac(data):
    mean=sum(data)/len(data)
    return [x-mean for x in data]


def rms(data): return math.sqrt(sum(x*x for x in data)/len(data))


def corr(data,lag):
    a,b=data[:-lag],data[lag:]
    return sum(x*y for x,y in zip(a,b))/math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))


def check(name, side, period, rate, fps, pcm):
    assert 59<fps<61 and 8000<=rate<=192000 and len(pcm)%2==0
    assert abs(len(pcm)//2-120*rate/fps)<rate*0.04
    channels=[ac(pcm[i::2][-int(rate/2):]) for i in range(2)]
    levels=[rms(x) for x in channels]
    print(f" {rate:.1f} Hz sample rate, {len(pcm)//2} stereo frames; AC RMS L/R={levels[0]:.2f}/{levels[1]:.2f}",end="")
    if side=="none":
        assert max(levels)<5
        print(); return
    active=[0,1] if side in ("both","split") else [0 if side=="left" else 1]
    if len(active)==1:
        assert levels[1-active[0]]<max(5,levels[active[0]]/30), (name,"route",levels)
    elif side=="both":
        assert channels[0]==channels[1], (name,"stereo symmetry")
    for i in active:
        assert levels[i]>5
        expected=rate*(period[i] if side=="split" else period)
        best=max((corr(channels[i],lag),lag) for lag in range(max(1,round(expected)-2),round(expected)+3))
        print(f" expected lag={expected:.3f}, observed={best[1]}, corr={best[0]:.4f}",end="")
        assert best[0]>0.82 and abs(best[1]-expected)<=2, (name,best,expected)
        assert corr(channels[i],max(1,round(expected/2)))<0.78, (name,"half period")
    print()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--clang",default=os.environ.get("BIRD_GBA_CLANG","clang-19"))
    p.add_argument("--lld",default=os.environ.get("BIRD_GBA_LLD","ld.lld-19"))
    p.add_argument("--core",type=Path)
    p.add_argument("--core-sha256")
    p.add_argument("--fixture-only",action="store_true")
    ns=p.parse_args()
    if bool(ns.core)!=bool(ns.core_sha256): p.error("provide --core and --core-sha256 together")
    if ns.core:
        ns.core=ns.core.resolve(strict=True)
        if hashlib.sha256(ns.core.read_bytes()).hexdigest()!=ns.core_sha256: p.error("core SHA mismatch")
    paths=[shutil.which(t) for t in (ns.clang,ns.lld)]
    if not all(paths): print("SKIP: LLVM19.1.7 needed"); return 77
    clang,lld=map(os.path.abspath,paths)
    for t in (clang,lld):
        v=cmd([t,"--version"],FIX).decode().splitlines()[0]
        if "19.1.7" not in v: print("SKIP: exact tool version required",v); return 77
    with tempfile.TemporaryDirectory(prefix="bird-gba-audio-") as d:
        for n,(name,side,period) in enumerate(CASES):
            folders=[Path(d)/f"{n}-{i}" for i in range(2)]
            for f in folders:f.mkdir()
            a,b=[build(clang,lld,f,n) for f in folders]
            assert a==b and len(a)==65536
            print(name,hashlib.sha256(a).hexdigest(),side,period,flush=True)
            if ns.core:
                rate,fps,pcm=run(ns.core,a)
                check(name,side,period,rate,fps,pcm)
                rate2,fps2,pcm2=run(ns.core,b)
                check(name,side,period,rate2,fps2,pcm2)
                assert (rate,fps,pcm)==(rate2,fps2,pcm2), (name,"independent native reinitializations differ")
    if not ns.core and not ns.fixture_only:
        print("SKIP: supply native core"); return 77
    return 0

if __name__=="__main__": sys.exit(main())
