#!/usr/bin/env python3
"""Native Atari 2600 WSYNC/RIOT timing original raster diagnostic."""
from pathlib import Path
import argparse
import hashlib
import sys
import tempfile
sys.dont_write_bytecode=True
FIX=Path(__file__).resolve().parent/'conformance'/'atari2600-timing'
sys.path.insert(0,str(FIX))
import build,oracle

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture-only',action='store_true')
    p.add_argument('--stella',type=Path)
    p.add_argument('--out',type=Path)
    a=p.parse_args()
    if a.out:a.out.mkdir(parents=True,exist_ok=False)
    if a.stella:
        exe=a.stella.resolve()
        sys.path.insert(0,str(FIX.parent/'atari2600-video'));from adapter import stella_capture
    with tempfile.TemporaryDirectory(prefix='bird-atari2600-timing-') as tmp:
        for div in (64,1024):
            rom=build.make(div)
            assert rom==build.make(div) and len(rom)==4096
            assert oracle.decode(oracle.expected(list(range(192))))==list(range(192))
            print(f'HOST fixture: divider {div}, ROM {hashlib.sha256(rom).hexdigest()}, decrement/scanline {float(oracle.ratio(div))}')
            if a.out:(a.out/f'riot-{div}.a26').write_bytes(rom)
            if a.stella:
                path=Path(tmp)/f'riot-{div}.a26';path.write_bytes(rom)
                image=stella_capture(exe,path,Path(tmp)/f'stella-{div}')
                pixels=oracle.classify(image);values=oracle.decode(pixels)
                oracle.check(values,div)
                assert pixels==oracle.expected(values),'playfield geometry mismatch'
                print(f'HOST native: divider {div}, 192 actual RIOT samples {values[0]}..{values[-1]}, all 18336 scanline spans pass floor/ceil')
                if a.out:(a.out/f'riot-{div}.trace').write_bytes(bytes(values))
    print('Native emulator interval/raster behavior only; no physical hardware, underflow or exact birdOS core claim.')
    return 0 if a.fixture_only or a.stella else 77
if __name__=='__main__':sys.exit(main())
