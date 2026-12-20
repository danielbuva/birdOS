#!/usr/bin/env python3
"""Replay the pinned SPL's firmware reads in QEMU, without a disk or a board."""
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


def replay(work, fit, fail):
    nodes, _ = NODES(fit)
    proper, atf, tree = (nodes["/images/" + k]["data"] for k in ("uboot", "atf", "fdt-1"))
    dtb = 0x4a000000 + len(proper) + (-len(proper) % 8)
    blocks = (len(fit) + 511) // 512
    (work / "fixture").write_bytes(struct.pack("<QQ", fail, blocks) + fit + bytes(-len(fit) % 512))
    # Observe the placed bytes in disposable guest memory after poweroff.
    ram = work / "ram"
    result = subprocess.run([
        "qemu-system-aarch64", "-object", "memory-backend-file,id=m,size=512M,mem-path=ram,share=on",
        "-machine", "virt,gic-version=3,memory-backend=m", "-cpu", "cortex-a53", "-m", "512",
        "-nodefaults", "-nographic", "-icount", "shift=0", "-serial", "stdio", "-nic", "none",
        "-kernel", "entry", "-device", "loader,file=spl,addr=0x52020000,force-raw=on",
        "-device", "loader,file=fixture,addr=0x58000000,force-raw=on"],
        cwd=work, check=True, timeout=30, stdin=subprocess.DEVNULL, text=True, stdout=subprocess.PIPE)
    expected = [("lba", 96), ("blocks", 1), ("buffer", 0x49ffffc0)]
    if fail != 1:
        expected += [("lba", 96), ("blocks", blocks), ("buffer", 0x4fd00000)]
    # SPL reports -ENOSYS on these two failed raw reads. It must leave
    # the entry unset, including after an allocation for the second read.
    expected += [("result", 0xffffffda if fail else 0), ("load", 0 if fail else 0x40000000),
                 ("entry", 0 if fail else 0x40000000), ("dtb", 0 if fail else dtb),
                 ("size", 0 if fail else len(atf)), ("allocated", 0 if fail == 1 else blocks * 512)]
    if result.stdout != "".join(f"{k} {v:016x}\n" for k, v in expected):
        raise ValueError(f"unexpected SPL trace with failure at {fail}\n{result.stdout}")
    if not fail:
        with ram.open("rb") as f:
            for address, data in ((0x40000000, atf), (0x4a000000, proper), (dtb, tree)):
                f.seek(address - 0x40000000)
                if f.read(len(data)) != data:
                    raise ValueError(f"SPL placement mismatch at {address:#x}")
    ram.unlink()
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
    for fail in (0, 1, 2):
        blocks = replay(work, fit, fail)
    print(f"PASS {digest[:8]} LBA 96, 1 + {blocks} sectors, placement and both failed reads")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("loader", type=Path, nargs="+", help="offline loader files, SPL followed by FIT")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        build(Path(tmp))
        for image in args.loader:
            check(Path(tmp), image)
