#!/usr/bin/env python3
"""Three small games that answer a button, to time a press from outside.

    button.py write FOLDER      ZZTEST-button.gb .gba .sfc

The picture is one color. As every game does, they read the buttons once a picture, in the pause
before it: A held is another color, nothing else ever changes. So whoever presses A and looks at the
panel's buffer knows when the answer is there, whatever program plays the game (drive.py button).
No battery memory, no sound, no third-party data: the makers' logos in the headers are left empty."""
import struct
import sys
from pathlib import Path

import rom

NAME = 'ZZTEST-button'
GB = '''
        F3 3E 20 E0 00      | di / ld a,$20 / ldh ($00),a : the direction keys off, the buttons on
        3E 10 E0 00         | ld a,$10 / ldh ($00),a
picture: F0 44 FE 90 20 >picture | ldh a,($44) / cp 144 / jr nz
        F0 00 F0 00 F0 00   | ldh a,($00), three times, until the lines are still
        E6 01 3D            | and 1 / dec a : 0 when A is up, $FF when it is held
        E0 47               | ldh ($47),a : the shade of the empty picture
over:   F0 44 FE 90 28 >over
        18 >picture
'''
GBA = bytes.fromhex(
    '0103a0e30010a0e3b010c0e10524a0e3134e80e2b630d0e1a00053e3fcffff0ab630d0e1a00053e3fcffff1ab050d4e1010015e3'
    '1f60a0030060a013b060c2e1f3ffffea')
# In ARM code: no layers at all, then for ever: wait until line 160 is over and comes again, r5 = the buttons at $4000130,
# bit 0 is A and 0 when held, r6 = $1F or 0 to the first color at $5000000.
SFC = '''
        78 D8 A2 FF 9A      | sei / cld / ldx #$FF / txs
        A9 80 8D 00 21      | the picture off
        A9 00 8D 2C 21 8D 2D 21 | no layers: the empty picture's color is all there is
        A9 0F 8D 00 21      | the picture on
        A9 01 8D 00 42      | the console reads the pad itself
up:     AD 12 42 30 >up     | lda $4212 / bmi : until the pause is over
down:   AD 12 42 10 >down   | bpl : until the next one
read:   AD 12 42 29 01 D0 >read | until the pad is read
        AD 18 42 29 80 F0 >none | lda $4218 / and #$80 : A
        A9 1F
none:   9C 21 21 8D 22 21 9C 22 21 | stz $2121 / sta $2122 / stz $2122
        80 >up
'''


def gb():
    rom_ = bytearray(rom.gb())
    code = rom.assemble(GB, 0x150)
    rom.put(rom_, 0x150, code.ljust(0x100, b'\xff'))
    rom.put(rom_, 0x134, b'ZZTESTBUTTON'[:11])
    rom_[0x147] = rom_[0x149] = 0
    rom_[0x14d] = -(sum(rom_[0x134:0x14d]) + 25) & 255
    rom.put(rom_, 0x14e, bytes(2))
    rom.put(rom_, 0x14e, struct.pack('>H', sum(rom_) & 0xffff))
    return rom_


def gba():
    rom_ = bytearray(rom.gba())
    rom.put(rom_, 0xc0, b'\xff' * 0x400)
    rom.put(rom_, 0xc0, GBA)
    return rom_


def sfc():
    rom_ = bytearray(rom.sfc())
    rom.put(rom_, 0, b'\xff' * 0x400)
    rom.put(rom_, 0, rom.assemble(SFC, 0x8000))
    rom.put(rom_, 0x7fd6, bytes([0, 5, 0]))     # no battery
    rom.put(rom_, 0x7fdc, bytes.fromhex('ffff0000'))
    total = sum(rom_) & 0xffff
    rom.put(rom_, 0x7fdc, struct.pack('<HH', total ^ 0xffff, total))
    return rom_


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] != 'write':
        sys.exit(__doc__)
    folder = Path(sys.argv[2])
    folder.mkdir(parents=True, exist_ok=True)
    for make in (gb, gba, sfc):
        (folder / f'{NAME}.{make.__name__}').write_bytes(bytes(make()))
