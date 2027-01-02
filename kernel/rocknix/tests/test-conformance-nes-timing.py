#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CA1d: original NTSC NMI frame-cadence witness and separate reported rate."""
import argparse,hashlib,sys
from fractions import Fraction
from pathlib import Path
FIX=Path(__file__).resolve().parent/'conformance/nes-input';sys.path.insert(0,str(FIX));from cartridge import build
sys.path.insert(0,str(FIX.parent/'nes-video'));from adapter import run
W,H=256,240
# NTSC master clock 236.25MHz / 11, PPU / 4, alternate odd dot skip.
FPS=Fraction(236250000,44)/Fraction(341*262*2-1,2)

def decode(frame):
    white,black=frame[W*10],frame[136];assert white!=black
    value=0
    for col in range(16):
        pixel=frame[col*8];assert pixel in (white,black)
        if pixel==black:value|=1<<col
    for i,pixel in enumerate(frame):
        y,x=divmod(i,W);col=x//8
        want=black if y<8 and (col==17 or col<16 and value&(1<<col)) else white
        assert pixel==want,(x,y,pixel,want)
    return value

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--fixture-only',action='store_true');ap.add_argument('--core',type=Path);ap.add_argument('--core-sha256');ns=ap.parse_args()
    a,b=build(timing=True),build(timing=True);assert a==b and len(a)==16+16384+8192
    print('HOST: original deterministic timing NROM',hashlib.sha256(a).hexdigest(),'NTSC nominal FPS',float(FPS))
    if ns.fixture_only:return 0
    if not ns.core or not ns.core_sha256:print('SKIP: SHA-pinned native stand-in needed');return 77
    core=ns.core.resolve(strict=True);assert hashlib.sha256(core.read_bytes()).hexdigest()==ns.core_sha256
    count=0;all_rates=True
    for trial in range(2):
        pictures,fps=run(core,a,{'nestopia_overscan_v':'disabled','nestopia_overscan_h':'disabled'},frames=64,checkpoints=set(range(40,56)),with_av=True)
        values=[decode(f) for f in pictures];assert len(values)==16
        assert all((b-a)&65535==1 for a,b in zip(values,values[1:])),values
        same_rate=abs(fps-float(FPS))<=0.001;all_rates&=same_rate
        print('trial',trial,'sequential NMI counts',values,'reported FPS',fps,'nominal match',same_rate)
        count+=len(values)*W*H
    print('PASS native NMI cadence and',count,'logical pixels; separate nominal-rate result:',all_rates)
    return 0 if all_rates else 1
if __name__=='__main__':raise SystemExit(main())
