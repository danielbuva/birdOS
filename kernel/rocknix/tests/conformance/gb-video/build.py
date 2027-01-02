# SPDX-License-Identifier: GPL-2.0-or-later
"""Original DMG/CGB diagnostic cartridge; emit SM83 instructions without an assembler."""
import struct

CASES = ("dmg-u8", "dmg-s16", "cgb-u8", "cgb-s16")
# Boot header's cartridge-identification constant (not a cartridge image or BIOS).
HEADER_CONSTANT = bytes.fromhex(
    "CE ED 66 66 CC 0D 00 0B 03 73 00 83 00 0C 00 0D "
    "00 08 11 1F 88 89 00 0E DC CC 6E E6 DD DD D9 99 "
    "BB BB 67 63 6E 0E EC CC DD DC 99 9F BB B9 33 3E"
)
# Eight original analytic patterns: four BG/window, four objects.
ART = (
    ("01230123",)*8,
    ("00112233", "11223300", "22330011", "33001122")*2,
    ("01232100", "12321001", "23210012", "32100123")*2,
    ("33333333", "22222222", "11111111", "00000000")*2,
    ("01110000", "00111000", "00011100", "00001110",
     "00000111", "10000011", "11000001", "11100000"),
    ("00000000", "01230123", "01230123", "01230123",
     "01230123", "01230123", "01230123", "33333333"),
    ("30000001", "03000010", "00300100", "00031000",
     "00013000", "00100300", "01000030", "10000003"),
    ("11111111", "10000001", "10222001", "10202001",
     "10222001", "10000001", "10000001", "11111111"),
)
# Packed palette words; each component is exactly 0 or 31.
BG = ((0x7FFF,31,992,0),(0x7FFF,31744,1023,0),
      (0x7FFF,32736,31775,0),(0,31775,1023,0x7FFF))
OB = ((0,992,31,31744),(0,31775,32736,1023),
      (0,31,31744,992),(0,0x7FFF,31744,31))
# Screen coordinates expressed as hardware OAM offsets.
def objects(cgb):
    return (
        (20,17,4,0),
        (46,40,5,0x29 if cgb else 0x30),
        (48,44,6,0xCA if cgb else 0xC0),
        (110,109,7,2 if cgb else 0x10),
        (153,163,7,0x6B if cgb else 0x60),
    )


def encode_tiles(bank, signed):
    encoded = bytearray()
    for tile in ART:
        for row in tile:
            colors = [(int(c) + int(signed)) % 4 for c in row]
            if bank:
                colors = [3 - c for c in colors]
            for plane in (0, 1):
                encoded.append(sum(((c >> plane) & 1) << (7-x)
                                   for x, c in enumerate(colors)))
    return encoded


def map_bytes(window, attrs):
    out = bytearray()
    for row in range(32):
        for col in range(32):
            if not attrs:
                out.append((3 * col + row + 1 if window else col + 3 * row) & 3)
                continue
            out.append(((col ^ row) & 3) | ((col & 1) << 3) |
                       ((row & 1) << 5) | (((col >> 1) & 1) << 6) |
                       (((col + row) % 5 == 0) << 7))
    return out


class Program:
    def __init__(self):
        self.code = bytearray()
        self.labels = {}
        self.patches = []

    def emit(self, *b):
        self.code.extend(b)

    def label(self, name):
        assert name not in self.labels
        self.labels[name] = 0x150 + len(self.code)

    def ref(self, opcode, label):
        self.emit(opcode)
        self.patches.append((len(self.code), label))
        self.emit(0, 0)

    def write(self, address, value):
        self.emit(0x3E, value, 0xE0, address)  # LD A,n; LDH [FF00+n],A

    def copy(self, name, address, count):
        self.ref(0x21, name)  # LD HL,source
        self.emit(0x11, address & 255, address >> 8)  # LD DE,destination
        self.emit(0x01, count & 255, count >> 8)  # LD BC,count
        self.ref(0xCD, "copy")  # CALL

    def data(self, name, data):
        self.label(name)
        self.code.extend(data)

    def finish(self):
        for pos, label in self.patches:
            self.code[pos:pos+2] = struct.pack("<H", self.labels[label])
        return self.code


