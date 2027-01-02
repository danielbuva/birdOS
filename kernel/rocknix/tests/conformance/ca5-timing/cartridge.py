#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""Original Mode V VBlank edge witness, no content or persistence."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ca5-vdp"))
from diagnostic import Cartridge, check_header

MARKER = (255, 255, 255)
CYCLE = ((255, 0, 0), (0, 255, 0), (0, 0, 255),
         (255, 255, 0), (0, 255, 255), (255, 0, 255))


def cram(rgb):
    r, g, b = rgb
    return ((b // 255) * 14 << 8) | ((g // 255) * 14 << 4) | (r // 255) * 14


def branch(c, opcode, target):
    # Bcc.s, displacement relative to the next instruction.
    offset = target - (len(c.code) + 2)
    assert -128 <= offset <= 127 and offset != 0
    c.op("H", opcode | (offset & 0xff))


def wait_edge(c):
    # Wait for a genuinely new VBlank, not another read within the same one.
    for opcode in (0x6600, 0x6700):  # BNE while set, BEQ while clear
        start = len(c.code)
        c.op("HI", 0x3039, 0xc00004)  # MOVE.W VDP status,D0
        c.op("HH", 0x0800, 3)         # BTST #3,D0 (VB)
        branch(c, opcode, start)


def build(period, region):
    assert period in (1, 2) and region in ("U", "E")
    c = Cartridge()
    c.op("HH", 0x46fc, 0x2700)  # IRQ disabled; use documented VB status
    c.op("HIHHH", 0x1039, 0xa10001, 0x0200, 0x000f, 0x670a)
    c.move_l(0x53454741, 0xa14000)  # same ordinary version-dependent init as CA5a
    c.op("HI", 0x3039, 0xc00004)
    # PAL's documented 30-cell mode avoids a post-capture border crop.
    mode = 0x0c if region == 'E' else 0x04
    regs = [4, mode, 0x30, 0x2c, 7, 0x68, 0, 0, 0, 0, 0xff,
            0, 0x81, 0x3c, 0, 2, 1, 0, 4, 0, 0, 0, 0, 0]
    for n, value in enumerate(regs):
        c.reg(n, value)
    # Zero VRAM, CRAM and VSRAM through ordinary word writes with display off.
    c.data(1, 0, [])
    c.op("H", 0x7000)          # MOVEQ #0,D0
    c.op("HH", 0x323c, 32767)  # MOVE.W #32767,D1
    clear = len(c.code)
    c.op("HI", 0x33c0, 0xc00000)  # MOVE.W D0,VDP data
    # DBRA D1,clear: word displacement is relative to extension word.
    offset = clear - (len(c.code) + 2)
    c.op("Hh", 0x51c9, offset)
    c.data(3, 0, [0] * 64)
    c.data(5, 0, [0] * 40)
    c.reg(1, 0x40 | mode)  # Mode V, display enabled, no V interrupt
    wait_edge(c)
    c.data(3, 0, [cram(MARKER)])  # unique white synchronization frame
    # Non-black six-colour sequence, every one or two complete blank intervals.
    cycle = len(c.code)
    for rgb in CYCLE:
        for _ in range(period):
            wait_edge(c)
        c.data(3, 0, [cram(rgb)])
    # Bcc.w branch extends from the displacement word (BRA.W).
    offset = cycle - (len(c.code) + 2)
    c.op("Hh", 0x6000, offset)
    rom = bytearray(c.finish())
    for start in (0x120, 0x150):
        rom[start:start+48] = b"ORIGINAL VBLANK WITNESS".ljust(48, b" ")
    rom[0x1f0:0x200] = region.encode().ljust(16, b" ")
    check_header(rom)
    return bytes(rom)


def oracle(period, count):
    """Expected visible colors from the fixed marker, not fitted to output."""
    return [MARKER]*period + [CYCLE[(frame//period) % len(CYCLE)]
                              for frame in range(count-period)]
