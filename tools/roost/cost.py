#!/usr/bin/env python3
"""Instructions the flock runs for one frame, by part, for several flock sizes.

The real flock code, built for the Cortex-A53 with the launcher's flags and run
in an emulator (pip: unicorn, pyelftools). A count, not a time on a handheld."""
import pathlib
import subprocess
import sys
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_BLOCK, Uc
from unicorn.arm64_const import UC_ARM64_REG_LR, UC_ARM64_REG_SP, UC_ARM64_REG_X0, UC_ARM64_REG_CPACR_EL1

HERE = pathlib.Path(__file__).resolve().parent
BACK = 0x10000000
STACK = 0x20000000
PARTS = ("step", "erase", "draw", "present")


def build(out):
    subprocess.run(["clang", "--target=aarch64-linux-gnu", "-mcpu=cortex-a53", "-O2", "-ffreestanding",
                    "-fno-builtin", "-fno-stack-protector", "-nostdlib", "-static", "-fuse-ld=lld",
                    "-o", out, HERE / "cost.c"], check=True)


class Machine:
    def __init__(self, path):
        self.uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        with open(path, "rb") as handle:
            elf = ELFFile(handle)
            spans = [(s["p_vaddr"], s["p_memsz"], s.data()) for s in elf.iter_segments() if s["p_type"] == "PT_LOAD"]
            self.at = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
        low = min(a for a, _, _ in spans) & ~0xFFFF
        high = (max(a + n for a, n, _ in spans) + 0xFFFF) & ~0xFFFF
        self.uc.mem_map(low, high - low)
        for address, _, data in spans:
            self.uc.mem_write(address, data)
        self.uc.mem_map(BACK, 0x1000)
        self.uc.mem_map(STACK, 0x100000)
        self.uc.reg_write(UC_ARM64_REG_CPACR_EL1, 3 << 20)  # the vector unit
        self.count = 0
        self.uc.hook_add(UC_HOOK_BLOCK, self.block)

    def block(self, uc, address, size, data):
        self.count += size // 4

    def call(self, name, x0=0):
        self.count = 0
        self.uc.reg_write(UC_ARM64_REG_X0, x0)
        self.uc.reg_write(UC_ARM64_REG_LR, BACK)
        self.uc.reg_write(UC_ARM64_REG_SP, STACK + 0x100000 - 64)
        self.uc.emu_start(self.at[name], BACK)
        return self.count


def measure(path, birds):
    machine = Machine(path)
    machine.call("cost_setup", birds)
    rows = {}
    for phase, frames in (("at rest", 24), ("changing shape", 24)):
        if phase == "changing shape":
            rows["new shape"] = machine.call("cost_form")
        total = dict.fromkeys(PARTS, 0)
        for _ in range(frames):
            for part in ("step", "erase", "draw", "present"):
                total[part] += machine.call(f"cost_{part}")
        rows[phase] = {part: total[part] // frames for part in PARTS}
    return rows


def main():
    with tempfile.TemporaryDirectory() as tmp:
        program = pathlib.Path(tmp) / "cost"
        build(program)
        print("| Birds | Phase | move | take away | draw | to screen | one frame | a shape change, once |")
        print("| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |")
        for birds in [int(n) for n in sys.argv[1:]] or [500, 1500, 4000]:
            rows = measure(program, birds)
            for phase in ("at rest", "changing shape"):
                parts = rows[phase]
                once = f"{rows['new shape'] / 1e6:.2f} M" if phase == "changing shape" else ""
                print(f"| {birds:,} | {phase} | " + " | ".join(f"{parts[p] / 1e6:.2f} M" for p in PARTS) +
                      f" | **{sum(parts.values()) / 1e6:.2f} M** | {once} |")


if __name__ == "__main__":
    main()