def build(case):
    if case not in CASES:
        raise ValueError(case)
    cgb = case.startswith("cgb")
    signed = case.endswith("s16")
    p = Program()
    p.emit(0xF3, 0x31, 0xFE, 0xFF)  # DI; LD SP,FFFE
    p.emit(0xAF, 0xEA, 0xFF, 0xFF)  # XOR A; LD [FFFF],A (IE)
    p.write(0x0F, 0)
    p.emit(0xF0, 0x40, 0xE6, 0x80)  # LCD enabled?
    p.ref(0xCA, "lcd_off")  # JP Z
    p.ref(0xCD, "vblank")  # only disable during VBlank
    p.label("lcd_off")
    p.write(0x40, 0)
    p.write(0x26, 0)
    banks = range(2) if cgb else range(1)
    for bank in banks:
        if cgb:
            p.write(0x4F, bank)
        # unsigned object data always at 8000; signed BG tiles at 9000.
        p.copy(f"unsigned{bank}", 0x8000, 128)
        p.copy(f"signed{bank}", 0x9000, 128)
        p.copy(f"bg{bank}", 0x9800, 1024)
        p.copy(f"win{bank}", 0x9C00, 1024)

    if cgb:
        p.write(0x4F, 0)
        p.write(0x6C, 0)  # CGB OAM index priority
        for index, port, words in ((0x68,0x69,BG),(0x6A,0x6B,OB)):
            p.write(index,0x80)
            for palette in words:
                for word in palette:
                    p.write(port,word & 255)
                    p.write(port,word >> 8)
    else:
        p.write(0x47,0xE4)
        p.write(0x48,0xE4)
        p.write(0x49,0x1B)
    p.copy("oam", 0xFE00, 160)
    p.write(0x42,251)
    p.write(0x43,247)
    p.write(0x4A,90)
    p.write(0x4B,108)
    p.write(0x40,0xE7 if signed else 0xF3)

    # Stable, repeated raster split. HBlank on line 71 is used for the
    # line-72 scroll; a fresh VBlank restores the upper region's scroll.
    p.label("frame")
    p.ref(0xCD, "vblank")
    p.write(0x43,247)
    p.label("line71")
    p.emit(0xF0,0x44,0xFE,71)  # LDH A,[LY]; CP 71
    p.ref(0xC2,"line71")
    p.label("hblank")
    p.emit(0xF0,0x41,0xE6,3)
    p.ref(0xC2,"hblank")
    p.write(0x43,11)
    p.ref(0xC3,"frame")

    p.label("vblank")
    p.label("leave")
    p.emit(0xF0,0x44,0xFE,144)
    p.ref(0xD2,"leave")  # JP NC
    p.label("enter")
    p.emit(0xF0,0x44,0xFE,144)
    p.ref(0xDA,"enter")  # JP C
    p.emit(0xC9)
    p.label("copy")
    p.emit(0x2A,0x12,0x13,0x0B,0x78,0xB1)  # LD A,[HL+]; LD [DE],A; INC DE; DEC BC; LD A,B; OR C
    p.ref(0xC2,"copy")
    p.emit(0xC9)
    for bank in banks:
        p.data(f"unsigned{bank}", encode_tiles(bank,False))
        p.data(f"signed{bank}", encode_tiles(bank,True))
        p.data(f"bg{bank}", map_bytes(False,bank))
        p.data(f"win{bank}", map_bytes(True,bank))
    oam = bytes(n for row in objects(cgb) for n in row)
    p.data("oam", oam + bytes(160-len(oam)))

    rom = bytearray(32768)
    rom[0x100:0x104] = bytes((0,0xC3,0x50,1))
    rom[0x104:0x134] = HEADER_CONSTANT
    rom[0x134:0x13A] = b"BIRDBG"
    rom[0x143] = 0xC0 if cgb else 0
    rom[0x144:0x146] = b"00"
    rom[0x14A] = 1
    rom[0x14B] = 0x33
    rom[0x14D] = (-sum(rom[0x134:0x14D])-25) & 255
    code = p.finish()
    assert 0x150+len(code) <= 32768
    rom[0x150:0x150+len(code)] = code
    rom[0x14E:0x150] = struct.pack(">H", sum(rom) & 65535)
    return bytes(rom)
