#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""CA8c: original NGP/NGPC joypad state picture, optional native software."""
import argparse
import hashlib
import os
import struct
from pathlib import Path
import sys
import tempfile

HERE=Path(__file__).resolve().parent/'conformance'
sys.path.insert(0,str(HERE/'ca8-input'))
from cartridge import build

ORDER=('up','down','left','right','a','b','option')
IDS={'up':4,'down':5,'left':6,'right':7,'a':0,'b':8,'option':3}
CASES=((),('up',),('down',),(),('left',),('right',),(),('a',),('b',),
       ('a','b'),(),('up','left','a'),('down','right','b'),(),('option',),
       (),('option','a','b'),())
W,H=160,152

def expected(keys):
    image=bytearray(W*H)
    for name in keys+('anchor',):
        x=112 if name=='anchor' else 40+8*ORDER.index(name)
        for y in range(48,56):
            image[y*W+x:y*W+x+8]=b'\1'*8
    return bytes(image)

def classify(rgb):
    zero=rgb[:3]
    offset=3*(48*W+112)
    one=rgb[offset:offset+3]
    assert len(rgb)==3*W*H and zero!=one,(zero,one)
    out=bytearray()
    for i in range(0,len(rgb),3):
        p=rgb[i:i+3]
        assert p in (zero,one),(i//3,p,zero,one)
        out.append(p==one)
    return bytes(out)

def audit(rom,color):
    # Decode the seven conditional branches and the long loop jump from
    # the actual program bytes, independently of their builder.
    assert len(rom)==524288
    assert struct.unpack_from('<I',rom,0x1c)[0]==0x200040
    assert rom[0x23]==(0x10 if color else 0)
    at=rom.index(b"\xc1\x82\x6f\x21\xc9\xcc")
    previous=at
    for bit in range(7):
        assert rom[at:at+7]==b"\xc1\x82\x6f\x21\xc9\xcc"+bytes((1<<bit,))
        assert rom[at+7:at+9]==b"\x66\x08"
        taken=at+9;not_taken=at+17
        addr=0x9000+2*(6*32+5+bit)
        assert rom[taken]==rom[not_taken]==0xf1
        assert struct.unpack_from('<HBH',rom,taken+1)==(addr,2,257)
        assert rom[at+15:at+17]==b"\x68\x06"
        assert struct.unpack_from('<HBH',rom,not_taken+1)==(addr,2,256)
        at+=23
    assert rom[at]==0x78
    target=at+3+struct.unpack_from('<h',rom,at+1)[0]
    assert previous-target==21 and rom[target:target+4]==b"\xc1\x10\x80\x21"
    assert rom[at+3:]==b'\xff'*(len(rom)-at-3)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--fixture-only',action='store_true')
    ap.add_argument('--core',type=Path)
    ap.add_argument('--core-sha256')
    a=ap.parse_args()
    for color in (False,True):
        rom=build(color)
        assert rom==build(color)
        audit(rom,color)
        for keys in CASES:
            assert sum(expected(keys))==64*(len(keys)+1)
        print(('NGPC' if color else 'NGP'),hashlib.sha256(rom).hexdigest(),len(CASES),'states')
    if a.fixture_only:
        print('HOST: two original cartridge pairs; 36 independent state pictures')
        return 0
    if not a.core or not a.core_sha256:
        print('SKIP: exact SHA-pinned native core required');return 77
    core=a.core.resolve(strict=True)
    assert hashlib.sha256(core.read_bytes()).hexdigest()==a.core_sha256
    sys.path.insert(0,str(HERE/'gb-video'))
    from adapter import capture
    count=observations=0
    warm,step=150,12
    checkpoints={warm+(i+1)*step-1 for i in range(len(CASES))}
    def inputs(n):
        return [IDS[s] for s in CASES[min(max(n-warm,0)//step,len(CASES)-1)]]
    with tempfile.TemporaryDirectory(prefix='bird-ca8c-') as tmp:
        for color in (False,True):
            for trial in range(2):
                d=Path(tmp)/f'{int(color)}-{trial}';d.mkdir()
                rom=d/('input.ngc' if color else 'input.ngp')
                rom.write_bytes(build(color))
                before=Path.cwd()
                try:
                    os.chdir(d)
                    frames=capture(core,rom,warm+step*len(CASES),{},geometry=(W,H),
                                   inputs=inputs,checkpoints=checkpoints,directories=d)
                finally:
                    os.chdir(before)
                assert sorted(f.name for f in d.iterdir()) == [rom.name]
                assert len(frames)==len(CASES)
                for keys,frame in zip(CASES,frames):
                    got=classify(frame);want=expected(keys)
                    assert got==want,(color,trial,keys,next((i for i,(x,y) in enumerate(zip(got,want)) if x!=y),None))
                    count+=len(want);observations+=1
    print(f'PASS native: {count} logical pixel placements, {observations} held/changed/released states')
    return 0

if __name__=='__main__':
    raise SystemExit(main())
