# SPDX-License-Identifier: GPL-2.0-or-later
"""Only input files are loader.bin and spl.elf. Stop before the first BL31 instruction."""

import hashlib
import sys
from array import array
from pathlib import Path

import unicorn as u
from capstone import CS_ARCH_ARM, CS_ARCH_ARM64, CS_MODE_ARM, Cs
from unicorn import arm64_const as r
from unicorn import arm_const as a

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kernel/uboot-fast/check"))
from spl_card import Boot, sd
from spl_image import BASE, SIZE, Package


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Recorder:
    def __init__(self, log):
        self.log = log
        self.total = 0
        self.pcs = array("I")
        self.args = {}
        self.memory = []
        self.property_returns = []
        self.properties = []

    def count(self, cpu, pc, size, data):
        self.total += 1

    def record(self, cpu, pc, size, data):
        self.pcs.append(pc)

    def attach(self, cpu):
        cpu.hook_add(u.UC_HOOK_INTR, self.exception)
        cpu.hook_add(u.UC_HOOK_CODE, self.record if self.log else self.count)
        if self.log:
            cpu.hook_add(u.UC_HOOK_MEM_READ | u.UC_HOOK_MEM_WRITE, self.access)

    def exception(self, cpu, number, _):
        raise ValueError(
            f"unmodeled exception {number} at {self.pcs[-1] if self.pcs else 0:#x}"
        )

    def access(self, cpu, op, addr, size, value, data):
        if (
            0x1000000 <= addr < 0xA000000 or BASE <= addr < BASE + SIZE
        ) or 0x4FF80000 <= addr < 0x4FF81000:
            self.memory.append(
                (
                    len(self.pcs),
                    "R" if op == u.UC_MEM_READ else "W",
                    addr,
                    size,
                    value if op == u.UC_MEM_WRITE else None,
                )
            )


def entry(pkg, rec):
    """Execute eGON and the A32 prefix. Model CP15 reads and the warm reset."""
    cpu = u.Uc(u.UC_ARCH_ARM, u.UC_MODE_ARM)
    cpu.mem_map(BASE, 0x10000)
    cpu.mem_write(BASE, pkg.spl)
    cpu.mem_map(0x03000000, 4096)
    vector = 0x9010040  # zero version byte
    cpu.mem_map(vector & ~4095, 4096)
    rec.attach(cpu)
    ops = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    reset = []
    instructions = []

    def cp15(cpu, pc, size, _):
        ins = next(ops.disasm(pkg.spl[pc - BASE : pc - BASE + 4], pc))
        instructions.append(pc)
        if ins.mnemonic == "mrrc":
            assert "c14" in ins.op_str
            cpu.reg_write(a.UC_ARM_REG_R0, 1)
            cpu.reg_write(a.UC_ARM_REG_R1, 0)
        elif ins.mnemonic == "mrc":
            cpu.reg_write(a.UC_ARM_REG_LR if "lr" in ins.op_str else a.UC_ARM_REG_R0, 0)
        elif ins.mnemonic == "mcr":
            assert cpu.reg_read(a.UC_ARM_REG_R0) == 3 and "c12" in ins.op_str
            reset.append(pc)
        elif ins.mnemonic == "wfi":
            cpu.emu_stop()
            return
        else:
            return
        cpu.reg_write(a.UC_ARM_REG_PC, pc + 4)

    cpu.hook_add(u.UC_HOOK_CODE, cp15)
    cpu.emu_start(BASE, 0, count=100)
    start = int.from_bytes(cpu.mem_read(vector, 4), "little")
    assert len(reset) == 1 and start == pkg.sym["_start"]
    assert instructions == [BASE, BASE + 96, *range(BASE + 0xE4, BASE + 0x15C, 4)]
    pkg.entry = bytes(cpu.mem_read(BASE + 0x68, 8))
    pkg.sram = bytes(cpu.mem_read(BASE, SIZE))
    return start


