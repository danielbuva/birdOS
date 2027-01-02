#!/usr/bin/env python3
'''CA12a: original Virtual Boy stereo framebuffer witness.'''
import argparse
import hashlib
from pathlib import Path
import struct
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).with_name('conformance')/'ca12-vb-video'))
import adapter
import build
import oracle


def digest(data):
    return hashlib.sha256(data).hexdigest()


def observed_channels(raw, fmt):
    formats = {0: (2, 10, 31), 1: (4, 16, 255), 2: (2, 11, 31)}
    size, red_shift, mask = formats[fmt]
    assert len(raw) == 384*224*size
    pixels = [int.from_bytes(raw[i:i+size], sys.byteorder) for i in range(0,len(raw),size)]
    return ([(word >> red_shift) & mask for word in pixels], [word & mask for word in pixels])


def test():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixture-only', action='store_true')
    parser.add_argument('--core', type=Path, help='local independently authorized/pinned libretro VB core')
    parser.add_argument('--core-sha256', help='expected hash of supplied shared object')
    parser.add_argument('--out', type=Path, help='optional new output directory for original ROM and expected PGM files')
    args = parser.parse_args()
    rom = build.cartridge()
    assert len(rom) == 131072 and len(rom) & (len(rom)-1) == 0
    reset = struct.unpack('<5H', rom[-16:-6])
    assert reset == (0xbc20, 0x0700, 0xb021, 0x0000, 0x1801), reset
    expected = tuple(oracle.expected_eye(i) for i in (0,1))
    assert expected[0] != expected[1]
    for  i, offset in enumerate((0x1000,0x7000)):
        actual = bytes((rom[offset+x*64+y//4] >> (2*(y%4))) & 3 for y in range(224) for x in range(384))
        assert actual == expected[i], f'eye {i} packed image disagrees'
        assert all(rom[offset+x*64+56:offset+x*64+64] == b'\0'*8 for x in range(384))
    # Compare actual separately written output files, not just Python objects.
    with tempfile.TemporaryDirectory(prefix='bird-vb-build-one-') as a, tempfile.TemporaryDirectory(prefix='bird-vb-build-two-') as b:
        pa,pb = Path(a)/'scene.vb',Path(b)/'scene.vb'
        pa.write_bytes(rom)
        pb.write_bytes(build.cartridge())
        assert pa.read_bytes() == pb.read_bytes()
    print(f'HOST: 172032 independently expected packed visible pixels, two identical ROM builds {digest(rom)}')
    for i, eye in enumerate(expected):
        print(f'eye {i} logical shade SHA256 {digest(eye)}')
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        (args.out/'scene.vb').write_bytes(rom)
        for i, eye in enumerate(expected):
            (args.out/f'eye-{i}.pgm').write_bytes(b'P5\n384 224\n3\n'+eye)
    if args.fixture_only:
        return 0
    if args.core is None:
        print('SKIP native core replay: supply authorized local core and SHA256')
        return 77
    if not args.core.is_file() or not args.core_sha256 or digest(args.core.read_bytes()) != args.core_sha256.lower():
        raise SystemExit('supplied core unavailable or SHA256 mismatch')
    samples = []
    for _ in range(2):
        raw, fmt = adapter.run(args.core, rom)
        for i, values in enumerate(observed_channels(raw,fmt)):
            levels = [{actual for exp, actual in zip(expected[i], values) if exp == shade} for shade in range(4)]
            assert all(len(group)==1 for group in levels), (i, levels)
            intensities = [next(iter(group)) for group in levels]
            assert intensities[0] == 0 and all(a < b for a,b in zip(intensities,intensities[1:])), (i, intensities)
            print(f'eye {i}: 86016 exact shade placements, strictly distinct ordered levels {intensities}')
        samples.append((fmt,raw))
    assert samples[0] == samples[1]
    print(f'HOST CORE: 344064 exact stereo shade placements across two separate game initializations; native image {digest(samples[0][1])}')
    return 0


if __name__ == '__main__':
    sys.exit(test())
