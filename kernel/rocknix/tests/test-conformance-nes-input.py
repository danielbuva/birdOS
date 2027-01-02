#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CA1c: standard NES controller serial read and independent picture."""
import argparse,hashlib,sys,tempfile
from pathlib import Path
FIX=Path(__file__).resolve().parent/'conformance/nes-input';sys.path.insert(0,str(FIX));from cartridge import build
sys.path.insert(0,str(FIX.parent/'nes-video'));from adapter import run
ORDER=('a','b','select','start','up','down','left','right')
IDS={'b':0,'select':2,'start':3,'up':4,'down':5,'left':6,'right':7,'a':8}
CASES=[(),('a',),(),('b',),('select',),('start',),(),('up',),('down',),('left',),('right',),(),('right','up','a','start'),('left','down','b','select'),('a','b','select','start'),()]
W,H=256,240

def expected(keys):
    return bytes(y<8 and (x//8==9 or x//8<8 and ORDER[x//8] in keys) for y in range(H) for x in range(W))

def classify(rgb):
    white=rgb[W*10];black=rgb[72];assert white!=black
    result=bytearray()
    for i,v in enumerate(rgb):
        assert v in (white,black),(i,v);result.append(v==black)
    return bytes(result)

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--fixture-only',action='store_true');ap.add_argument('--core',type=Path);ap.add_argument('--core-sha256');ns=ap.parse_args()
    a,b=build(),build();assert a==b and len(a)==16+16384+8192;assert len({expected(k) for k in CASES})==len(set(CASES))
    for keys in CASES: assert sum(expected(keys))==64*(len(keys)+1)
    print('HOST: original NROM',hashlib.sha256(a).hexdigest(),'; 16 held/changed/released state oracles')
    if ns.fixture_only:return 0
    if not ns.core or not ns.core_sha256:print('SKIP: SHA-pinned native stand-in needed');return 77
    core=ns.core.resolve(strict=True);assert hashlib.sha256(core.read_bytes()).hexdigest()==ns.core_sha256
    warm,step=30,12;checkpoints={warm+(i+1)*step-1 for i in range(len(CASES))};count=0
    def inputs(n):return [IDS[k] for k in CASES[min(max(n-warm,0)//step,len(CASES)-1)]]
    with tempfile.TemporaryDirectory(prefix='bird-nes-input-') as d:
        rom=Path(d)/'input.nes';rom.write_bytes(a)
        for trial in range(2):
            frames=run(core,a,{'nestopia_overscan_v':'disabled','nestopia_overscan_h':'disabled'},frames=warm+step*len(CASES),inputs=inputs,checkpoints=checkpoints)
            assert len(frames)==len(CASES)
            for keys,frame in zip(CASES,frames):
                got=classify(frame);want=expected(keys);assert got==want,(trial,keys,next((i for i,(a,b) in enumerate(zip(got,want)) if a!=b),None));count+=len(want)
    print(f'PASS native placement: {count} pixels, 32 held/changed/released states')
    return 0
if __name__=='__main__':raise SystemExit(main())
