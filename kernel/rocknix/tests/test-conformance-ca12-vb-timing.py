#!/usr/bin/env python3
"""CA12g: original Virtual Boy normal timer / display cadence witness."""
import argparse
import hashlib
import importlib.util
from pathlib import Path
import sys
import tempfile

D=Path(__file__).resolve().parent/'conformance'
sys.dont_write_bytecode=True
sys.path.insert(0,str(D/'ca12-vb-video'))
import adapter

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

build=load('timer_build',D/'ca12-vb-timing/build.py')
oracle=load('timer_oracle',D/'ca12-vb-timing/oracle.py')
video=load('video_test',Path(__file__).with_name('test-conformance-ca12-vb-video.py'))
def digest(data):return hashlib.sha256(data).hexdigest()

def read_eye(values,eye):
    # Permanent top stripe shades (0..3); recover each logical bit from a cell.
    levels=[values[24*i] for i in range(4)]
    assert levels[0]==0 and levels==sorted(set(levels)) and len(levels)==4
    def field(y,n):
        return sum((values[y*384+48+bit*16]==levels[3])<<bit for bit in range(n))
    timer,frame=field(192,16),field(200,8)
    assert bytes(levels.index(x) for x in values)==oracle.expected(eye,timer,frame)
    return timer,frame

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
    for eye in range(2):
        for t,f in ((65535,0),(0x1234,0x5a),(0,255)):
            assert read_eye(oracle.expected(eye,t,f),eye)==(t,f)
    for mode in build.MODES:
        rom=build.cartridge(mode)
        with tempfile.TemporaryDirectory() as x,tempfile.TemporaryDirectory() as y:
            f,g=Path(x)/'timer.vb',Path(y)/'timer.vb'
            f.write_bytes(rom);g.write_bytes(build.cartridge(mode))
            assert len(rom)==131072 and f.read_bytes()==g.read_bytes()
        print('HOST fixture',mode,digest(rom),'1-frame bounds',oracle.bounds(mode,1),'15-frame bounds',oracle.bounds(mode,15),flush=True)
        if a.fixture_only or not a.core:continue
        replays=[]
        for _ in range(2):
            samples=adapter.run(a.core,rom,frames=24,input_schedule=[((),1)]*16)
            decoded=[]
            for raw,fmt in samples:
                pair=[read_eye(values,i) for i,values in enumerate(video.observed_channels(raw,fmt))]
                assert pair[0]==pair[1],(mode,pair)
                decoded.append(pair[0])
            print(mode,'decoded',decoded,flush=True)
            for i in range(1,16):
                assert decoded[i][1]-decoded[i-1][1]==1,('display cadence',mode,decoded)
                for j in sorted({0,i-1}):
                    delta=decoded[j][0]-decoded[i][0]
                    lo,hi=oracle.bounds(mode,i-j)
                    if not lo<=delta<=hi:failures.append((mode,i-j,delta,(lo,hi)))
            if mode=='stopped':assert all(t==65535 for t,_ in decoded)
            replays.append(samples)
        assert replays[0]==replays[1]
        print('HOST CORE',mode,'16 frame samples twice, SHA',digest(b''.join(raw for raw,_ in replays[0])))
        print('Timer interval gate',mode,'FAIL' if any(x[0]==mode for x in failures) else 'PASS')
    if failures:
        print('FAIL documented timer cadence:',len(failures),'interval comparisons; first',failures[0])
        return 1
    if not a.fixture_only and not a.core:
        print('SKIP native replay: no authorized core')
        return 77
    return 0
if __name__=='__main__':sys.exit(main())
