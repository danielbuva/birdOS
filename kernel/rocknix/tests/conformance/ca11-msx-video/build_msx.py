# SPDX-License-Identifier: CC0-1.0
"""Original MSX1 standard AB-header cartridge and TMS9918A port setup."""
import struct
from build import tables

BASE = 0x4000
ENTRY = 0x4010


def make(scene):
    reg, chunks = tables(scene)
    rom = bytearray(0x4000)
    # INIT entry, no STATEMENT/DEVICE/TEXT entry points; reserved bytes zero.
    rom[:2] = b'AB'
    struct.pack_into('<H', rom, 2, ENTRY)
    code = bytearray((0xf3, 0x31, 0x80, 0xf3)) # DI; LD SP,F380
    # Obtain control-read port number via documented MAIN-ROM descriptor.
    # LD A,(0006h); INC A; LD C,A; IN A,(C) (clears VDP address latch)
    code.extend((0x3a, 0x06, 0, 0x3c, 0x4f, 0xed, 0x78))
    # LD A,(0007h); LD C,A; INC C => control-write port.
    code.extend((0x3a, 0x07, 0, 0x4f, 0x0c))
    fixups = []

    def out(value):
        # LD A,n; OUT (C),A; four NOPs for ordinary control port spacing.
        code.extend((0x3e, value, 0xed, 0x79, 0, 0, 0, 0))

    def wrreg(index, value):
        out(value)
        out(0x80 | index)

    wrreg(1, 0x80) # display blank, 16 KiB, VDP interrupts disabled
    for index, value in enumerate(reg):
        if index != 1:
            wrreg(index, value)
    for addr, data in chunks:
        assert 0 <= addr < addr + len(data) <= 0x4000
        out(addr & 255)
        out(0x40 | (addr >> 8))
        # Use DE as remaining byte count, C as port. Control -> data.
        code.extend((0x0d, 0x21)) # DEC C; LD HL, source
        fixups.append((len(code), data))
        code.extend((0, 0, 0x11, len(data)&255, len(data)>>8))
        # LD A,(HL); OUT (C),A; INC HL; DEC DE; LD A,D; OR E; JR NZ,-9
        # 51 T on repeat, > minimum VDP transfer interval.
        code.extend((0x7e, 0xed, 0x79, 0x23, 0x1b, 0x7a, 0xb3, 0x20, 0xf7))
        code.append(0x0c) # INC C: data -> control
    wrreg(1, reg[1])
    code.extend((0x76, 0x18, 0xfd))
    data_start = ENTRY + len(code)
    payload = bytearray()
    for fix_at, data in fixups:
        struct.pack_into('<H', code, fix_at, data_start+len(payload))
        payload.extend(data)
    end = ENTRY-BASE+len(code)+len(payload)
    assert end <= len(rom)
    rom[ENTRY-BASE:end] = code + payload
    return bytes(rom)
