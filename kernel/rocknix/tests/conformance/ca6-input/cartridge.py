# SPDX-License-Identifier: GPL-2.0-or-later
"""Original SMS/GG Z80 controller read + visible tile witness."""


def build(gg):
    rom = bytearray(32768)
    rom[:3] = bytes((0xC3, 0, 1))
    rom[0x38:0x3a] = bytes((0xED, 0x4D))
    rom[0x66:0x68] = bytes((0xED, 0x45))
    code = bytearray((0xF3, 0x31, 0xF0, 0xDF, 0xDB, 0xBF))

    def emit(*ops):
        code.extend(ops)

    def out(port, value):
        emit(0x3e, value, 0xd3, port, 0, 0, 0)

    def reg(n, value):
        out(0xbf, value)
        out(0xbf, 0x80 | n)

    def address(addr, cram=False):
        out(0xbf, addr & 255)
        out(0xbf, 0xc0 if cram else 0x40 | addr >> 8)

    def copy(src, addr, data, cram=False):
        address(addr, cram)
        count = len(data)
        emit(0x21, src & 255, src >> 8, 0x01, count & 255, count >> 8)
        emit(0x7e, 0xd3, 0xbe, 0x23, 0x0b, 0x78, 0xb1, 0x20, 0xf7)
        rom[src:src+count] = data

    if not gg:
        # Both external ports' TR/TH pins remain inputs.
        out(0x3f, 0xff)
    reg(1, 0x80)
    for volume in (0x9f, 0xbf, 0xdf, 0xff):
        out(0x7f, volume)
    for n, v in ((0, 0x06), (2, 0xff), (3, 0xff), (4, 0xff),
                 (5, 0xff), (6, 0xfb), (7, 0), (8, 0), (9, 0), (10, 0xff)):
        reg(n, v)
    copy(0x1000, 0, bytes(32) + bytes((255, 0, 0, 0))*8)
    names = bytearray(32*28*2)
    names[2*(5*32+15)] = 1  # Invariant white reference tile.
    copy(0x1100, 0x3800, names)
    copy(0x1800, 0x3f00, bytes((0xd0,)))
    pal = bytearray(64 if gg else 32)
    if gg:
        pal[2:4] = bytes((255, 15))
    else:
        pal[1] = 0x3f
    copy(0x1900, 0, pal, cram=True)
    reg(1, 0xc0)

    # Poll the ordinary VDP status flag (cleared upon reading), and update
    # name-table entries only once per vertical blank.
    frame = len(code)
    emit(0xdb, 0xbf, 0xe6, 0x80, 0x28, 0xfa)  # IN; AND 80; JR Z,frame
    address(0x3800+2*(5*32+7))

    def tiles(bits):
        for bit in bits:
            # A = input-derived bit: explicit AND, zero/nonzero conversion.
            emit(0x78, 0xe6, 1 << bit, 0x28, 0x02, 0x3e, 1)
            # Send low tile index then zero high name byte. Space writes.
            emit(0xd3, 0xbe, 0, 0, 0, 0xaf, 0xd3, 0xbe, 0, 0, 0)

    emit(0xdb, 0xdc, 0x2f, 0x47)  # IN A,(DC); CPL; LD B,A
    tiles(range(6))
    if gg:
        emit(0xdb, 0, 0x2f, 0x47)
        tiles((7,))
    target = 0x100+frame
    emit(0xc3, target & 255, target >> 8)
    assert 0x100+len(code) <= 0x1000
    rom[0x100:0x100+len(code)] = code
    rom[0x7ff0:0x7ff8] = b'TMR SEGA'
    rom[0x7ffa:0x7ffc] = (sum(rom[:0x7ff0]) & 65535).to_bytes(2, 'little')
    rom[0x7fff] = 0x6c if gg else 0x4c
    return bytes(rom)
