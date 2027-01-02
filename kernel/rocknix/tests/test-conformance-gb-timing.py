#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CA2d: normal-speed DMG/CGB divider vs VBlank cadence of original cart."""
import argparse,hashlib,sys,tempfile
from pathlib import Path
FIX=Path(__file__).resolve().parent/'conformance/gb-input';sys.path.insert(0,str(FIX));from cartridge import build
from adapter import capture
W,H=160,144
# 154 *456 PPU dots/frame and DIV high byte ticking every 256 clocks.
CYCLES=154*456;DEN=256;LOW=CYCLES//DEN-256;HIGH=LOW+1;SUM=16*CYCLES//DEN-16*256

def decode(rgb):
    white=rgb[W*10*3:W*10*3+3];black=rgb[72*3:72*3+3];assert white!=black
    values=[]
    for row in (0,16):
        value=0
        for col in range(8):
            i=(row*W+col*8)*3;px=rgb[i:i+3];assert px in (white,black)
            if px==black:value|=1<<col
        values.append(value)
    for y in range(H):
        for x in range(W):
            row=0 if y<8 else 1 if 16<=y<24 else None;col=x//8
            want=black if row is not None and (col==9 or col<8 and values[row]&(1<<col)) else white
            i=(y*W+x)*3;assert rgb[i:i+3]==want,(x,y,rgb[i:i+3],want)
    return tuple(values)


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--fixture-only',action='store_true');ap.add_argument('--core',type=Path);ap.add_argument('--core-sha256');ns=ap.parse_args()
    assert (CYCLES,LOW,HIGH,SUM)==(70224,18,19,293)
    for cgb in (False,True):
        a,b=build(cgb,timing=True),build(cgb,timing=True);assert a==b and len(a)==32768
        assert ((-sum(a[0x134:0x14d])-25)&255)==a[0x14d]
        print('CGB' if cgb else 'DMG','original ROM',hashlib.sha256(a).hexdigest())
    if ns.fixture_only:return 0
    if not ns.core or not ns.core_sha256:print('SKIP: pinned native host stand-in required');return 77
    core=ns.core.resolve(strict=True);assert hashlib.sha256(core.read_bytes()).hexdigest()==ns.core_sha256;count=0
    with tempfile.TemporaryDirectory(prefix='bird-gb-timing-') as d:
        for cgb in (False,True):
            for trial in range(2):
                p=Path(d)/f'{cgb}-{trial}';p.mkdir();rom=p/('timing.gbc' if cgb else 'timing.gb');rom.write_bytes(build(cgb,timing=True))
                frames=capture(core,rom,64,{'gambatte_gb_colorization':'disabled','gambatte_gbc_color_correction':'disabled'},checkpoints=set(range(40,56)),directories=p)
                values=[decode(f) for f in frames];assert len(values)==16
                assert all((b[1]-a[1])&255==1 for a,b in zip(values,values[1:])),values
                # Polling VBlank samples the DIV high byte at a bounded endpoint;
                # no reset or double-speed mode. Sum across 16 intervals telescopes.
                assert all(LOW<=t<=HIGH for t,_ in values),values
                assert abs(sum(t for t,_ in values)-SUM)<=1,values
                print(cgb,trial,'intervals',[t for t,_ in values],'counts',[c for _,c in values]);count+=len(values)*W*H
    print('PASS 64 interval readings and',count,'digital pixel positions; no physical timing claim');return 0
if __name__=='__main__':raise SystemExit(main())
