#!/usr/bin/env python3
"""Replay the pinned SD path in QEMU or the linked SPL and MMC registers in Unicorn."""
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
LOADER = "fe50103b9e5451875f488a170a6508d8683b6801301a00d545133c8c8c7ebafe"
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
# The order in which SPL loads images outside the FIT header, and where to.
DIRECT = (("atf", 0x40000000), ("uboot", 0x4a000000), ("fdt-1", None))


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


def layout(fit):
    """Each image's bytes, and its first sector if it lies outside the FIT header."""
    nodes, ext = NODES(fit)
    images = {}
    for name in ("atf", "uboot", "fdt-1"):
        props = nodes["/images/" + name]
        if "data" in props:
            images[name] = props["data"], None
            continue
        offset, size = (struct.unpack(">I", props[k])[0] for k in ("data-offset", "data-size"))
        start = ext + offset
        if start % 512 or start + size > len(fit):
            raise ValueError(f"{name} does not start on a sector inside the file")
        images[name] = fit[start:start + size], start // 512
    outside = [sector is not None for _, sector in images.values()]
    if any(outside) != all(outside):
        raise ValueError("some images are inside the FIT header and some are not")
    # SPL ignores a failed DTB read. Zeros from the last sector of proper must
    # then be where its header belongs, so that proper refuses to start.
    if all(outside):
        proper, sector = images["uboot"]
        end = sector * 512 + len(proper)
        if len(proper) % 512 in (0, *range(505, 512)) or any(fit[end:-(-end // 512) * 512]):
            raise ValueError("a failed DTB read could leave an old DTB in place")
    return images, (struct.unpack_from(">I", fit, 4)[0] + 511) // 512


def expected_trace(images, blocks, dtb, fail, caps, busy, length_errors):
    """The simple control already has a block device. The SD path creates one."""
    size = len(images["atf"][0])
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
        # Images outside the header go straight to their address. Only the
        # DTB's address is not a multiple of 64, so SPL reads it just above.
        for number, (name, address) in enumerate(DIRECT, 3):
            data, sector = images[name]
            if sector is None or 0 < fail < number:
                break
            count = (len(data) + 511) // 512
            if caps is not None:
                trace += [("length", 512), ("cmd", 18 if count > 1 else 17)]
            trace += [("lba", 96 + sector), ("blocks", count),
                      ("buffer", (dtb + 63) & ~63 if address is None else address)]
    # A failed block length or data transfer must return an error, including
    # after allocating the second read's temporary buffer. BL31's address is
    # already noted when a later image fails, but the error stops the start.
    # Only a failed DTB read goes unnoticed, with a DTB address of no meaning.
    error = 0 < fail < 5 or length_errors >= 5
    noted = not error or fail > 3
    trace += [("result", 0xffffffda if error else 0), ("load", 0x40000000 if noted else 0),
              ("entry", 0x40000000 if noted else 0), ("dtb", None if fail == 5 else 0 if error else dtb),
              ("size", size if noted else 0), ("allocated", base)]
    return trace


def replay(work, fit, fail, caps=None, busy=0, length_errors=0):
    images, header_blocks = layout(fit)
    proper, atf, tree = (images[k][0] for k in ("uboot", "atf", "fdt-1"))
    dtb = 0x4a000000 + len(proper) + (-len(proper) % 8)
    blocks = (len(fit) + 511) // 512
    header = struct.pack("<QQ4I", fail, blocks, caps is not None, caps or 0, busy, length_errors)
    (work / "fixture").write_bytes(header + fit + bytes(-len(fit) % 512))
    expected = expected_trace(images, header_blocks, dtb, fail, caps, busy, length_errors)
    with tempfile.NamedTemporaryFile(dir=work) as ram:
        if fail == 5:
            # Simulate a warm reset with a valid DTB header left in DRAM.
            # Only the last sector of proper can clear it on this failed read.
            ram.truncate(512 << 20)
            ram.seek(dtb - 0x40000000)
            ram.write(tree[:8])
            ram.flush()
        name = Path(ram.name).name
        result = subprocess.run([
            "qemu-system-aarch64", "-object", f"memory-backend-file,id=m,size=512M,mem-path={name},share=on",
            "-machine", "virt,gic-version=3,memory-backend=m", "-cpu", "cortex-a53", "-m", "512",
            "-nodefaults", "-nographic", "-icount", "shift=4", "-serial", "stdio", "-nic", "none",
            "-kernel", "entry", "-device", "loader,file=spl,addr=0x52020000,force-raw=on",
            "-device", "loader,file=fixture,addr=0x58000000,force-raw=on"],
            cwd=work, check=True, timeout=30, stdin=subprocess.DEVNULL, text=True, stdout=subprocess.PIPE)
        trace = [line.split() for line in result.stdout.splitlines()]
        if len(trace) != len(expected) or any(
                k != name or v is not None and value != f"{v:016x}"
                for (name, value), (k, v) in zip(trace, expected)):
            raise ValueError(f"unexpected SPL trace: {fail=} {caps=} {busy=} {length_errors=}\n{result.stdout}")
        if ("result", 0) in expected:
            if fail == 5:
                tree = bytes(8)
            for address, data in ((0x40000000, atf), (0x4a000000, proper), (dtb, tree)):
                ram.seek(address - 0x40000000)
                if ram.read(len(data)) != data:
                    raise ValueError(f"SPL placement mismatch at {address:#x}")
    return 1 + header_blocks + sum((len(d) + 511) // 512 for d, s in images.values() if s is not None)


def check(work, path, reviewed=None):
    """Return the first stage. A candidate must have the reviewed one."""
    if not path.is_file() or path.stat().st_size > 1 << 20:
        raise ValueError("expected a standalone loader file")
    data = path.read_bytes()
    spl, fit = data[:40960], data[40960:]
    digest = hashlib.sha256(data).hexdigest()
    if digest != LOADER and spl != reviewed:
        raise ValueError("unreviewed loader. Give the pinned one first, then candidates with its first stage")
    outside = layout(fit)[0]["atf"][1] is not None
    (work / "spl").write_bytes(spl)
    # Compare a preinitialized block device with the linked SDHC path.
    for caps in (None, *MODES):
        for fail in range(6 if outside else 3):
            sectors = replay(work, fit, fail, caps)
    for busy in (1, 1000, 1001):
        replay(work, fit, 0, BOTH, busy=busy)
    for errors in (4, 5):
        replay(work, fit, 0, BOTH, length_errors=errors)
    print(f"PASS {digest[:8]} LBA 96, {sectors} sectors in {5 if outside else 2} reads, "
          f"{'images straight to their address' if outside else 'images copied out of a buffer'}, "
          "SD setup, placement and failures")
    return spl


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--linux-dtb", type=Path, help="Linux tree for the linked /chosen check")
    parser.add_argument("--compat", type=Path, nargs=2, metavar=("REFERENCE", "BENCH"),
                        help="cross-check a marked package against the fe50103b package and c14b54f reader")
    parser.add_argument("--status-retry", action="store_true",
                        help="require the linked card-session loader to recheck an isolated command CRC error")
    parser.add_argument("--linked", action="store_true",
                        help="use accepted or fit-direct package directories containing loader.bin and spl.elf")
    parser.add_argument("loader", type=Path, nargs="+",
                        help="offline loader files, SPL followed by FIT: the pinned one, then "
                             "candidates with its first stage")
    args = parser.parse_args()
    if args.linked:
        from spl_card import check_linked, previous
        compat = previous(*args.compat) if args.compat else None
        for folder in args.loader:
            check_linked(folder, args.linux_dtb, compat, status_retry=args.status_retry)
        sys.exit(0)
    if args.linux_dtb or args.compat or args.status_retry:
        parser.error("--linux-dtb, --compat and --status-retry require --linked")
    with tempfile.TemporaryDirectory() as tmp:
        build(Path(tmp))
        spl = None
        for image in args.loader:
            spl = check(Path(tmp), image, spl)
