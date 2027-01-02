#!/usr/bin/env python3
"""CA10c: deterministic original Atari Lynx RAM-loaded video witnesses."""
from pathlib import Path
import argparse
import hashlib
import shutil
import sys
import tempfile
FIX=Path(__file__).resolve().parent/"conformance/atari-lynx-video"
sys.path.insert(0,str(FIX))
from build import build,CASES,digest,CA_PIN,LD_PIN
from oracle import expected,ppm,packed
from adapter import execute,decode,PIN


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ca65",default="ca65");ap.add_argument("--ld65",default="ld65")
    ap.add_argument("--py65-wheel",type=Path)
    ap.add_argument("--fixture-only",action="store_true");ap.add_argument("--out",type=Path)
    ns=ap.parse_args()
    ca,ld=shutil.which(ns.ca65),shutil.which(ns.ld65)
    if not ca or not ld or digest(ca)!=CA_PIN or digest(ld)!=LD_PIN:
        print("SKIP: exact pinned ca65/ld65 assembler/linker missing");return 77
    if ns.py65_wheel and digest(ns.py65_wheel)!=PIN:raise SystemExit("CPU wheel SHA mismatch")
    if ns.out:ns.out.mkdir(parents=True,exist_ok=False)
    count=0;writes=0
    with tempfile.TemporaryDirectory(prefix="bird-lynx-video-") as t:
        temp=Path(t)
        for case in CASES:
            folders=[temp/f"{case}-{n}" for n in range(2)]
            for folder in folders:folder.mkdir()
            images=[build(case,folder,ca,ld) for folder in folders]
            assert images[0]==images[1]
            gold=expected(case)
            assert len(gold)==160*102*3 and len(set(zip(gold[::3],gold[1::3],gold[2::3])))==16
            assert expected(case,0x8000)!=expected(case,0xA000)
            if ns.out:
                (ns.out/f"{case}.o").write_bytes(images[0])
                (ns.out/f"{case}.ppm").write_bytes(ppm(gold))
            print(case,len(images[0]),hashlib.sha256(images[0]).hexdigest(),hashlib.sha256(ppm(gold)).hexdigest())
            if ns.py65_wheel and not ns.fixture_only:
                for image in images:
                    bus=execute(image,ns.py65_wheel)
                    assert decode(bus.mem)==gold
                    for base in (0x8000,0xA000):
                        assert bus.mem[base:base+8160]==packed(case,base)
                        assert decode(bus.mem,base)==expected(case,base)
                        count+=160*102
                    writes+=len(bus.writes)
    print("HOST: 4 independent two-directory BLL builds, 65280 independently expected displayed pixels")
    if ns.fixture_only:return 0
    if not ns.py65_wheel:print("SKIP: pinned independent CPU wheel absent");return 77
    print(f"PASS CPU witness: {count} logical pixels in both initialized buffers, {writes} writes; no console rendering/timing claim")
    return 0


if __name__=="__main__":raise SystemExit(main())
