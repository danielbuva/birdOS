"""Original LoROM cartridge: mode 0 all backgrounds, scroll, flips and two objects.

No SDK, copyrighted content or pre-existing ROM needed. Emit the small set of
65C816 instructions used by this program and lay out cartridge data directly.
"""
import struct


def le16(value):
    return struct.pack("<H", value)


def tile(bpp, pixel):
    result = bytearray()
    for plane in range(0, bpp, 2):
        for y in range(8):
            for bit in (plane, plane + 1):
                result.append(sum(((pixel(x, y) >> bit) & 1) << (7-x)
                                  for x in range(8)))
    return bytes(result)


def build():
    rom = bytearray(b"\xff" * 32768)
    code = bytearray()
    data_position = 0x1000  # CPU address $009000

    def emit(*values):
        code.extend(values)

    def word(value):
        code.extend(le16(value))

    def write(address, value):
        emit(0xA9, value, 0x8D)  # LDA #imm8; STA abs
        word(address)

    def put(payload):
        nonlocal data_position
        at = data_position
        data_position += len(payload)
        assert data_position < 0x7FC0
        rom[at:data_position] = payload
        return at + 0x8000

    def dma(payload, register, mode=0):
        assert len(payload) > 0
        addr = put(payload)
        for reg, val in ((0x4300, mode), (0x4301, register),
                         (0x4302, addr & 255), (0x4303, addr >> 8),
                         (0x4304, 0), (0x4305, len(payload) & 255),
                         (0x4306, len(payload) >> 8), (0x420B, 1)):
            write(reg, val)

    def vram(address, payload):
        write(0x2116, address & 255)
        write(0x2117, address >> 8)
        dma(payload, 0x18, 1)  # alternating low/high VRAM bytes

    # Emulation -> native mode, no IRQ, 8-bit A, 16-bit X/Y, known stack/DB.
    emit(0x78, 0xD8, 0x18, 0xFB, 0xC2, 0x10, 0xE2, 0x20,
         0xA2, 0xFF, 0x1F, 0x9A, 0x4B, 0xAB)
    write(0x2100, 0x8F)
    for address in (0x4200, 0x420C, 0x420D, 0x2105, 0x2106,
                    0x2123, 0x2124, 0x2125, 0x212A, 0x212B,
                    0x212C, 0x212D, 0x212E, 0x212F, 0x2130,
                    0x2131, 0x2133):
        write(address, 0)
    write(0x2101, 3)       # object tiles word $6000, 8/16 sizes
    write(0x210B, 0x10)    # BG1/BG2 bases word $0000/$1000
    write(0x210C, 0x32)    # BG3/BG4 bases word $2000/$3000
    for layer in range(4):
        write(0x2107 + layer, 0x40 + 4 * layer)
        # Same five-pixel horizontal scroll; compensate hidden first line.
        write(0x210D + 2 * layer, 5)
        write(0x210D + 2 * layer, 0)
        write(0x210E + 2 * layer, 255)
        write(0x210E + 2 * layer, 255)
    write(0x2115, 0x80)    # increment word address after high byte

    # Each BG layer has its own tile data and 8-column stripe in a 32x32 map.
    # Tile zero transparent. Tile one is an asymmetric bicolor-bit pattern.
    for layer in range(4):
        vram(0x1000 * layer, bytes(16) + tile(2, lambda x, y: (x + 2*y) % 4))
        words = []
        for row in range(32):
            for col in range(32):
                word_value = 0
                if col // 8 == layer:
                    word_value = 1 | ((col & 1) << 14) | ((row & 1) << 15)
                words.append(le16(word_value))
        vram(0x4000 + 0x400 * layer, b"".join(words))

    # Object tile zero is transparent. Tile one uses a separate 4bpp pattern.
    vram(0x6000, bytes(32) + tile(4, lambda x, y: 1+(x//2+y//2)%3
                                 if x == y or x+y == 7 else 0))
    oam = bytearray(bytes((0, 224, 0, 0)) * 128 + bytes(32))
    oam[:8] = bytes((31, 13, 1, 0x30, 161, 199, 1, 0x70))
    write(0x2102, 0)
    write(0x2103, 0)
    dma(oam, 4)
    write(0x2102, 0)
    write(0x2103, 0)

    # All channels are endpoints; exact RGB expansion is unambiguous.
    colors = [0] * 256
    for layer, rgb_words in enumerate(((31, 992, 31744), (32767, 1023, 31775),
                                      (32736, 31, 1023), (992, 31775, 32767))):
        colors[layer*32+1:layer*32+4] = rgb_words
    colors[129:132] = [32767, 1023, 31775]
    write(0x2121, 0)
    dma(b"".join(le16(c) for c in colors), 0x22)
    write(0x212C, 0x1F)   # all BGs and OBJ on main display

    # Start a complete visible frame after vblank begins. Forced blank stays
    # engaged throughout initialization. The two loops use BIT $4212 / BMI/BPL.
    emit(0x2C, 0x12, 0x42, 0x30, 0xFB, 0x2C, 0x12, 0x42, 0x10, 0xFB)
    write(0x2100, 0x0F)
    loop = 0x8000 + len(code)
    emit(0x80, 0xFE)      # BRA self; stable picture
    assert len(code) < 0x1000
    rom[:len(code)] = code

    rom[0x7FC0:0x7FD5] = b"CA4 MODE0 VIDEO      "
    rom[0x7FD5:0x7FDC] = bytes((0x20, 0, 5, 0, 1, 0, 0))  # LoROM, 32 KiB, NTSC
    # Native/emulation unused vectors point to the stable idle instruction.
    for offset in range(0x7FE0, 0x8000, 2):
        rom[offset:offset+2] = le16(loop)
    rom[0x7FFC:0x7FFE] = le16(0x8000)
    rom[0x7FDC:0x7FE0] = bytes(4)
    checksum = (sum(rom) + 510) & 0xFFFF
    rom[0x7FDC:0x7FE0] = le16(checksum ^ 0xFFFF) + le16(checksum)
    assert len(rom) == 32768 and sum(rom) & 0xFFFF == checksum
    return bytes(rom)
