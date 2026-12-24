#!/usr/bin/env python3
"""The counting games of tools/system/save-count: their files are complete, and a save that is
old, torn or begun again is told from a good one."""
import runpy
import struct
import sys
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
rom = runpy.run_path(str(ROOT / 'tools/system/save-count/rom.py'))
read, judge, holds, unpack = rom['read'], rom['judge'], rom['holds'], rom['unpack']


def memory(pictures, starts, order='<', size=0x2000, cells=None):
    """What a game leaves after so many pictures, counted here one by one."""
    data = cells or bytearray(size)
    data[:4] = b'BIRD'
    for n in range(max(1, pictures - 300), pictures + 1):
        data[4096 + (n & 255) * 16:4112 + (n & 255) * 16] = bytes([((n >> 8) ^ n) & 255]) * 16
    data[4:16] = struct.pack(order + '3I', starts, pictures, pictures)
    return data


with tempfile.TemporaryDirectory() as folder:
    assert rom['main'](['write', folder]) == 0
    files = {p.suffix: p.read_bytes() for p in Path(folder).iterdir()}
assert {k: len(v) for k, v in files.items()} == {
    '.gb': 0x8000, '.gba': 0x10000, '.nes': 0x8010, '.sfc': 0x8000, '.md': 0x8000, '.sms': 0x20000}
# What an emulator looks at to give a game a battery.
assert files['.gb'][0x147:0x14a] == b'\x1b\0\2' and (sum(files['.gb'][0x134:0x14e]) + 25) & 255 == 0
assert b'SRAM_V' in files['.gba'] and files['.nes'][6] == 0x12 and files['.sfc'][0x7fd8] == 3
assert files['.md'][0x1b0:0x1b4] == b'RA\xf8\x20'
assert sum(struct.unpack('<HH', files['.sfc'][0x7fdc:0x7fe0])) == 0xffff

for count in (1, 5, 255, 256, 257, 4000, 65535, 65536, 70000):
    good = memory(count, 2)
    assert read(bytes(good)) == (count, 2, []), count
    wide = bytearray(0x4000)
    wide[1::2] = memory(count, 2, '>')
    assert read(bytes(wide)) == (count, 2, []), count
    wide[::2], wide[1::2] = wide[1::2], wide[::2]
    assert read(bytes(wide)) == (count, 2, []), count
    parts = [bytes(good[i:i + 4096]) for i in (0, 4096)]
    packed = b'#RZIPv\1#' + struct.pack('<IQ', 4096, len(good))
    packed += b''.join(struct.pack('<I', len(z)) + z for z in map(zlib.compress, parts))
    assert read(packed) == (count, 2, [])
    try:
        read(packed[:20 + 4 + len(zlib.compress(parts[0]))])
        raise SystemExit('a cut file passed')
    except ValueError:
        pass
# In the middle of a picture: the count is ahead, its block may be new or old.
half = memory(1000, 1)
half[8:12] = struct.pack('<I', 1001)
assert read(bytes(half)) == (1000, 1, [])
half[4096 + (1001 & 255) * 16:4112 + (1001 & 255) * 16] = bytes([(3 ^ 1001) & 255]) * 16
assert read(bytes(half)) == (1000, 1, [])
# Half an old file and half a new one, one lost sector, an empty file.
old, new = memory(1000, 1), memory(1600, 1)
assert read(bytes(new[:0x1800] + old[0x1800:]))[2] == ['128 of 256 blocks, first 128']
assert read(bytes(old[:0x1000] + new[0x1000:]))[2]
torn = new[:]
torn[0x1a00:0x1c00] = bytes(512)
assert read(bytes(torn))[2] == ['32 of 256 blocks, first 160']
assert read(bytes(0x2000))[2] == ['empty'] and read(b'\xff' * 0x2000)[2] == ['empty'] and read(b'')[2]

assert not judge((900, 2, []), 900, {1, 2})
assert judge((900, 2, []), 800, {1}) == ['began again: 2 power-ons, not [1]']
assert judge((310, 1, []), 700, {1}) == ['an old one: 310 pictures, not 700']
assert judge((900, 1, ['x']), 1, {1}) == ['x']

core = bytes(100) + struct.pack('<I', 1600) + bytes(33)
state = b'RASTATE\1MEM ' + struct.pack('<I', len(core)) + core.ljust(144, b'\0') + b'END \0\0\0\0'
assert unpack(state) == core and holds(core, 1600) and holds(core, 1601) and not holds(core, 1000)
for cut in (state[:100], state[:-8]):
    try:
        unpack(cut)
        raise SystemExit('a cut position passed')
    except ValueError:
        pass
print('ok')
