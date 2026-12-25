#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Take the late code out of a kernel that order.py linked, and put it behind the early archive.

    split.py LINKED ARCHIVE OUT     LINKED has vmlinux and Image. OUT gets Image, KERNEL,
                                    bird-initramfs.cpio.gz and late-code. Needs pyelftools and zstd.
    split.py --halves BROTLI_TGZ LINKED ARCHIVE OUT     KERNEL as two Brotli halves, for a kernel
                                    with held-core.patch too (kernel/bird-boot/pair.py)
    split.py --join ARCHIVE LATE-CODE FILE      the same late code behind another archive

The front keeps a table with every block's place, size and sum, so late code of another
kernel is refused. bird-late.c in kernel-split.patch reads it and brings the blocks in.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import runpy
import struct
import subprocess
import sys

BLOCK, BLOCKS, PAGE = 128 << 10, 64, 4096     # as in bird-late.c
PAIR = Path(__file__).resolve().parents[2] / 'kernel/bird-boot/pair.py'
branch = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'kernel/bird-boot/branch.py'))


def xxh64(data):
    """As in the kernel's lib/xxhash.c, with seed 0."""
    a, b, c, d = 11400714785074694791, 14029467366897019727, 1609587929392839161, 9650029242287828579
    m = (1 << 64) - 1

    def turn(x, n):
        return (x << n | x >> 64 - n) & m
    assert len(data) >= 32 and not len(data) % 8
    v, words = [a + b & m, b, 0, -a & m], struct.unpack(f'<{len(data) // 8}Q', data)
    whole = len(words) & ~3
    for i, lane in enumerate(v):
        for word in words[i:whole:4]:
            lane = lane + word * b & m
            lane = (lane << 31 | lane >> 33) * a & m
        v[i] = lane
    h = sum(map(turn, v, (1, 7, 12, 18))) & m
    for lane in v:
        h = ((h ^ turn(lane * b & m, 31) * a & m) * a + d) & m
    h = h + len(data) & m
    for word in words[whole:]:
        h = (turn(h ^ turn(word * b & m, 31) * a & m, 27) * a + d) & m
    h = (h ^ h >> 33) * b & m
    h = (h ^ h >> 29) * c & m
    return h ^ h >> 32


def pack(data, *more):
    return subprocess.run(['zstd', '-q', '-19', '-c', f'--stream-size={len(data)}', *more], input=data, stdout=subprocess.PIPE, check=True).stdout


def split(linked, archive):
    """The front of the Image and the archive's file with the late code."""
    from elftools.elf.elffile import ELFFile    # not needed to join
    image = (linked / 'Image').read_bytes()
    with open(linked / 'vmlinux', 'rb') as f:
        at = {s.name: s['st_value'] for s in ELFFile(f).get_section_by_name('.symtab').iter_symbols()
              if s.name in ('_text', 'bird_late', 'bird_late_end', 'bird_late_table')}
    start, end, table = (at[name] - at['_text'] for name in ('bird_late', 'bird_late_end', 'bird_late_table'))
    assert start < end and not (start | end) % PAGE and not at['_text'] % BLOCK
    cuts = [start, *range((start // BLOCK + 1) * BLOCK, end, BLOCK), end]
    assert len(cuts) - 1 <= BLOCKS
    assert not any(image[table:table + 8 + 16 * BLOCKS])
    changed = branch['change'](image, 1)
    with ThreadPoolExecutor() as pool:
        frames = list(pool.map(lambda i: pack(changed[cuts[i]:cuts[i + 1]], '--no-check'), range(len(cuts) - 1)))
    rows, place = [], 0
    for i, frame in enumerate(frames):
        rows.append(struct.pack('<2IQ', place, len(frame), xxh64(image[cuts[i]:cuts[i + 1]])))
        place += len(frame)
    words = struct.pack('<2I', place, len(frames)) + b''.join(rows)
    front = image[:start] + bytes(end - start) + image[end:]
    front = front[:table] + words + front[table + len(words):]
    return front, join(archive, b''.join(frames))


def join(archive, late):
    """The kernel finds the late code from the file's end. It begins on a page of its own."""
    return archive + bytes(-len(archive) % PAGE) + late


def halves(tgz, image, out):
    """The front for two cores. The late blocks stay in zstd: Linux unpacks them, and has no Brotli."""
    subprocess.run([sys.executable, '-B', PAIR, tgz, image, out], check=True)


def main():
    tgz = None
    if sys.argv[1] == '--halves':
        tgz = sys.argv.pop(2)
        del sys.argv[1]
    if sys.argv[1] == '--join':
        archive, late, out = map(Path, sys.argv[2:])
        out.write_bytes(join(archive.read_bytes(), late.read_bytes()))
        return
    linked, archive, out = map(Path, sys.argv[1:])
    out.mkdir(parents=True, exist_ok=True)
    front, both = split(linked, archive.read_bytes())
    (out / 'Image').write_bytes(front)
    if tgz:
        halves(tgz, out / 'Image', out / 'KERNEL')
    else:
        (out / 'KERNEL').write_bytes(branch['MARK'] + pack(branch['change'](front, 1), '--check'))
    (out / 'bird-initramfs.cpio.gz').write_bytes(both)
    late = both[len(join(archive.read_bytes(), b'')):]
    (out / 'late-code').write_bytes(late)
    print(*(f'{name} {(out / name).stat().st_size}' for name in ('KERNEL', 'bird-initramfs.cpio.gz')),
          f'late-code {len(late)}')


if __name__ == '__main__':
    main()