class Replay(Boot):
    def __init__(self, pkg, rec):
        self.rec = rec
        self.requests = []
        self.words = 0
        self.moves = []
        self.tick = 1
        self.start = entry(pkg, rec)
        super().__init__(pkg, sd.BOTH)
        self.check()
        assert self.words * 4 + (self.dma.bytes if self.dma else 0) == sum(
            n * 512 for _, n in self.transfers
        )
        self.handoff = [self.x(i) for i in range(5)]
        self.split = rec.total or len(rec.pcs)

    def request(self, cpu, pc, size, data):
        super().request(cpu, pc, size, data)
        self.requests.append(
            (self.rec.total or len(self.rec.pcs), self.destination, *self.transfers[-1])
        )

    def read(self, cpu, offset, size, data):
        if self.transfers and offset + 0x01000000 == 0x04020200:
            self.words += 1
        return super().read(cpu, offset, size, data)

    def call(self, cpu, address, size, _):
        # Keep the training model and the split point, never skip a linked function.
        if address in (
            self.sym["board_init_f"],
            self.sym["mctl_core_init"],
            self.sym["panic"],
        ):
            super().call(cpu, address, size, _)
        elif address == self.sym["udelay"]:
            self.now += self.x(0)
            if self.rec.log:
                self.rec.args[len(self.rec.pcs) + 1] = self.x(0)
            if self.setup:
                self.setup.delay(self.x(0))

    def instrument(self):
        # Board starts at sym["_main"]. Give only this board a private entry alias.
        self.pkg.sym = self.sym.copy()
        self.sym["_main"] = self.start
        self.uc.mem_write(BASE, self.pkg.sram)
        self.rec.attach(self.uc)
        if self.rec.log:
            addr = self.sym["memmove"]
            self.uc.hook_add(u.UC_HOOK_CODE, self.move, begin=addr, end=addr)
            addr = self.sym["fdt_getprop"]
            self.uc.hook_add(u.UC_HOOK_CODE, self.property_start, begin=addr, end=addr)
            for pc in self.rec.property_returns:
                self.uc.hook_add(u.UC_HOOK_CODE, self.property_end, begin=pc, end=pc)
        super().instrument()
        self.scr = 0
        for pc, _, op, args in Cs(CS_ARCH_ARM64, CS_MODE_ARM).disasm_lite(
            self.pkg.spl[self.sym["reset"] - BASE :], self.sym["reset"]
        ):
            if pc >= self.sym["apply_core_errata"] + 64:
                break
            if op in ("mrs", "msr"):
                self.hook(pc, (op, args.lower()))
        self.hook(self.sym["get_ticks"] + 4, ("mrs", "x0, cntpct_el0"))
        self.hook(self.sym["get_tbclk"], ("mrs", "x0, cntfrq_el0"))

    def hook(self, pc, data):
        self.uc.hook_add(u.UC_HOOK_CODE, self.system, data, begin=pc, end=pc)

    def property_start(self, cpu, pc, size, _):
        key = bytes(cpu.mem_read(self.x(2), 64)).split(b"\0", 1)[0].decode("ascii")
        self.rec.properties.append(
            [cpu.reg_read(r.UC_ARM64_REG_LR), self.x(0), self.x(1), key]
        )

    def property_end(self, cpu, pc, size, _):
        row = self.rec.properties[-1]
        assert len(row) == 4 and row[0] == pc
        row.append(self.x(0))

    def move(self, cpu, pc, size, _):
        self.moves.append((len(self.rec.pcs), self.x(0), self.x(1), self.x(2)))

    def system(self, cpu, pc, size, data):
        op, args = data
        if op == "mrs":
            dest, src = args.split(", ")
            if src == "cntpct_el0":
                self.tick += 2400
            value = {
                "currentel": 12,
                "scr_el3": self.scr,
                "midr_el1": 0x410FD034,
                "cntpct_el0": self.tick,
                "cntfrq_el0": 24000000,
            }[src]
            cpu.reg_write(r.UC_ARM64_REG_X0 + int(dest[1:]), value)
        elif args.startswith("scr_el3"):
            self.scr = self.x(0)
        cpu.reg_write(r.UC_ARM64_REG_PC, pc + 4)

    def load(self):
        self.sym = self.pkg.sym
        self.before = self.rec.total or len(self.rec.pcs)
        super().load()


class Reference(Boot):
    """Reproduce the post-board_init_f counter placement in tools/a53/first_stage.py."""

    def load(self):
        self.pcs = array("I")
        self.uc.hook_add(u.UC_HOOK_CODE, self.visit, begin=BASE, end=BASE + SIZE - 1)
        super().load()

    def visit(self, cpu, pc, size, data):
        self.pcs.append(pc)


def compare_reference(folder, boot):
    from collections import Counter

    pkg = Package(folder)
    pkg.entry = boot.pkg.entry
    old = Reference(pkg, sd.BOTH)
    old.check()
    counts = Counter(boot.rec.pcs[boot.before :])
    counts.subtract(old.pcs)
    return len(old.pcs), {pc: n for pc, n in counts.items() if n}
