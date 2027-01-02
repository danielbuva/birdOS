#!/usr/bin/env python3
"""Native SNES NMI-count/raster-position timing witness."""
from pathlib import Path
import argparse
import hashlib
import os
import sys
import tempfile
sys.dont_write_bytecode=True
FIX=Path(__file__).resolve().parent/'conformance'/'ca4-snes-nmi'
sys.path.insert(0,str(FIX))
import build,oracle
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture-only',action='store_true')
    p.add_argument('--core',type=Path)
    p.add_argument('--core-sha256')
    p.add_argument('--out',type=Path)
    a=p.parse_args()
    if bool(a.core)!=bool(a.core_sha256):p.error('both core and digest required')
    rom=build.make()
    assert rom==build.make() and len(rom)==32768
    assert oracle.decode(oracle.expected(255))==(255,225,1,1)
    print(f'HOST fixture: original LoROM {hashlib.sha256(rom).hexdigest()}, independent NMI line/flag oracle')
    if a.out:
        a.out.mkdir(parents=True,exist_ok=False)
        (a.out/'nmi.sfc').write_bytes(rom)
    if a.core:
        core=a.core.resolve();assert hashlib.sha256(core.read_bytes()).hexdigest()==a.core_sha256
        sys.path.insert(0,str(FIX.parent/'ca4-snes-video'))
        from adapter import run
        with tempfile.TemporaryDirectory(prefix='bird-snes-nmi-') as tmp:
            d=Path(tmp);path=d/'nmi.sfc';path.write_bytes(rom)
            before=Path.cwd()
            try:
                os.chdir(d)
                frames=run(core,a.core_sha256,path,None,checkpoints=set(range(8,40)),frames=40)
            finally:os.chdir(before)
            assert sorted(p.name for p in d.iterdir())==[path.name]
            assert len(frames)==32
            values=[oracle.decode(frame) for frame in frames]
            first=values[0][0]
            for i,(value,frame) in enumerate(zip(values,frames)):
                count=(first+i)&255
                assert value==(count,225,1,1),(i,value,count,values)
                assert frame==oracle.expected(count),(i,value,'raster mismatch')
            assert 255 in [v[0] for v in values] and 0 in [v[0] for v in values]
            print(f'HOST native: 32 consecutive exact NMI counter/raster views, {values[0][0]}..{values[-1][0]}, wrap included; line 225, both flags set')
            if a.out:(a.out/'trace.csv').write_text('nmi_count,vertical,blank,nmi_flag\n'+''.join(','.join(map(str,v))+'\n' for v in values))
    print('Native emulator frame/NMI timing only, no physical hardware or birdOS matched core.')
    return 0 if a.fixture_only or a.core else 77
if __name__=='__main__':sys.exit(main())
