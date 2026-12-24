#!/usr/bin/env python3
"""Compare a first stage with spl:dram-known against the same one without it.

    dram-known.py u-boot-2026.01.tar.gz    builds both
    dram-known.py WITHOUT WITH             U-Boot trees or jump/build.sh packages

The board model of spl-dram.py runs both linked first stages. This shows that
one set-up leaves the same registers as four, whatever the registers held
before, that RAM keeps its contents and that every other chip is still found.
It proves nothing about real training, voltages or a real RAM chip.
"""
from concurrent.futures import ThreadPoolExecutor
import importlib
from pathlib import Path
import random
import subprocess
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
spl = importlib.import_module("spl-dram")

KNOWN = (10, 15, 2, 1)
UNFINISHED = 0x07000118
COM = 0x047FA000
# What an earlier set-up leaves behind and a later one still sees while it
# runs, unless the reset at its start clears it, which only a chip can show:
# clocks, PHY access, the switches for calibrated reads (PHY 4, bit 5) and for
# the lane delays (PHY 8, bit 3). Today's first set-up runs without them too.
# PHY 0x60, 0x14c and 0x190 have one bit each that is cleared on the way, so
# they differ only if the chip's reset sets it.
LEFT = {0x03001010, 0x03001540, 0x0300180C, COM + 0x500, spl.PHY + 4, spl.PHY + 8,
        spl.PHY + 0x60, spl.PHY + 0x14C, spl.PHY + 0x190}
ADDRMAP = range(spl.CTL + 0x200, spl.CTL + 0x224)


class Board(spl.Board):
    """A board whose registers, RAM and training can start out badly."""

    def __init__(self, tree, shape=KNOWN, seed=None, count=0, fail=0, hole=False, stuck=False, **options):
        self.seed, self.count_word, self.fail, self.hole, self.stuck = seed, count, fail, hole, stuck
        self.attempts, self.touched = 0, {}
        super().__init__(tree, *shape, **options)

    def instrument(self):
        if self.seed is not None:
            rng = random.Random(self.seed)
            for start, size in ((COM, 0x1000), (spl.CTL, 0x4400), (spl.PHY, 0x1000)):
                self.regs.update({a: rng.getrandbits(32) for a in range(start, start + size, 4)})
        self.regs[UNFINISHED] = self.count_word

    def core_init(self):
        self.attempts += 1
        super().core_init()

    def read(self, uc, offset, size, data):
        value = super().read(uc, offset, size, data)
        if offset + 0x01000000 == spl.PHY + 0x184 and self.attempts <= self.fail:
            return 0x20
        return value

    def byte(self, cell):
        return self.ram.get(cell, cell * 167 >> 3 & 0xFF)

    def ram_read(self, uc, offset, size, _):
        if self.hole and self.config[1] == 15 and offset >> 28 == 7:
            return 0  # a 6 or 12 Gbit chip has nothing in its last quarter
        cells = [self.cell(offset + i) for i in range(size)]
        return int.from_bytes(bytes(self.byte(c) for c in cells), "little")

    def ram_write(self, uc, offset, size, value, _):
        if self.stuck and self.attempts == 1:
            value &= ~1
        super().ram_write(uc, offset, size, value, _)

    def kept(self):
        """RAM as it was before the start, as the last set-up sees it."""
        return all(value == cell * 167 >> 3 & 0xFF for cell, value in self.ram.items())

    def setup(self, which):
        """The writes of one set-up: 0 is the first, -1 the last with all that follows it."""
        at = [i for i, e in enumerate(self.trace) if e[0] == "geometry"] + [None]
        return self.trace[at[which % self.attempts]:at[which % self.attempts + 1]]


def tree(path):
    if (path / "loader.bin").exists():
        return importlib.import_module("spl_image").Package(path)
    nm = subprocess.check_output([spl.CROSS + "nm", "--defined-only", path / "spl/u-boot-spl"], text=True)
    return SimpleNamespace(spl=(path / "spl/sunxi-spl.bin").read_bytes(),  # with the header for the size
                           sym={f[2]: int(f[0], 16) for f in map(str.split, nm.splitlines())})


def ram_size(board):
    return int.from_bytes(board.uc.mem_read(0x20024, 4), "little")


def same(a, b):
    for board in (a, b):
        assert board.result == "done", board.text
    assert a.regs == b.regs, {hex(k): (a.regs.get(k), b.regs.get(k))
                              for k in a.regs.keys() | b.regs.keys() if a.regs.get(k) != b.regs.get(k)}
    left = [x[0] for x, y in zip(a.setup(-1), b.setup(-1), strict=True) if x != y]
    assert not set(left) - LEFT, "the last set-up writes something else"
    assert a.detected == b.detected and ram_size(a) == ram_size(b) and a.pmic == b.pmic


def main():
    paths = [Path(p).resolve() for p in sys.argv[1:]]
    if len(paths) != 1:
        return check(*map(tree, paths))
    known = spl.FAST / "jump/patches/dram-known.patch"
    spl.BUILDS["dram-known"] = ({}, (*spl.BUILDS["strap-quiet"][1], known))
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(2) as pool:
        check(*pool.map(lambda name: tree(spl.build(paths[0], Path(tmp), name)), ("strap-quiet", "dram-known")))


def check(old, new):
    for low, name in ((False, "LPDDR4"), (True, "LPDDR3")):
        for seed in (None, 1, 2, 3):
            a, b = (Board(t, seed=seed, low=low) for t in (old, new))
            same(a, b)
            assert (a.attempts, b.attempts) == (4, 1) and b.detected == KNOWN and b.kept()
            assert ram_size(b) == 2048
            # It is today's first set-up, but for the address wiring.
            first = a.setup(0)
            only = b.setup(0)[:len(first)]
            changed = {x[0] for x, y in zip(first[1:], only[1:], strict=True) if x != y}
            assert changed and changed <= set(ADDRMAP), [hex(c) for c in changed]
        print(f"{name}: one set-up instead of four, same registers from any state before. "
              f"{a.now - b.now} us of waits less, {len(a.trace) - len(b.trace)} writes less, "
              f"{len([e for e in b.accesses if e[1].startswith('probe')])} RAM accesses")
        for shape in spl.SHAPES + [(9, 14, 1, 0), (11, 14, 2, 1), (10, 14, 2, 1)]:
            a, b = (Board(t, shape, low=low) for t in (old, new))
            if shape == KNOWN:
                continue
            if shape == (10, 16, 2, 1):  # 4 GiB: works, with half of it
                assert b.detected == KNOWN and ram_size(b) == 2048 and ram_size(a) == 4096
                continue
            same(a, b)
            assert b.detected == shape and b.attempts == a.attempts + 1, shape
        a, b = (Board(t, count=0x42534601, low=low) for t in (old, new))
        same(a, b)
        assert a.trace == b.trace, "after an unfinished start nothing may differ"
        b = Board(new, fail=1, low=low)      # training refused once: search
        same(Board(old, low=low), b)
        assert b.attempts == 5
        for fault in ("hole", "stuck"):
            b = Board(new, low=low, **{fault: True})
            assert b.attempts == 5, f"{fault}: the check passed"
        assert Board(old, fail=4, low=low).result == Board(new, fail=5, low=low).result == "panic"
        print(f"{name}: other chips, a refused training, holes, stuck bits and an unfinished start "
              "all take the full search")
    print("PASS")


if __name__ == "__main__":
    main()
