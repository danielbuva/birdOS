#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Random Game Boy Advance programs, to compare two builds of the emulator with compare.c.

gba-random.py OUT COUNT [--seed N] writes COUNT cartridges. Each one is a ring of short
blocks in ARM and Thumb code that run in the cartridge (three wait regions), in both work
RAMs and with the prefetch on and off. Each block points registers at some memory, then
runs random instructions on them: every kind of arithmetic with flags, multiplications,
loads and stores of every width and alignment, block transfers, swaps, banked registers and
jumps of every form. The addresses include mirrors, the ends of regions, video memory,
registers, the BIOS, a missing part of the cartridge and unmapped space (open bus). A timer
interrupts at uneven moments. Nothing is printed: the emulator's saved position holds all
registers, flags, clocks and memory, and compare.c reads it after every picture.
"""
import argparse
from pathlib import Path
import random
import struct

IWRAM_CODE, EWRAM_CODE, SIZE = 0x03000400, 0x02000400, 0x40000
BASES = {"rom0": 0x08000000, "rom1": 0x0A000000, "rom2": 0x0C000000, "iwram": 0x03000000, "ewram": 0x02000000}


class Program:
    def __init__(self, seed):
        self.r = random.Random(seed)
        self.blocks = []

    # Memory a block may point at. Stores stay off the code, the stacks and the interrupt vector.
    def pointer(self, write):
        r = self.r
        kinds = ["iwram"] * 6 + ["ewram"] * 6 + ["edge", "mirror", "vram", "palette", "oam", "sram"]
        if not write:
            kinds += ["rom"] * 5 + ["romend", "missing", "bios", "io", "io", "none", "none", "high", "top"]
        kind = r.choice(kinds)
        low = r.choice([0, 0, 0, 0, 1, 2, 3])
        a = {
            "iwram": lambda: 0x03004000 + r.randrange(0, 0x2800, 4),
            "ewram": lambda: 0x02020000 + r.randrange(0, 0x18000, 4),
            "edge": lambda: 0x0203FF80 + r.randrange(0, 160, 4),
            "mirror": lambda: r.choice([0x03FFC000, 0x03014000, 0x02FE0000, 0x020E0000]) + r.randrange(0, 0x1000, 4),
            "vram": lambda: 0x06000000 + r.choice([0, 0x8000, 0x10000, 0x17F00, 0x18000, 0x1FF00]) + r.randrange(0, 0x80, 4),
            "palette": lambda: 0x05000000 + r.randrange(0, 0x380, 4),
            "oam": lambda: 0x07000000 + r.randrange(0, 0x380, 4),
            "sram": lambda: 0x0E000000 + r.randrange(0, 0x7F00, 4),
            "rom": lambda: r.choice([0x08000000, 0x09000000, 0x0A000000, 0x0C000000]) + r.randrange(0, SIZE - 256, 4),
            "romend": lambda: r.choice([0x08000000, 0x0A000000, 0x0C000000]) + SIZE - r.randrange(-64, 64, 4),
            "missing": lambda: r.choice([0x08800000, 0x0B000000, 0x0D000000]) + r.randrange(0, 0x1000, 4),
            "bios": lambda: r.randrange(0, 0x5000, 4),
            "io": lambda: 0x04000000 + r.choice([0, 4, 0x100, 0x130, 0x200, 0x204]),
            "none": lambda: r.choice([0x01000000, 0x10000000, 0x4C000000, 0xF0000000]) + r.randrange(0, 256, 4),
            "high": lambda: 0x02FFFFC0 + r.randrange(0, 128, 4),
            "top": lambda: 0x03007F80 + r.randrange(0, 0x7C, 4),
        }[kind]()
        if kind == "io":
            low = 0
        return (a + low) & 0xFFFFFFFF

    # ---- ARM. r0-r3 and r8-r11 hold data, r4 and r5 point at memory to write, r6 and r7 to read.
    def arm_body(self, n):
        r = self.r
        data = [0, 1, 2, 3, 8, 9, 10, 11]
        out = []

        def cond():
            return r.randrange(0, 14) if r.random() < 0.3 else 14

        def shifter():
            form = r.random()
            if form < 0.35:
                return 1 << 25 | r.randrange(16) << 8 | r.randrange(256)
            rm = r.choice(data + [4, 6, 12, 13, 14, 15])
            if form < 0.75:
                return r.choice([0, 0, r.randrange(32)]) << 7 | r.randrange(4) << 5 | rm
            return r.choice(data) << 8 | r.randrange(4) << 5 | 0x10 | rm

        while len(out) < n:
            c = cond() << 28
            k = r.random()
            if k < 0.40:
                op = r.randrange(16)
                s = 1 if 8 <= op <= 11 else r.randrange(2)
                rn = r.choice(data + data + [4, 7, 13, 15])
                out.append(c | op << 21 | s << 20 | rn << 16 | r.choice(data) << 12 | shifter())
            elif k < 0.48:
                regs = r.sample(data, 4)
                op = r.choice([0, 1, 4, 5, 6, 7])
                out.append(c | op << 21 | r.randrange(2) << 20 | regs[0] << 16 | (regs[1] if op else 0) << 12 |
                           regs[2] << 8 | 0x90 | regs[3])
            elif k < 0.66:  # word and byte
                load = r.randrange(2)
                rn = r.choice([4, 5, 6, 7] if load else [4, 5])
                word = c | 1 << 26 | r.randrange(2) << 24 | r.randrange(2) << 23 | r.randrange(2) << 22 | load << 20 | rn << 16
                word |= r.choice(data + ([] if load else [15])) << 12
                if r.random() < 0.7:
                    word |= r.randrange(64)
                else:  # a small index in r12
                    word |= 1 << 25 | 12 | r.randrange(4) << 5 | r.randrange(0, 4) << 7
                    if (word >> 5 & 3) and not word >> 7 & 31:
                        word |= 1 << 7
                word |= r.randrange(2) << 21 if word >> 24 & 1 else 0
                out.append(word)
            elif k < 0.76:  # halfword and signed
                load = r.randrange(2)
                rn = r.choice([4, 5, 6, 7] if load else [4, 5])
                kind = r.choice([1, 2, 3]) if load else 1
                p = r.randrange(2)
                word = c | p << 24 | r.randrange(2) << 23 | load << 20 | rn << 16 | r.choice(data) << 12 | 0x90 | kind << 5
                word |= (r.randrange(2) << 21) if p else 0
                word |= 1 << 22 | r.randrange(3) << 8 | r.randrange(16) if r.random() < 0.7 else 12
                out.append(word)
            elif k < 0.86:  # block transfers
                load = r.randrange(2)
                rn = r.choice([4, 5, 6, 7] if load else [4, 5])
                regs = sum(1 << x for x in r.sample(data, r.randrange(1, 9)))
                if not load:
                    regs |= r.choice([0, 0, 1 << rn, 1 << 15, 1 << 14])
                s = r.random() < 0.1
                w = 0 if s else r.randrange(2)
                out.append(c | 4 << 25 | r.randrange(4) << 23 | int(s) << 22 | w << 21 | load << 20 | rn << 16 | regs)
            elif k < 0.89:
                out.append(c | 1 << 24 | r.randrange(2) << 22 | r.choice([4, 5]) << 16 | r.choice(data) << 12 | 0x90 | r.choice(data))
            elif k < 0.92:  # flags into the status register, and out
                out.append(c | (0x0328F000 | r.randrange(16) << 0 | 4 << 8 if r.randrange(2) else 0x010F0000 | r.choice(data) << 12))
            elif k < 0.94:  # another mode and back, with its own r13 and r14 and saved status
                # The interrupt's own stack stays
                mode = r.choice([0x11, 0x13, 0x17, 0x1B])
                out += [0xE321F0C0 | mode, 0xE1A0D000 | r.choice(data), 0xE14F0000 | r.choice(data) << 12, 0xE321F01F]
            elif k < 0.98:  # skip one instruction in different ways
                skip = r.choice([0xEA000000, 0xE28FF000, 0xE29FF000, 0xE1A0F00F, 0x0A000000, 0x1A000000, 0x2A000000, 0xBA000000])
                out += [skip, 0xE2800001 | r.choice(data) << 12]
            else:  # a pointer back to where it started. arm_block fills in the distance
                out.append(0xE59F0000 | r.choice([4, 5, 6, 7]) << 12)
        return out

    def arm_block(self, target):
        r = self.r
        count = r.randrange(1, 5)
        head = []
        literals = []

        def literal(rd, value):
            head.append((rd, len(literals)))
            literals.append(value & 0xFFFFFFFF)
        for reg in (4, 5):
            literal(reg, self.pointer(True))
        for reg in (6, 7):
            literal(reg, self.pointer(False))
        literal(12, r.choice([0, 4, 8, 1, 3, 12]))
        literal(r.choice([0, 1, 2, 3]), r.getrandbits(32))
        body = self.arm_body(r.randrange(8, 40))
        # r14 counts the rounds: random code never writes it
        words = [None] * len(head) + [0xE3A0E000 | count]
        top = len(words)
        words += body
        words += [0xE25EE001]  # subs lr, lr, #1
        words += [0x1A000000 | (top - (len(words) + 2)) & 0xFFFFFF]
        at = len(words)
        words += [None, 0xE12FFF10]  # bx r0
        jump = len(literals)
        literals.append(target)
        pool = len(words)

        def ldr(i, rd, n):
            return 0xE59F0000 | rd << 12 | ((pool + n) - (i + 2)) * 4
        for i, (rd, n) in enumerate(head):
            words[i] = ldr(i, rd, n)
        words[at] = ldr(at, 0, jump)
        for i, w in enumerate(words):
            if w is not None and top <= i < at and w & 0xFFFF0FFF == 0xE59F0000:
                words[i] = ldr(i, w >> 12 & 15, (w >> 12 & 15) - 4)
        return words + literals

    # ---- Thumb. r0-r3 data, r4 and r5 written memory, r6 read, r7 counts, r8 to r11 data.
    def thumb_body(self, n):
        r = self.r
        out = []
        while len(out) < n:
            d, a, b = r.randrange(4), r.randrange(4), r.randrange(4)
            k = r.random()
            if k < 0.12:
                out.append(r.randrange(3) << 11 | r.choice([0, r.randrange(32)]) << 6 | a << 3 | d)
            elif k < 0.20:
                out.append(0x1800 | r.randrange(4) << 9 | b << 6 | a << 3 | d)
            elif k < 0.30:
                out.append(0x2000 | r.randrange(4) << 11 | d << 8 | r.randrange(256))
            elif k < 0.45:
                out.append(0x4000 | r.randrange(16) << 6 | a << 3 | d)
            elif k < 0.51:  # high registers. Never into the counter or the pointers
                op = r.randrange(3)
                src = r.choice([8, 9, 10, 11, 0, 1, 15, 14])
                dst = r.choice([8, 9, 10, 11, 0, 1])
                if dst < 8 and src < 8:
                    src += 8
                out.append(0x4400 | op << 8 | (dst >> 3) << 7 | (src >> 3) << 6 | (src & 7) << 3 | dst & 7)
            elif k < 0.55:
                out.append(0x4800 | d << 8 | r.randrange(4))
            elif k < 0.80:
                base = r.choice([4, 5, 6, 6])
                load = 1 if base == 6 else r.randrange(2)
                form = r.randrange(4)
                if form == 0:
                    out.append(0x6000 | r.randrange(2) << 12 | load << 11 | r.randrange(8) << 6 | base << 3 | d)
                elif form == 1:
                    out.append(0x8000 | load << 11 | r.randrange(8) << 6 | base << 3 | d)
                else:  # register offset: a small one, made first
                    op = r.choice([3, 4, 5, 6, 7]) if load else r.randrange(3)
                    o = (d + 1) % 4 if not load else a
                    out += [0x2000 | o << 8 | r.randrange(40), 0x5000 | op << 9 | o << 6 | base << 3 | d]
            elif k < 0.84:  # near the stack
                out.append(0x9000 | r.randrange(2) << 11 | d << 8 | r.randrange(8))
            elif k < 0.87:
                out.append(r.choice([0xA000, 0xA800]) | d << 8 | r.randrange(256))
            elif k < 0.90:
                v = r.randrange(1, 16)
                out += [0xB400 | v, 0xBC00 | r.choice([v, v ^ 1 if bin(v ^ 1).count("1") == bin(v).count("1") else v])]
            elif k < 0.95:
                base = r.choice([4, 5, 6])
                out.append(0xC000 | (1 if base == 6 else r.randrange(2)) << 11 | base << 8 | r.randrange(1, 16))
            elif k < 0.99:  # over one instruction
                out += [r.choice([0xD000 | r.randrange(14) << 8, 0xE000]), 0x3001 | d << 8]
            else:  # a call and its return
                out += [0xF000, 0xF801, 0xE001, 0x4770, 0x46C0]
        return out

    def thumb_block(self, address, target):
        r = self.r
        literals = [self.pointer(True), self.pointer(True), self.pointer(False), r.getrandbits(32), target]
        count = r.randrange(1, 5)
        halves = [None, None, None, None, 0x2700 | count, 0xB082]
        top = len(halves)
        body = self.thumb_body(r.randrange(8, 60))
        halves += body
        halves += [0x3F01]  # sub r7, #1
        distance = top - (len(halves) + 2)
        if distance >= -128:
            halves += [0xD100 | distance & 0xFF]
        halves += [0xB002]
        at = len(halves)
        halves += [None, 0x4700]
        if len(halves) & 1:
            halves += [0x46C0]
        pool = len(halves) // 2

        def ldr(i, rd, n):
            return 0x4800 | rd << 8 | (pool + n) - ((i + 2) // 2)
        for i, rd in enumerate((4, 5, 6, 0)):
            halves[i] = ldr(i, rd, i)
        halves[at] = ldr(at, 0, 4)
        return struct.pack(f"<{len(halves)}H", *halves) + struct.pack(f"<{len(literals)}I", *(x & 0xFFFFFFFF for x in literals))

    def wait_block(self, target):
        """Other cartridge waits. Now and then other speed of the large work RAM, or a rest."""
        r = self.r
        value = r.randrange(0x8000)
        if r.random() < 0.6:
            value |= 0x4000
        words = [0xE59F0014, 0xE59F1014, 0xE1C010B0, 0xE59F0010, 0xE12FFF10, 0xE1A00000, 0xE1A00000,
                 0x04000204, value, target]
        if r.random() < 0.2:
            words[7:9] = [0x04000800, 0]
            words[2] = 0xE5801000
            words[8] = r.randrange(1, 15) << 24 | 0x20
        elif r.random() < 0.15:
            words[7:9] = [0x04000301, 0]
            words[2] = 0xE5C01000
        return words

    def build(self):
        r = self.r
        code = {"rom": bytearray(), "iwram": bytearray(), "ewram": bytearray()}
        plan = []
        for i in range(r.randrange(60, 140)):
            place = r.choice(["rom0", "rom0", "rom0", "rom1", "rom2", "iwram", "iwram", "ewram"])
            kind = r.choice(["arm", "arm", "thumb", "thumb", "thumb", "wait"] if i % 7 == 0 else ["arm", "thumb"])
            plan.append((place, kind))
        # Two passes: sizes don't depend on the targets, so the first finds the addresses.
        state = r.getstate()
        addresses = [0] * len(plan)
        for attempt in range(2):
            r.setstate(state)
            code = {"rom": bytearray(b"\0" * 0x800), "iwram": bytearray(b"\0" * 0x400), "ewram": bytearray(b"\0" * 0x400)}
            found = []
            for i, (place, kind) in enumerate(plan):
                area = code["rom" if place[:3] == "rom" else place]
                if len(area) & 2:
                    area += b"\xc0\x46"
                address = BASES[place] + len(area)
                target = addresses[(i + 1) % len(plan)]
                if kind == "thumb":
                    found.append(address | 1)
                    area += self.thumb_block(address, target)
                else:
                    found.append(address)
                    words = self.wait_block(target) if kind == "wait" else self.arm_block(target)
                    area += struct.pack(f"<{len(words)}I", *words)
            addresses = found
        if len(code["iwram"]) > 0x3C00 or len(code["ewram"]) > 0x10000 or len(code["rom"]) > 0x20000:
            raise ValueError("Too much code")
        rom = bytearray(r.randbytes(SIZE))
        rom[:len(code["rom"])] = code["rom"]
        rom[0x20000:0x20000 + len(code["iwram"])] = code["iwram"]
        rom[0x24000:0x24000 + len(code["ewram"])] = code["ewram"]
        names = [("sp", 0x03007E00), ("a", 0x08020000), ("b", 0x03000000), ("n", 0x0F00), ("c", 0x08024000),
                 ("d", 0x02000000), ("m", 0x4000), ("irq", 0x080004C0), ("vector", 0x03007FFC), ("io", 0x04000100),
                 ("timer", 0x00C00000 | r.randrange(0xE000, 0xFF80)), ("ie", 0x04000200), ("on", 0x00000009),
                 ("lcd", 0x04000000), ("mode", 0x00080100), ("first", addresses[0])]
        text = [("ldr", 0, "sp"), 0xE1A0D000, ("ldr", 0, "a"), ("ldr", 1, "b"), ("ldr", 2, "n"),
                0xE4903004, 0xE4813004, 0xE2522001, 0x1AFFFFFB,
                ("ldr", 0, "c"), ("ldr", 1, "d"), ("ldr", 2, "m"),
                0xE4903004, 0xE4813004, 0xE2522001, 0x1AFFFFFB,
                ("ldr", 0, "irq"), ("ldr", 1, "vector"), 0xE5810000,
                ("ldr", 0, "timer"), ("ldr", 1, "io"), 0xE5810000,
                ("ldr", 0, "mode"), ("ldr", 1, "lcd"), 0xE5810000,
                ("ldr", 1, "ie"), ("ldr", 0, "on"), 0xE1C100B0, 0xE3A00001, 0xE5810008,
                ("ldr", 0, "first"), 0xE12FFF10]
        order = [n for n, _ in names]
        words = [w if isinstance(w, int) else 0xE59F0000 | w[1] << 12 | ((len(text) + order.index(w[2])) - (i + 2)) * 4
                 for i, w in enumerate(text)] + [v for _, v in names]
        rom[0:4] = struct.pack("<I", 0xEA00002E)
        rom[4:0xC0] = b"\0" * 0xBC
        rom[0xA0:0xA4] = b"RAND"
        rom[0xB2] = 0x96
        rom[0xC0:0xC0 + 4 * len(words)] = struct.pack(f"<{len(words)}I", *words)
        # Interrupt: acknowledge, count, and give the timer another uneven length.
        irq = [0xE59F0000 | (13 - 2) * 4, 0xE1D010B2, 0xE1C010B2,                     # IF
               0xE59F2000 | (14 - 5) * 4, 0xE1D230B8, 0xE1833001, 0xE1C230B8,         # the BIOS's copy
               0xE59F2000 | (15 - 9) * 4, 0xE5923000, 0xE2833001, 0xE5823000,         # a count
               0xE1A00000, 0xE12FFF1E, 0x04000200, 0x03007FF0, 0x03007E40]
        rom[0x4C0:0x4C0 + 4 * len(irq)] = struct.pack(f"<{len(irq)}I", *irq)
        rom[0x3FF00:0x3FF0C] = b"SRAM_V113\0\0\0"
        return bytes(rom)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("count", type=int)
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args()
    a.out.mkdir()
    for i in range(a.count):
        (a.out / f"random{a.seed + i:04}.gba").write_bytes(Program(a.seed + i).build())


if __name__ == "__main__":
    main()
