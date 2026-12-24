#!/usr/bin/env python3
"""Small games that count, to prove that no save is lost.

A game counts its pictures and its power-ons into its battery memory, and every
picture also changes 16 of 4,096 bytes in a way that only the count explains. So
the file alone says how far the game got, whether it went on from its position
(the power-ons stay) or began again, and whether any part of it is old or torn.

    rom.py write FOLDER             ZZTEST-count.gb .gba .nes .sfc .md .sms
    rom.py read FILE.srm...         pictures, power-ons and what is wrong

Battery memory: 0 "BIRD", 4 power-ons, 8 pictures, 12 pictures again, written last,
4096 the blocks. Block n % 256 holds (n >> 8) ^ n, 16 times. Numbers lie low byte
first. The Mega Drive's lie high byte first, in every second byte.

CODE is nes.s and snes.s from ca65 and ld65 2.19, md.s from binutils 2.42, gba.s from
clang and ld.lld 18, each file's first line says where it goes. No third-party data:
the makers' logos in the headers are left empty."""
import struct
import sys
import zlib
from pathlib import Path

NAME = 'ZZTEST-count'
SYSTEMS = {'gb': 'GB', 'gba': 'GBA', 'nes': 'FC', 'sfc': 'SNES', 'md': 'MD', 'sms': 'MS'}  # ending: the card's folder
CODE = {
    'nes': bytes.fromhex(
        '78d8a2ff9aa9008d00208d01202c022010fb2c022010fba203bd0060ddbfe0d005ca10f53022a9008500a8a9608501a220a9'
        '009100c8d0fbe601cad0f6a203bdbfe09d0060ca10f7ee0460d00dee0560d008ee0660d003ee0760a203bd08609510ca10f8'
        '2c022010fbe610d00ae611d006e612d002e613a203b5109d0860ca10f8a5100a0a0a0a8500a5104a4a4a4a09708501a51145'
        '10a00f91008810fba203b5109d0c60ca10f8a93f8d0620a9008d0620a5104a4a4a292f8d07204c64e042495244'),
    'snes': bytes.fromhex(
        '78d8a2ff9aa97048aba90f8f002100ad0000c942d015ad0100c949d00ead0200c952d007ad0300c944f027a90085008501a8'
        'a2209100c8d0fbe601cad0f6a9428d0000a9498d0100a9528d0200a9448d0300ee0400d00dee0500d008ee0600d003ee0700'
        'a203bd08009510ca10f8af12420030faaf12420010fae610d00ae611d006e612d002e613a203b5109d0800ca10f8a5100a0a'
        '0a0a8500a5104a4a4a4a09108501a5114510a00f91008810fba203b5109d0c00ca10f8a9008f212100a5108f222100a51129'
        '7f8f2221004c6e80'),
    'md': bytes.fromhex(
        '103900a100010200000f670a23fc5345474100a1400041f9002000014bf900c0000413fc000100a130f13abc80043abc8144'
        '3abc87003abc8c81014800000c8042495244671a2248323c1fff12bc0000548951c9fff8203c4249524401c8000001480008'
        '528001c800080f48001030150800000366f830150800000367f852870fc8001072001207eb8943e82000d3c12407e08abf02'
        '760f1282548951cbfffa0fc800182abcc00000003b47fffc60be'),
    'gba': bytes.fromhex(
        '0103a0e3011ba0e3031081e3b010c0e10e44a0e3015a84e2fc109fe50000a0e32b0000eb010052e10700000a0020a0e30239'
        'a0e3013053e20320c4e7fcffff1a0120a0e10000a0e32a0000eb0400a0e31f0000eb012082e2260000eb0800a0e31b0000eb'
        '0270a0e10183a0e3b600d8e1a00050e3fcffff0ab600d8e1a00050e3fcffff1a017087e20720a0e10800a0e3180000ebff00'
        '07e2003285e0272427e01010a0e30120c3e4011051e2fcffff1a0720a0e10c00a0e30e0000eb0604a0e3011ca0e3b270c0e0'
        '011051e2fcffff1ae4ffffea006084e00020d6e50130d6e5032482e10230d6e5032882e10330d6e5032c82e11eff2fe10060'
        '84e00020c6e52234a0e10130c6e52238a0e10230c6e5223ca0e10330c6e51eff2fe1424952445352414d5f56313133000000'),
}

