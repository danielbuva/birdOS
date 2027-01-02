#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""CA8d: original Neo Geo Pocket scanline/VBlank and audio cadence witness."""
import argparse
import hashlib
import os
from pathlib import Path
import sys
import tempfile
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent/'conformance'
sys.path[:0]=[str(D/'ca8-timing'),str(D/'gb-video')]
import timing_build
# The reused input setup adds video-emitter path; load the independent timing
# oracle by path to avoid accidentally importing that static video oracle.
import importlib.util
spec=importlib.util.spec_from_file_location('timing_oracle',D/'ca8-timing/oracle.py')
oracle=importlib.util.module_from_spec(spec);spec.loader.exec_module(oracle)
from adapter import capture

def digest(data):return hashlib.sha256(data).hexdigest()

def decode(color,frame):
    assert len(frame)==oracle.WIDTH*oracle.HEIGHT*3
    on=oracle.palette(color)[1]
    vals=[]
    for row in (3,7,11,15):
        vals.append(sum((frame[(row*8*oracle.WIDTH+(3+i)*8)*3:(row*8*oracle.WIDTH+(3+i)*8)*3+3]==on)<<i for i in range(8)))
    assert frame==oracle.expected(color,vals)
    return vals

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--core',type=Path)
    p.add_argument('--core-sha256')
    p.add_argument('--fixture-only',action='store_true')
    a=p.parse_args()
    if bool(a.core)!=bool(a.core_sha256):p.error('supply core and SHA together')
    core=None
    if a.core:
        core=a.core.resolve(strict=True)
        if digest(core.read_bytes())!=a.core_sha256.lower():p.error('core SHA mismatch')
    metadata_fail=[]
    count=0
    with tempfile.TemporaryDirectory(prefix='bird-ca8-timing-') as t:
        for color in (False,True):
            label='NGPC' if color else 'NGP'
            rom_prev=None;run_prev=None
            assert decode(color,oracle.expected(color,(199,37,198,152)))==[199,37,198,152]
            for trial in range(2):
                d=Path(t)/f'{label}-{trial}';d.mkdir()
                rom=timing_build.cartridge(color)
                assert len(rom)==512*1024 and rom[35]==(16 if color else 0)
                path=d/('original.ngc' if color else 'original.ngp')
                path.write_bytes(rom)
                if rom_prev is not None:assert path.read_bytes()==rom_prev
                rom_prev=path.read_bytes()
                if not core or a.fixture_only:continue
                info={}
                prev=Path.cwd()
                try:
                    os.chdir(d)
                    frames=capture(core,path,180,{},geometry=(oracle.WIDTH,oracle.HEIGHT),
                                   checkpoints=set(range(149,180,2)),directories=d,expected_format=2,timing=info)
                finally:os.chdir(prev)
                assert sorted(f.name for f in d.iterdir())==[path.name]
                assert len(frames)==len(info['audio_counts'])==16
                assert info['sample_rate']==oracle.SAMPLE_RATE
                if abs(info['fps']-float(oracle.FPS))>0.01:
                    metadata_fail.append((label,trial,info['fps']))
                values=[decode(color,frame) for frame in frames]
                for i,(lines,seq,refresh,start) in enumerate(values):
                    assert lines==oracle.LINES and refresh==oracle.LINES-1 and start==152,(label,i,values[i])
                    assert seq==(values[0][1]+i)%256
                    if i:
                        delta=info['audio_counts'][i]-info['audio_counts'][0]
                        lo,hi=oracle.bounds(i*2)
                        assert lo<=delta<=hi,(label,i,delta,(lo,hi))
                    count+=oracle.WIDTH*oracle.HEIGHT
                run_data=(frames,info)
                if run_prev is not None:assert run_prev==run_data
                run_prev=run_data
                print('HOST CORE',label,trial,'first/last',values[0],values[-1],
                      'audio delta',info['audio_counts'][-1]-info['audio_counts'][0],
                      'reported FPS',info['fps'],'sequence SHA',digest(b''.join(frames)),flush=True)
            print('HOST fixture',label,digest(rom_prev),flush=True)
    if a.fixture_only:return 0
    if not core:
        print('SKIP approved native core absent')
        return 77
    print('PASS actual scanline and stereo callback cadence,',count,'exact decoded raster placements')
    if metadata_fail:
        print('FAIL reported nominal FPS, expected',float(oracle.FPS),'within 0.01;',metadata_fail)
        return 1
    return 0
if __name__=='__main__':sys.exit(main())
