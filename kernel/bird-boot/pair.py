#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pack a kernel as two halves for bird-boot's two cores (README.md, "Two halves on two cores").

    pair.py BROTLI_TGZ IMAGE OUTPUT
    pair.py zstd IMAGE OUTPUT             for a START built with ZSTD_HALVES
    pair.py frames IMAGE OUTPUT           for one built with FOUR_CORES too: many small zstd frames (frames.c)

BROTLI_TGZ is the v1.1.0 archive that build.sh takes. Its encoder is built here
without the word list, which bird-boot doesn't have. The halves get about the
same packed size, not the same Image size, so that both cores finish together. IMAGE has to be a kernel with held-core.patch. Takes about two minutes.
Both halves are unpacked again with Brotli's own decoder before OUTPUT is written, or with the zstd program that packed them.
"""
from concurrent.futures import ThreadPoolExecutor
import ctypes
import hashlib
import os
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
ARCHIVE = 'e720a6ca29428b803f4ad165371771f5398faba397edf6778837a18599ea13ff'
MARK = struct.pack('<2I8s', 0x184d2a5b, 56, b'arm64-2\0')
TURN = 1 << 16
# Packed bytes. The second half's turns come last, and it unpacks to twice as much, so with equal halves its core would finish
# later. With so much less to do both are done about 2 ms after the last byte of a split kernel's first part (README.md).
LEAD = 96 << 10
# zstd halves are for a card that is quicker than the unpacking. Then both cores should have the same work, and the first half,
# most of it instructions, takes less time for a packed byte than the tables behind them (counted for the Cortex-A53).
LEAD_ZSTD = 128 << 10
EVEN = 1 << 13          # how near is near enough
# Each core takes the next frame, so what counts is how long the last ones take. With 64 KiB of the Image that is about 1 ms.
FRAMED, FRAME, FRAMES = struct.pack('<2I8s', 0x184d2a5b, 56, b'arm64-f\0'), 1 << 16, 128


def encoder(archive, work):
    """Brotli's encoder and decoder as two functions, with nothing found in the word list and set for arm64 code.

    Most of a kernel's repeats are single instructions from anywhere before, so
    distances are multiples of four: two postfix bits say so for free. More
    rounds over each part and the context by the last byte's upper bits, which
    are an instruction's kind, help a little more. Together 0.75% of the file.
    """
    if hashlib.sha256(Path(archive).read_bytes()).hexdigest() != ARCHIVE:
        sys.exit(f'{archive}: not the v1.1.0 archive')
    with tarfile.open(archive) as file:
        file.extractall(work, filter='data')
    source = work / 'brotli-1.1.0/c'
    for name, old, new in (('backward_references_hq.c', 'for (i = 0; i < 2; i++) {', 'for (i = 0; i < 6; i++) {'),
                           ('encode.c', 'return CONTEXT_SIGNED;', 'return CONTEXT_MSB6;')):
        text = (source / 'enc' / name).read_text()
        assert text.count(old) == 1, name
        (source / 'enc' / name).write_text(text.replace(old, new))
    (work / 'none.c').write_text('''#include "enc/static_dict.h"
#include <brotli/decode.h>
#include <brotli/encode.h>
BROTLI_BOOL BrotliFindAllStaticDictionaryMatches(const BrotliEncoderDictionary* d, const uint8_t* s,
    size_t least, size_t most, uint32_t* m) { (void)d; (void)s; (void)least; (void)most; (void)m; return BROTLI_FALSE; }
size_t pack(const uint8_t* from, size_t bytes, uint8_t* to, size_t room) {
    BrotliEncoderState* s = BrotliEncoderCreateInstance(NULL, NULL, NULL);
    size_t got = 0;
    if (!s || !BrotliEncoderSetParameter(s, BROTLI_PARAM_QUALITY, 11) || !BrotliEncoderSetParameter(s, BROTLI_PARAM_LGWIN, 24) ||
        !BrotliEncoderSetParameter(s, BROTLI_PARAM_NPOSTFIX, 2) || !BrotliEncoderSetParameter(s, BROTLI_PARAM_NDIRECT, 16) ||
        !BrotliEncoderSetParameter(s, BROTLI_PARAM_SIZE_HINT, (uint32_t)bytes) ||
        !BrotliEncoderCompressStream(s, BROTLI_OPERATION_FINISH, &bytes, &from, &room, &to, &got) || !BrotliEncoderIsFinished(s)) got = 0;
    BrotliEncoderDestroyInstance(s);
    return got;
}
size_t unpack(const uint8_t* from, size_t bytes, uint8_t* to, size_t room) {
    return BrotliDecoderDecompress(bytes, from, &room, to) == BROTLI_DECODER_RESULT_SUCCESS ? room : 0;
}
''')
    files = [file for part in ('common', 'enc', 'dec') for file in sorted((source / part).glob('*.c'))
             if file.name != 'static_dict.c']
    subprocess.run([os.environ.get('HOSTCC', 'cc'), '-O2', '-shared', '-fPIC', '-I', source, '-I', source / 'include',
                    work / 'none.c', *files, '-lm', '-o', work / 'encoder.so'], check=True)
    library = ctypes.CDLL(str(work / 'encoder.so'))
    for function in (library.pack, library.unpack):
        function.restype = ctypes.c_size_t
        function.argtypes = ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t

    def pack(data):
        room = len(data) + (len(data) >> 8) + 1024
        out = ctypes.create_string_buffer(room)
        size = library.pack(data, len(data), out, room)
        if not size:
            sys.exit('Brotli failed')
        return out.raw[:size]

    def unpack(data, room):
        out = ctypes.create_string_buffer(room + 1)
        size = library.unpack(data, len(data), out, room + 1)
        return out.raw[:size]
    return pack, unpack


def frames():
    """The same two functions with the zstd program. No checksum: the head has one of the packed bytes."""
    def run(*words, data):
        return subprocess.run(['zstd', '-q', '-c', '--single-thread', *words], input=data, stdout=subprocess.PIPE, check=True).stdout
    return (lambda data: run('--no-check', '--ultra', '-22', f'--stream-size={len(data)}', data=data),
            lambda data, room: run('-d', '--memory=32MB', data=data)[:room + 1])


def halves(pack, data, lead=LEAD):
    """Where to cut so that the first side packs to so much more than the second."""
    low, high, share = 0, len(data), 0.46
    with ThreadPoolExecutor(2) as pool:
        for _ in range(8):
            cut = min(max(int(low + (high - low) * share), low + 4), high - 4) & ~3
            packed = list(pool.map(pack, (data[:cut], data[cut:])))
            ahead = len(packed[0]) - len(packed[1]) - lead
            if abs(ahead) <= EVEN:
                break
            if ahead > 0:
                high = cut
            else:
                low = cut
            # Half of what is too much has to move, at this place's own ratio.
            side = 0 if ahead > 0 else 1
            size = cut if side == 0 else len(data) - cut
            aim = cut - ahead / 2 * size / len(packed[side])
            share = min(max((aim - low) / (high - low), 0.02), 0.98)
    return cut, packed


def in_frames(pack, unpack, data):
    """DATA as frames of their own, and frames.c's list of them."""
    parts = [data[at:at + FRAME] for at in range(0, len(data), FRAME)]
    with ThreadPoolExecutor() as pool:
        packed = list(pool.map(pack, parts))
        if list(pool.map(lambda one, part: unpack(one, len(part)), packed, parts)) != parts:
            sys.exit('the frames are not these bytes again')
    return b''.join(struct.pack('<Q2I', xxh64(one), len(one), 0) for one in packed), b''.join(packed)


