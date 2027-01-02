#!/usr/bin/env python3
"""CA11a ColecoVision original static video cartridge + independent witnesses."""
from pathlib import Path
import argparse
import hashlib
import struct
import sys

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent / 'conformance' / 'ca11-coleco-video'))
import build
import oracle
import adapter


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compare(observed, expected):
    assert observed[:2] == expected[:2], (observed[:2], expected[:2])
    got,want = observed[2],expected[2]
    assert len(got) == len(want)
    for index, (a,b) in enumerate(zip(got, want)):
        assert a == b, (index % expected[0], index // expected[0], a,b)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture-only', action='store_true', help='build and compare independent table/index raster only')
    p.add_argument('--z80ex', type=Path, help='exact local native Z80Ex library; no BIOS loaded')
    p.add_argument('--z80ex-sha256', help='required SHA256 of supplied CPU library')
    p.add_argument('--out', type=Path, help='new directory for generated cartridge and indexed PGM files')
    p.add_argument('--actual-dir', type=Path, help='external capture files <scene>.pgm, logical palette index (no analog RGB mapping)')
    args = p.parse_args()
    if bool(args.z80ex) != bool(args.z80ex_sha256):
        p.error('--z80ex and --z80ex-sha256 must be provided together')
    if args.z80ex:
        args.z80ex = args.z80ex.resolve()
        assert sha(args.z80ex.read_bytes()) == args.z80ex_sha256
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
    pixels, portbytes = 0, 0
    for scene in build.SCENES:
        rom = build.make(scene)
        assert rom == build.make(scene) and len(rom) == 32768
        assert rom[:2] == b'\x55\xaa' and struct.unpack_from('<H',rom,10) == (0x8040,)
        regs, chunks = build.tables(scene)
        vram = bytearray([0x9d])*16384
        for address, data in chunks:
            vram[address:address+len(data)] = data
        expected = oracle.expected(scene)
        compare(adapter.decode(regs,vram),expected)
        if args.z80ex:
            current_regs,current_vram,bytes_written = adapter.run(rom,args.z80ex)
            assert current_regs == regs and current_vram == vram and bytes_written == sum(len(d) for _,d in chunks), scene
            compare(adapter.decode(current_regs,current_vram),expected)
            portbytes += bytes_written
        w,h,index = expected
        pgm = f'P5\n{w} {h}\n15\n'.encode()+index
        if args.out:
            (args.out / (scene + '.col')).write_bytes(rom)
            (args.out / (scene + '.pgm')).write_bytes(pgm)
        if args.actual_dir:
            assert (args.actual_dir / (scene + '.pgm')).read_bytes() == pgm, scene
        pixels += w*h
        print(f'{scene}: {w}x{h} {w*h} expected pixels ROM={sha(rom)} indices={sha(index)}')
    print(f'HOST fixture pass: {len(build.SCENES)} original ROMs, {pixels} exact expected indices')
    if args.z80ex:
        print(f'HOST CPU witness: {len(build.SCENES)} original Z80 executions, {portbytes} VRAM writes, {pixels} exact decoded indices; not full VDP emulation')
    if args.actual_dir:
        print(f'EXTERNAL capture comparison PASS: {pixels} palette indices; capture provenance not inferred')
    else:
        print('Full ColecoVision emulator/BIOS/device replay not performed.')
    if not (args.fixture_only or args.z80ex or args.actual_dir):
        return 77
    return 0


if __name__ == '__main__':
    sys.exit(main())
