#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""Build the original MD fixtures and compare exact independent expected pixels."""
import argparse
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'conformance'/'ca5-vdp'))
from diagnostic import SCENES,build,oracle,check_header,digest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,help='new empty directory for generated ROMs and expected PPMs')
    parser.add_argument('--build-only',action='store_true',help='return success for host build/oracle checks only')
    parser.add_argument('--captures',type=Path,help='optional independently captured native RGB P6 frames, named <scene>.ppm')
    args=parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True,exist_ok=False)
    pixels=0
    for scene in SCENES:
        name,width,_,_=scene
        rom=build(scene)
        check_header(rom)
        expected=oracle(scene)
        # Independent build directory is irrelevant to the pure byte emitter.
        assert build(scene)==rom
        header=f'P6\n{width} 224\n255\n'.encode()
        assert len(expected)==len(header)+width*224*3
        # Hand-derived top-window stripe: palette 2, colors 3 and 4,
        # alternating tile h-flip gives white/black/black/white runs.
        assert expected[len(header):len(header)+48]==(b'\xff'*12+b'\0'*24+b'\xff'*12)
        pixels+=width*224
        if args.output:
            (args.output/(name+'.md')).write_bytes(rom)
            (args.output/(name+'.ppm')).write_bytes(expected)
        if args.captures:
            assert (args.captures/(name+'.ppm')).read_bytes()==expected,name
        print(name,'ROM',digest(rom),'PPM',digest(expected))
    print(f'HOST: six deterministic original cartridge builds, {pixels} expected RGB pixels; '+('actual external PPMs matched' if args.captures else 'native/emulator replay NOT RUN (no supplied captures)'))
    return 0 if args.captures or args.build_only else 77

if __name__=='__main__':
    sys.exit(main())
