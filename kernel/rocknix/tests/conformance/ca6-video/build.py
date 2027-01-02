"""Original public-spec Z80/Sega Mode 4 test-cartridge emitter."""
from pathlib import Path

# Deliberately use only full-intensity component values: exact RGB endpoints
# are representable on both the SMS 2-bit and GG 4-bit DACs.
def tile_pixel(tile, x, y):
    if tile == 0:
        return 0
    return (tile + x * (tile % 3 + 1) + y * 2) % 8

def tile_bytes(tile):
    out = bytearray()
    for y in range(8):
        for plane in range(4):
            byte = 0
            for x in range(8):
                byte |= ((tile_pixel(tile, x, y) >> plane) & 1) << (7 - x)
            out.append(byte)
    return out

def name_bytes():
    out = bytearray()
    for row in range(28):
        for col in range(32):
            tile = (col + 2 * row) % 5
            word = tile | ((col & 1) << 9) | ((row & 1) << 10)
            word |= (((col >> 1) ^ row) & 1) << 11
            word |= (int((col + row) % 4 == 0) << 12)
            out.extend(word.to_bytes(2, "little"))
    return out

# Deliberate overlap between sprites 0 and 1; no scanline has >8 sprites.
# Values are display-space top/left positions, not encoded Y bytes.
SPRITES = ((83, 57, 6), (86, 60, 8), (121, 91, 10), (179, 129, 12),
           (33, 17, 14), (220, 173, 4))

def palette(gg):
    out = bytearray()
    for bank in range(2):
        for color in range(16):
            bits = (color & 7) ^ (7 if bank else 0)
            r, g, b = (bits & 1), ((bits >> 1) & 1), ((bits >> 2) & 1)
            if gg:
                out.extend((r * 15 | (g * 15 << 4), b * 15))
            else:
                out.append(r * 3 | (g * 3 << 2) | (b * 3 << 4))
    return out

def build(gg=False, tall=False):
    rom = bytearray(32768)
    # Reset, IRQ and NMI vectors. The scene never enables interrupts.
    rom[:3] = bytes((0xC3, 0x00, 0x01))  # JP $0100
    rom[0x38:0x3A] = bytes((0xED, 0x4D))  # RETI
    rom[0x66:0x68] = bytes((0xED, 0x45))  # RETN
    code = bytearray((0xF3, 0x31, 0xF0, 0xDF, 0xDB, 0xBF))  # DI, LD SP,$DFF0, IN A,($BF)
    def emit(*ops):
        code.extend(ops)
    def out(port, value):
        # LD A,n; OUT (n),A; three NOPs. Each pair of writes is
        # separated by >=30 T-states even before display is disabled.
        emit(0x3E, value, 0xD3, port, 0x00, 0x00, 0x00)
    def reg(n, value):
        out(0xBF, value)
        out(0xBF, 0x80 | n)
    def copy(src, addr, content, cram=False):
        out(0xBF, addr & 0xFF)
        out(0xBF, 0xC0 if cram else (0x40 | (addr >> 8)))
        count = len(content)
        assert count and src + count <= 0x7FF0
        emit(0x21, src & 255, src >> 8, 0x01, count & 255, count >> 8)
        # LD A,(HL); OUT ($BE),A; INC HL; DEC BC; LD A,B; OR C;
        # JR NZ,-9. This uses >=43 T-states between data port writes.
        emit(0x7E, 0xD3, 0xBE, 0x23, 0x0B, 0x78, 0xB1, 0x20, 0xF7)
        rom[src:src+count] = content
    # Turn the display off before the other writes, mute all PSG channels.
    reg(1, 0x80 | (2 if tall else 0))
    for volume in (0x9F, 0xBF, 0xDF, 0xFF):
        out(0x7F, volume)
    # 192-line Mode 4; background at $3800, SAT at $3F00, sprite
    # patterns from low bank. R3/R4 ignored by Mode 4.
    for n, value in ((0, 0x26), (2, 0xFF), (3, 0xFF), (4, 0xFF),
                     (5, 0xFF), (6, 0xFB), (7, 0xF0), (8, 13), (9, 11), (10, 0xFF)):
        reg(n, value)
    copy(0x1000, 0, b"".join(tile_bytes(t) for t in range(16)))
    copy(0x1200, 0x3800, name_bytes())
    sat = bytearray(256)
    for i, (x, y, tile) in enumerate(SPRITES):
        sat[i] = y - 1
        sat[128+2*i:130+2*i] = bytes((x,tile))
    sat[len(SPRITES)] = 0xD0  # 192-line sprite terminator
    copy(0x1900, 0x3F00, sat)
    copy(0x1A00, 0, palette(gg), cram=True)
    # Enable display only after complete deterministic scene setup.
    reg(1, 0xC0 | (2 if tall else 0))
    emit(0x18, 0xFE)  # JR $
    assert 0x100 + len(code) <= 0x1000
    rom[0x100:0x100+len(code)] = code
    # Official cartridge format; not a copied game/BIOS.
    rom[0x7FF0:0x7FF8] = b"TMR SEGA"
    rom[0x7FFA:0x7FFC] = (sum(rom[:0x7FF0]) & 0xFFFF).to_bytes(2, "little")
    rom[0x7FFF] = 0x6C if gg else 0x4C  # export GG/SMS, 32KiB
    return bytes(rom)

def cases():
    for target in ("sms", "gg"):
        for height in (8, 16):
            yield target, height

def write_to(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    for target, height in cases():
        (directory / f"mode4-{height}.{target}").write_bytes(build(target=="gg",height==16))