def framed(pack, unpack, data):
    """The file for START on four cores."""
    rows, packed = in_frames(pack, unpack, data)
    if len(rows) // 16 > FRAMES:
        sys.exit(f'{len(rows) // 16} frames, and frames.c takes {FRAMES}')
    head = FRAMED + struct.pack('<2IQ', len(data), len(rows) // 16, 0)
    return head + struct.pack('<4Q', xxh64(head + rows), 0, 0, 0) + rows + packed


def turns(first, second):
    even = min(len(first), len(second)) // TURN * TURN
    both = [part[at:at + TURN] for at in range(0, even, TURN) for part in (first, second)]
    return b''.join(both) + first[even:] + second[even:]


def known(kernel):
    """Bytes of the Image that a file of main() holds, or 0 if it is not one or not whole."""
    if kernel[:16] == FRAMED and len(kernel) >= 64:
        image, count, _, total = struct.unpack_from('<2I2Q', kernel, 16)
        rows, at = kernel[64:64 + 16 * count], 64 + 16 * count
        if not 0 < count <= FRAMES or count != -(-image // FRAME) or len(rows) != 16 * count or xxh64(kernel[:32] + rows) != total:
            return 0
        for sum_, packed, _ in struct.iter_unpack('<Q2I', rows):
            if xxh64(kernel[at:at + packed]) != sum_:
                return 0
            at += packed
        return image if at == len(kernel) else 0
    if len(kernel) < 64 or kernel[:16] != MARK:
        return 0
    image, cut, *sizes = struct.unpack_from('<4I', kernel, 16)
    even, body = min(sizes) // TURN, kernel[64:]
    if len(body) != sum(sizes) or not 0 < cut < image:
        return 0
    pieces = [body[at * TURN:(at + 1) * TURN] for at in range(2 * even)]
    rest = body[2 * even * TURN:]
    left = sizes[0] - even * TURN
    packed = b''.join(pieces[::2]) + rest[:left], b''.join(pieces[1::2]) + rest[left:]
    return image if [xxh64(kernel[:32] + part) for part in packed] == list(struct.unpack_from('<2Q', kernel, 32)) else 0


def main(archive, image, output):
    data = Path(image).read_bytes()
    if b'bird,held-core\0' not in data:
        sys.exit(f'{image}: has no held-core.patch, so it could not start its second core')
    change = runpy.run_path(str(HERE / 'branch.py'))['change']
    image, data = data, change(data, 1)
    if archive == 'frames':
        result = framed(*frames(), data)
        assert known(result) == len(data)
        Path(output).write_bytes(result)
        print(f'{len(result)} bytes, {-(-len(data) // FRAME)} frames, {len(data)} of the Image')
        return
    with tempfile.TemporaryDirectory() as work:
        pack, unpack = frames() if archive == 'zstd' else encoder(archive, Path(work))
        cut, packed = halves(pack, data, LEAD_ZSTD if archive == 'zstd' else LEAD)
        there = unpack(packed[0], cut) + unpack(packed[1], len(data) - cut)
        if change(there, -1) != image:
            sys.exit('the halves are not this kernel again')
    head = MARK + struct.pack('<4I', len(data), cut, *map(len, packed))
    sums = [xxh64(head + part) for part in packed]
    result = head + struct.pack('<4Q', *sums, 0, 0) + turns(*packed)
    assert known(result) == len(data)
    Path(output).write_bytes(result)
    print(f'{len(result)} bytes, halves {len(packed[0])} and {len(packed[1])}, cut at {cut} of {len(data)}')


def xxh64(data):
    m = (1 << 64) - 1
    p1, p2, p3, p4, p5 = (0x9E3779B185EBCA87, 0xC2B2AE3D27D4EB4F, 0x165667B19E3779F9,
                          0x85EBCA77C2B2AE63, 0x27D4EB2F165667C5)

    def turn(value, by):
        return (value << by | value >> 64 - by) & m

    def mix(lane, word):
        return turn(lane + word * p2 & m, 31) * p1 & m
    at, size = 0, len(data)
    if size >= 32:
        lanes = [p1 + p2 & m, p2, 0, -p1 & m]
        whole = size // 32 * 32
        for words in struct.iter_unpack('<4Q', data[:whole]):
            lanes = [mix(lane, word) for lane, word in zip(lanes, words)]
        at = whole
        value = sum(map(turn, lanes, (1, 7, 12, 18))) & m
        for lane in lanes:
            value = ((value ^ mix(0, lane)) * p1 + p4) & m
    else:
        value = p5
    value = value + size & m
    while at + 8 <= size:
        value = (turn(value ^ mix(0, int.from_bytes(data[at:at + 8], 'little')), 27) * p1 + p4) & m
        at += 8
    if at + 4 <= size:
        value = (turn(value ^ int.from_bytes(data[at:at + 4], 'little') * p1 & m, 23) * p2 + p3) & m
        at += 4
    for byte in data[at:]:
        value = turn(value ^ byte * p5 & m, 11) * p1 & m
    value = (value ^ value >> 33) * p2 & m
    value = (value ^ value >> 29) * p3 & m
    return value ^ value >> 32


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