# The Game Boy's, by hand. > is a short jump, @ a call, what follows | is for people.
GB = '''
        F3                  | di
        31 F0 DF            | ld sp,$DFF0
        3E 0A               | ld a,$0A
        EA 00 00            | ld ($0000),a
        AF                  | xor a
        EA 00 40            | ld ($4000),a
        21 00 A0            | ld hl,$A000
        2A FE 42 20 >first  | ld a,(hl+) / cp 'B' / jr nz,first
        2A FE 49 20 >first
        2A FE 52 20 >first
        2A FE 44 28 >known
first:  21 00 A0            | ld hl,$A000
clear:  AF 22               | xor a / ld (hl+),a
        7C FE C0 20 >clear  | ld a,h / cp $C0 / jr nz,clear
        21 00 A0
        3E 42 22 3E 49 22 3E 52 22 3E 44 22
known:  21 04 A0 CD @inc    | boots
        21 08 A0 11 00 C0 0E 04   | ld hl,$A008 / ld de,$C000 / ld c,4
c0:     2A 12 13 0D 20 >c0  | ld a,(hl+) / ld (de),a / inc de / dec c / jr nz
picture: F0 44 FE 90 20 >picture | ldh a,($44) / cp 144 / jr nz
        21 00 C0 CD @inc
        11 08 A0 CD @copy
        FA 00 C0 47         | ld a,($C000) / ld b,a
        CB 37 E6 0F F6 B0 67 | swap a / and 15 / or $B0 / ld h,a
        78 CB 37 E6 F0 6F   | ld a,b / swap a / and $F0 / ld l,a
        FA 01 C0 A8 0E 10   | ld a,($C001) / xor b / ld c,16
fill:   22 0D 20 >fill      | ld (hl+),a / dec c / jr nz
        11 0C A0 CD @copy
        78 E0 47            | ld a,b / ldh ($47),a : the shade of the empty picture
over:   F0 44 FE 90 28 >over
        18 >picture
inc:    34 C0 23 34 C0 23 34 C0 23 34 C9 | inc (hl) / ret nz / inc hl ...
copy:   21 00 C0 0E 04
c1:     2A 12 13 0D 20 >c1 C9
'''

# The Master System's, by hand too.
SMS = '''
        F3 ED 56 31 F0 DF   | di / im 1 / ld sp,$DFF0
        3E 08 32 FC FF      | ld a,8 / ld ($FFFC),a : battery memory at $8000
        21 00 80            | ld hl,$8000
        7E 23 FE 42 20 >first | ld a,(hl) / inc hl / cp 'B' / jr nz,first
        7E 23 FE 49 20 >first
        7E 23 FE 52 20 >first
        7E FE 44 28 >known
first:  21 00 80
clear:  AF 77 23            | xor a / ld (hl),a / inc hl
        7C FE A0 20 >clear  | ld a,h / cp $A0 / jr nz,clear
        21 00 80
        36 42 23 36 49 23 36 52 23 36 44
known:  21 04 80 CD @inc    | power-ons
        21 08 80 11 00 C0 01 04 00 ED B0 | ld hl,$8008 / ld de,$C000 / ld bc,4 / ldir
        3E C0 D3 BF 3E 81 D3 BF DB BF    | display on
picture: DB BF CB 7F 28 >picture         | in a,($BF) / bit 7,a / jr z
        21 00 C0 CD @inc
        11 08 80 CD @copy
        3A 00 C0 47         | ld a,($C000) / ld b,a
        CB 3F CB 3F CB 3F CB 3F F6 90 67 | srl a, four times / or $90 / ld h,a
        78 87 87 87 87 6F   | ld a,b / add a,a, four times / ld l,a
        3A 01 C0 A8 0E 10   | ld a,($C001) / xor b / ld c,16
fill:   77 23 0D 20 >fill
        11 0C 80 CD @copy
        AF D3 BF 3E C0 D3 BF 3A 00 C0 D3 BE | the color of the empty picture is the count
        18 >picture
inc:    34 C0 23 34 C0 23 34 C0 23 34 C9
copy:   21 00 C0 01 04 00 ED B0 C9
'''


