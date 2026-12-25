# SPDX-License-Identifier: GPL-2.0-or-later
"""Check SPL entry, SRAM ownership and the chosen node written by U-Boot proper."""
import hashlib
from importlib import import_module
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile

import unicorn
from unicorn import arm64_const as reg

from spl_image import BASE, linked

PROPER, RECORD, COMPLETE = 0x4a000000, BASE + 0x68, 0x31535042


def entry(pkg):
    """Boot the exact A32 instructions in QEMU and return the first mark."""
    assert pkg.sym["bird_spl_record"] == RECORD
    assert not any(pkg.spl[0x68:0xe0])
    assert struct.unpack_from("<I", pkg.spl)[0] == 0xea000016
    switch, branch = struct.unpack_from("<2I", pkg.spl, 0x60)
    assert switch == 0xea00001f and branch >> 26 == 5
    assert BASE + 0x64 + 4 * (branch & 0x3ffffff) == pkg.sym["reset"]
    assert struct.unpack_from("<I", pkg.spl, 0xe4)[0] == 0xec510f0e  # MRRC CNTPCT
    # Byte-identical remainder of the A32 save and RMR switch, including
    # both RVBAR alternatives and restart address (fe50103b, 0xec..0x164).
    assert hashlib.sha256(pkg.spl[0xf8:0x170]).hexdigest() == (
        "0996c7b256af57b79b4b6a4348b9fadf488b9fa9fd029e958fc1fc621559496a")
    stash = pkg.sym["fel_stash"] - BASE
    assert 0xe0 + struct.unpack_from("<I", pkg.spl, 0xe0)[0] == stash
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "spl").write_bytes(pkg.spl)
        asm = Path(__file__).resolve().with_name("spl-entry.S")
        subprocess.run(["clang", "--target=aarch64-none-elf", "-DSHIM", "-c", asm, "-o", "shim.o"],
                       cwd=tmp, check=True)
        subprocess.run(["ld.lld", "--oformat=binary", "-Ttext=0x4021f000", "shim.o", "-o", "shim"],
                       cwd=tmp, check=True)
        subprocess.run(["clang", "--target=armv8a-none-eabi", f"-DSTASH={stash}", "-c", asm, "-o", "entry.o"],
                       cwd=tmp, check=True)
        subprocess.run(["ld.lld", "--oformat=binary", "-Ttext=0x4021f000", "entry.o", "-o", "entry"],
                       cwd=tmp, check=True)
        result = subprocess.run(["qemu-system-aarch64", "-machine", "virt,secure=on,gic-version=3",
                        "-cpu", "cortex-a53", "-nodefaults", "-nographic", "-nic", "none", "-serial", "stdio",
                        "-icount", "shift=5", "-semihosting-config", "enable=on,target=native",
                        "-device", "loader,file=entry,addr=0x4021f000,force-raw=on,cpu-num=0"],
                       cwd=tmp, timeout=6, check=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    assert len(result.stdout) == 8 and any(result.stdout), result.stdout
    return result.stdout


def linux_tree(folder, proper, dtb, sram, first):
    # Execute the Linux-DTB part of ft_board_setup() including the linked
    # tick writers and libfdt, stopping before Ethernet / board identity.
    sym = linked(folder / "u-boot.elf", PROPER, proper)
    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(PROPER, 0x80000)
    uc.mem_write(PROPER, proper)
    uc.mem_map(BASE, 0x1000, unicorn.UC_PROT_READ)
    uc.mem_write(BASE, bytes(sram[:4096]))
    src, dst, end = 0x48000000, 0x48020000, 0x48080000
    uc.mem_map(src, end - src)
    uc.mem_write(src, dtb)
    uc.mem_write(sym["__bss_start"], bytes(sym["__bss_end"] - sym["__bss_start"]))
    uc.mem_write(sym["bird_ticks"], struct.pack("<Q", first))

    def call(name, *args, stop=None):
        uc.reg_write(reg.UC_ARM64_REG_SP, end - 16)
        uc.reg_write(reg.UC_ARM64_REG_LR, 0)
        for i, v in enumerate(args):
            uc.reg_write(reg.UC_ARM64_REG_X0 + i, v)
        last = sym[stop] if stop else 0
        uc.emu_start(sym[name], last, count=15_000_000)
        assert uc.reg_read(reg.UC_ARM64_REG_PC) == last, name
        return uc.reg_read(reg.UC_ARM64_REG_X0)

    def counter(uc, pc, size, op):
        nonlocal now
        if op & ~31 == 0xd53be000:  # CNTFRQ_EL0
            val = 24_000_000
        else:                      # CNTPCT_EL0
            now += 1
            val = now
        uc.reg_write(reg.UC_ARM64_REG_X0 + (op & 31), val)
        uc.reg_write(reg.UC_ARM64_REG_PC, pc + 4)

    now = first
    for pc in range(PROPER, sym["__text_end"], 4):
        op = struct.unpack_from("<I", proper, pc - PROPER)[0]
        if op & ~31 in (0xd53be000, 0xd53be020):
            uc.hook_add(unicorn.UC_HOOK_CODE, counter, user_data=op, begin=pc, end=pc)

    room = len(dtb) + 0x3000  # CONFIG_SYS_FDT_PAD in base.config
    assert room <= dst - src
    assert call("fdt_open_into", src, dst, room) == 0
    call("ft_board_setup", dst, 0, stop="setup_environment")
    assert call("fdt_initrd", dst, 0x4fe00000, 0x4ff00000) == 0
    size = call("fdt_shrink_to_minimum", dst, 0)
    assert 0 < size <= room

    # Run both jump fixups and the last stores through the cached pointers.
    # No real teardown. The CPU stops at the EL2 switch with the Linux DTB in x0.
    def skip(cpu, *_):
        cpu.reg_write(reg.UC_ARM64_REG_PC, cpu.reg_read(reg.UC_ARM64_REG_LR))

    for name in ("board_quiesce_devices", "printf", "dm_remove_devices_active", "cleanup_before_linux",
                 "smp_kick_all_cpus", "dcache_disable", "update_os_arch_secondary_cores", "bird_safe_done"):
        uc.hook_add(unicorn.UC_HOOK_CODE, skip, begin=sym[name], end=sym[name])
    images = dst + 0x20000  # pinned bootm_headers: arch, entry point and ft_addr
    uc.mem_write(images + 0xe3, bytes([22]))
    uc.mem_write(images + 0xe8, struct.pack("<Q", 0x40200000))
    uc.mem_write(images + 0x100, struct.pack("<Q", dst))
    assert call("boot_jump_linux", images, 0, stop="armv8_switch_to_el2") == dst
    assert uc.reg_read(reg.UC_ARM64_REG_X4) == 0x40200000
    assert uc.mem_read(BASE, 4096) == sram[:4096]
    blob = bytes(uc.mem_read(dst, size))
    chosen = import_module("fel-image").fdt_nodes(blob)[0]["/chosen"]
    assert struct.unpack_from(">2Q", chosen["bird,boot-ticks"]) == (24_000_000, first)
    assert len(chosen["bird,boot-safe"]) == 8
    start, finish = struct.unpack(">2Q", chosen["bird,boot-jump"])
    assert first < start < finish == now
    assert struct.unpack(">6Q", chosen["bird,boot-jump-detail"]) == tuple(range(start + 1, finish))
    return chosen


class Marks:
    """Trace every access to the record. Give each A64 sample a distinct value."""

    def __init__(self, boot):
        self.boot = boot
        self.slots = []
        self.reads = []
        self.samples = [int.from_bytes(boot.pkg.entry, "little")]
        boot.uc.mem_write(RECORD, boot.pkg.entry)
        boot.uc.hook_add(unicorn.UC_HOOK_MEM_READ | unicorn.UC_HOOK_MEM_WRITE, self.access,
                         begin=RECORD, end=RECORD + 55)
        words = struct.unpack(f"<{len(boot.pkg.spl) // 4}I", boot.pkg.spl)
        sites = []
        for i, word in enumerate(words):
            if word & ~31 == 0xd53be020 and words[i - 1] == 0xd5033fdf:
                pc = BASE + 4 * i
                if pc == boot.sym["get_ticks"] + 4:
                    continue  # SPL's own timeouts use the ordinary timer
                sites.append(pc)
                boot.uc.hook_add(unicorn.UC_HOOK_CODE, self.counter, user_data=word & 31, begin=pc, end=pc)
        assert len(sites) == 5, sites

    def counter(self, uc, pc, size, n):
        # Exercise the upper word too. These values encode order, never time.
        self.samples.append(self.samples[-1] + 0x100000001)
        assert n < 29
        uc.reg_write(reg.UC_ARM64_REG_X0 + n, self.samples[-1])
        uc.reg_write(reg.UC_ARM64_REG_PC, pc + 4)

    def access(self, uc, access, address, size, value, data):
        b = self.boot
        assert size == 8 and not (address & 7)
        slot = (address - RECORD) // 8
        if access == unicorn.UC_MEM_READ:
            assert slot == 4 and self.slots[-1] == 5
            return
        self.slots.append(slot)
        if slot == 6:
            assert value == COMPLETE
            return
        if slot == 4:
            self.reads.append(len(b.transfers))
            assert not b.fifo and not b.host[0x38]
            if value == 0:
                assert b.fail == len(b.transfers) - b.second
                return
        assert value == self.samples[-1] and value > self.samples[0]
        if slot == 1:
            assert b.config is None and b.pmic[0x85] == (70 if b.low else 60)
        elif slot == 2:
            assert b.result is None and b.config == b.real
        elif slot == 3:
            assert b.result == "done" and (b.polls or b.session) and not b.transfers  # a kept session polls nothing
        elif slot == 5:
            b.cache.finish(False)

    def check(self):
        b = self.boot
        record = struct.unpack("<7Q", b.uc.mem_read(RECORD, 56))
        assert record[0] == self.samples[0]
        expected = [1, 2]
        reads = list(range(1, len(b.transfers) + 1))
        if b.second and b.fail:
            reads.remove(b.fail)        # second-copy: only what arrived is marked, or that nothing did
        if not b.fel and b.transfers:
            expected += [3] + [4] * len(reads)
            if b.pc == 0x40000000:
                expected.append(5)
                if not b.fail or b.second:
                    expected.append(6)
        assert self.slots == expected, (self.slots, expected)
        assert self.reads == reads
        if 6 in expected:
            assert record == (*self.samples[:4], *self.samples[-2:], COMPLETE), record
        else:
            assert not record[6]
        self.record = record


def previous_reader(reader):
    """Import only the verified snapshot of the pre-marks bench."""
    source = reader.read_bytes()
    if hashlib.sha256(source).hexdigest() != "cd6e7e84ca1014083537e40f1d816726cbc22647b9992fa76e9cb5ac404bf683":
        raise ValueError("--compat requires bird-bench.py from c14b54f")
    with tempfile.TemporaryDirectory() as tmp:
        snapshot = Path(tmp) / "bird-bench.py"
        snapshot.write_bytes(source)
        return runpy.run_path(str(snapshot))["parse_uboot_ticks"]


def handoff(folder, boot, dtb, compat=None):
    """Apply the linked /chosen fixups and read the device tree with bird-bench."""
    proper = boot.images["uboot"][0]
    first = boot.marks.record[5] + 100
    sram = bytes(boot.uc.mem_read(BASE, 4096))
    chosen = linux_tree(folder, proper, dtb, sram, first)
    ticks = chosen.pop("bird,spl-ticks")
    # A missing record, either zero endpoint or any repeated sample
    # must leave all previously reported properties intact.
    blank = bytearray(sram)
    blank[RECORD - BASE:RECORD - BASE + 56] = bytes(56)
    assert linux_tree(folder, proper, dtb, bytes(blank), first) == chosen
    for slot in range(7):
        before = bytearray(sram)
        start = RECORD - BASE + 8 * slot
        before[start:start + 8] = sram[start - 8:start] if 0 < slot < 6 else bytes(8)
        old = linux_tree(folder, proper, dtb, bytes(before), first)
        assert chosen == old and "bird,spl-ticks" not in old
    assert struct.unpack(">6Q", ticks) == boot.marks.record[:6]
    raw = {k: v.hex() for k, v in chosen.items()}
    bench = runpy.run_path(str(Path(__file__).resolve().parents[3] / "bird-bench.py"))
    parse = bench["parse_uboot_ticks"]
    marked = {**raw, "bird,spl-ticks": ticks.hex()}
    metrics = parse(marked)
    assert parse(raw) == {k: v for k, v in metrics.items() if not k.startswith("spl_")}
    for name, tick in zip(bench["SPL_TICK_SLOTS"], boot.marks.record):
        assert metrics["spl_" + name] == tick * 1000 / 24_000_000
    print("PASS entry and FEL save, 6 marks in /chosen/bird,spl-ticks at the EL2 switch, "
          "old properties intact, bench decoded all 64 bits.")
    if compat:
        ref, old_proper, old_sram, old_parse = compat
        for path, code, page in ((ref, old_proper, old_sram), (ref, old_proper, sram),
                                 (folder, proper, old_sram)):
            assert linux_tree(path, code, dtb, page, first) == chosen
        assert old_parse(marked) == old_parse(raw) == parse(raw)
        print("PASS fe50103b and candidate, both SRAM layouts with both versions of proper, "
              "c14b54f and current bench agree on all shared metrics.")
