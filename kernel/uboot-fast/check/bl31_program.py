# SPDX-License-Identifier: GPL-2.0-or-later
"""program-bl31 on QEMU's Cortex-A53: BL31's handler of standard calls with a program handed over.

The virt board has no memory at the H700's on-chip memory. There the copy goes to
its secure memory at 0x0e000000. That one instruction, there twice, is the only
difference from the BL31 that a loader gets, whose digest is pinned.

    CROSS_COMPILE=aarch64-linux-gnu- python3 -B kernel/uboot-fast/check/bl31_program.py BL31.elf|BL31.bin
"""
import binascii
import os
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PATCHES = HERE.parent / "jump/patches"
PATCH = runpy.run_path(str(PATCHES / "program-bl31.py"))
HANDLER, PLACE = 0x40007134, 0x0e000000
LOSES = 0x0a000000         # empty virtio slots: they take a write and forget it
CALL, UNKNOWN, REFUSED = 0xc4004257, 2 ** 64 - 1, 2 ** 64 - 2
FLASH_BL31, FLASH_PROGRAM = 0x100000, 0x200000

# It checks what it was promised, spoils every register it may, and answers 0x99 + size of its own field.
SOURCE = """
	.text
	adr	x9, .-16
	cmp	x0, x9
	b.ne	bad
	cmp	x1, #0x77
	b.ne	bad
	cmp	x2, #0x88
	b.ne	bad
	mrs	x9, sctlr_el3
	mov	x10, #5
	tst	x9, x10
	b.ne	bad
	mrs	x9, daif
	cmp	x9, #0x3c0
	b.ne	bad
	mov	x9, sp
	add	x10, x0, #0x7000
	mov	sp, x10
	stp	x9, x30, [sp, #-16]!
	msr	ttbr0_el3, xzr
	dsb	sy
	tlbi	alle3
	ldp	x9, x30, [sp], #16
	mov	sp, x9
	ldr	x9, =0x40110000
	msr	ttbr0_el3, x9
	mov	x2, #0
	mov	x3, #0
	mov	x6, #0
	mov	x8, #0
	mov	x18, #0
	mov	x0, #0x99
	ret
bad:	mov	x0, #1
	ret
"""


def tool(name):
    return os.environ.get("CROSS_COMPILE", "aarch64-linux-gnu-") + name


def assemble(tmp, name, source, address, *defines):
    file = tmp / f"{name}.S"
    file.write_text(source)
    subprocess.run([tool("gcc"), "-nostdlib", "-static", "-Wl,--build-id=none", "-Wl,-e,0", f"-Wl,-Ttext={address:#x}", *defines,
                    file, "-o", tmp / name], check=True)
    subprocess.run([tool("objcopy"), "-O", "binary", tmp / name, tmp / f"{name}.bin"], check=True)
    return (tmp / f"{name}.bin").read_bytes()


def package(code, magic=b"BSP1", bytes_=None, size=None):
    size = size or max(48, 16 + len(code) + 4 + 15 & ~15)
    body = (struct.pack("<4sIQ", magic, size if bytes_ is None else bytes_, 0) + code).ljust(size - 4, b"\xa5")
    return body + struct.pack("<I", binascii.crc32(body))


def flipped(data, at):
    data = bytearray(data)
    data[at] ^= 4
    return bytes(data)


