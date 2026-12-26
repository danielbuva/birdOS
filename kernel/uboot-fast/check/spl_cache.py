# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the two EL3 control writes, their barriers and invalidations."""
from pathlib import Path
import struct
import subprocess
import tempfile

import unicorn
from unicorn import arm64_const as reg

from spl_image import BASE

I = 1 << 12
MRS, MSR = 0xd53e1000, 0xd51e1000
DSB, IC, ISB = 0xd5033f9f, 0xd508751f, 0xd5033fdf


def el3(pkg):
    """Execute the linked wrapper with real system registers on QEMU's A53."""
    wrapper = pkg.sym["spl_mmc_load_image"] - BASE
    callee = pkg.sym["spl_mmc_load"] - BASE
    assert 0 < callee < wrapper < len(pkg.spl)
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "spl").write_bytes(pkg.spl)
        asm = Path(__file__).resolve().with_name("spl-cache.S")
        subprocess.run(["clang", "--target=aarch64-none-elf", f"-DWRAPPER={wrapper}", f"-DCALLEE={callee}",
                        "-c", asm, "-o", "probe.o"], cwd=tmp, check=True)
        subprocess.run(["ld.lld", "--oformat=binary", "--image-base=0", "-Ttext=0", "probe.o", "-o", "probe"],
                       cwd=tmp, check=True)
        subprocess.run(["qemu-system-aarch64", "-machine", "virt,secure=on,gic-version=3",
                        "-cpu", "cortex-a53", "-nodefaults", "-nographic", "-nic", "none",
                        "-semihosting-config", "enable=on,target=native", "-bios", "probe"],
                       cwd=tmp, timeout=8, check=True, stdin=subprocess.DEVNULL)
    print("PASS QEMU EL3: I alone changes inside spl_mmc_load, all bits restored for returns 0 and -5.")


def sites(pkg):
    """Find every SCTLR write in the packaged SPL. Check the surrounding opcodes."""
    words = struct.unpack(f"<{len(pkg.spl) // 4}I", pkg.spl)
    writes = [i for i, w in enumerate(words) if w & ~31 in (MSR, 0xd51c1000, 0xd5181000)]
    invalidations = [i for i, w in enumerate(words) if w in (IC, 0xd508711f)]
    if not writes and not invalidations:
        return {}
    a, b = writes
    if "bird_opening" in pkg.sym:       # one before it enters a wake program, in no ordinary start
        own = [i for i in invalidations if 0 <= BASE + 4 * i - pkg.sym["bird_opening"] < 1024]
        assert len(own) == 1 and tuple(words[own[0] - 1:own[0] + 3]) == (DSB, IC, DSB, ISB)
        invalidations.remove(own[0])
    assert invalidations == [a - 5, b + 2]
    assert pkg.sym["spl_mmc_load_image"] <= BASE + 4 * (a - 6) < BASE + 4 * (b - 3)
    ops = {}
    for start, expect in ((a - 6, (DSB, IC, DSB, ISB, MRS, None, MSR, ISB)),
                          (b - 3, (DSB, MRS, None, MSR, ISB, IC, DSB, ISB))):
        for i, op in enumerate(expect, start):
            if op is None:  # execute the actual ORR / BIC and check its result on MSR
                continue
            word = words[i]
            assert (word & ~31 if op in (MRS, MSR) else word) == op, hex(BASE + 4 * i)
            ops[BASE + 4 * i] = op, word & 31
    return ops


class Trace:
    """Follow the linked instructions around the real load, including failed reads.

    Unicorn does not implement SCTLR_EL3. Model MRS and MSR here, execute
    the arithmetic in the SPL, and independently run the same code in el3().
    """
    initial = 0x30c50830  # nonzero test pattern, M, C and I all clear

    def __init__(self, board):
        self.board = board
        self.control = self.initial
        self.ops = sites(board.pkg)
        self.seen = []
        self.events = []
        for pc in self.ops:
            board.uc.hook_add(unicorn.UC_HOOK_CODE, self.step, begin=pc, end=pc)

    def step(self, uc, pc, size, data):
        assert self.board.result == "done", "cache operation before DRAM setup finished"
        self.seen.append(pc)
        op, n = self.ops[pc]
        if op == IC:
            assert not self.control & I
            if self.board.transfers:
                # At the final invalidation, all loaded code must already
                # be in place. No further SD access is allowed.
                assert not self.board.fifo and not self.board.host[0x38]
                if self.board.fail in (0, 5) and (not self.board.wrong or self.board.part and self.board.copy == "same"):
                    self.board.check_images()
        if op in (MRS, MSR):
            assert n < 29
            if op == MRS:
                uc.reg_write(reg.UC_ARM64_REG_X0 + n, self.control)
            else:
                value = uc.reg_read(reg.UC_ARM64_REG_X0 + n)
                assert self.control ^ value == I, hex(value)
                self.control = value
            uc.reg_write(reg.UC_ARM64_REG_PC, pc + 4)
        name = {IC: "IC IALLU", MRS: "MRS", MSR: "MSR I=" + str(int(bool(self.control & I))),
                ISB: "ISB", DSB: "DSB SY"}[op]
        self.events.append(f"{pc:#x} {name}")

    def mmc(self):
        assert self.control == (self.initial | I if self.ops else self.initial)

    def finish(self, fel):
        assert self.seen == ([] if fel else list(self.ops)), [hex(pc) for pc in self.seen]
        assert self.control == self.initial
