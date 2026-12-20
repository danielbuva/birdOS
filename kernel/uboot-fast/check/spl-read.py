#!/usr/bin/env python3
"""Replay the pinned SPL's SD setup and firmware reads in QEMU, without a disk or a board."""
import argparse
import hashlib
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
KNOWN = runpy.run_path(str(HERE.parent / "headroom.py"))["DIGESTS"]
EARLIER = "64155294f73f25b9423a4688f15e2dd5882bd7821483bd7351048954864d804a"
SAFE = "7b370b2a2bdb219bb90ab6a7870e94a90a6de09a2876b8361fdedc2999557a7a"
SPL = "0bef5378bc25e4597512fc302f90fa6afe994e3eff09a7a6d16fc3e95b95f26c"
NODES = runpy.run_path(str(HERE.parent / "jump/fit-payload.py"))["fdt_nodes"]
WIDE, HIGH_SPEED, REFUSE_SPEED, REFUSE_WIDTH = 1, 2, 4, 8
BOTH = WIDE | HIGH_SPEED
# Expected data width, MHz and rejected attempts in order. The host can
# try High Speed with one data line before reverting to legacy speed.
W4 = ("refused_width", 4)
HS4 = ("refused_speed_at_width", 4)
HS1 = ("refused_speed_at_width", 1)
MODES = {
    0: (1, 25, ()),
    WIDE: (4, 25, ()),
    HIGH_SPEED: (1, 50, ()),
    BOTH: (4, 50, ()),
    BOTH | REFUSE_SPEED: (4, 25, (HS4, HS1)),
    BOTH | REFUSE_WIDTH: (1, 50, (W4,)),
    BOTH | REFUSE_SPEED | REFUSE_WIDTH: (1, 25, (W4, HS1, W4)),
}


def build(work):
    (work / "layout.ld").write_text("""
ENTRY(entry)
SECTIONS {
 . = 0x40080000;
 .text : { *(.text.entry) *(.text*) }
 .rodata : { *(.rodata*) }
}""")
    subprocess.run(["clang", "--target=aarch64-none-elf", "-Os", "-ffreestanding", "-ffixed-x18",
                    "-mstrict-align", "-mgeneral-regs-only", "-fno-stack-protector", "-Wall", "-Werror",
                    "-c", HERE / "spl-read.c", "-o", "entry.o"], cwd=work, check=True)
    subprocess.run(["ld.lld", "--oformat=binary", "-T", "layout.ld", "entry.o", "-o", "entry"],
                   cwd=work, check=True)


def expected_trace(blocks, dtb, size, fail, caps, busy, length_errors):
    """The simple control already has a block device. The SD path creates one."""
    trace = []
    base = 0
    if caps is not None:
        trace += [("identify_width", 1), ("identify_clock", 400000)]
        if busy > 1000:
            return trace + [("polls", 1001), ("init", 0xffffffa1)]  # -EOPNOTSUPP
        width, mhz, refusals = MODES[caps]
        trace.extend(refusals)
        trace += [("polls", busy + 1), ("init", 0), ("width", width), ("clock", mhz * 1000000)]
        base = 512  # mmc_create uses this much of the guest's simple allocator
        trace += [("length", 512)] * min(5, length_errors + 1)
    if length_errors < 5:
        if caps is not None:
            trace.append(("cmd", 17))
        trace += [("lba", 96), ("blocks", 1), ("buffer", 0x49ffffc0)]
        if fail != 1:
            if caps is not None:
                trace += [("length", 512), ("cmd", 18)]
            trace += [("lba", 96), ("blocks", blocks), ("buffer", 0x4fd00000 + base)]
            base += blocks * 512
    # Failed block length or data transfer must leave the entry unset,
    # including after allocating the second read's temporary buffer.
    error = fail or length_errors >= 5
    trace += [("result", 0xffffffda if error else 0), ("load", 0 if error else 0x40000000),
              ("entry", 0 if error else 0x40000000), ("dtb", 0 if error else dtb),
              ("size", 0 if error else size), ("allocated", base)]
    return trace


def replay(work, fit, fail, caps=None, busy=0, length_errors=0):
    nodes, _ = NODES(fit)
    proper, atf, tree = (nodes["/images/" + k]["data"] for k in ("uboot", "atf", "fdt-1"))
    dtb = 0x4a000000 + len(proper) + (-len(proper) % 8)
    blocks = (len(fit) + 511) // 512
    header = struct.pack("<QQ4I", fail, blocks, caps is not None, caps or 0, busy, length_errors)
    (work / "fixture").write_bytes(header + fit + bytes(-len(fit) % 512))
    expected = expected_trace(blocks, dtb, len(atf), fail, caps, busy, length_errors)
    # Start every run with fresh RAM, even after a failed comparison.
    with tempfile.NamedTemporaryFile(dir=work) as ram:
        name = Path(ram.name).name
        result = subprocess.run([
            "qemu-system-aarch64", "-object", f"memory-backend-file,id=m,size=512M,mem-path={name},share=on",
            "-machine", "virt,gic-version=3,memory-backend=m", "-cpu", "cortex-a53", "-m", "512",
            "-nodefaults", "-nographic", "-icount", "shift=4", "-serial", "stdio", "-nic", "none",
            "-kernel", "entry", "-device", "loader,file=spl,addr=0x52020000,force-raw=on",
            "-device", "loader,file=fixture,addr=0x58000000,force-raw=on"],
            cwd=work, check=True, timeout=30, stdin=subprocess.DEVNULL, text=True, stdout=subprocess.PIPE)
        if result.stdout != "".join(f"{k} {v:016x}\n" for k, v in expected):
            raise ValueError(f"unexpected SPL trace: {fail=} {caps=} {busy=} {length_errors=}\n{result.stdout}")
        if ("entry", 0x40000000) in expected:
            for address, data in ((0x40000000, atf), (0x4a000000, proper), (dtb, tree)):
                ram.seek(address - 0x40000000)
                if ram.read(len(data)) != data:
                    raise ValueError(f"SPL placement mismatch at {address:#x}")
    return blocks


def check(work, path):
    if not path.is_file() or path.stat().st_size not in (411977, 466433, 474169):
        raise ValueError("expected a standalone loader file")
    data = path.read_bytes()
    spl, fit = data[:40960], data[40960:]
    digest = hashlib.sha256(data).hexdigest()
    if (hashlib.sha256(spl).hexdigest() != SPL or
            digest not in (KNOWN["control"], KNOWN["inline"], EARLIER, SAFE)):
        raise ValueError("unreviewed loader or SPL layout")
    (work / "spl").write_bytes(spl)
    # Compare a preinitialized block device with the linked SDHC path.
    for caps in (None, *MODES):
        failures = (0, 1, 2) if caps in (None, BOTH) else (0,)
        for fail in failures:
            blocks = replay(work, fit, fail, caps)
    for busy in (1, 1000, 1001):
        replay(work, fit, 0, BOTH, busy=busy)
    for errors in (4, 5):
        replay(work, fit, 0, BOTH, length_errors=errors)
    print(f"PASS {digest[:8]} LBA 96, 1 + {blocks} sectors, SD setup, placement and failures")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("loader", type=Path, nargs="+", help="offline loader files, SPL followed by FIT")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        build(Path(tmp))
        for image in args.loader:
            check(Path(tmp), image)
