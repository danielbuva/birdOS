# SPDX-License-Identifier: GPL-2.0-or-later
"""Original CP1610 cartridge emitter for four static STIC witnesses.

The emitter uses a small, auditable subset of documented opcodes. It does not
include an EXEC or GROM, and never reads an installed cartridge or BIOS.
"""
import struct

SCENES = ("fgbg", "colorstack", "squares", "mob")
BASE = 0x5000
WORDS = 4096
CFG = b"[mapping]\n$0000 - $0FFF = $5000\n"
STACK = (1, 9, 10, 15)


def pattern(card, y):
    # Four deliberately asymmetric original patterns. High pixel bit is left.
    if card == 0:
        return sum((x < y) << (7-x) for x in range(8))
    if card == 1:
        return sum(((x + 2*y) % 5 < 2) << (7-x) for x in range(8))
    if card == 2:
        return sum((x == 1 or y == 6 or x + y == 8) << (7-x) for x in range(8))
    return sum(((x ^ y) & 3 == 0) << (7-x) for x in range(8))


def background(x, y, mode):
    card = (x + 2*y) % 4
    if mode in ("fgbg", "mob"):
        fg = (3*x + y + 1) % 8
        bg = (x + 5*y + 8) % 16
        return 0x800 | (card << 3) | fg | ((bg & 3) << 9) | ((bg & 4) << 11) | ((bg & 8) << 9)
    if mode == "squares" and (x + y) % 3 == 1:
        a, b, c, d = ((x + 2*y + k) % 8 for k in (0, 3, 5, 7))
        return 0x1000 | a | (b << 3) | (c << 6) | ((d & 3) << 9) | ((d & 4) << 11)
    fg = (x + 3*y + 4) % 16
    advance = x % 5 == 0
    return 0x800 | (card << 3) | (fg & 7) | ((fg & 8) << 9) | (advance << 13)


class Program:
    """Tiny emitter, no external assembler dependency."""
    def __init__(self):
        self.words = [0] * 13
        self.labels = {}
        self.pointer_stores = []

    def label(self, name):
        self.labels[name] = BASE + len(self.words)

    def emit(self, *words):
        self.words.extend(words)

    def store(self, addr, value):
        self.emit(0x2b8, value, 0x240, addr)  # MVII #value,R0; MVO R0,addr

    def pointer(self, label):
        self.pointer_stores.append((len(self.words)+1, label, 0))
        self.store(0x100, 0)
        self.pointer_stores.append((len(self.words)+1, label, 8))
        self.store(0x101, 0)

    def finish(self):
        def put_pair(i, label):
            addr = self.labels[label]
            self.words[i:i+2] = [addr & 255, addr >> 8]

        for i, label in enumerate(("zero", "zero", "main", "zero", "stack", "title")):
            put_pair(2*i, label)
        self.words[12] = 0x03c0
        for i, name, shift in self.pointer_stores:
            self.words[i] = self.labels[name] >> shift & 255
        assert len(self.words) < WORDS
        self.words.extend([0] * (WORDS-len(self.words)))
        return struct.pack(">4096H", *self.words)


def cartridge(mode):
    if mode not in SCENES:
        raise ValueError(mode)
    p = Program()
    p.label("zero")
    p.emit(0, int(mode in ("fgbg", "mob")))
    p.label("stack")
    p.emit(1, 1, 1, 1, 1)
    p.label("title")
    p.emit(127, *b"BIRD STIC WITNESS", 0)
    p.label("main")
    p.emit(3)  # DIS
    # System RAM is accessible while the program leaves display disabled.
    for y in range(12):
        for x in range(20):
            p.store(0x200 + y*20 + x, background(x, y, mode))
    p.pointer("first_frame")
    p.emit(2)  # EIS
    p.emit(0x220, 1)  # B to itself, interruptible

    p.label("first_frame")
    if mode in ("fgbg", "mob"):
        p.store(0x21, 0)
    else:
        p.emit(0x280, 0x21)  # MVI $21,R0, read selects color stack
    for reg, color in enumerate(STACK, 0x28):
        p.store(reg, color)
    p.store(0x2c, 0)
    for reg in (0x30, 0x31, 0x32):
        p.store(reg, 0)
    for reg in range(8):
        p.store(reg, 0)
    if mode == "mob":
        # MOB 0 foreground, 1 behind BG on-pixels. Logical y scaling 1x.
        p.store(0, (16+8) | 0x200 | 0x400)
        p.store(8, (24+8) | 0x100 | 0x400)
        p.store(16, 0x800 | 2*8 | 6 | 0x1000)
        p.store(1, (96+8) | 0x200)
        p.store(9, (56+8) | 0x100 | 0x800)
        p.store(17, 0x800 | 3*8 | 3 | 0x2000)
    # Active display is strobed while in VBlank1. The GRAM writes follow in
    # the longer VBlank2 window; no GROM tile source is ever selected.
    p.store(0x20, 0)
    for card in range(4):
        for y in range(8):
            p.store(0x3800 + 8*card+y, pattern(card, y))
    p.pointer("next_frame")
    p.emit(0xaf)  # JR R5, return through documented EXEC interrupt ABI

    p.label("next_frame")
    p.store(0x20, 0)
    p.emit(0xaf)
    return p.finish()
