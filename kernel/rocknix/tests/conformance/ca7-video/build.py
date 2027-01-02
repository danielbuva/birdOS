# SPDX-License-Identifier: CC0-1.0
"""Emit original HuCard images, with no existing ROM, SDK, or assembler."""
import struct

ORIGIN = 0xe000
BANK = 0x2000
PATTERN = 0x1000
SPRITE = 0x2000
SAT = 0x7000
SCENES = {
    "map32": (32, 0, 0),
    "map64-scroll": (64, 499, 243),
}


def words(values):
    return b"".join(struct.pack("<H", v) for v in values)


def colors():
    # 512 VCE entries, 9-bit GRB words. Background index 0 is black.
    return [0] + [(i * 73 + 19) & 511 for i in range(1, 512)]


def tile_data():
    result = []
    for kind in range(4):
        for first_plane in (0, 2):
            for y in range(8):
                word = 0
                for x in range(8):
                    color = (x + 3*y + 5*kind) & 15
                    word |= ((color >> first_plane) & 1) << (7-x)
                    word |= ((color >> (first_plane+1)) & 1) << (15-x)
                result.append(word)
    return result


def sprite_data():
    result = []
    for plane in range(4):
        for y in range(16):
            word = 0
            for x in range(16):
                color = (x + 3*y + 1) & 15
                word |= ((color >> plane) & 1) << (15-x)
            result.append(word)
    return result


def map_data(width):
    return [((x + 3*y) & 15) << 12 | ((PATTERN >> 4) + ((x + 2*y) & 3))
            for y in range(32) for x in range(width)]


class Program:
    def __init__(self):
        self.code = bytearray()
        self.transfers = []

    def emit(self, *data):
        self.code.extend(data)

    def reg(self, index, value):
        # ST0 #AR; ST1 #low; ST2 #high
        self.emit(0x03, index, 0x13, value & 255, 0x23, value >> 8)

    def store(self, address, value):
        # LDA #imm; STA abs
        self.emit(0xa9, value, 0x8d, address & 255, address >> 8)

    def transfer(self, port, data):
        # TIA source, destination, byte count. Alternate the two data ports.
        offset = len(self.code)
        self.emit(0xe3, 0, 0, port & 255, port >> 8,
                  len(data) & 255, len(data) >> 8)
        self.transfers.append((offset + 1, data))

    def vram(self, address, data):
        self.reg(0, address)
        self.emit(0x03, 2)
        self.transfer(2, words(data))

    def finish(self):
        address = ORIGIN + len(self.code)
        self.emit(0x4c, address & 255, address >> 8)  # stable self-loop
        for position, data in self.transfers:
            source = ORIGIN + len(self.code)
            self.code[position:position+2] = struct.pack("<H", source)
            self.code.extend(data)
        if len(self.code) > BANK-10:
            raise ValueError("first bank overflow")
        rom = self.code + bytes([0xff]) * (BANK-10-len(self.code))
        # All five vectors point to reset. IRQs disabled, no active source.
        rom += words([ORIGIN] * 5)
        # Headerless 32 KiB original HuCard, with reset-visible bank zero.
        return bytes(rom) * 4


def build(name):
    width, sx, sy = SCENES[name]
    p = Program()
    # SEI; CLD; CSH; LDA #ff; TAM #1; LDA #f8; TAM #2; LDX #ff; TXS
    p.emit(0x78, 0xd8, 0xd4, 0xa9, 0xff, 0x53, 1,
           0xa9, 0xf8, 0x53, 2, 0xa2, 0xff, 0x9a)
    p.store(0x1402, 7)  # mask all interrupt sources
    p.store(0x0c01, 0)  # stop timer
    p.reg(5, 0)         # display off while tables are filled
    p.store(0x0400, 0)  # 5 MHz class pixel clock
    p.store(0x0402, 0)
    p.store(0x0403, 0)
    p.transfer(0x0404, words(colors()))
    p.reg(9, 0x10 if width == 64 else 0)
    p.reg(10, 0x0202)
    p.reg(11, 0x041f)  # 32 characters visible
    p.reg(12, 0x1702)
    p.reg(13, 223)     # 224 active lines
    p.reg(14, 0x000c)
    p.vram(0, map_data(width))
    p.vram(PATTERN, tile_data())
    p.vram(SPRITE, sprite_data())
    # Two separated sprites: first in front, second behind nonzero BG.
    # SAT positions have hardware offsets (Y+64, X+32).
    sat = [64+36, 32+24, SPRITE >> 5, 0x0083,
           64+140, 32+188, SPRITE >> 5, 0x8806]
    sat += [0, 0, 0, 0] * 62
    p.vram(SAT, sat)
    p.reg(7, sx)
    p.reg(8, sy)
    p.reg(15, 0x10)    # repeat SATB copy each vblank
    p.reg(19, SAT)
    p.reg(5, 0xc0)     # enable both layers, no IRQs
    return p.finish()
