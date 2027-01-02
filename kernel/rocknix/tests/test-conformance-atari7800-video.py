#!/usr/bin/env python3
"""CA10b: original Atari 7800 MARIA scenes and independent expected pixels."""
from pathlib import Path
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

SRC=Path(__file__).resolve().parent/'conformance'/'atari7800-video'
sys.path.insert(0,str(SRC))
from build import build,CASES
from oracle import expected,WIDTH,HEIGHT
from adapter import execute,decode

def sha(b):return hashlib.sha256(b).hexdigest()

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--dasm',default=os.environ.get('BIRD_DASM','dasm'))
    ap.add_argument('--py65-wheel',type=Path,help='exact BSD CPU stand-in wheel (optional)')
    ap.add_argument('--fixture-only',action='store_true')
    ap.add_argument('--out',type=Path,help='new directory for original A78 and logical PGM files')
    ns=ap.parse_args()
    tool=shutil.which(ns.dasm)
    if not tool:
        print('SKIP pinned DASM unavailable');return 77
    tool=Path(tool).resolve(); v=subprocess.run([str(tool)],capture_output=True,text=True).stdout.splitlines()[0]
    if v!='DASM 2.20.14.1': print('SKIP pinned DASM 2.20.14.1 required; got',v);return 77
    if ns.out: ns.out.mkdir(parents=True,exist_ok=False)
    count=writes=0
    with tempfile.TemporaryDirectory(prefix='bird-7800-scenes-') as temp:
        for case in CASES:
            paths=[Path(temp)/f'{case}-{i}' for i in range(2)]
            for p in paths:p.mkdir()
            first,second=[build(case,tool,p) for p in paths]
            assert first==second
            gold=expected(case);assert len(gold)==WIDTH*HEIGHT
            if case=='direct160a': assert gold[16:24]==bytes((0,0,8,8,16,16,24,24))
            if ns.py65_wheel:
                for rom in (first,second):
                    bus=execute(rom,ns.py65_wheel); observed=decode(bus.mem)
                    if observed!=gold:
                        i=next(i for i,(a,b) in enumerate(zip(observed,gold)) if a!=b)
                        raise AssertionError((case,i%WIDTH,i//WIDTH,observed[i],gold[i]))
                    count+=len(gold);writes+=len(bus.writes)
            if ns.out:
                (ns.out/(case+'.a78')).write_bytes(first)
                (ns.out/(case+'.pgm')).write_bytes(f'P5\n{WIDTH} {HEIGHT}\n255\n'.encode()+gold)
            print(case,sha(first),sha(gold))
    print(f'HOST: {len(CASES)} original reproducible cartridges; {len(CASES)*WIDTH*HEIGHT} independently expected logical pixels')
    if ns.py65_wheel: print(f'PASS CPU witness: {writes} initialization writes, {count} decoded exact pixels; no full emulator/DMA/timing claim')
    if not ns.py65_wheel and not ns.fixture_only: print('SKIP CPU witness not supplied');return 77
    return 0

if __name__=='__main__':sys.exit(main())
