#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""CA9d: original ordinary WonderSwan scanline and blank timer cadence."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent/'conformance'
sys.path[:0]=[str(D/'ca9-timing'),str(D/'gb-video')]
import build
import oracle
from adapter import capture
def digest(data):return hashlib.sha256(data).hexdigest()

def decoded(frame):
    assert len(frame)==oracle.WIDTH*oracle.HEIGHT*3
    vals=[]
    for y,n in ((4,8),(7,16),(10,16),(13,8),(16,8)):
        vals.append(sum((frame[(y*8*oracle.WIDTH+(4+j)*8)*3:(y*8*oracle.WIDTH+(4+j)*8)*3+3]==bytes(3))<<j for j in range(n)))
    assert frame==oracle.expected(vals)
    return vals

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture-only',action='store_true')
    p.add_argument('--core',type=Path)
    p.add_argument('--core-sha256')
    a=p.parse_args()
    if bool(a.core)!=bool(a.core_sha256):p.error('supply core and SHA together')
    core=None
    if a.core:
        core=a.core.resolve(strict=True)
        if digest(core.read_bytes())!=a.core_sha256.lower():p.error('core SHA mismatch')
    assembler,objcopy=shutil.which('as'),shutil.which('objcopy')
    if not assembler or not objcopy:
        print('SKIP pinned GNU Binutils unavailable')
        return 77
    for tool in (assembler,objcopy):
        version=subprocess.check_output([tool,'--version'],text=True).splitlines()[0]
        if not version.endswith(' 2.44'):print('SKIP pinned GNU Binutils 2.44 required');return 77
        print(version,'SHA',digest(Path(tool).read_bytes()))
    vals=(159,0xff01,0xfe02,7,158)
    assert decoded(oracle.expected(vals))==list(vals)
    issues=[]
    total=0
    with tempfile.TemporaryDirectory(prefix='bird-ca9-timing-') as t:
        for mode in (0,0x80):
            rom_prev=None
            run_prev=None
            label='WSC' if mode else 'WS'
            for trial in range(2):
                d=Path(t)/f'{mode}-{trial}';d.mkdir()
                rom=build.cartridge(mode,d/'build',assembler,objcopy)
                assert len(rom)==131072 and rom[-9]==bool(mode) and rom[-5]==0
                assert struct.unpack('<H',rom[-2:])[0]==sum(rom[:-2])&0xffff
                if rom_prev is not None:assert rom==rom_prev
                rom_prev=rom
                if not core or a.fixture_only:continue
                run=d/'run';run.mkdir()
                path=run/('original.wsc' if mode else 'original.ws');path.write_bytes(rom)
                info={}
                prev=Path.cwd()
                try:
                    os.chdir(run)
                    frames=capture(core,path,44,{},geometry=(oracle.WIDTH,oracle.HEIGHT),
                                   checkpoints=set(range(12,44,2)),directories=run,expected_format=2,timing=info)
                finally:os.chdir(prev)
                assert sorted(f.name for f in run.iterdir())==[path.name]
                assert len(frames)==16 and len(info['audio_counts'])==16
                assert info['sample_rate']==oracle.SAMPLE_RATE and abs(info['fps']-float(oracle.FPS))<0.005
                values=[decoded(raw) for raw in frames]
                for i,(lines,h,v,seq,total_readback) in enumerate(values):
                    if lines!=oracle.LINES:issues.append(('scanlines',label,trial,i,lines,oracle.LINES))
                    if total_readback!=oracle.LINES-1:issues.append(('readback',label,trial,i,total_readback,oracle.LINES-1))
                    assert seq==(values[0][3]+i)%256
                    if i:
                        assert values[i-1][2]-v==2,('VBlank counter',label,i,values[i-1],values[i])
                        if values[i-1][1]-h!=2*oracle.LINES:issues.append(('HBlank timer',label,trial,i,values[i-1][1]-h,2*oracle.LINES))
                        delta=info['audio_counts'][i]-info['audio_counts'][0]
                        lo,hi=oracle.bounds(i*2)
                        if not lo<=delta<=hi:issues.append(('audio',label,trial,i,delta,(lo,hi)))
                    total+=oracle.WIDTH*oracle.HEIGHT
                run_data=(frames,info)
                if run_prev is not None:assert run_prev==run_data
                run_prev=run_data
                print('HOST CORE',label,trial,'FPS',info['fps'],'first/last',values[0],values[-1],
                      'PCM delta',info['audio_counts'][-1]-info['audio_counts'][0],
                      'sequence SHA',digest(b''.join(frames)),flush=True)
            print('HOST fixture',label,digest(rom_prev))
    if a.fixture_only:return 0
    if not core:
        print('SKIP approved SHA-pinned native core absent')
        return 77
    print('HOST decoded raster placements',total)
    if issues:
        for name in sorted({i[0] for i in issues}):
            cases=[i for i in issues if i[0]==name]
            print('FAIL',name,len(cases),'first',cases[0],'last',cases[-1])
        return 1
    return 0
if __name__=='__main__':sys.exit(main())
