#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""CA7b original PC Engine isolated PSG voices and independent periodicity."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import math
import os
from pathlib import Path
import struct
import sys
import tempfile

FIX=Path(__file__).resolve().parent/'conformance/ca7-audio'
sys.path.insert(0,str(FIX));from pce_cartridge import CASES,build,validate
# Reuse CA5b's ordinary Mednafen WAV capture adapter; no copied subprocess runner.
SOURCE=Path(os.environ.get('BIRD_CA5_CAPTURE',Path(__file__).with_name('test-conformance-ca5-audio.py')))
spec=importlib.util.spec_from_file_location('ca5_capture',SOURCE)
shared=importlib.util.module_from_spec(spec);sys.modules[spec.name]=shared;spec.loader.exec_module(shared)
capture=shared.capture

# Hudson PSG manual section 2.2.1: f = 7.15909 MHz / (2*32*F).
# Use the NTSC master rate 21,477,272 Hz and divide by 3 for high CPU clock.
CLOCK=21477272/3

def period(case,rate):
    return rate*64*case.divisor/CLOCK if case.channel>=0 else None

def analyze(case,pcm,rate):
    raw=struct.unpack('<'+'h'*(len(pcm)//2),pcm)
    expected=period(case,rate);results=[]
    for lane,enabled in enumerate((bool(case.balance&0xf0),bool(case.balance&15))):
        original=raw[lane::2];mean=sum(original)/len(original);v=[x-mean for x in original]
        rms=math.sqrt(sum(x*x for x in v)/len(v))
        if not enabled:
            assert rms<4,(case.name,lane,'unexpected side energy',rms)
            results.append((rms,None,None));continue
        assert rms>30,(case.name,lane,'expected audio absent',rms)
        def corr(lag):
            a,b=v[:-lag],v[lag:]
            return sum(x*y for x,y in zip(a,b))/math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))
        lag=max(range(round(expected)-2,round(expected)+3),key=corr)
        recurrence=corr(lag);half=corr(round(expected/2))
        assert abs(lag-expected)<=1 and recurrence>.95 and half<-.8,(case.name,lane,expected,lag,recurrence,half)
        results.append((rms,lag,recurrence))
    if case.balance==0xff:assert raw[::2]==raw[1::2],(case.name,'center channels differ')
    return results

def run_one(exe,base,rate,case,trial):
    work=base/f'{case.name}-{trial}';work.mkdir()
    rom=work/'original.pce';rom.write_bytes(build(case));pcm=capture(exe,work,rom,rate)
    return case.name,trial,analyze(case,pcm,rate),len(pcm)//4

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--fixture-only',action='store_true');ap.add_argument('--mednafen',type=Path);ap.add_argument('--mednafen-sha256');ap.add_argument('--workers',type=int,default=2);ap.add_argument('--case',choices=[c.name for c in CASES],action='append');ns=ap.parse_args()
    if not 1<=ns.workers<=4:ap.error('workers must be 1..4')
    if bool(ns.mednafen)!=bool(ns.mednafen_sha256):ap.error('provide both executable and SHA')
    cases=[c for c in CASES if not ns.case or c.name in ns.case];rate=48000
    with tempfile.TemporaryDirectory(prefix='bird-pce-audio-') as d:
        base=Path(d)
        for case in cases:
            a,b=base/'one',base/'two';a.mkdir(exist_ok=True);b.mkdir(exist_ok=True)
            for folder in (a,b):
                rom=build(case);validate(case,rom);(folder/f'{case.name}.pce').write_bytes(rom)
            first=(a/f'{case.name}.pce').read_bytes();assert first==(b/f'{case.name}.pce').read_bytes()
            print(case.name,hashlib.sha256(first).hexdigest(),f'expected sample lag {period(case,rate):.6f}' if case.channel>=0 else 'silence')
        print(f'HOST: {len(cases)} original identical ROM pairs and independent register decode')
        if ns.fixture_only:return 0
        if not ns.mednafen:print('SKIP native replay: no approved SHA-pinned stand-in');return 77
        exe=ns.mednafen.resolve(strict=True)
        if hashlib.sha256(exe.read_bytes()).hexdigest()!=ns.mednafen_sha256:ap.error('emulator SHA mismatch')
        with ThreadPoolExecutor(max_workers=ns.workers) as pool:
            jobs=[pool.submit(run_one,exe,base,rate,case,trial) for case in cases for trial in range(2)]
            total=0
            for f in jobs:
                name,trial,result,n=f.result();total+=n;print(name,trial,'L/R (AC RMS, lag, corr)',result,flush=True)
        print(f'PASS native stand-in: {len(cases)*2} independent initializations; {total} steady stereo PCM frames')
    return 0
if __name__=='__main__':raise SystemExit(main())
