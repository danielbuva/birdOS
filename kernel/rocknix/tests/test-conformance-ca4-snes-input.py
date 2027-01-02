#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CA4c: independent SNES joypad serial-order picture oracle."""
import argparse
import hashlib
from pathlib import Path
import sys
import tempfile

FIX=Path(__file__).resolve().parent/'conformance/ca4-snes-input'
sys.path.insert(0,str(FIX))
from build import build
sys.path.insert(0,str(FIX.parent/'ca4-snes-video'))
from adapter import run

ORDER=('b','y','select','start','up','down','left','right','a','x','l','r')
IDS={key:i for i,key in enumerate(ORDER)}
CASES=[(),('b',),('y',),(),('select',),('start',),('up',),('down',),
       ('left',),('right',),(),('a',),('x',),('l',),('r',),(),
       ('up','right','a','r'),('down','left','b','l'),('a','b','x','y','l','r'),()]
W,H=256,224

def expected(keys):
    line=bytes(1 if x//16==13 or x<192 and ORDER[x//16] in keys else 0 for x in range(W))
    return line*H

def classify(rgb):
    white=rgb[192*3:192*3+3];black=rgb[208*3:208*3+3]
    assert len(rgb)==W*H*3 and (white,black)==(bytes([255])*3,bytes(3)),(white,black)
    result=bytearray()
    for i in range(0,len(rgb),3):
        p=rgb[i:i+3];assert p in (white,black),(i//3,p,white,black)
        result.append(p==black)
    return bytes(result)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--fixture-only',action='store_true');ap.add_argument('--core',type=Path);ap.add_argument('--core-sha256');ns=ap.parse_args()
    a,b=build(),build()
    assert len(a)==32768 and a==b
    complement,checksum=(int.from_bytes(a[o:o+2],'little') for o in (0x7fdc,0x7fde))
    assert complement^checksum==65535 and sum(a)&65535==checksum
    assert len({expected(k) for k in CASES})==len(set(CASES))
    for k in CASES:assert sum(expected(k))==16*H*(1+len(k))
    print('HOST: original LoROM',hashlib.sha256(a).hexdigest(),'; 20 independent state oracles',flush=True)
    if ns.fixture_only:return 0
    if not ns.core or not ns.core_sha256:print('SKIP: SHA-pinned native stand-in required');return 77
    core=ns.core.resolve(strict=True);assert hashlib.sha256(core.read_bytes()).hexdigest()==ns.core_sha256
    warm,step=30,12
    checkpoints={warm+(i+1)*step-1 for i in range(len(CASES))}
    def inputs(n):return [IDS[k] for k in CASES[min(max(n-warm,0)//step,len(CASES)-1)]]
    count=0
    with tempfile.TemporaryDirectory(prefix='bird-snes-input-') as tmp:
        rom=Path(tmp)/'input.sfc';rom.write_bytes(a)
        for trial in range(2):
            frames=run(core,ns.core_sha256,rom,None,inputs,checkpoints,warm+step*len(CASES))
            assert len(frames)==len(CASES)
            for keys,frame in zip(CASES,frames):
                got=classify(frame);want=expected(keys)
                assert got==want,(trial,keys,next((i for i,(x,y) in enumerate(zip(got,want)) if x!=y),None))
                count+=len(want)
    print(f'PASS native {count} exact RGB pixel placements; 40 held/change/release observations')
    return 0
if __name__=='__main__':raise SystemExit(main())