def check(reference):
    """reference: the BL31 that restart-bl31 makes."""
    image = PATCH["program"](reference)
    changed = {i & ~3 for i in range(len(image)) if image[i] != reference[i]}
    assert len(image) == len(reference) and min(changed) == PATCH["SITE"]
    assert all(PATCH["HOLE"] <= i < PATCH["END"] for i in changed - {PATCH["SITE"]})
    assert PATCH["undo"](image) == reference
    here = PATCH["program"](reference, f"-DPLACE={PLACE:#x}")
    differs = [i for i in range(0, len(image), 4) if image[i:i + 4] != here[i:i + 4]]
    assert len(differs) == 2, differs
    forgets = PATCH["program"](reference, f"-DPLACE={LOSES:#x}")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        good = package(assemble(tmp, "handed", SOURCE, PLACE + 16))
        back = struct.pack("<2I", 0xd2801320, 0xd65f03c0)       # mov x0, #0x99; ret
        at = 0x40200000
        cases = {
            "runs": (CALL, at, good, 0x99),
            "the smallest": (CALL, at, package(back), 0x99),
            "the largest": (CALL, at, package(back, size=24576), 0x99),
            "only asks": (CALL, 0, good, REFUSED),
            "not aligned": (CALL, at + 16, good, REFUSED),
            "BL31's own memory": (CALL, 0x4003ffc0, good, REFUSED),
            "on-chip memory": (CALL, 0x20000, good, REFUSED),
            "another magic": (CALL, at, package(back, magic=b"BWP1"), REFUSED),
            "too short": (CALL, at, package(back, bytes_=32), REFUSED),
            "no length": (CALL, at, package(back, bytes_=0), REFUSED),
            "too long": (CALL, at, package(back, size=24592), REFUSED),
            "a length of nearly 4 GiB": (CALL, at, package(back, bytes_=0xfffffff0), REFUSED),
            "a length that is no whole 16": (CALL, at, package(back, bytes_=52), REFUSED),
            "nothing there": (CALL, at, bytes(64), REFUSED),
            **{f"a bit at {n}": (CALL, at, flipped(good, n), REFUSED) for n in (9, 16, 40, len(good) - 20, len(good) - 1)},
            "a call nobody knows": (0xc4004258, at, good, UNKNOWN),
            "the same number, 32 bits": (0x84004257, at, good, UNKNOWN),
            "count of standard calls": (0x8400ff00, 0, good, 0x19),
            "UID of standard calls": (0x8400ff01, 0, good, 0x108d905b),
            "revision of standard calls": (0x8400ff03, 0, good, 0),
            "a PSCI call, before PSCI is set up": (0x84000000, 0, good, UNKNOWN),
        }
        for name, (call, address, program, want) in cases.items():
            tries = [(here, want), (reference, want if call != CALL else UNKNOWN)]
            if name == "runs":
                tries.append((forgets, REFUSED))        # good in RAM, but the copy isn't
            for blob, answer in tries:
                probe = assemble(tmp, "probe", (HERE / "bl31-program.S").read_text(), 0,
                                 f"-DFID={call:#x}", f"-DADDRESS={address:#x}", f"-DWHERE={address if address >= 0x40000000 and not address & 63 else at:#x}",
                                 f"-DWANT={answer:#x}", f"-DHANDLER={HANDLER:#x}",
                                 f"-DBL31={FLASH_BL31:#x}", f"-DBL31_SIZE={len(blob)}", f"-DPROGRAM={FLASH_PROGRAM:#x}", f"-DSIZE={len(program)}")
                (tmp / "flash").write_bytes((probe.ljust(FLASH_BL31, b"\0") + blob).ljust(FLASH_PROGRAM, b"\0") + program)
                result = subprocess.run(["qemu-system-aarch64", "-machine", "virt,secure=on,gic-version=3", "-cpu", "cortex-a53", "-nodefaults",
                                         "-nographic", "-nic", "none", "-semihosting-config", "enable=on,target=native", "-bios", tmp / "flash"],
                                        timeout=20, stdin=subprocess.DEVNULL)
                assert result.returncode == 0, (name, "with the program" if blob is here else "without" if blob is reference else "a copy that is wrong")
    print(f"PASS BL31 with a program handed over: {len(cases)} calls, each also without the change. Same length, one branch and "
          f"{len(changed) - 1} words in a hole.")
    return image


if __name__ == "__main__":
    data = Path(sys.argv[1]).read_bytes()
    if data[:4] == b"\x7fELF":
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([tool("objcopy"), "-O", "binary", sys.argv[1], f"{tmp}/bl31"], check=True)
            data = Path(tmp, "bl31").read_bytes()
        data = runpy.run_path(str(PATCHES / "restart-bl31.py"))["restart"](runpy.run_path(str(PATCHES / "quiet-bl31.py"))["quiet"](data))
    check(data)
