# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify the four H616 boot notices against the linked TF-A reference."""
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import tempfile

BASE, PROPER, UART = 0x40000000, 0x4a000000, 0x05000000
PATCH = runpy.run_path(str(Path(__file__).resolve().parents[1] / "jump/patches/quiet-bl31.py"))
MISSING = b"NOTICE:  BL31: No DTB found.\r\n"


def compare(reference, candidate, log):
    """Decode exactly the changed A64 words, including the BL destination."""
    if hashlib.sha256(reference).hexdigest() != PATCH["REFERENCE"] or len(reference) != len(candidate):
        raise ValueError("wrong BL31 reference or length")
    changes = []
    for i in range(0, len(reference), 4):
        if reference[i:i + 4] == candidate[i:i + 4]:
            continue
        if i + 4 > len(reference):
            raise ValueError("BL31 tail changed")
        old, = struct.unpack_from("<I", reference, i)
        new, = struct.unpack_from("<I", candidate, i)
        # Sign-extend the 26-bit displacement relative to this instruction.
        offset = ((old & 0x3ffffff) ^ 0x2000000) - 0x2000000
        if old >> 26 != 0x25 or BASE + i + 4 * offset != log or new != 0xd503201f:
            raise ValueError(f"unexpected BL31 change at {BASE + i:#x}")
        changes.append(i)
    if changes != list(PATCH["CALLS"]) or hashlib.sha256(candidate).hexdigest() != PATCH["QUIET"]:
        raise ValueError("unexpected BL31 notice set")
    return changes


def serial(blob, proper, dtb, *, effects=None):
    """Replay console registration and the boot notices up to GIC setup.

    The UART model accepts data immediately. A single H616 SoC ID is
    supplied through the mirrored version register. Execute the linked
    search for proper's tree, libfdt, formatter and 16550 polling code.
    """
    import unicorn
    from unicorn import arm64_const as reg

    digest = hashlib.sha256(blob).hexdigest()
    if digest not in (PATCH["REFERENCE"], PATCH["QUIET"]):
        raise ValueError("unreviewed BL31 for UART replay")
    cpu = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    cpu.mem_map(BASE, 0x40000)
    cpu.mem_write(BASE, blob)
    cpu.mem_map(PROPER, 0x80000, unicorn.UC_PROT_READ)
    cpu.mem_write(PROPER, proper + dtb)
    cpu.mem_map(0x03000000, 4096)
    cpu.mem_write(0x03000024, struct.pack("<I", 0x18230000))
    uart = {0x0c: 0, 0x14: 0x60}
    tx = bytearray()

    def read(uc, off, size, data):
        assert size == 4
        return uart[off]

    def write(uc, off, size, value, data):
        assert size == 4
        if off == 0 and not uart[0x0c] & 0x80:  # DLAB clear, transmit
            tx.append(value)
        else:
            uart[off] = value

    cpu.mmio_map(UART, 4096, read, None, write, None)
    cpu.reg_write(reg.UC_ARM64_REG_SP, BASE + 0x40000)
    cpu.reg_write(reg.UC_ARM64_REG_LR, BASE + 0x1520)
    cpu.emu_start(BASE + 0x14cc, BASE + 0x1520, count=3000)  # early platform setup
    assert cpu.reg_read(reg.UC_ARM64_REG_PC) == BASE + 0x1520
    assert uart[0] == 13 and uart[4] == 0 and uart[0x0c] == 3 and not tx
    visits = []

    def visit(uc, pc, size, data):
        if pc == BASE + 0x152c:  # skip two architectural extension calls
            uc.reg_write(reg.UC_ARM64_REG_PC, pc + 8)
        else:
            visits.append(pc)

    cpu.hook_add(unicorn.UC_HOOK_CODE, visit)
    cpu.emu_start(BASE + 0x1520, BASE + 0x16d0, count=100000)
    assert cpu.reg_read(reg.UC_ARM64_REG_PC) == BASE + 0x16d0
    tree, = struct.unpack("<Q", cpu.mem_read(BASE + 0xbd68, 8))
    assert tree == (PROPER + len(proper) if dtb else 0)
    callers = [visits[i - 1] - BASE for i, pc in enumerate(visits) if pc == BASE + 0x7d40]
    expected = list(PATCH["CALLS"]) if digest == PATCH["REFERENCE"] else []
    if not dtb:
        expected = expected[:3] + [0x177c]
        assert tx.endswith(MISSING)
    assert callers == expected
    assert len(tx.splitlines()) == len(callers) and tx.count(b"NOTICE:  BL31: ") == len(callers)
    if effects is not None:
        # Compare the path outside tf_log, the callee-saved registers and
        # the global state below the model stack. Calls may clobber x0-x18
        # and LR. The next three instructions reload x0 and call GIC setup.
        path, resume = [], None
        for pc in visits:
            if resume is not None and pc != resume:
                continue
            resume = pc + 4 if pc - BASE in callers else None
            path.append(pc)
        assert resume in (None, BASE + 0x16d0)
        preserved = [getattr(reg, f"UC_ARM64_REG_X{i}") for i in range(19, 30)]
        effects.update(path=path, uart=uart, soc=cpu.mem_read(0x03000024, 4),
                       registers=[cpu.reg_read(n) for n in preserved + [reg.UC_ARM64_REG_SP]],
                       globals=cpu.mem_read(BASE + len(blob), 0x3f000 - len(blob)))
    return dict(bl31_notice_calls=len(callers), bl31_uart_bytes=len(tx),
                bl31_setup_visits=len(visits)), bytes(tx)


