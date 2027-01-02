#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CA7c standard PC Engine two-button input witness."""
import argparse
import hashlib
import os
from pathlib import Path
import sys
import tempfile

FIX = Path(__file__).resolve().parent/'conformance/ca7-input'
sys.path.insert(0,str(FIX))
from cartridge import build

ORDER=('up','right','down','left','one','two','select','run')
IDS={'up':4,'right':7,'down':5,'left':6,'one':8,'two':0,'select':2,'run':3}
CASES=((),('up',),('right',),(),('down',),('left',),(),('one',),('two',),('select',),('run',),(),
       ('one','two'),('left','up','one'),('right','down','two'),())
WIDTH,HEIGHT=256,243
TOP,BOTTOM=48,176

def expected(keys):
    image=bytearray(WIDTH*(BOTTOM-TOP))
    for col in [17]+[7+ORDER.index(name) for name in keys]:
        for y in range(BOTTOM-TOP):
            image[y*WIDTH+col*8:y*WIDTH+(col+1)*8]=bytes([1])*8
    return bytes(image)

def classify(rgb):
    assert len(rgb)==3*WIDTH*HEIGHT
    black=rgb[3*TOP*WIDTH:3*TOP*WIDTH+3]
    ref=TOP*WIDTH+136
    white=rgb[3*ref:3*ref+3]
    assert sum(white)>sum(black),(black,white)
    out=bytearray()
    for i in range(3*TOP*WIDTH,3*BOTTOM*WIDTH,3):
        value=rgb[i:i+3]
        assert value in (black,white),(i//3,value)
        out.append(value==white)
    return bytes(out)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--fixture-only',action='store_true')
    ap.add_argument('--core',type=Path)
    ap.add_argument('--core-sha256')
    ns=ap.parse_args()
    rom=build()
    assert rom==build() and len(rom)==32768
    assert all(rom[i:i+8192]==rom[:8192] for i in range(0,len(rom),8192))
    assert rom[8182:8192]==b'\x00\xe0'*5
    for keys in CASES: assert sum(expected(keys))==8*(BOTTOM-TOP)*(1+len(keys))
    print('HOST original HuCard',hashlib.sha256(rom).hexdigest(),len(CASES),'independent state pictures')
    if ns.fixture_only:return 0
    if not ns.core or not ns.core_sha256:print('SKIP: exact SHA-pinned native core required');return 77
    core=ns.core.resolve(strict=True)
    assert hashlib.sha256(core.read_bytes()).hexdigest()==ns.core_sha256
    sys.path.insert(0,str(FIX.parent/'gb-video'))
    from adapter import capture
    warm,step=30,12
    checkpoints={warm+(i+1)*step-1 for i in range(len(CASES))}
    def inputs(n):return [IDS[k] for k in CASES[min(max(n-warm,0)//step,len(CASES)-1)]]
    count=observations=0
    with tempfile.TemporaryDirectory(prefix='bird-ca7-input-') as tmp:
        for trial in range(2):
            d=Path(tmp)/str(trial);d.mkdir()
            path=d/'input.pce';path.write_bytes(rom)
            before=Path.cwd()
            try:
                os.chdir(d)
                frames=capture(core,path,warm+step*len(CASES),{},geometry=(WIDTH,HEIGHT),
                               inputs=inputs,checkpoints=checkpoints,directories=d,fullpath_contract=True)
            finally:os.chdir(before)
            assert sorted(p.name for p in d.iterdir())==[path.name]
            assert len(frames)==len(CASES)
            for keys,frame in zip(CASES,frames):
                got=classify(frame);want=expected(keys)
                assert got==want,(trial,keys,next((i for i,(a,b) in enumerate(zip(got,want)) if a!=b),None))
                count+=len(want);observations+=1
    print(f'PASS native: {count} logical pixel placements, {observations} held/changed/released states')
    return 0

if __name__=='__main__':raise SystemExit(main())
