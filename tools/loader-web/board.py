# SPDX-License-Identifier: GPL-2.0-or-later
"""Privileged instructions and the H700 registers used by the linked paths."""

from collections import Counter

import unicorn as u
from native import Filter, Tape
from unicorn import arm64_const as r

TWI = 0x07081400
UART = 0x05000000
GPIO = 0x0300B000
X = [getattr(r, "UC_ARM64_REG_X" + str(i)) for i in range(31)]


class Board:
    def __init__(self, text, level):
        self.text = text
        self.cpu = cpu = u.Uc(u.UC_ARCH_ARM64, u.UC_MODE_ARM)
        self.level = level
        self.sp = {0: 0, 1: 0}
        self.sel = 1
        self.sys = {
            "currentel": level << 2,
            "midr_el1": 0x410FD034,
            "mpidr_el1": 0x80000000,
            "cntfrq_el0": 24000000,
            "ctr_el0": 0x84448004,
            "dczid_el0": 4,
            "id_aa64pfr0_el1": 0x2222,
            "id_aa64dfr0_el1": 0x10305006,
            "clidr_el1": 0x02000023,
            "sctlr_el3": 0x30C50830,
            "sctlr_el2": 0x30C50830,
            "sctlr_el1": 0x30D00800,
        }
        self.io = {0x03000024: 0x18230000, UART + 0x14: 0x60, TWI + 0x10: 0xF8}
        self.pmic = {3: 0xFF, 0x27: 0, 0x83: 40}
        self.chip = []
        self.pointer = None
        self.ticks = 1
        self.step = 2400
        self.tx = []
        cpu.mmio_map(0x01000000, 0x09000000, self.read, None, self.write, None)
        cpu.hook_add(u.UC_HOOK_INTR, self.exception)
        cpu.hook_add(u.UC_HOOK_MEM_INVALID, self.unmapped)

    def attach(self, log=True):
        self.mmio = []
        self.control = []
        self.chip = []
        self.delays = {}
        self.inline = []
        self.requests = []
        self.sys_reads = Counter()
        self.tape = Tape(self.cpu, self.text, log)
        self.ops = {}
        for pc, (op, args) in self.text.ins.items():
            if op in ("msr", "mrs", "dc", "ic", "tlbi", "eret", "wfi", "wfe", "sevl"):
                self.hook(pc, self.system, (op, args))
        self.configure()
        if log:
            self.observe()
        self.filter = Filter(self)

    def hook(self, pc, callback, data=None):
        self.ops.setdefault(pc, []).append((callback, data))

    def detach(self):
        self.tape.finish(self.cpu, self.destination)

    def configure(self):
        pass

    def observe(self):
        pass

    def exception(self, cpu, number, _):
        raise ValueError(f"unhandled exception {number} at {self.pc:#x}")

    def unmapped(self, cpu, kind, addr, size, value, _):
        raise ValueError(f"unmapped access {kind} at {addr:#x} from {self.pc:#x}")

    @property
    def pc(self):
        return self.cpu.reg_read(r.UC_ARM64_REG_PC)

    def x(self, n):
        return self.cpu.reg_read(X[n])

    def stop(self, dest):
        self.destination = dest
        self.cpu.emu_stop()

    def start(self, pc, limit, end=0):
        self.destination = None
        self.cpu.emu_start(pc, end, count=limit)
        if self.filter.error:
            raise self.filter.error
        if end and self.pc == end:
            self.destination = end
        if self.destination is None:
            raise ValueError(f"no boundary at {self.pc:#x}, {self.tape.count} visits")

    def reg(self, name):
        if name == "xzr":
            return 0
        if name.startswith("#"):
            return int(name[1:], 0)
        return self.x(int(name[1:]))

    def msr(self, name, value):
        if name == "spsel":
            self.sp[self.sel] = self.cpu.reg_read(r.UC_ARM64_REG_SP)
            self.sel = value
            self.cpu.reg_write(r.UC_ARM64_REG_SP, self.sp[self.sel])
        elif name == "sp_el0":
            self.sp[0] = value
        self.sys[name] = value

    def mrs(self, name):
        self.sys_reads[name] += 1
        if name == "cntpct_el0":
            self.ticks += self.step
            return self.ticks
        if name == "ccsidr_el1":
            return {0: (127 << 13) | (3 << 3) | 2, 2: (511 << 13) | (15 << 3) | 2}[
                self.sys.get("csselr_el1", 0)
            ]
        if name == "sp_el0":
            return self.sp[0]
        return self.sys.get(name, 0)

    def system(self, cpu, pc, size, info):
        op, args = info
        if op == "msr":
            name, reg = args.lower().split(", ")
            val = self.reg(reg)
            self.msr(name, val)
            self.control.append((self.tape.count, pc, name, val))
        elif op == "mrs":
            reg, name = args.lower().split(", ")
            val = self.mrs(name)
            if reg != "xzr":
                cpu.reg_write(X[int(reg[1:])], val)
        elif op == "dc" and args.startswith("zva, "):
            cpu.mem_write(self.reg(args.split(", ")[1]) & ~63, bytes(64))
        elif op in ("eret", "wfi"):
            self.terminal(op)
            return
        cpu.reg_write(r.UC_ARM64_REG_PC, pc + 4)

    def terminal(self, op):
        raise ValueError(f"unexpected {op} at {self.pc:#x}")

    def read(self, cpu, off, size, _):
        addr = off + 0x01000000
        value = self.read_port(addr, size)
        self.mmio.append((self.tape.count, self.pc, "R", addr, size, value))
        return value

    def write(self, cpu, off, size, val, _):
        addr = off + 0x01000000
        self.mmio.append((self.tape.count, self.pc, "W", addr, size, val))
        self.write_port(addr, size, val)

    def read_port(self, addr, size):
        return self.io.get(addr, 0)

    def write_port(self, addr, size, val):
        if addr == UART and not self.io.get(UART + 0xC, 0) & 0x80:
            self.tx.append(val & 255)
        self.io[addr] = val
        if addr == TWI + 0x18:
            self.io[TWI + 0x10] = 0xF8
            self.io[TWI + 0x0C] = 0
        elif addr == TWI + 0xC:
            self.transfer(val)

    def transfer(self, ctl):
        # Acknowledge a byte, START, repeated START or STOP. Once the
        # register index is sent it survives STOP for a separate read.
        status, data = TWI + 0x10, TWI + 8
        prev = self.io[status]
        if ctl & 0x10:
            self.io[status] = 0xF8
            self.io[TWI + 0xC] = ctl & ~0x38
            return
        if ctl & 0x20:
            self.io[status] = 8 if prev == 0xF8 else 0x10
        elif not ctl & 8 or prev == 0xF8:
            self.io[TWI + 0xC] = ctl & ~8
            return
        elif prev in (8, 0x10):
            byte = self.io[data]
            assert byte in (0x68, 0x69), hex(byte)
            self.io[status] = 0x18 if byte == 0x68 else 0x40
        elif prev == 0x18:
            self.pointer = self.io[data] & 255
            self.io[status] = 0x28
        elif prev == 0x28:
            self.pmic[self.pointer] = self.io[data] & 255
            self.chip.append(
                (self.tape.count, "W", self.pointer, self.pmic[self.pointer])
            )
        elif prev == 0x40:
            self.io[data] = self.pmic[self.pointer]
            self.chip.append((self.tape.count, "R", self.pointer, self.io[data]))
            self.io[status] = 0x58
        elif prev == 0x58:
            pass  # final NACK held through duplicate clear until STOP
        else:
            raise ValueError(f"unexpected two-wire status {prev:#x}, control {ctl:#x}")
        self.io[TWI + 0xC] = (ctl & ~0x30) | 8
