#!/usr/bin/env python3
"""CA11b MSX1 original static VDP cartridges and independent CPU witness."""
import argparse
import hashlib
from pathlib import Path
import struct
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent / 'conformance'
sys.path.insert(0, str(HERE / 'ca11-coleco-video'))
sys.path.insert(0, str(HERE / 'ca11-msx-video'))
import build
import build_msx
import oracle
import adapter


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compare(got, want):
    assert got[:2] == want[:2] and len(got[2]) == len(want[2])
    for i, (actual, expected) in enumerate(zip(got[2], want[2])):
        assert actual == expected, (i%want[0], i//want[0], actual, expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixture-only', action='store_true')
    parser.add_argument('--z80ex', type=Path)
    parser.add_argument('--z80ex-sha256')
    parser.add_argument('--out', type=Path, help='new directory for .rom and indexed .pgm')
    parser.add_argument('--actual-dir', type=Path, help='externally captured logical palette-index PGMs')
    args = parser.parse_args()
    if bool(args.z80ex) != bool(args.z80ex_sha256):
        parser.error('--z80ex and --z80ex-sha256 must be supplied together')
    if args.z80ex:
        args.z80ex = args.z80ex.resolve(strict=True)
        assert sha(args.z80ex.read_bytes()) == args.z80ex_sha256
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
    pixels = writes = 0
    for scene in build.SCENES:
        rom = build_msx.make(scene)
        assert rom == build_msx.make(scene) and len(rom) == 16384
        assert rom[:2] == b'AB' and struct.unpack_from('<H',rom,2) == (0x4010,)
        assert rom[4:16] == bytes(12)
        regs, chunks = build.tables(scene)
        vram = bytearray([0x9d])*16384
        for address, data in chunks:
            vram[address:address+len(data)] = data
        expected = oracle.expected(scene)
        compare(adapter.decode(regs,vram),expected)
        if args.z80ex:
            got_regs,got_vram,n = adapter.run(rom,args.z80ex,platform='msx')
            assert got_regs == regs and got_vram == vram
            assert n == sum(len(data) for _,data in chunks)
            compare(adapter.decode(got_regs,got_vram),expected)
            writes += n
        w,h,index = expected
        pgm = f'P5\n{w} {h}\n15\n'.encode()+index
        if args.out:
            (args.out/(scene+'.rom')).write_bytes(rom)
            (args.out/(scene+'.pgm')).write_bytes(pgm)
        if args.actual_dir:
            assert (args.actual_dir/(scene+'.pgm')).read_bytes() == pgm,scene
        pixels += w*h
        print(f'{scene}: {w}x{h}, ROM={sha(rom)}, palette indices={sha(index)}')
    print(f'HOST fixture pass: six original MSX1 cartridges, {pixels} expected indexed pixels')
    if args.z80ex:
        print(f'HOST direct CPU witness: six Z80 executions, {writes} VDP writes, {pixels} decoded exact pixels; not full console replay')
    if args.actual_dir:
        print(f'EXTERNAL capture comparison pass: {pixels} palette indices; capture provenance not inferred')
    else:
        print('No full MSX emulator, BIOS, physical VDP or display replay.')
    return 0 if args.fixture_only or args.z80ex or args.actual_dir else 77


if __name__ == '__main__':
    sys.exit(main())
