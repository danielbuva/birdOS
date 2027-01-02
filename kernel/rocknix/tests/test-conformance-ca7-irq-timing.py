#!/usr/bin/env python3
"""Original PC Engine native VDC/timer interrupt counts."""
from pathlib import Path
import argparse
import hashlib
import os
import sys
import tempfile
sys.dont_write_bytecode=True
FIX=Path(__file__).resolve().parent/'conformance'/'ca7-irq-timing'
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
    if a.out:a.out.mkdir(parents=True,exist_ok=False)
    if a.core:
        core=a.core.resolve();assert hashlib.sha256(core.read_bytes()).hexdigest()==a.core_sha256
        sys.path.insert(0,str(FIX.parent/'gb-video'));from adapter import capture
    with tempfile.TemporaryDirectory(prefix='bird-ca7-timing-') as tmp:
        for reload in (3,7):
            rom=build.make(reload)
            assert rom==build.make(reload) and len(rom)==32768
            assert oracle.decode(oracle.expected(255,1234))==(255,1234,1)
            print(f'HOST fixture: reload {reload}, ROM {hashlib.sha256(rom).hexdigest()}, timer/frame {float(oracle.ratio(reload)):.9f}')
            if a.out:(a.out/(f'irq-{reload}.pce')).write_bytes(rom)
            if a.core:
                d=Path(tmp)/str(reload);d.mkdir();path=d/f'irq-{reload}.pce';path.write_bytes(rom)
                before=Path.cwd()
                try:
                    os.chdir(d)
                    frames=capture(core,path,48,{},geometry=(256,243),checkpoints=set(range(8,48)),directories=d,fullpath_contract=True)
                finally:os.chdir(before)
                assert sorted(p.name for p in d.iterdir())==[path.name] and len(frames)==40
                values=[]
                for frame in frames:
                    pixels=oracle.classify(frame);n,t,flag=oracle.decode(pixels)
                    assert flag==1 and pixels==oracle.expected(n,t),(reload,n,t,flag)
                    values.append((n,t,flag))
                oracle.check(values,reload)
                assert 255 in [v[0] for v in values] and 0 in [v[0] for v in values]
                print(f'HOST native: reload {reload}, 40 frames {values[0][0]}..{values[-1][0]}, timer count {values[0][1]}..{values[-1][1]}, all 780 frame spans within independent floor/ceil')
                if a.out:(a.out/f'irq-{reload}.csv').write_text('frame_irq_count,timer_irq_count,vblank_flag\n'+''.join(','.join(map(str,v))+'\n' for v in values))
    print('No physical IRQ cycle latency, hardware, or exact birdOS core claim.')
    return 0 if a.fixture_only or a.core else 77
if __name__=='__main__':sys.exit(main())
