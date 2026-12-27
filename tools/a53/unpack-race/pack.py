#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pack a kernel in one, two and four parts of the same packed size, for race.c.

    pack.py BROTLI_TGZ IMAGE FOLDER

BROTLI_TGZ is the archive that pair.py takes, and Brotli packs as pair.py does.
zstd is the program of that name, level 22. FOLDER gets the Image, b1.0, z1.0
and so on, and the places of the parts in b1.cuts. Takes about ten minutes.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

BIRD_BOOT = Path(__file__).resolve().parents[3] / 'kernel/bird-boot'
EVEN = 1 << 13          # packed bytes between the largest and the smallest part


def zstd(data):
    return subprocess.run(['zstd', '-q', '-c', '--single-thread', '--no-check', '--ultra', '-22', '--zstd=wlog=24',
                           f'--stream-size={len(data)}'], input=data, stdout=subprocess.PIPE, check=True).stdout


def halve(pack, data, low, high):
    """The place where both sides pack to the same size, and what they pack to."""
    first, last = low, high
    with ThreadPoolExecutor(2) as pool:
        while True:
            cut = (low + high) // 2 & ~3
            both = list(pool.map(pack, (data[first:cut], data[cut:last])))
            ahead = len(both[0]) - len(both[1])
            if abs(ahead) <= EVEN or high - low < 64:
                return cut, both
            if ahead > 0:
                high = cut
            else:
                low = cut


def main(archive, image, folder):
    folder.mkdir(parents=True)
    shutil.copyfile(image, folder / 'Image')
    data = runpy.run_path(str(BIRD_BOOT / 'branch.py'))['change'](image.read_bytes(), 1)
    with tempfile.TemporaryDirectory() as work:
        brotli, _ = runpy.run_path(str(BIRD_BOOT / 'pair.py'))['encoder'](archive, Path(work))
        for name, pack in (('b', brotli), ('z', zstd)):
            half, two = halve(pack, data, 0, len(data))
            one, front = halve(pack, data, 0, half)
            three, back = halve(pack, data, half, len(data))
            for places, packed in (((0, len(data)), [pack(data)]), ((0, half, len(data)), two),
                                   ((0, one, half, three, len(data)), front + back)):
                start = f'{name}{len(packed)}'
                (folder / f'{start}.cuts').write_text(' '.join(map(str, places)) + '\n')
                for number, part in enumerate(packed):
                    (folder / f'{start}.{number}').write_bytes(part)
                print(start, sum(map(len, packed)), 'bytes:', *map(len, packed), flush=True)


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
