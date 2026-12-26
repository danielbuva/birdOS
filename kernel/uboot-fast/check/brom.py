#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run a dump of the H616/H700 boot ROM against a simulated card (docs/BOOT_ROM.md).

    brom.py ROM [--length BYTES] [--busy N] [--at SECTOR] [--xo VALUE] [--trace]

ROM is a binary dump of the non-secure boot ROM, from address 0 (rom-facts.py
--dump makes one). None is in this repository: it is Allwinner's. The card holds
a made-up first stage of --length bytes at --at, and answers ACMD41 "busy" --busy
times. Delays are counted, not waited. Card clocks are those of the ROM's own
clock settings with about the shortest gaps the SD protocol allows, so the bus
time is a floor: a real card adds its own waiting. With --at 512 sector 16 is all
zeros, as while a loader with a second copy is written. Needs the unicorn module.
"""
import argparse
import struct
import sys

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM, Uc, UcError
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP, UC_CPU_ARM_CORTEX_A15

LOAD, DELAY = 0x20000, 0x7c40   # where the first stage goes; the ROM's microsecond delay
TICK_READ = 0x7c38              # its read of the 24 MHz counter, just stored on the stack
SMHC, MODCLK = 0x04020000, 0x03001830
OCR, RCA = 0xc0ff8000, 0x1234
XO_RESET = 0x883f10f7    # RTC 0x07000160 after power-on (D1 layout); bits 0 and 1 on


def egon(length):
    b = bytearray(length)
    struct.pack_into("<I", b, 0, 0xea000016)
    b[4:12] = b"eGON.BT0"
    struct.pack_into("<II", b, 12, 0x5f0a6c39, length)
    struct.pack_into("<I", b, 12, sum(struct.unpack(f"<{length // 4}I", b)) & 0xffffffff)
    return bytes(b)


class Run:
    def __init__(self, rom, length=40960, busy=0, at=16, trace=False, xo=XO_RESET, ticks=False):
        image = egon(length)
        self.card = {at + i: image[i * 512:i * 512 + 512] for i in range(length // 512)}
        self.busy, self.trace = busy, trace
        self.ticks = {} if ticks else None
        self.regs, self.resp, self.rint, self.fifo, self.app = {0x07000160: xo}, [0] * 4, 0, b"", False
        self.commands, self.delays, self.bus, self.instructions, self.jumped = [], [], [], 0, False
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
        u.mem_map(0, 0x10000)
        u.mem_write(0, rom[:0x10000])
        u.mem_map(LOAD, 0x60000)
        for base, size in ((0x01000000, 0x01000000), (0x03000000, 0x01000000), (0x04000000, 0x02000000),
                           (0x07000000, 0x01000000), (0x08000000, 0x01000000), (0x09000000, 0x01000000)):
            u.mmio_map(base, size, self.read, base, self.write, base)
        u.hook_add(UC_HOOK_CODE, self.code)

    def code(self, u, address, size, _):
        if address == LOAD:
            self.jumped = True
            u.emu_stop()
        elif self.ticks is not None and address == TICK_READ:
            # A driven counter: each reading is its own number, so it can be found again.
            value = (len(self.ticks) + 1) << 12 | 0xabc
            sp = u.reg_read(UC_ARM_REG_SP)
            u.mem_write(sp, value.to_bytes(4, "little") + bytes(4))
            self.ticks[value] = len(self.commands)
            self.instructions += 1
        elif address == DELAY and self.ticks is None:
            self.delays.append(u.reg_read(UC_ARM_REG_R0))
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        else:
            self.instructions += 1

    def card_hz(self):
        v = self.regs.get(MODCLK, 0)
        source = (24_000_000, 600_000_000, 1_200_000_000, 0)[v >> 24 & 3]
        return source / (1 << (v >> 8 & 3)) / ((v & 15) + 1) / 2   # the H616 halves it for MMC0

    def read(self, u, offset, size, base):
        a = base + offset
        v = self.regs.get(a, 0)
        if a == 0x03000024:                     # FEL pin released, boot select pins open
            return 0x3f00
        if 0x03001000 <= a < 0x03001100 and v & 1 << 29:
            return v | 1 << 28                  # a PLL that was asked to lock has locked
        if not SMHC <= a < SMHC + 0x1000:
            return v
        o = a - SMHC
        if o == 0x00:
            return v & ~7
        if o == 0x18:
            return v & ~0x80000000
        if 0x20 <= o < 0x30:
            return self.resp[(o - 0x20) // 4]
        if o == 0x38:
            return self.rint
        if o == 0x3c:
            return len(self.fifo) // 4 << 17 if self.fifo else 4
        if o == 0x80:
            return v & ~5
        if o == 0x200:
            word, self.fifo = self.fifo[:4], self.fifo[4:]
            return int.from_bytes(word.ljust(4, b"\0"), "little")
        return v

    def write(self, u, offset, size, value, base):
        a = base + offset
        if self.trace:
            print(f"  {u.reg_read(UC_ARM_REG_PC):05x} {a:08x} = {value:08x}")
        if a == SMHC + 0x38:
            self.rint &= ~value
        elif a == SMHC + 0x88:
            self.regs[a] = self.regs.get(a, 0) & ~value
        else:
            self.regs[a] = value
            if a == SMHC + 0x18 and value & 0x80000000 and not value & 1 << 21:
                self.command(value)

    def command(self, v):
        index, arg = v & 63, self.regs.get(SMHC + 0x1c, 0)
        app, self.app = self.app, False
        self.commands.append((("ACMD" if app else "CMD") + str(index), arg))
        clocks = 48 + 2 + (136 if v & 0x80 else 48 if v & 0x40 else 0) + 8
        self.rint |= 4
        resp = [0x900, 0, 0, 0]
        if index == 8:
            resp[0] = arg & 0xfff
        elif index == 55:
            self.app, resp[0] = True, 0x920
        elif index == 41 and app:
            resp[0] = 0x00ff8000 if self.busy else OCR
            self.busy -= bool(self.busy)
        elif index == 2:
            resp = [0x44332211, 0x88776655, 0xccbbaa99, 0x00ffeedd]
        elif index == 3:
            resp[0] = RCA << 16 | 0x500
        elif index == 9:
            resp = [0x0a404000, 0x7f800a40, 0x5b59001d, 0x400e0032]
        self.resp = resp
        data = 0
        if v & 0x200:
            count = self.regs.get(SMHC + 0x14, 0)
            if index in (17, 18):
                payload = b"".join(self.card.get(arg + i, bytes(512)) for i in range((count + 511) // 512))
            else:
                payload = bytes([2, 0x35, 0x80, 0, 0, 0, 0, 0])      # SCR: four lines
            payload = payload[:count]
            lines = 4 if self.regs.get(SMHC + 0x0c, 0) & 1 else 1
            data = sum(8 * min(512, count - i) // lines + 20 for i in range(0, count, 512))
            if self.regs.get(SMHC, 0) & 0x20 and self.regs.get(SMHC + 0x80, 0) & 0x80:
                self.dma(payload)
            else:
                self.fifo = payload
            self.rint |= 8 | (0x4000 if v & 0x1000 else 0)
        self.bus.append((self.commands[-1][0], clocks + data, self.card_hz(), self.regs.get(SMHC + 0x14, 0) if data else 0))

    def dma(self, payload):
        at, done = self.regs[SMHC + 0x84] << 2, 0
        while at and done < len(payload):
            _, size, buffer, nxt = struct.unpack("<4I", bytes(self.u.mem_read(at, 16)))
            size = size or 0x10000
            self.u.mem_write(buffer << 2, payload[done:done + size])
            done, at = done + size, nxt << 2
        self.regs[SMHC + 0x88] = 3

    def run(self):
        try:
            self.u.emu_start(0, 0xffffffff, count=3_000_000)
        except UcError as error:
            sys.exit(f"ROM stopped at {self.u.reg_read(UC_ARM_REG_PC):#x}: {error}")
        return self

    def bus_ms(self):
        return sum(clocks / hz for _, clocks, hz, _ in self.bus) * 1000

    def word(self, address):
        return struct.unpack("<I", bytes(self.u.mem_read(address, 4)))[0]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("rom")
    p.add_argument("--length", type=int, default=40960)
    p.add_argument("--busy", type=int, default=0)
    p.add_argument("--at", type=int, default=16)
    p.add_argument("--xo", type=lambda x: int(x, 0), default=XO_RESET, help="RTC 0x07000160 at reset")
    p.add_argument("--trace", action="store_true", help="print every register write")
    p.add_argument("--ticks", action="store_true", help="list the counter readings left on the ROM's stack")
    a = p.parse_args()
    with open(a.rom, "rb") as f:
        r = Run(f.read(), a.length, a.busy, a.at, a.trace, a.xo, a.ticks).run()
    if not r.jumped:
        sys.exit("the ROM did not reach the first stage")
    for name, clocks, hz, count in r.bus:
        print(f"{name:7s} {hz / 1e6:5.1f} MHz {clocks:7d} clocks {clocks / hz * 1000:6.2f} ms" + (f"  {count} bytes" if count else ""))
    delays = "" if a.ticks else (f"fixed delays {sum(r.delays) / 1000:.2f} ms "       # with --ticks they run
                                 f"({r.delays.count(800)} of 800 us), ")
    print(f"card bus {r.bus_ms():.2f} ms, {delays}{r.instructions} instructions")
    if a.ticks:
        for at in range(0x52a00, 0x55200, 4):
            value = r.word(at)
            if value in r.ticks:
                n = r.ticks[value]
                print(f"tick at {at:#07x}: left after command {n} ({r.commands[n - 1][0]})")


if __name__ == "__main__":
    main()
