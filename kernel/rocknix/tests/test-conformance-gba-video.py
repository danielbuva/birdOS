#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build six original GBA video scenes twice; verify host writes against geometry."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

FIXTURES = Path(__file__).resolve().parent / "conformance/gba-video"
sys.path.insert(0,str(FIXTURES))
from oracle import expected, decode_state, ppm


def cmd(argv, cwd):
    return subprocess.check_output([str(x) for x in argv],cwd=cwd,timeout=30)


def build(clang,lld,cc,folder,mode,host,qemu=None):
    for name in ("scene.c","start.S","rom.ld"):
        shutil.copyfile(FIXTURES/name,folder/name)
    flags=["--target=armv4t-none-eabi","-mcpu=arm7tdmi","-marm"]
    common=["-std=c11","-O2","-ffreestanding","-fno-builtin",f"-DSCENE={mode}"]
    cmd([clang,*flags,*common,"-c","scene.c","-o","scene.o"],folder)
    cmd([clang,*flags,"-c","start.S","-o","start.o"],folder)
    cmd([lld,"--oformat=binary","-T","rom.ld","start.o","scene.o","-o","raw.gba"],folder)
    raw=bytearray((folder/"raw.gba").read_bytes())
    assert len(raw)>=192 and raw[0xB2]==0x96 and raw[4:0xA0]==bytes(156)
    raw[0xBD]=(-0x19-sum(raw[0xA0:0xBD]))&255
    assert (sum(raw[0xA0:0xBE])+0x19)&255==0
    raw+=bytes(-len(raw)%0x10000)
    capture=None
    if host:
        cmd([cc,"-std=c11","-O2","-DHOST_WITNESS",f"-DSCENE={mode}","scene.c","-o","host-scene"],folder)
        capture=cmd([folder/"host-scene"],folder)
        if qemu:
            cmd([clang,*flags,*common,"-DHOST_WITNESS","-DARM_WITNESS","-c","scene.c","-o","arm-witness.o"],folder)
            cmd([lld,"-static","-e","witness_entry","arm-witness.o","-o","arm-witness"],folder)
            arm=cmd([qemu,"-cpu","arm926",folder/"arm-witness"],folder)
            assert arm==capture,(mode,"ARM32 and native captured writes differ")
    return bytes(raw),capture


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--clang",default=os.environ.get("BIRD_GBA_CLANG","clang-19"))
    ap.add_argument("--lld",default=os.environ.get("BIRD_GBA_LLD","ld.lld-19"))
    ap.add_argument("--cc",default=os.environ.get("CC","cc"))
    ap.add_argument("--qemu-arm",default=os.environ.get("BIRD_GBA_QEMU"),help="optional pinned QEMU 10.0.13 ARM Linux-user stand-in")
    ap.add_argument("--output",type=Path,help="optional new directory for generated ROMs and gold PPMs (not Git)")
    ap.add_argument("--observed",type=Path,help="optional directory of six exact P6 RGB888 screenshots named modeN.ppm")
    ns=ap.parse_args()
    tools=[shutil.which(x) for x in (ns.clang,ns.lld,ns.cc)]
    if not all(tools):
        print("SKIP: LLVM clang/LLD 19.1.7 and a native C compiler required")
        return 77
    clang,lld,cc=map(os.path.abspath,tools)
    for tool in (clang,lld):
        version=cmd([tool,"--version"],FIXTURES).decode().splitlines()[0]
        if "19.1.7" not in version:
            print(f"SKIP: pinned LLVM 19.1.7 required; found {version}")
            return 77
        print(version)
    qemu=None
    if ns.qemu_arm:
        path=shutil.which(ns.qemu_arm)
        if not path:
            print("SKIP: requested QEMU arm stand-in not available")
            return 77
        qemu=os.path.abspath(path)
        version=cmd([qemu,"--version"],FIXTURES).decode().splitlines()[0]
        if "10.0.13" not in version:
            print(f"SKIP: pinned QEMU 10.0.13 required; found {version}")
            return 77
        print(version)
    if ns.output: ns.output.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="bird-gba-video-") as temp:
        for mode in range(6):
            folders=[Path(temp)/f"mode-{mode}-{i}" for i in range(2)]
            for folder in folders:folder.mkdir()
            first,raw=build(clang,lld,cc,folders[0],mode,True,qemu)
            second,_=build(clang,lld,cc,folders[1],mode,False)
            assert first==second,(mode,"independent ROM builds differ")
            got_mode,picture=decode_state(raw)
            gold=expected(mode)
            assert got_mode==mode
            for index,(actual,want) in enumerate(zip(picture,gold)):
                assert actual==want, (mode,index%240,index//240,hex(actual),hex(want))
            assert len(picture)==len(gold)==38400
            raster=ppm(gold)
            if ns.output:
                (ns.output/f"mode{mode}.gba").write_bytes(first)
                (ns.output/f"mode{mode}.ppm").write_bytes(raster)
            if ns.observed:
                assert (ns.observed/f"mode{mode}.ppm").read_bytes()==raster,(mode,"external picture differs")
            print(f"mode {mode}: 38400 exact host write-decoded pixels; ROM {len(first)} bytes {hashlib.sha256(first).hexdigest()}; PPM {hashlib.sha256(raster).hexdigest()}")
    print("PASS: 230400 pixels, 6 independently identical two-directory ROM builds; host write witness, not GBA execution")
    if qemu: print("PASS: 6 ARM32 QEMU Linux-user write captures byte-identical to x86_64 native captures; no GBA hardware emulation")
    if ns.observed: print("PASS: 6 supplied external PPMs also match (provenance must be recorded independently)")
    else: print("GBA replay not run: no matched emulator supplied; use --output and --observed for a separate replay")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
