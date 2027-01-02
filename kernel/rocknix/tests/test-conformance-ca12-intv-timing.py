#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CA12h: original INT VBlank counter and native audio callback cadence."""
import argparse
import hashlib
import importlib.util
from pathlib import Path
import sys
import tempfile
D=Path(__file__).resolve().parent/'conformance'
sys.dont_write_bytecode=True

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
build=load('timing_build',D/'ca12-intv-timing/build.py')
oracle=load('timing_oracle',D/'ca12-intv-timing/oracle.py')
adapter=load('video_adapter',D/'ca12-intv-video/adapter.py')
def digest(data):return hashlib.sha256(data).hexdigest()

def frame_register(raw):
    def pixel(x,y):
        i=(y*2*318+x*2)*4
        return raw[i:i+4]
    on=pixel(48,0)
    return sum((pixel((2+2*i)*8,40)==on)<<i for i in range(8))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture-only',action='store_true')
    p.add_argument('--core',type=Path)
    p.add_argument('--core-sha256')
    a=p.parse_args()
    if bool(a.core)!=bool(a.core_sha256):p.error('supply core and exact SHA')
    if a.core:
        a.core=a.core.resolve(strict=True)
        if digest(a.core.read_bytes())!=a.core_sha256.lower():p.error('core SHA mismatch')
    failures=[]
    with tempfile.TemporaryDirectory() as t:
        dirs=[Path(t)/name for name in ('first','second')]
        for d in dirs:
            d.mkdir()
            for region in oracle.CLOCKS:
                path=d/f'timing ({region}).bin'
                path.write_bytes(build.cartridge())
                path.with_suffix('.cfg').write_bytes(build.CFG)
        for region in oracle.CLOCKS:
            paths=[d/f'timing ({region}).bin' for d in dirs]
            assert len(paths[0].read_bytes())==8192 and paths[0].read_bytes()==paths[1].read_bytes()
            assert paths[0].with_suffix('.cfg').read_bytes()==paths[1].with_suffix('.cfg').read_bytes()
            print('HOST fixture',region,digest(paths[0].read_bytes()),'64-frame audio bounds',oracle.audio_bounds(region,64))
            if a.fixture_only or not a.core:continue
            palette,reverse={},{}
            replays=[]
            for path in paths:
                fps,rate,samples=adapter.native_capture(a.core,path,count=32,timing_frames=64)
                assert rate==oracle.SAMPLE_RATE and abs(fps-float(oracle.fps(region)))<0.0001,(region,fps,rate)
                first=None
                for n,(raw,pcm) in enumerate(samples,1):
                    value=frame_register(raw)
                    if first is None:first=value
                    assert value==(first+n-1)%256,(region,n,first,value)
                    adapter.compare_native(raw,oracle.expected(value),palette,reverse)
                    lo,hi=oracle.audio_bounds(region,n)
                    if not lo<=pcm<=hi:failures.append((region,n,pcm,lo,hi))
                assert len(palette)==len(reverse)==8
                print('HOST CORE',region,'reported FPS',fps,'counter',first,frame_register(samples[-1][0]),'PCM frames',samples[-1][1])
                replays.append(samples)
            assert replays[0]==replays[1]
            print('image sequence SHA256',digest(b''.join(raw for raw,_ in replays[0])))
    if failures:
        print("FAIL documented clock/audio cadence",len(failures),"comparisons:",failures[:1],failures[-1:])
        return 1
    if not a.fixture_only and not a.core:
        print('SKIP native replay: supply approved core and SHA')
        return 77
    return 0
if __name__=='__main__':sys.exit(main())
