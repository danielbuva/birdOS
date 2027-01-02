"""Original, deterministic ColecoVision cartridge construction (no BIOS bytes)."""
import struct

SCENES = {
    'graphics1': ('g1', 8, 1),
    'graphics1-mag': ('g1', 8, 2),
    'graphics2': ('g2', 16, 1),
    'graphics2-mag': ('g2', 16, 2),
    'multicolor': ('mc', 8, 2),
    'text': ('text', 8, 1),
}
ENTRY = 0x8040
BASE = 0x8000


def bit(bank, tile, row, column):
    return (column * 3 + row * 5 + tile * 7 + bank * 11) % 13 < 6


def sprite_bit(sprite, row, column):
    if sprite % 2 == 0:
        return (column + row + sprite * 3) % 5 < 2
    return column % 7 == (row + sprite) % 7 or row % 5 == 1


def tables(scene):
    mode, size, mag = SCENES[scene]
    cols = 40 if mode == 'text' else 32
    name = bytes((3*x + 5*y) % 32 for y in range(24) for x in range(cols))
    patterns = bytearray()
    colors = bytearray()
    for bank in range(3 if mode == 'g2' else 1):
        for tile in range(256):
            for row in range(8):
                if mode == 'mc':
                    patterns.append(((tile*5 + row*3) % 16) << 4 | (tile*5 + row*3 + 7) % 16)
                else:
                    patterns.append(sum(int(bit(bank, tile, row, x)) << (7-x)
                                        for x in range(6 if mode == 'text' else 8)))
                if mode == 'g2':
                    colors.append(((tile + row + bank*4) % 15 + 1) << 4 |
                                  (tile*2 + row + bank) % 16)
    chunks = [(0, bytes(patterns)), (0x1800, name)]
    if mode == 'g1':
        colors = bytearray(((g*3) % 15 + 1) << 4 | (g*5) % 16 for g in range(32))
    if mode in ('g1', 'g2'):
        chunks.append((0x2000, bytes(colors)))
    if mode != 'text':
        # (raw x, top y, visible colour, early-clock flag); the fourth
        # sprite is entirely transparent, but still has a valid pattern.
        specs = [(8, 28, 6, 0), (12, 32, 11, 0), (26, 96, 9, 0x80), (120, 60, 0, 0)]
        sg = bytearray(2048)
        sat = bytearray()
        for index, (x, y, color, early) in enumerate(specs):
            pattern = index * (4 if size == 16 else 1)
            sat += bytes((y-1, x, pattern, color | early))
            for sy in range(size):
                for sx in range(size):
                    if sprite_bit(index, sy, sx):
                        # The two left quadrants precede the two right ones.
                        offset = pattern*8 + (sx//8)*16 + sy
                        sg[offset] |= 1 << (7-(sx%8))
        sat += bytes((0xd0, 0, 0, 0))
        sat += bytes(128-len(sat))
        chunks += [(0x1b00, bytes(sat)), (0x3800, bytes(sg))]
    reg = [0x02 if mode == 'g2' else 0,
           0xc0 | (0x10 if mode == 'text' else 0x08 if mode == 'mc' else 0) |
           (0x02 if size == 16 else 0) | (0x01 if mag == 2 else 0),
           6, 0xff if mode == 'g2' else 0x80, 3 if mode == 'g2' else 0,
           0x36, 7, 0xf4]
    if mode == 'text':
        reg[1] = 0xd0  # text mode; sprite flags off
    return bytes(reg), chunks


def make(scene):
    reg, chunks = tables(scene)
    rom = bytearray(0x8000)
    # Standard cartridge header; direct-start test cartridge signature.
    rom[0:2] = bytes((0x55, 0xaa))
    # Four legal mirrored internal RAM pointers for conventional header users.
    struct.pack_into('<5H', rom, 2, 0x7000, 0x7080, 0x7100, 0x7128, ENTRY)
    # RST slots are JP to an original RET, NMI slot JP to original RETN.
    for i in range(7):
        rom[12+3*i:15+3*i] = bytes((0xc3, 0x30, 0x80))
    rom[33:36] = bytes((0xc3, 0x31, 0x80))
    rom[0x30:0x33] = bytes((0xc9, 0xed, 0x45))
    code = bytearray((0xf3, 0x31, 0xff, 0x73, 0xdb, 0xbf))  # DI; LD SP; read status
    fixups = []

    def out(port, value):
        code.extend((0x3e, value, 0xd3, port, 0, 0, 0, 0))

    def wrreg(index, value):
        out(0xbf, value)
        out(0xbf, 0x80 | index)

    wrreg(1, 0x80)  # blank display, 16 KiB VRAM, VDP interrupts disabled
    for index, value in enumerate(reg):
        if index != 1:
            wrreg(index, value)
    for addr, data in chunks:
        assert 0 <= addr < addr + len(data) <= 0x4000
        out(0xbf, addr & 255)
        out(0xbf, 0x40 | (addr >> 8))
        code.append(0x21)  # LD HL, source (resolved after code emission)
        fixups.append((len(code), data))
        code.extend((0, 0, 0x01, len(data) & 255, len(data) >> 8))  # LD BC,len
        # 50T per byte in the loop (comfortably beyond VDP access interval).
        # LD A,(HL); OUT (BE),A; INC HL; DEC BC; LD A,B; OR C; JR NZ,-9.
        code.extend((0x7e, 0xd3, 0xbe, 0x23, 0x0b, 0x78, 0xb1, 0x20, 0xf7))
    wrreg(1, reg[1])  # display on, keep VDP interrupts disabled
    code.extend((0x76, 0x18, 0xfd))  # HALT; loop to HALT if resumed
    data_start = ENTRY + len(code)
    payload = bytearray()
    for fix_at, data in fixups:
        struct.pack_into('<H', code, fix_at, data_start+len(payload))
        payload.extend(data)
    end = ENTRY-BASE+len(code)+len(payload)
    assert end <= len(rom)
    rom[ENTRY-BASE:end] = code + payload
    return bytes(rom)
