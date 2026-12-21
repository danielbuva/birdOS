#!/usr/bin/env python3
"""Run linked SPLs up to the end of DRAM setup and compare their hardware traces.

Builds three SPLs from the pinned U-Boot: today's LPDDR4 one, U-Boot's own
LPDDR3-only one, and the strap build (optional/0110). A CPU emulator runs the
linked code from _main. Registers, the RAM's address wiring, the strap and the
PMIC are models, so this proves which writes happen in which order. It proves
nothing about signal quality, voltages, real delays or a real RAM chip.

Needs an AArch64 GCC (CROSS_COMPILE), fdtget and the Python package unicorn.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

FAST = Path(__file__).resolve().parents[1]
STRAP = FAST / "optional/0110-lpddr3-strap.patch"
QUIET = FAST / "optional/0103-quiet-spl.patch"
SHA = "03bb43c58d2343ee48dd191e0f181f0108425b179d84519add3a977071c3f654"
CROSS = os.getenv("CROSS_COMPILE", "aarch64-linux-gnu-")
# ROCKNIX anbernic_rg35xx_h700_lpddr3_defconfig, as differences from base.config.
LPDDR3 = {"SUNXI_DRAM_H616_LPDDR3": "y", "SUNXI_DRAM_H616_LPDDR4": None,
          "DRAM_SUNXI_DX_ODT": "0x06060606", "DRAM_SUNXI_DX_DRI": "0x0d0d0d0d",
          "DRAM_SUNXI_CA_DRI": "0x1919", "DRAM_SUNXI_ODT_EN": "0x9988eeee",
          "DRAM_SUNXI_TPR6": "0x2fb08080", "DRAM_SUNXI_TPR10": "0x402f4489",
          "DRAM_SUNXI_TPR11": "0x10121013", "DRAM_SUNXI_TPR12": "0x0d0e0d0e",
          "AXP_DCDC3_VOLT": "1200"}
BUILDS = {"lpddr4": ({}, ()), "lpddr3": (LPDDR3, ()), "strap": ({}, (STRAP,)),
          "strap-quiet": ({}, (STRAP, QUIET))}
CTL, PHY, PIO = 0x047FB000, 0x04800000, 0x0300B000
PLLS = (0x03001000, 0x03001010, 0x03001020)
PH = PIO + 7 * 0x24
DRAM = 0x40000000


def build(archive, work, name):
    config, patches = BUILDS[name]
    tree = work / name
    tree.mkdir()
    subprocess.run(["tar", "xzf", archive, "-C", tree, "--strip-components=1"], check=True)
    for patch in (FAST / "patches/0001-rocknix-dram_sun50i_h616.patch", *patches):
        with patch.open() as text:
            subprocess.run(["patch", "-p1", "--fuzz=0", "-s"], stdin=text, cwd=tree, check=True)
    lines = (FAST / "base.config").read_text()
    for key, value in config.items():
        lines, n = re.subn(rf"^(# )?CONFIG_{key}(=.*| is not set)$",
                           f"CONFIG_{key}={value}" if value else f"# CONFIG_{key} is not set",
                           lines, flags=re.M)
        assert n == 1, key
    (tree / ".config").write_text(lines)
    (tree / "board/sunxi/bird-rg34xx-sp-handoff.env").write_text("fdt_high=ffffffffffffffff\n")
    env = dict(os.environ, ARCH="arm", CROSS_COMPILE=CROSS, SOURCE_DATE_EPOCH="1782880730", LC_ALL="C")
    for target in (["olddefconfig"], ["-j2", "spl/sunxi-spl.bin", "u-boot.dtb"]):
        done = subprocess.run(["make", "-s", *target], cwd=tree, env=env, text=True,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if done.returncode:
            raise SystemExit(f"{name}: {done.stdout[-3000:]}")
    resolved = (tree / ".config").read_text()
    for key, value in config.items():
        assert value is None or f"CONFIG_{key}={value}\n" in resolved, key
    return tree


class Board:
    """One simulated power-on. trace holds writes, PMIC writes and delays."""

    def __init__(self, tree, cols=10, rows=16, ranks=2, full=1, low=False, settle=0, pmic_fails=False):
        import unicorn
        from unicorn import arm64_const as reg
        self.real = (cols, rows, ranks, full)
        self.low, self.settle, self.pmic_fails = low, settle, pmic_fails
        self.trace, self.regs, self.ram, self.pmic, self.text = [], {}, {}, {}, ""
        self.now = self.reads = self.instructions = 0
        self.pulled = None
        self.config = None
        self.result = None
        nm = subprocess.check_output([CROSS + "nm", tree / "spl/u-boot-spl"], text=True)
        sym = {f[2]: int(f[0], 16) for f in (l.split() for l in nm.splitlines()) if len(f) == 3}
        self.uc = uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
        self.reg = reg
        uc.mem_map(0, 0x100000)
        uc.mem_write(0x20060, (tree / "spl/u-boot-spl.bin").read_bytes())
        uc.mmio_map(0x01000000, 0x09000000, self.read, None, self.write, None)
        uc.mmio_map(DRAM, 1 << 32, self.ram_read, None, self.ram_write, None)
        calls = {"udelay": self.udelay, "i2c_write": self.i2c_write, "i2c_read": self.i2c_read,
                 "serial_putc": self.putc, "mctl_core_init": self.core_init,
                 "panic": self.panic, "board_init_f": self.entry, "get_timer": self.zero}
        self.calls = {sym[k]: v for k, v in calls.items()}
        for address in self.calls:
            uc.hook_add(unicorn.UC_HOOK_CODE, self.call, begin=address, end=address)
        uc.hook_add(unicorn.UC_HOOK_CODE, self.count)
        self.sym = sym
        try:
            uc.emu_start(sym["_main"], 0, count=30_000_000)
        except unicorn.UcError as error:
            raise SystemExit(f"{error} at {uc.reg_read(reg.UC_ARM64_REG_PC):#x} {self.text!r}")
        assert self.result, f"never finished, pc {uc.reg_read(reg.UC_ARM64_REG_PC):#x}"

    def x(self, n):
        return self.uc.reg_read(getattr(self.reg, f"UC_ARM64_REG_X{n}"))

    def leave(self, value=0):
        self.uc.reg_write(self.reg.UC_ARM64_REG_X0, value)
        self.uc.reg_write(self.reg.UC_ARM64_REG_PC, self.uc.reg_read(self.reg.UC_ARM64_REG_LR))

    def count(self, uc, address, size, _):
        self.instructions += 1
        if address == self.end_address:
            self.result = "done"
            uc.emu_stop()

    end_address = None

    def call(self, uc, address, size, _):
        self.calls[address]()

    def entry(self):  # board_init_f returns once sunxi_board_init is done
        self.end_address = self.uc.reg_read(self.reg.UC_ARM64_REG_LR)

    def zero(self):
        self.leave()

    def udelay(self):
        self.now += self.x(0)
        self.trace.append(("delay", self.x(0)))
        self.leave()

    def putc(self):
        self.text += chr(self.x(0) & 0xFF)
        self.leave()

    def panic(self):
        self.result = "panic"
        self.uc.emu_stop()

    def i2c_write(self):
        address, value = self.x(1), self.uc.mem_read(self.x(3), 1)[0]
        self.now += 73  # 29 bits at 400 kHz
        if self.pmic_fails and address == 0x85:
            return self.leave(1)
        self.pmic[address] = value
        self.trace.append(("pmic", address, value))
        self.leave()

    def i2c_read(self):
        self.now += 98
        self.uc.mem_write(self.x(3), bytes([self.pmic.get(self.x(1), 0)]))
        self.leave()

    def core_init(self):  # runs on, only note the geometry being tried
        self.config = tuple(self.uc.mem_read(self.x(1), 4))
        self.trace.append(("geometry", *self.config))

    def read(self, uc, offset, size, _):
        address = offset + 0x01000000
        self.reads += 1
        value = self.regs.get(address, 0)
        if address in PLLS:
            value |= 1 << 28  # locked
        elif address == PH + 0x10:
            up = self.pulled is not None and self.now - self.pulled >= self.settle
            value = 0 if self.low or not up else 1 << 6
        elif address in (CTL + 0x324, CTL + 0x1BC, CTL + 4):
            value = 1
        elif address == CTL + 0x10:
            value &= ~(1 << 31)
        elif address == PHY + 0x180:
            value = 4
        elif address == PHY + 0x184:  # read calibration of the right shape only
            ok = self.config[2:] == self.real[2:]
            value = (0xF if self.config[3] else 3) if ok else 0x20
        elif address in (0x0300B348, 0x07022348):
            value = 0
        elif address == 0x05000014 or address == 0x0500007C:
            value = 0x60  # UART idle
        return value

    def write(self, uc, offset, size, value, _):
        address = offset + 0x01000000
        self.regs[address] = value
        if address == PH + 0x1C:
            pull = value >> 12 & 3
            if pull != 1:
                self.pulled = None
            elif self.pulled is None:
                self.pulled = self.now
        self.trace.append((address, value))

    def cell(self, offset):
        """Drop address bits that are configured but not wired in this RAM."""
        cols, rows, _, full = self.config
        for real, used, base in ((self.real[0], cols, full + 1),
                                 (self.real[1], rows, full + 1 + cols + 3)):
            for bit in range(real, used):
                offset &= ~(1 << (base + bit))
        return offset

    def ram_read(self, uc, offset, size, _):
        return int.from_bytes(bytes(self.ram.get(self.cell(offset + i), 0) for i in range(size)), "little")

    def ram_write(self, uc, offset, size, value, _):
        for i, byte in enumerate(value.to_bytes(size, "little")):
            self.ram[self.cell(offset + i)] = byte

    @property
    def detected(self):
        return self.config


def is_strap(event):
    return event[0] in (PH, PH + 0x1C)


def hardware(board):
    """Everything but the strap pin and its wait, up to and from the RAM supply."""
    return [e for e in board.trace if not is_strap(e)]


def check(trees):
    spl = {name: (tree / "spl/sunxi-spl.bin").read_bytes() for name, tree in trees.items()}
    for name, data in spl.items():
        length = int.from_bytes(data[16:20], "little")
        used = len(data.rstrip(b"\0"))
        assert len(data) == length == 40960, f"{name}: the ROM would read {length} bytes"
        print(f"{name}: {used} of 40960 bytes used")
    dtb = trees["strap"] / "u-boot.dtb"
    rail = "/soc/i2c@7081400/pmic@34/regulators/dcdc3"
    volts = [subprocess.check_output(["fdtget", dtb, rail, f"regulator-{x}-microvolt"], text=True).strip()
             for x in ("min", "max")]
    assert volts == ["1100000", "1200000"], volts
    shapes = [(10, 16, 2, 1), (10, 15, 2, 1), (10, 16, 1, 1), (10, 14, 1, 1), (10, 15, 1, 1),
              (9, 15, 2, 1), (10, 15, 2, 0)]
    for shape in shapes:
        old = Board(trees["lpddr4"], *shape)
        new = Board(trees["strap"], *shape)
        assert old.detected == new.detected == shape, (old.detected, new.detected)
        assert hardware(new) == hardware(old), "the LPDDR4 path changed"
        assert new.pmic == old.pmic and new.pmic[0x85] == 60  # 1.10 V
        assert new.now == old.now and new.text == old.text
        reference = Board(trees["lpddr3"], *shape)
        three = Board(trees["strap"], *shape, low=True)
        assert three.detected == reference.detected == shape
        assert three.pmic == reference.pmic and three.pmic[0x85] == 70  # 1.20 V
        events = hardware(three)
        at = events.index(("pmic", 0x85, 70))
        wait = events[at - 499:at]
        assert wait == [("delay", 10)] * 499, "the strap is not given 5 ms"
        rest = events[:at - 499] + events[at:]
        # The rail is switched on right after its voltage is written.
        ramp = next(i for i, e in enumerate(rest) if e == ("delay", 500))
        assert all(e[0] == "pmic" for e in rest[at - 499:ramp])
        del rest[ramp]
        assert rest == hardware(reference), "LPDDR3 differs from U-Boot's LPDDR3 build"
        size = 1 << (sum(shape[:2]) + 3 + shape[3] + 1 + shape[2] - 1 - 20)
        print(f"{size} MiB {shape}: LPDDR4 +{new.reads - old.reads} reads, "
              f"+{len(new.trace) - len(old.trace)} writes, +{new.instructions - old.instructions} of "
              f"{old.instructions} instructions, +{new.now - old.now} us of delays. "
              f"LPDDR3 +{three.now - reference.now} us")
        pins = [[e for e in b.trace if is_strap(e)] for b in (old, new, three)]
        # Pull-up, input, no pull, off. The serial pins share these registers.
        assert pins[1] == pins[2] and pins[1][:len(pins[0])] == pins[0]
        assert len(pins[1]) == len(pins[0]) + 4
    # A pin that is still rising must not be taken for LPDDR3.
    for settle in (300, 2000, 4900):
        slow = Board(trees["strap"], low=False, settle=settle)
        assert slow.pmic[0x85] == 60, f"misread after {settle} us"
    failed = Board(trees["strap"], low=True, pmic_fails=True)
    assert failed.result == "panic" and not any(e[0] == "geometry" for e in failed.trace)
    quiet = Board(trees["strap-quiet"])
    loud = Board(trees["strap"])
    assert hardware(quiet) == hardware(loud) and len(quiet.text) < len(loud.text)
    print(f"quiet: {len(loud.text)} -> {len(quiet.text)} serial characters by the end of DRAM setup")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path, help="pinned u-boot v2026.01 tar.gz")
    parser.add_argument("--trees", type=Path, help="keep the builds here, or reuse them")
    args = parser.parse_args()
    if hashlib.sha256(args.archive.read_bytes()).hexdigest() != SHA:
        raise SystemExit("wrong U-Boot archive")
    with tempfile.TemporaryDirectory() as tmp:
        work = args.trees or Path(tmp)
        work.mkdir(exist_ok=True)
        with ThreadPoolExecutor(2) as pool:
            trees = dict(zip(BUILDS, pool.map(
                lambda n: work / n if (work / n).exists() else build(args.archive, work, n), BUILDS)))
        check(trees)


if __name__ == "__main__":
    main()
