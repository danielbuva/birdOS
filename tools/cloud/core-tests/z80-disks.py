#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate original, self-contained read-only D88 Z80 diagnostics.

No ROM, assembler, font, firmware, disk template or binary dependency.
See z80-disks.md for the source-verified boot contracts and runtime limits.
"""
import argparse
import hashlib
from pathlib import Path
import struct


class Z80:
    """Tiny emitter: immediate opcodes, absolute labels and relative JR fixups."""
    def __init__(self, origin):
        self.origin = origin
        self.code = bytearray()
        self.labels = {}
        self.fixups = []

    def emit(self, *values):
        self.code.extend(values)

    def word(self, value):
        self.code.extend(struct.pack("<H", value))

    def imm16(self, opcode, value):
        self.emit(opcode)
        self.word(value)

    def at(self, label):
        assert label not in self.labels
        self.labels[label] = self.origin + len(self.code)

    def branch(self, opcode, label, relative=False):
        self.emit(opcode)
        self.fixups.append((len(self.code), label, relative))
        self.emit(0)
        if not relative:
            self.emit(0)

    def out8(self, port, value):
        self.emit(0x3E, value, 0xD3, port)  # LD A,value; OUT (port),A

    def out16(self, port, value):
        self.imm16(0x01, port)  # LD BC,port
        self.emit(0x3E, value, 0xED, 0x79)  # LD A,value; OUT (C),A

    def finish(self):
        for index, label, relative in self.fixups:
            addr = self.labels[label]
            if relative:
                delta = addr - (self.origin + index + 1)
                assert -128 <= delta < 128
                self.code[index] = delta & 0xFF
            else:
                struct.pack_into("<H", self.code, index, addr)
        return bytes(self.code)


def pc88():
    """PC-8801: one sector at C000; relocate before banking C000..FFFF."""
    z = Z80(0x9000)
    z.imm16(0x31, 0xBFF0)  # LD SP,BFF0; stack outside graphics window
    z.out8(0x31, 0x1B)  # 200-line color graphics displayed, RAM mapped
    z.emit(0xDB, 0x32, 0xE6, 0x9F, 0xD3, 0x32)  # standard VRAM, digital palette
    z.out8(0x53, 1)    # hide text overlay, leave graphics enabled
    for index in range(8):
        z.out8(0x54 + index, index)
    # Two different striped planes = four colors; a zero green plane.
    # Repeat-byte writes deliberately fill all 16 KiB via LDIR.
    for bank, pattern in ((0x5C, 0xAA), (0x5D, 0xF0), (0x5E, 0)):
        z.out8(bank, 0)
        z.emit(0x3E, pattern)
        z.branch(0xCD, "fill")
    z.out8(0x5F, 0)    # main memory restored
    z.out8(0x40, 0x20)  # hardware beep
    z.at("wait_x")
    z.emit(0xDB, 5, 0xE6, 1)  # IN A,(5); AND 1: X key active low
    z.branch(0x20, "wait_x", True)  # JR NZ
    # Latch visible color change and silence beep; survives release.
    z.out8(0x55, 4)
    z.out8(0x56, 6)
    z.out8(0x57, 7)
    z.out8(0x40, 0)
    z.at("done")
    z.branch(0x18, "done", True)
    z.at("fill")
    z.imm16(0x21, 0xC000)  # LD HL,C000
    z.emit(0x77)           # LD (HL),A
    z.imm16(0x11, 0xC001)  # LD DE,C001
    z.imm16(0x01, 0x3FFF)  # LD BC,3FFF
    z.emit(0xED, 0xB0, 0xC9)  # LDIR; RET
    body = z.finish()

    stub = Z80(0xC000)
    stub.emit(0xF3)  # DI; never invoke the pseudo BIOS after relocation
    stub.imm16(0x21, 0xC00F)
    stub.imm16(0x11, 0x9000)
    stub.imm16(0x01, len(body))
    stub.emit(0xED, 0xB0)  # LDIR
    stub.imm16(0xC3, 0x9000)  # JP 9000
    loader = stub.finish()
    assert len(loader) == 0x0F
    program = loader + body
    assert len(program) <= 256
    return [program.ljust(256, b"\0")]


def x1():
    """Sharp X1 default IPL header + sector 2, loaded at 8000."""
    z = Z80(0x8000)
    z.emit(0xF3)  # DI
    z.imm16(0x31, 0xF000)
    # X1 IN clears any pending simultaneous-plane output mode.
    z.imm16(0x01, 0x1A01)
    z.emit(0xED, 0x78)  # IN A,(C), read PPI B
    # 40-column CRTC configuration is inherited from IPL. Clear its text
    # cells using the hardware attribute/character I/O windows; graphics
    # are independent of external fonts.
    for port, count, pattern in ((0x2000, 0x800, 7), (0x3000, 0x800, 0x20),
                                 (0x4000, 0x4000, 0xAA),
                                 (0x8000, 0x4000, 0xF0),
                                 (0xC000, 0x4000, 0)):
        z.imm16(0x01, port)
        z.imm16(0x11, count)
        z.emit(0x26, pattern)  # LD H,value
        z.branch(0xCD, "fill")
    # AY PSG channel A tone only, period 0x100, volume 8.
    # High-byte port dispatch: 1Cxx index, 1Bxx data/read.
    for reg, value in ((0, 0), (1, 1), (7, 0x3E), (8, 8)):
        z.out16(0x1C00, reg)
        z.out16(0x1B00, value)
    z.out16(0x1C00, 14)
    z.imm16(0x01, 0x1B00)
    z.at("wait_a")
    z.emit(0xED, 0x78, 0xE6, 0x40)  # IN A,(C); AND 40, active-low button 1
    z.branch(0x20, "wait_a", True)
    # Latch visible pattern and change tone period (0x180).
    z.imm16(0x01, 0xC000)
    z.imm16(0x11, 0x4000)
    z.emit(0x26, 0xCC)
    z.branch(0xCD, "fill")
    z.out16(0x1C00, 0)
    z.out16(0x1B00, 0x80)
    z.at("done")
    z.branch(0x18, "done", True)
    z.at("fill")
    z.emit(0xED, 0x61)  # OUT (C),H
    z.emit(0x03, 0x1B, 0x7A, 0xB3)  # INC BC; DEC DE; LD A,D; OR E
    z.branch(0x20, "fill", True)
    z.emit(0xC9)
    body = z.finish()
    assert 0 < len(body) <= 256

    # The emulator's built-in IPL recognizes type 1 and first 3 extension
    # bytes "Sys". A logical starting-sector index of 1 means C0/H0/R2.
    header = bytearray(256)
    header[0] = 1
    header[1:13] = b"BIRDX1      "
    header[14:17] = b"Sys"
    struct.pack_into("<HHH", header, 0x12, len(body), 0x8000, 0x8000)
    struct.pack_into("<H", header, 0x1E, 1)
    return [bytes(header), body.ljust(256, b"\0")]


def d88(name, initial_sectors):
    """Single 2D disk, 40 cylinders, 2 sides, 16 sectors × 256 bytes."""
    assert len(name) <= 16 and name.isascii()
    header = bytearray(0x2B0)
    header[:len(name)] = name.encode("ascii")
    header[0x1A] = 0x10  # write protect
    header[0x1B] = 0     # 2D
    disk = bytearray(header)
    for track in range(80):
        struct.pack_into("<I", disk, 0x20 + 4 * track, len(disk))
        for sector in range(1, 17):
            # C/H/R/N, sector count LE16, density MFM (0), deletion,
            # status, five reserved bytes, byte count LE16.
            disk.extend(struct.pack("<BBBBH8xH", track // 2, track % 2,
                                    sector, 1, 16, 256))
            idx = track * 16 + sector - 1
            disk.extend(initial_sectors[idx] if idx < len(initial_sectors)
                        else b"\0" * 256)
    struct.pack_into("<I", disk, 0x1C, len(disk))
    return bytes(disk)


def verify(image, initial_sectors):
    """Independently inspect every D88 header/offset/sector; not a boot test."""
    assert len(image) == 0x2B0 + 80 * 16 * (16 + 256)
    assert image[0x1A:0x1C] == b"\x10\0"
    assert int.from_bytes(image[0x1C:0x20], "little") == len(image)
    offsets = struct.unpack_from("<164I", image, 0x20)
    assert not any(offsets[80:])
    cursor = 0x2B0
    for track in range(80):
        assert offsets[track] == cursor
        for sector in range(1, 17):
            assert image[cursor:cursor + 6] == bytes((track // 2, track % 2,
                                                      sector, 1, 16, 0))
            assert image[cursor + 6:cursor + 14] == b"\0" * 8
            assert image[cursor + 14:cursor + 16] == b"\0\1"
            idx = track * 16 + sector - 1
            expected = initial_sectors[idx] if idx < len(initial_sectors) else b"\0" * 256
            assert image[cursor + 16:cursor + 272] == expected
            cursor += 272
    assert cursor == len(image)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output_dir", type=Path)
    ns = ap.parse_args()
    ns.output_dir.mkdir(parents=True, exist_ok=True)
    for name, filename, sectors in (("BIRD PC88", "bird-pc88.d88", pc88()),
                                    ("BIRD X1", "bird-x1.d88", x1())):
        image = d88(name, sectors)
        verify(image, sectors)
        path = ns.output_dir / filename
        path.write_bytes(image)
        print(f"{path}: {len(image)} bytes sha256={hashlib.sha256(image).hexdigest()}")


if __name__ == "__main__":
    main()
