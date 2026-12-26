#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The save trial's carts (chip-test.c), and what a save of theirs says.
  chip-test.py build OUT [BY_ITSELF]   one .nds for each kind of save chip
  chip-test.py read SAVE...            one line for each save file"""
import json, os, struct, subprocess, sys, tempfile

# name: chip size, game code. A listed code makes an emulator take the chip from its list;
# an unlisted one makes it find out. "ir": behind an infrared eye, as Pokemon Black 2.
CHIPS = {'512b': (512, 'BA2E'), '8k': (0x2000, 'AB2E'), '64k': (0x10000, 'CA2E'), '128k': (0x20000, 'C2SE'),
         '256k': (0x40000, 'BS2E'), '512k': (0x80000, 'YC2E'), '1m': (0x100000, 'VAAE'), '1mz': (0x100000, 'BKIE'), 'ir': (0x80000, 'IREO'),
         'new8k': (0x2000, 'ZZ1E'), 'new512k': (0x80000, 'ZZ2E')}
COOKIE = b'|-DESMUME SAVE-|'


def cart(size, code, title, flags):
    here = os.path.dirname(os.path.abspath(__file__))
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(['clang', '--target=armv5te-none-eabi', '-mcpu=arm946e-s', '-marm', '-O2', '-Wall', '-Werror', '-ffreestanding', '-fno-builtin',
                        '-nostdlib', '-fuse-ld=lld', f'-DSIZE={size:#x}', *flags, '-Wl,-e,_start', '-Wl,-T,'+here+'/chip-test.ld', '-Wl,--oformat=binary',
                        '-o', d+'/bin', here+'/chip-test.c'], check=True)
        body = open(d+'/bin', 'rb').read()
    assert 0x100 < len(body) < 0x3e00
    rom = bytearray(0x20000)
    rom[0:12] = title.encode().ljust(12, b'\0'); rom[12:18] = code.encode()+b'00'
    # ARM9 at 0x200, ARM7 (a loop) at 0x4000
    struct.pack_into('<8I', rom, 0x20, 0x200, 0x02000000, 0x02000000, len(body)+3 & ~3, 0x4000, 0x02380000, 0x02380000, 4)
    struct.pack_into('<2I', rom, 0x80, len(rom), 0x200)
    rom[0x200:0x200+len(body)] = body; struct.pack_into('<I', rom, 0x4000, 0xEAFFFFFE)
    crc = 0xFFFF
    for x in rom[:0x15e]:
        crc ^= x
        for _ in range(8): crc = crc >> 1 ^ (0xA001 if crc & 1 else 0)
    struct.pack_into('<H', rom, 0x15e, crc)
    return bytes(rom)


def pattern(turn, i):
    h = (turn*0x9E3779B1 ^ i*0x85EBCA6B) & 0xFFFFFFFF
    return (h ^ h >> 13) >> 8 & 0xFF


def read(data, chip=0):
    """What a save file holds: the chip's bytes, the footer, the turn, and every byte checked, those
    of the chip alone if its size is told: an emulator may take a small one for a larger one."""
    o = dict(bytes=len(data), footer=data[-16:] == COOKIE)
    if o['footer']: o['sizes'] = [struct.unpack_from('<I', data, len(data)-122+at)[0] for at in (82, 86, 98)]; data = data[:-122]
    o['chip'] = len(data)
    if not data.strip(b'\xff') or not data.strip(b'\0'): return dict(o, state='empty')
    if data[:4] != b'BSAV': return dict(o, state='BAD', why='no mark', head=data[:16].hex())
    turn, again = struct.unpack_from('<2I', data, 4)
    o.update(turn=turn, found={1: 'empty', 2: 'good'}.get(data[12], data[12]), presses=data[13], read_back_wrong=data[14])
    size = chip or max([s for s, _ in CHIPS.values() if s <= len(data)] or [0])
    if size > len(data): return dict(o, state='BAD', why='shorter than the chip')
    wrong = sum(data[i] != pattern(turn, i) for i in range(16, size))
    return dict(o, state='good' if again == turn and not wrong and not data[14] else 'BAD', wrong=wrong, again=again)


if __name__ == '__main__':
    if sys.argv[1] == 'build':
        os.makedirs(sys.argv[2], exist_ok=True)
        for name, (size, code) in CHIPS.items():
            flags = ['-D'+f for f in sys.argv[3:]] + (['-DINFRARED'] if name == 'ir' else [])
            open(f'{sys.argv[2]}/bird-save-{name}.nds', 'wb').write(cart(size, code, 'BIRDSAVE'+name[:4].upper(), flags))
    else:
        for f in sys.argv[2:]: print(os.path.basename(f), json.dumps(read(open(f, 'rb').read())))