def assemble(text, base):
    out, labels, holes = [], {}, []
    for line in text.strip('\n').split('\n'):
        line = line.split('|')[0]
        if ':' in line:
            label, line = line.split(':')
            labels[label.strip()] = len(out)
        for word in line.split():
            if word[0] in '>@':
                holes.append((len(out), word))
                out += [0] * (1 + (word[0] == '@'))
            else:
                out.append(int(word, 16))
    for at, word in holes:
        to = labels[word[1:]]
        if word[0] == '@':
            out[at:at + 2] = struct.pack('<H', base + to)
        else:
            out[at] = struct.pack('b', to - at - 1)[0]
    return bytes(out)


def put(rom, at, data):
    rom[at:at + len(data)] = data


def gb():
    rom = bytearray(b'\xff' * 0x8000)
    put(rom, 0x100, bytes(0x50))
    put(rom, 0x100, bytes.fromhex('00c35001'))
    put(rom, 0x134, b'ZZTESTCOUNT')
    put(rom, 0x147, bytes.fromhex('1b0002'))  # MBC5 with 8 KB of battery memory
    rom[0x14d] = -(sum(rom[0x134:0x14d]) + 25) & 255
    put(rom, 0x150, assemble(GB, 0x150))
    put(rom, 0x14e, struct.pack('>H', sum(rom) & 0xffff))
    return rom


def gba():
    rom = bytearray(b'\xff' * 0x10000)
    put(rom, 0, bytes(0xc0))
    put(rom, 0, bytes.fromhex('2e0000ea'))
    put(rom, 0xa0, b'ZZTESTCOUNT\0ZZTE00')
    rom[0xb2] = 0x96
    rom[0xbd] = -(sum(rom[0xa0:0xbd]) + 0x19) & 255
    put(rom, 0xc0, CODE['gba'])
    return rom


def nes():
    rom = bytearray(b'\xff' * 0x8000)
    put(rom, 0x6000, CODE['nes'])  # at $E000, in the half that never moves
    put(rom, 0x7ffa, struct.pack('<3H', 0xe000, 0xe000, 0xe000))
    return b'NES\x1a' + bytes([2, 0, 0x12, 0]) + bytes(8) + rom  # MMC1, battery, 8 KB for the picture


def sfc():
    rom = bytearray(b'\xff' * 0x8000)
    put(rom, 0, CODE['snes'])
    put(rom, 0x7fc0, b'ZZTESTCOUNT'.ljust(21) + bytes.fromhex('20020503010000'))  # 8 KB with a battery
    put(rom, 0x7fdc, bytes.fromhex('ffff0000'))
    put(rom, 0x7fe0, struct.pack('<16H', *[0x8000] * 16))
    total = sum(rom) & 0xffff
    put(rom, 0x7fdc, struct.pack('<HH', total ^ 0xffff, total))
    return rom


def md():
    rom = bytearray(b'\xff' * 0x8000)
    put(rom, 0, struct.pack('>2I', 0x00ffe000, 0x200) + struct.pack('>62I', *[0x200] * 62))
    head = b'SEGA MEGA DRIVE ' + b'(C)BIRD 2026.DEC' + b'ZZTESTCOUNT'.ljust(48) * 2 + b'GM ZZTEST-00' + bytes(4)
    head = head[:0x90].ljust(0x90) + b'J'.ljust(16)
    head += struct.pack('>4I', 0, 0x7fff, 0xff0000, 0xffffff) + b'RA\xf8\x20' + struct.pack('>2I', 0x200001, 0x203fff)
    put(rom, 0x100, head.ljust(0xf0) + b'JUE'.ljust(16))
    put(rom, 0x200, CODE['md'])
    put(rom, 0x18e, struct.pack('>H', sum(struct.unpack('>16128H', bytes(rom[0x200:]))) & 0xffff))
    return rom


