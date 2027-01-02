#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CA2c: Joypad matrix read, ordinary held/changed/released inputs."""
import argparse
import hashlib
from pathlib import Path
import sys
import tempfile

FIX=Path(__file__).resolve().parent/'conformance/gb-input'
sys.path.insert(0,str(FIX));from cartridge import build
from adapter import capture

# Explicit API-to-physical input mapping; no opposite-direction combinations.
ORDER=('right','left','up','down','a','b','select','start')
IDS={'b':0,'select':2,'start':3,'up':4,'down':5,'left':6,'right':7,'a':8}
CASES=[(),('right',),(),('left',),('up',),('down',),(),('a',),('b',),('select',),('start',),(),('right','up','a','start'),('left','down','b','select'),('a','b','select','start'),()]


def expected(keys):
    # Independent screen-coordinate oracle. Bit reads are not reused here.
    return bytes(1 if y<8 and (x//8==9 or x//8<8 and ORDER[x//8] in keys) else 0
                 for y in range(144) for x in range(160))


def classify(rgb):
    # Two reference colors from invariant white and black tiles. This measures
    # digital button placement, not analog LCD tint or RGB transfer curves.
    white=rgb[(10*160)*3:(10*160)*3+3];black=rgb[72*3:72*3+3]
    assert white!=black and len(white)==len(black)==3
    result=bytearray()
    for i in range(0,len(rgb),3):
        pixel=rgb[i:i+3];assert pixel in (white,black),(i//3,pixel)
        result.append(pixel==black)
    return bytes(result)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--core',type=Path);ap.add_argument('--core-sha256');ap.add_argument('--fixture-only',action='store_true');ns=ap.parse_args()
    for cgb in (False,True):
        first=build(cgb);second=build(cgb)
        assert first==second and len(first)==32768 and ((-sum(first[0x134:0x14d])-25)&255)==first[0x14d]
        assert (sum(first[:0x14e])+sum(first[0x150:]))&65535==int.from_bytes(first[0x14e:0x150],'big')
        print(('CGB' if cgb else 'DMG'),'ROM',hashlib.sha256(first).hexdigest())
    assert len({expected(k) for k in CASES})==len(set(CASES))
    for keys in CASES: assert sum(expected(keys))==64*(1+len(keys))
    print('HOST: 2 reproducible original ROMs; 16 independently expected button states')
    if ns.fixture_only:return 0
    if not ns.core or not ns.core_sha256:print('SKIP: SHA-pinned native stand-in needed');return 77
    core=ns.core.resolve(strict=True);assert hashlib.sha256(core.read_bytes()).hexdigest()==ns.core_sha256
    count=0;step=12;warm=30
    checkpoints={warm+(i+1)*step-1 for i in range(len(CASES))}
    def inputs(n): return [IDS[k] for k in CASES[min(max(n-warm,0)//step,len(CASES)-1)]]
    with tempfile.TemporaryDirectory(prefix='bird-gb-input-') as tmp:
        for cgb in (False,True):
            rom=Path(tmp)/('input.gbc' if cgb else 'input.gb');rom.write_bytes(build(cgb))
            for trial in range(2):
                frames=capture(core,rom,warm+step*len(CASES),{'gambatte_gb_colorization':'disabled','gambatte_gbc_color_correction':'disabled'},inputs=inputs,checkpoints=checkpoints)
                assert len(frames)==len(CASES)
                for keys,frame in zip(CASES,frames):
                    got=classify(frame);want=expected(keys)
                    assert got==want,(cgb,trial,keys,next((i for i,(a,b) in enumerate(zip(got,want)) if a!=b),None))
                    count+=len(want)
    print(f'PASS native class placements: {count} pixels, 64 held/changed/released state observations')
    return 0

if __name__=='__main__':raise SystemExit(main())
