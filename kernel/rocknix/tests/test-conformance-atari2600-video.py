#!/usr/bin/env python3
"""CA10a ordinary original Atari 2600 playfield video and optional Stella replay."""
import argparse
import hashlib
from pathlib import Path
import tempfile
import sys

HERE = Path(__file__).resolve().parent / 'conformance' / 'atari2600-video'
sys.path.insert(0, str(HERE))
from build import CASES, build, write_roms
from oracle import expected, pgm, read_encoded
from adapter import stella_capture, compare


def check(folder):
    write_roms(folder)
    total = 0
    for name, mode in CASES.items():
        rom = (folder / (name + '.a26')).read_bytes()
        ref = expected(bool(mode & 1), bool(mode & 2))
        assert len(rom) == 4096 and rom[-4:] == b'\x00\xf0\x00\xf0'
        assert read_encoded(rom, bool(mode & 1), bool(mode & 2)) == ref
        (folder / (name + '.pgm')).write_bytes(pgm(ref))
        assert len(ref) == 30720
        total += len(ref)
        print(name, 'ROM', hashlib.sha256(rom).hexdigest(), 'logical image', hashlib.sha256(ref).hexdigest())
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixture-only', action='store_true')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--stella', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='bird-atari2600-video-') as tmp:
        work = Path(tmp)
        first, second = work / 'first', work / 'second-other'
        total = check(first)
        write_roms(second)
        for name, mode in CASES.items():
            assert (first / (name + '.a26')).read_bytes() == (second / (name + '.a26')).read_bytes()
            assert (first / (name + '.a26')).read_bytes() == build(mode)
            (second / (name + '.pgm')).write_bytes(pgm(expected(bool(mode & 1), bool(mode & 2))))
            assert (first / (name + '.pgm')).read_bytes() == (second / (name + '.pgm')).read_bytes()
        print(f'HOST PASS: four original 4KiB ROMs, {total} expected/decoded pixels, exact two-folder builds')
        if args.out:
            args.out.mkdir(parents=True, exist_ok=False)
            for file in first.iterdir():
                (args.out / file.name).write_bytes(file.read_bytes())
        if args.fixture_only:
            return 0
        if not args.stella:
            print('SKIP: no explicitly supplied pinned Stella stand-in executable')
            return 77
        try:
            import PIL.Image
        except ImportError:
            print('SKIP: optional Pillow required for PNG snapshot replay')
            return 77
        palette = {}
        visible = 0
        for name, mode in CASES.items():
            ref = expected(bool(mode & 1), bool(mode & 2))
            prior = None
            for repeat in range(2):
                capture = stella_capture(args.stella.resolve(), first / (name + '.a26'), work / f'{name}-{repeat}')
                observed = compare(capture, ref, palette)
                if prior is not None:
                    assert observed == prior, f'{name} changed between fresh processes'
                prior = observed
                visible += len(ref)
            print('STELLA', name, 'two exact fresh-process captures', hashlib.sha256(prior).hexdigest())
        assert set(palette) == {0, 1, 2, 3}
        print('PASS Debian Stella host stand-in:', visible, 'visible pixels, 4 distinct color classes', palette)
        print('No birdOS pinned emulator, hardware or analog timing claim.')
        return 0


if __name__ == '__main__':
    sys.exit(main())
