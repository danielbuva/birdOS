#!/usr/bin/env python3
"""Run the deep sleep stub in the SPL's simulated board (docs/DEEP_SLEEP.md).

The strap SPL sets up RAM first, as on a real start. The linked stub then runs
from its first instruction to its return to BL31 on the registers and RAM the
SPL left behind. Checks:

* waking replays exactly the SPL's last RAM setup, apart from the writes the
  stub's own resume patch makes;
* RAM is not touched while it refreshes itself, and every byte is back after;
* clocks, bus masters and the watchdog end as they were;
* RAM that will not enter self-refresh, or that the stub was not built for,
  goes straight back to Linux, and a failed wake ends in a watchdog restart.

Registers, RAM and the interrupt are models. Nothing here proves that a real
RAM chip keeps its contents, or how long it takes to wake one.

Needs what spl-dram.py needs, and the output of sleep/build.sh.
"""
import argparse
import hashlib
import importlib
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
spl = importlib.import_module("spl-dram")
CTL, PHY, DRAM = spl.CTL, spl.PHY, spl.DRAM
CCU, COM, RTC, PRCM = 0x03001000, 0x047FA000, 0x07000000, 0x07010000
GICD, WDOG = 0x03021000, 0x030090A0
STUB, RESUME = 0x20000, 0x40000080
WAKE_IRQ = 32 + 104
SAVED = 0x50 * 4  # bytes that training may overwrite, at the start and the middle
# Everything the sleep path changes for its own sake and must put back.
RESTORED = [CCU, CCU + 0x500, CCU + 0x520, CCU + 0x524,
            COM + 0x20, COM + 0x24, COM + 0x28, WDOG + 0x14, WDOG + 0x18]


