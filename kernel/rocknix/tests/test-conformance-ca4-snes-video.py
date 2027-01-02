#!/usr/bin/env python3
"""Build original Mode 0 SNES diagnostic; optionally replay a pinned core."""
import argparse
import hashlib
from pathlib import Path
import struct
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent /
                       'conformance/ca4-snes-video'))
from build import build
from expected import expected_rgb, ppm
from adapter import run

ROM_SHA = '4b884afe9ae4bc855c71dd372de8126b6ebf4cf3a6bfcdbf4e2a394154f13f60'
PICTURE_SHA = 'ab58130f927f46153afcbea4f1aaede08a5fd79d83e04464f8ad5932de50607d'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--core', type=Path)
    p.add_argument('--core-sha256')
    p.add_argument('--build-only', action='store_true')
    p.add_argument('--output', type=Path, help='new dir for ROM and expected PPM')
    args = p.parse_args()
    if bool(args.core) != bool(args.core_sha256):
        p.error('--core and --core-sha256 must be supplied together')
    if args.build_only and args.core:
        p.error('--build-only and --core are mutually exclusive')
    image, picture = build(), expected_rgb()
    assert image == build() and picture == expected_rgb()
    assert hashlib.sha256(image).hexdigest() == ROM_SHA
    assert hashlib.sha256(ppm(picture)).hexdigest() == PICTURE_SHA
    complement, checksum = struct.unpack_from('<HH', image, 0x7FDC)
    assert checksum ^ complement == 0xFFFF
    assert sum(image) & 0xFFFF == checksum
    assert struct.unpack_from('<H', image, 0x7FFC)[0] == 0x8000
    assert len(image) == 32768 and len(picture) == 256*224*3
    print(f'HOST: original 32KiB LoROM {ROM_SHA}; independent PPM {PICTURE_SHA}')
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output/'ca4-mode0.sfc').write_bytes(image)
        (args.output/'expected.ppm').write_bytes(ppm(picture))
    if args.build_only:
        return 0
    if not args.core:
        print('SKIP: no pinned native SNES libretro core supplied; emulator replay not established')
        return 77
    with tempfile.TemporaryDirectory(prefix='bird-ca4-') as d:
        path = Path(d)/'ca4-mode0.sfc'
        path.write_bytes(image)
        name, frames = run(args.core, args.core_sha256, path, picture)
    print(f'HOST: {name}: {frames} stable frames, {frames*256*224} exact RGB pixels')
    return 0


if __name__ == '__main__':
    sys.exit(main())