def sms():
    rom = bytearray(b'\xff' * 0x20000)  # below 48 KB Gearsystem expects no battery
    put(rom, 0, bytes.fromhex('c30001'))  # jp $0100
    put(rom, 0x38, bytes.fromhex('c9'))
    put(rom, 0x66, bytes.fromhex('ed45'))  # the pause button does nothing
    put(rom, 0x100, assemble(SMS, 0x100))
    put(rom, 0x7ff0, b'TMR SEGA' + bytes(2) + struct.pack('<H', (sum(rom[:0x7ff0]) + 0xff * 0x18000) & 0xffff) + bytes.fromhex('0000004f'))
    return rom


def read(data):
    """(pictures, power-ons, [faults]) of a battery memory file, as bytes."""
    data = plain(data)
    if data[1:8:2] == b'BIRD':
        data, order = data[1::2], '>'
    elif data[2:8:2] == b'IRD':  # the Mega Drive's again, its words turned
        data, order = data[::2], '>'
    else:
        order = '<'
    if data[:4] != b'BIRD':
        return 0, 0, ['not a save' if any(data) and set(data) != {255} else 'empty']
    if len(data) < 0x2000:
        data = data.ljust(0x2000, b'\xff')
    starts, begun, done = struct.unpack(order + '3I', data[4:16])
    wrong = [] if begun in (done, done + 1) else [f'counts {begun} and {done}']
    blocks = []
    for b in range(256):
        n = done - ((done - b) & 255)
        cell = data[4096 + b * 16:4112 + b * 16]
        want = [((n >> 8) ^ n) & 255 if n > 0 else 0]
        if b == begun & 255:  # the picture that was being counted
            want.append(((begun >> 8) ^ begun) & 255)
        if not set(cell) <= set(want) and not (n <= 0 and set(cell) <= {0, 255}):
            blocks.append(b)
    if blocks:
        wrong.append(f'{len(blocks)} of 256 blocks, first {blocks[0]}')
    return done, starts, wrong


def judge(after, least, starts):
    """What is wrong with `after`, as read() gives it: fewer pictures than `least`, or a number of
    power-ons that is not in `starts`, so that the game began again."""
    pictures, on, wrong = after
    wrong = list(wrong)
    if on not in starts:
        wrong.append(f'began again: {on} power-ons, not {sorted(starts)}')
    if pictures < least:
        wrong.append(f'an old one: {pictures} pictures, not {least}')
    return wrong


def plain(data):
    """A file as it was before RetroArch packed it. An error when a part of it is missing."""
    if data[:6] != b'#RZIPv':
        return data
    total, = struct.unpack_from('<Q', data, 12)
    at, parts = 20, []
    while at < len(data):
        size, = struct.unpack_from('<I', data, at)
        parts.append(zlib.decompress(data[at + 4:at + 4 + size]))
        at += 4 + size
    data = b''.join(parts)
    if len(data) != total:
        raise ValueError(f'{len(data)} of {total} bytes')
    return data


def unpack(data):
    """The core's memory inside a saved position, or an error when a part of it is missing."""
    data = plain(data)
    if data[:7] != b'RASTATE':
        return data
    at, memory = 8, None
    while at + 8 <= len(data):
        kind, (size,) = data[at:at + 4], struct.unpack_from('<I', data, at + 4)
        if kind == b'END ':
            break
        if at + 8 + size > len(data):
            raise ValueError(f'{kind} is cut')
        if kind == b'MEM ':
            memory = data[at + 8:at + 8 + size]
        at += 8 + (size + 7 & ~7)
    else:
        raise ValueError('no end')
    if memory is None:
        raise ValueError('no memory')
    return memory


def holds(memory, pictures):
    """Whether a position was saved within a picture of the battery memory's count."""
    return any(struct.pack('<I', pictures + k) in memory for k in (0, 1, -1) if pictures + k >= 0)


def main(args):
    if args[:1] == ['write'] and len(args) == 2:
        Path(args[1]).mkdir(parents=True, exist_ok=True)
        for end in SYSTEMS:
            (Path(args[1]) / f'{NAME}.{end}').write_bytes(globals()[end]())
    elif args[:1] == ['read'] and len(args) > 1:
        bad = False
        for name in args[1:]:
            pictures, starts, wrong = read(Path(name).read_bytes())
            bad |= bool(wrong)
            print(f'{name}: {pictures} pictures, {starts} power-ons, ' + ('; '.join(wrong) or 'whole'))
        return bad
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
