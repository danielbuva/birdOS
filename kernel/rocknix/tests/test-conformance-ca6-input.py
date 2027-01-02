#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CA6c: original SMS/GG controller state witness, optional native replay."""
import argparse
import hashlib
import os
from pathlib import Path
import sys
import tempfile

FIX = Path(__file__).resolve().parent/'conformance/ca6-input'
sys.path.insert(0, str(FIX))
from cartridge import build

# VDP port DC bits 0-5; GG Start additionally port 00 bit 7.
ORDER = ('up', 'down', 'left', 'right', 'one', 'two', 'start')
IDS = {'up': 4, 'down': 5, 'left': 6, 'right': 7, 'one': 0, 'two': 8, 'start': 3}
BASE_CASES = ((), ('up',), ('down',), (), ('left',), ('right',), (), ('one',), ('two',),
              ('one','two'), (), ('left','up','one'), ('right','down','two'), ())
GG_CASES = BASE_CASES + (('start',), (), ('start','one','two'), ())


def geometry(gg):
    return (160, 144) if gg else (256, 192)


def expected(keys, gg):
    # Independent coordinate oracle: GG's 160x144 center in 256x192 video.
    w, h = geometry(gg)
    dx, dy = (48, 24) if gg else (0, 0)
    image = bytearray(w*h)
    for name in keys:
        col = 7 + ORDER.index(name)
        x, y = col*8-dx, 5*8-dy
        for j in range(y, y+8):
            image[j*w+x:j*w+x+8] = bytes([1])*8
    x, y = 15*8-dx, 40-dy
    for j in range(y, y+8):
        image[j*w+x:j*w+x+8] = bytes([1])*8
    return bytes(image)


def classify(rgb, gg):
    w,h = geometry(gg)
    assert len(rgb) == 3*w*h
    dx,dy = (48,24) if gg else (0,0)
    black = rgb[:3]
    ref = (40-dy)*w + 120-dx
    white = rgb[3*ref:3*ref+3]
    assert sum(white) > sum(black)
    out = bytearray()
    for i in range(0, len(rgb), 3):
        value = rgb[i:i+3]
        assert value in (white, black), (i//3, value)
        out.append(value == white)
    return bytes(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--fixture-only',action='store_true')
    ap.add_argument('--core',type=Path)
    ap.add_argument('--core-sha256')
    ns=ap.parse_args()
    for gg in (False,True):
        rom=build(gg)
        assert rom==build(gg) and len(rom)==32768 and rom[0x7ff0:0x7ff8]==b'TMR SEGA'
        assert int.from_bytes(rom[0x7ffa:0x7ffc],'little') == sum(rom[:0x7ff0])&65535
        assert rom[0x7fff]==(0x6c if gg else 0x4c)
        cases=GG_CASES if gg else BASE_CASES
        for keys in cases:
            want=expected(keys,gg)
            assert sum(want)==64*(1+len(keys))
        print(('GG' if gg else 'SMS'),hashlib.sha256(rom).hexdigest(),len(cases),'states')
    if ns.fixture_only:
        print('HOST: two original reproducible 32KiB ROMs, 32 independent state pictures')
        return 0
    if not ns.core or not ns.core_sha256:
        print('SKIP: exact SHA-pinned native core required');return 77
    core=ns.core.resolve(strict=True)
    assert hashlib.sha256(core.read_bytes()).hexdigest()==ns.core_sha256
    sys.path.insert(0,str(FIX.parent/'gb-video'))
    from adapter import capture
    count=observations=0
    warm,step=30,12
    with tempfile.TemporaryDirectory(prefix='bird-ca6-input-') as tmp:
        for gg in (False,True):
            cases=GG_CASES if gg else BASE_CASES
            checkpoints={warm+(i+1)*step-1 for i in range(len(cases))}
            def inputs(n):
                return [IDS[k] for k in cases[min(max(n-warm,0)//step,len(cases)-1)]]
            for trial in range(2):
                d=Path(tmp)/f'{int(gg)}-{trial}';d.mkdir()
                rom=d/('input.gg' if gg else 'input.sms')
                rom.write_bytes(build(gg))
                # Isolate the core's optional firmware and save discovery.
                before=Path.cwd()
                try:
                    os.chdir(d)
                    frames=capture(core,rom,warm+step*len(cases),{},geometry=geometry(gg),
                                   inputs=inputs,checkpoints=checkpoints)
                finally:
                    os.chdir(before)
                assert sorted(p.name for p in d.iterdir()) == [rom.name]
                assert len(frames)==len(cases)
                for keys,frame in zip(cases,frames):
                    got=classify(frame,gg);want=expected(keys,gg)
                    assert got==want,(gg,trial,keys,next((i for i,(a,b) in enumerate(zip(got,want)) if a!=b),None))
                    count+=len(want);observations+=1
    print(f'PASS native: {count} logical pixel placements, {observations} held/changed/released states')
    return 0

if __name__=='__main__':
    raise SystemExit(main())