class Stub:
    def __init__(self, board, directory, selfrefresh=True, trains=True, mstr=None):
        import unicorn
        from unicorn import arm64_const as reg
        self.uc = uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
        self.reg, self.board = reg, board
        self.enters, self.trains = selfrefresh, trains
        self.trace, self.reads, self.instructions = [], 0, 0
        self.ticks = 0
        self.slept = self.asleep = self.lost = False
        self.at_wake = None
        self.result = None
        self.regs = dict(board.regs)
        # As Linux leaves it: CPU PLL on, buses on PLLs, watchdog running.
        self.regs.update({CCU: 0xE9002300, CCU + 0x500: 0x03000301, CCU + 0x520: 0x03000002,
                          CCU + 0x524: 0x02000000, WDOG + 0x14: 1, WDOG + 0x18: 0xB1,
                          COM + 0x20: 0xFFFFFFFF, COM + 0x24: 0x7FF, COM + 0x28: 0xFFFF,
                          GICD + 4: 5, GICD + 0x100 + 4 * (WAKE_IRQ // 32): 1 << WAKE_IRQ % 32})
        if mstr is not None:
            self.regs[CTL] = mstr
        self.before = {a: self.regs.get(a, 0) for a in RESTORED}
        cols, rows, ranks, full = board.config
        self.size = 1 << (cols + rows + 3 + full + 1 + ranks - 1)
        self.ram = {}
        for base in (DRAM, DRAM + self.size // 2):
            for i in range(SAVED + 64):
                self.ram[base - DRAM + i] = (i * 7 + (base >> 24)) & 0xFF
        self.ram_before = dict(self.ram)
        names = subprocess.check_output([spl.CROSS + "nm", directory / "stub.elf"], text=True)
        sym = {f[2]: int(f[0], 16) for f in map(str.split, names.splitlines()) if len(f) == 3}
        uc.mem_map(0x20000, 0x8000)
        uc.mem_write(STUB, (directory / "stub.bin").read_bytes())
        uc.mem_write(STUB + 0x20, RESUME.to_bytes(8, "little"))
        uc.mmio_map(0x01000000, 0x09000000, self.read, None, self.write, None)
        uc.mmio_map(DRAM, self.size, self.ram_read, None, self.ram_write, None)
        calls = {"udelay": self.udelay, "read_cntpct": self.clock, "cpu_wfi": self.wfi,
                 "read_cntfrq": lambda: self.leave(24_000_000), "read_scr_el3": lambda: self.leave(0x401),
                 "write_scr_el3": self.leave, "stub_vectors": lambda: self.stop("exception")}
        self.calls = {sym[k]: v for k, v in calls.items()}
        # The emulator starts below EL3, so step over the vector base write.
        code = (directory / "stub.bin").read_bytes()
        vbar = code.index(bytes.fromhex("00c01ed5"), sym["_start"] - STUB) + STUB
        self.calls[vbar] = lambda: uc.reg_write(reg.UC_ARM64_REG_PC, vbar + 4)
        for address in self.calls:
            uc.hook_add(unicorn.UC_HOOK_CODE, lambda u, a, s, _: self.calls[a](), begin=address, end=address)
        uc.hook_add(unicorn.UC_HOOK_CODE, self.count)
        uc.reg_write(reg.UC_ARM64_REG_SP, 0)
        try:
            uc.emu_start(STUB, RESUME, count=5_000_000)
        except unicorn.UcError as error:
            pc = uc.reg_read(reg.UC_ARM64_REG_PC)
            if pc != RESUME:
                raise SystemExit(f"{error} at {pc:#x}")
        if not self.result:
            assert uc.reg_read(reg.UC_ARM64_REG_PC) == RESUME, "the stub never finished"
            self.result = "returned"
        self.status = int.from_bytes(uc.mem_read(STUB + 0x2C, 4), "little")

    def count(self, uc, address, size, _):
        self.instructions += 1

    def stop(self, why):
        self.result = why
        self.uc.emu_stop()

    def leave(self, value=0):
        self.uc.reg_write(self.reg.UC_ARM64_REG_X0, value)
        self.uc.reg_write(self.reg.UC_ARM64_REG_PC, self.uc.reg_read(self.reg.UC_ARM64_REG_LR))

    def clock(self):
        self.ticks += 24 * 50  # a poll costs 50 us here, so a timeout ends soon
        self.leave(self.ticks)

    def udelay(self):
        us = self.uc.reg_read(self.reg.UC_ARM64_REG_X0)
        self.ticks += us * 24
        self.trace.append(("delay", us))
        self.leave()

    def wfi(self):
        if self.slept:  # stub_panic waits here for the watchdog
            return self.stop("watchdog" if self.regs.get(WDOG + 0x18, 0) & 1 else "hang")
        assert self.asleep, "waiting with RAM still in use"
        ccu = {r: self.regs.get(CCU + r, 0) for r in (0, 0x10, 0x500, 0x520, 0x524, 0x540, 0x800, 0x80C)}
        assert not ccu[0] >> 31 and not ccu[0x10] >> 31, "a PLL is still on"
        assert all(ccu[r] >> 24 & 3 == 1 for r in (0x500, 0x520, 0x524)), "a bus is not on 32 kHz"
        assert not self.regs.get(RTC + 0x1F4, 0) & 1, "the RAM pads are not held"
        assert not self.regs[WDOG + 0x18] & 1, "the watchdog would restart a sleeping unit"
        assert not any(self.regs[COM + r] for r in (0x20, 0x24, 0x28)), "a bus master can still reach RAM"
        self.slept = True
        self.at_wake = len(self.trace)
        self.tick = self.ticks
        self.regs[GICD + 0x200 + 4 * (WAKE_IRQ // 32)] = 1 << WAKE_IRQ % 32
        self.leave()

    def read(self, uc, offset, size, _):
        address = offset + 0x01000000
        self.reads += 1
        value = self.regs.get(address, 0)
        if address in spl.PLLS:
            value |= 1 << 28
        elif address == CTL + 4:
            value = 3 if self.asleep else 1
        elif address == CTL + 0x324:
            value = self.regs.get(CTL + 0x320, 0) & 1
        elif address == CTL + 0x1BC:  # off once the low-power frequency is asked for
            value = int(self.regs.get(CTL + 0x1B0, 0) >> 8 & 0x1F != 0x1F)
        elif address == CTL + 0x10:
            value &= ~(1 << 31)
        elif address == PHY + 0x180:
            value = 4
        elif address == PHY + 0x184:
            value = (0xF if self.board.config[3] else 3) if self.trains else 0
        elif address == 0x05000014:
            value = 0x60
        return value

    def write(self, uc, offset, size, value, _):
        address = offset + 0x01000000
        if address in spl.PLLS:
            value &= ~(1 << 28)  # the lock bit is read-only
        self.regs[address] = value
        if address in (CTL + 0x30, RTC + 0x1F4):
            # The chip sleeps when told to and stays asleep while its pads are held.
            held = self.slept and not self.regs.get(RTC + 0x1F4, 0) & 1
            want = self.enters and bool(self.regs.get(CTL + 0x30, 0) & 0x20 or held)
            if self.asleep and not want:
                if self.regs.get(CTL + 0xD0, 0) >> 30 != 1:
                    self.lost = True  # a cold RAM setup would clear the contents
                # Training writes its patterns over the start and the middle.
                for base in (0, self.size // 2):
                    for i in range(SAVED):
                        self.ram[base + i] = 0xA5
            self.asleep = want
        self.trace.append((address, value))

    def ram_read(self, uc, offset, size, _):
        assert not self.asleep, "read RAM during self-refresh"
        return int.from_bytes(bytes(self.ram.get(offset + i, 0) for i in range(size)), "little")

    def ram_write(self, uc, offset, size, value, _):
        assert not self.asleep, "wrote RAM during self-refresh"
        for i, byte in enumerate(value.to_bytes(size, "little")):
            self.ram[offset + i] = byte

    def check_restored(self):
        for address, value in self.before.items():
            now = self.regs.get(address, 0)
            assert now == value, f"{address:#x} was {value:#x}, is {now:#x}"
        assert self.ram == self.ram_before, "RAM contents changed"


def setup(events):
    """Writes to the RAM controller and PHY, and the waits between them."""
    at = [i for i, e in enumerate(events) if e[0] != "delay" and COM <= e[0] < 0x05000000]
    return [e for e in events[at[0]:at[-1] + 1] if e[0] == "delay" or COM <= e[0] < 0x05000000]


def compare(cold, warm):
    """The wake is the SPL's last RAM setup plus one write.

    INIT0 bits 31:30 = 01 skips the power-up commands that would clear RAM.
    """
    extra = [i for i, e in enumerate(warm) if e[0] == CTL + 0xD0 and e[1] >> 30 == 1]
    assert len(extra) == 1, "the wake must skip the RAM's power-up commands once"
    at = extra[0]
    init = next(v for a, v in cold if a == CTL + 0xD0)
    assert warm[at][1] == init & 0x3FFFFFFF | 1 << 30, "INIT0 changed more than its top bits"
    rest = warm[:at] + warm[at + 1:]
    for index, (old, new) in enumerate(zip(cold, rest)):
        assert old == new, f"step {index}: the SPL did {show(old)}, the wake {show(new)}"
    assert len(cold) == len(rest)
    return len(cold)


def show(event):
    return f"{event[0]:#x}={event[1]:#x}" if event[0] != "delay" else f"a wait of {event[1]} us"


def last_setup(board):
    at = max(i for i, e in enumerate(board.trace) if e[0] == "geometry")
    return setup([e for e in board.trace[at + 1:] if e[0] not in ("geometry", "pmic")])


def check(tree, directory):
    for shape in ((10, 16, 2, 1), (10, 15, 2, 1), (10, 16, 1, 1), (10, 15, 2, 0)):
        board = spl.Board(tree, *shape)
        stub = Stub(board, directory)
        assert stub.result == "returned" and stub.slept and stub.status == 1, (stub.result, stub.status)
        assert not stub.lost, "the RAM was set up from cold"
        stub.check_restored()
        assert stub.regs[RTC + 0x10C] == 0x70 and stub.regs[RTC + 0x110] == WAKE_IRQ
        assert stub.regs[RTC + 0x114] == stub.tick + 24 * 50, "no tick of the wake"
        same = compare(last_setup(board), setup(stub.trace[stub.at_wake:]))
        for r in (0x10, 0x540, 0x800, 0x80C):  # RAM PLL, bus clock, RAM clock and gate
            old, new = (b.regs[CCU + r] & ~(1 << 28) for b in (board, stub))
            assert old == new, f"RAM clock {r:#x}: the SPL left {old:#x}, the wake {new:#x}"
        waits = sum(e[1] for e in stub.trace[stub.at_wake:] if e[0] == "delay")
        print(f"{stub.size >> 20} MiB {shape}: slept and woke, {same} setup steps match the SPL, "
              f"{waits} us of fixed waits after the wake, {stub.instructions} instructions")
    board = spl.Board(tree)
    # The loader keeps its own notes in 0x118 and 0x11c.
    used = {a for a, _ in Stub(board, directory).trace if a != "delay" and RTC + 0x100 <= a < RTC + 0x200}
    assert not used & {RTC + 0x108, RTC + 0x118, RTC + 0x11C}, "the stub writes a word the loader owns"
    awake = Stub(board, directory, selfrefresh=False)
    assert awake.result == "returned" and not awake.slept and awake.status == 3
    awake.check_restored()
    other = Stub(board, directory, mstr=board.regs[CTL] & ~0x3F | 8)
    assert other.result == "returned" and not other.slept and other.status == 2
    other.check_restored()
    assert not any(a != "delay" and a < RTC for a, _ in other.trace), "touched RAM it was not built for"
    dead = Stub(board, directory, trains=False)
    assert dead.slept and dead.result == "watchdog", dead.result
    print("RAM that stays awake or is LPDDR3 returns to Linux. A failed wake restarts by watchdog.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path, help="pinned u-boot v2026.01 tar.gz")
    parser.add_argument("built", type=Path, help="the OUT directory of sleep/build.sh")
    parser.add_argument("--trees", type=Path, help="keep the SPL build here, or reuse it")
    args = parser.parse_args()
    if hashlib.sha256(args.archive.read_bytes()).hexdigest() != spl.SHA:
        raise SystemExit("wrong U-Boot archive")
    with tempfile.TemporaryDirectory() as tmp:
        work = args.trees or Path(tmp)
        work.mkdir(exist_ok=True)
        tree = work / "strap"
        check(tree if tree.exists() else spl.build(args.archive, work, "strap"), args.built)


if __name__ == "__main__":
    main()