def reference_elf(elf):
    prefix = os.getenv("CROSS_COMPILE", "llvm-" if shutil.which("llvm-objcopy") else "aarch64-linux-gnu-")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "reference.bin"
        subprocess.run([prefix + "objcopy", "-O", "binary", elf, out], check=True)
        reference = out.read_bytes()
    nm = subprocess.check_output([prefix + "nm", "--defined-only", "-S", elf], text=True)
    symbols = {f[3]: (int(f[0], 16), int(f[1], 16)) for line in nm.splitlines()
               if len(f := line.split()) == 4}
    return reference, symbols


def check(folder, images):
    reference, sym = reference_elf(folder / "bl31-reference.elf")
    trial, proper, dtb = (images[key][0] for key in ("atf", "uboot", "fdt-1"))
    log = sym["tf_log"][0]
    assert sym["bl31_early_platform_setup2"][0] == BASE + 0x14cc
    assert sym["bl31_main"][0] == BASE + 0x1520
    assert sym["fdt"] == (BASE + 0xbd68, 8)
    for off in compare(reference, trial, log):
        name = PATCH["CALLS"][off].split(":")[0]
        pc, size = sym[name]
        assert pc <= BASE + off < pc + size
        print(f"{BASE + off:#x}: bl {log:#x} <tf_log> -> nop ({PATCH['CALLS'][off]})")
    for name in ("psci_smc_handler", "psci_cpu_on", "psci_cpu_on_start", "psci_system_reset",
                 "psci_system_off", "sunxi_native_psci_ops", "sunxi_pwr_domain_on", "sunxi_cpu_on",
                 "sunxi_system_reset", "sunxi_system_off", "sunxi_power_down", "sunxi_pmic_setup"):
        pc, size = sym[name]
        lo, hi = pc - BASE, pc - BASE + size
        assert 0 <= lo < hi <= len(reference) and reference[lo:hi] == trial[lo:hi]
        print(f"{name} at {pc:#x}: {size} bytes identical")
    table = sym["sunxi_native_psci_ops"][0] - BASE
    for slot, name in ((0x08, "sunxi_pwr_domain_on"), (0x50, "sunxi_system_off"),
                       (0x58, "sunxi_system_reset")):
        pointer, = struct.unpack_from("<Q", trial, table + slot)
        assert pointer == sym[name][0]
    for tree in (dtb, b""):
        old, new = {}, {}
        before, original = serial(reference, proper, tree, effects=old)
        after, result = serial(trial, proper, tree, effects=new)
        assert old == new, "BL31 platform setup changed outside the notice calls"
        assert result == (b"" if tree else MISSING)
        if not tree:
            assert original.endswith(MISSING)
        print(f"BL31 {'with' if tree else 'without'} DTB: {before['bl31_notice_calls']} -> "
              f"{after['bl31_notice_calls']} calls, {len(original)} -> {len(result)} UART bytes")
