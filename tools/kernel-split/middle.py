#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The middle part of a split kernel, as START's second core unpacks it (docs/KERNEL_SPLIT.md, "While Linux starts").

    middle.py FILE      say what such a file holds, and refuse a damaged one

It lies in front of the first early archive, in gzip files of 64 KiB that hold an empty archive each. The bytes are in a field of
their heads that every tool skips, and so does U-Boot, which looks into none. Linux skips all of it: split.py tells it how much
that is. The layout is kernel/bird-boot/middle.h's.
"""
from pathlib import Path
import runpy
import struct
import sys
import zlib

FILE, DATA, EACH, PIECE, PIECES, STEP = 1 << 16, 16, 65440, 32 << 10, 60, 4096     # as in middle.h
MARK, HEAD = b'BMIDDLE1', struct.Struct(f'<8s4IQ{PIECES}Q')
FRAMED, FRAMES, LIST = b'BMIDDLE2', 30, struct.Struct('<8s4IQ')   # the same for START on four cores: many frames, and their list
SENT = 0xdeadb12d                                   # START's own mark at the end of each step, while the card hasn't sent it
FIELD = b'bm'
pair = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'kernel/bird-boot/pair.py'))
xxh64 = pair['xxh64']


def empty():
    """An archive (newc) without a file, packed."""
    name = b'TRAILER!!!\0'
    plain = b'070701' + b'%08X' * 13 % (0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name), 0) + name
    plain += bytes(-len(plain) % 512)
    packer = zlib.compressobj(9, zlib.DEFLATED, -15)
    return packer.compress(plain) + packer.flush() + struct.pack('<2I', zlib.crc32(plain), len(plain))


def head(at, plain, packed):
    """plain: what Linux runs, for the place AT in its Image. packed: the same as START unpacks it."""
    sums = [xxh64(plain[n:n + PIECE]) for n in range(0, len(plain), PIECE)]
    if at % 4096 or len(plain) % 4096 or not 0 < len(sums) <= PIECES:
        raise ValueError(f'a middle part of {len(plain)} bytes doesn\'t fit (at most {PIECES * PIECE})')
    return HEAD.pack(MARK, at, len(plain), len(packed), len(sums), 0, *sums, *[0] * (PIECES - len(sums)))


def in_frames(at, changed, packer):
    """(head, packed) for START on four cores. changed: the bytes as branch.py packs them. A frame's sum is of what is packed."""
    rows, packed = pair['in_frames'](*packer, changed)
    if at % 4096 or len(changed) % 4096 or not 0 < len(rows) // 16 <= FRAMES:
        raise ValueError(f'a middle part of {len(changed)} bytes doesn\'t fit (at most {FRAMES * pair["FRAME"]})')
    return LIST.pack(FRAMED, at, len(changed), len(packed), len(rows) // 16, 0) + rows.ljust(16 * FRAMES, b'\0'), packed


def wrap(data):
    """DATA in the heads of gzip files, up to a whole page. A theme's or a picture's program lays the archive's files behind each
    other again, each on a multiple of 512 (themes.py). So the last one fills its page, and all keep their places."""
    done, end = b'', empty()
    for n in range(0, len(data), EACH):
        field = data[n:n + EACH]
        field = field.ljust(min(EACH, -(-(DATA + len(field) + len(end)) // 4096) * 4096 - DATA - len(end)), b'\0')
        done += struct.pack('<4BI2BH2sH', 0x1f, 0x8b, 8, 4, 0, 0, 255, len(field) + 4, FIELD, len(field)) + field + end
        done += bytes(-len(done) % 512)
    assert not len(done) % 4096
    if any(struct.unpack_from('<I', done, at)[0] == SENT for at in range(STEP - 4, len(done), STEP)):
        raise ValueError('a step ends with the mark that means it is not there yet')
    return done


def unwrap(file):
    """(head's fields, packed bytes, bytes of FILE that belong to it), or None if FILE begins with something else."""
    if file[:4] != b'\x1f\x8b\x08\x04' or file[DATA:DATA + len(MARK)] not in (MARK, FRAMED):
        return None
    if len(file) < DATA + HEAD.size:
        raise ValueError('short middle head')
    fields = HEAD.unpack_from(file, DATA)
    mark, base, plain, packed, count, zero = fields[:6]
    step, maximum = (pair['FRAME'], FRAMES) if mark == FRAMED else (PIECE, PIECES)
    if (zero or (base | plain) % STEP or not 0 < count <= maximum or count != -(-plain // step)
            or not 0 < packed <= len(file)):
        raise ValueError('bad middle sizes')
    want, data, at = HEAD.size + fields[3], b'', 0
    while len(data) < want:
        if len(file) < at + DATA:
            raise ValueError('short middle part')
        size, = struct.unpack_from('<H', file, at + DATA - 2)
        if (file[at:at + 4] != b'\x1f\x8b\x08\x04' or file[at + 12:at + 14] != FIELD
                or not 0 < size <= EACH or struct.unpack_from('<H', file, at + 10)[0] != size + 4
                or (size != EACH and len(data) + size < want)):
            raise ValueError('a damaged middle part')
        data += file[at + DATA:at + DATA + size]
        at += FILE
    end = at - FILE + -(-(DATA + size + len(empty())) // STEP) * STEP
    if end > len(file) or data[want:].strip(b'\0'):
        raise ValueError('a damaged middle part')
    if mark == FRAMED:
        offset = HEAD.size
        for i in range(count):
            check, size, zero = struct.unpack_from('<Q2I', data, LIST.size + i * 16)
            if zero or not 0 < size <= want - offset or xxh64(data[offset:offset + size]) != check:
                raise ValueError('a damaged middle frame')
            offset += size
        if offset != want:
            raise ValueError('wrong length of middle frames')
    return fields, data[HEAD.size:want], end



def without(archive):
    """An early archive for another kernel than its own."""
    found = unwrap(archive)
    return archive[found[2]:] if found else archive


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    found = unwrap(Path(sys.argv[1]).read_bytes())
    if not found:
        sys.exit('no middle part')
    print(f'{found[0][2]} bytes for {found[0][1]:#x}, packed {found[0][3]}, {found[2]} of the file')
