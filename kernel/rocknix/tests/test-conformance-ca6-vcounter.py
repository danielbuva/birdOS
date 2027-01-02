#!/usr/bin/env python3
"""Original SMS/GG actual native VCounter transition sequence."""
from pathlib import Path
import argparse
import hashlib
import os
import sys
import tempfile
sys.dont_write_bytecode=True
FIX=Path(__file__).resolve().parent/'conformance'/'ca6-vcounter'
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
    assert len(oracle.FRAME)==262 and len(oracle.TRACE)==525
    if a.out:a.out.mkdir(parents=True,exist_ok=False)
    if a.core:
        core=a.core.resolve()
        assert hashlib.sha256(core.read_bytes()).hexdigest()==a.core_sha256
        sys.path.insert(0,str(FIX.parent/'gb-video'))
        from adapter import capture
    with tempfile.TemporaryDirectory(prefix='bird-ca6timing-') as tmp:
        for gg in (False,True):
            suffix='gg' if gg else 'sms'
            rom=build.make(gg);want=oracle.expected(gg)
            assert rom==build.make(gg) and len(rom)==32768 and rom[0x7ff0:0x7ff8]==b'TMR SEGA'
            assert oracle.decode(want,gg)==oracle.TRACE
            print(f'HOST fixture: {suffix} ROM {hashlib.sha256(rom).hexdigest()}, 525 expected VCounter values')
            if a.out:(a.out/('counter.'+suffix)).write_bytes(rom)
            if a.core:
                d=Path(tmp)/suffix;d.mkdir()
                path=d/('counter.'+suffix);path.write_bytes(rom)
                before=Path.cwd()
                try:
                    os.chdir(d)
                    frames=capture(core,path,40,{},geometry=oracle.geometry(gg),checkpoints={19,29,39})
                finally:os.chdir(before)
                assert sorted(p.name for p in d.iterdir())==[path.name]
                assert len(frames)==3
                for frame in frames:
                    got=oracle.classify(frame,gg);trace=oracle.decode(got,gg)
                    assert trace==oracle.TRACE,(suffix,next((i for i,(u,v) in enumerate(zip(trace,oracle.TRACE)) if u!=v),None),trace[:20],trace[210:235])
                    assert got==want,(suffix,'reference raster differs')
                print(f'HOST native: {suffix} 3 exact frozen captured pictures, each recording 525 successive VCounter values across two frames')
                if a.out:(a.out/(suffix+'.trace')).write_bytes(trace)
    print('No birdOS-matched core, physical VDP timing or device claims.')
    return 0 if a.fixture_only or a.core else 77
if __name__=='__main__':sys.exit(main())
