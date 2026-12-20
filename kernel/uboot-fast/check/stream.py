#!/usr/bin/env python3
"""Boot a source check-boot guest through a pinned birdjump FAT reader and decoder."""
import argparse
import hashlib
from pathlib import Path
import random
import re
import runpy
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
BOOT = runpy.run_path(str(HERE.parents[2] / "tools/system/check-boot.py"))
# The C stub supplies a synthetic blk_desc, gd, device and driver. Refuse to
# guess their layout for a different build, even one with matching symbols.
BUILDS = {
    "5ebbb35a861324c5c5488c8a0870abf248a0a47e29c9bffa1f6de808289597ea":
        ("exact", "fa65e1a0c53cef7266c6ff46b5dd29cdd4c565068d722e673f2638d46a516b44"),
    "6ef6172dfad61bd35681671251a065cf3c965994fc7edcca34b222892fdeb38b":
        ("prefix", "c70c958fd1aa140d3c73b69a09ca28d8b930506ff57ad764d3e1d4444001abec"),
    "85aa356af9d0f948f81d4adea856fd2a6d6cb77e2dabd41de5f91dfb033ec418":
        ("window", "a6ae298d5308a35e450b46bde0eab15446b3ef19cbe0a731dbc0891d1b4ea26a"),
    "43b428818a08ef1e4171fad7f49da6de3b0eeaf19ca45f18751e84c29ef47479":
        ("timed-v1", "90f96ac6a2f76510d01c1ad5e5fc6617880f339ee7958f28b818866155764b3e"),
    "d28bca79583401c06733e57aaed65a5c17507ce3b673536ca16632d3bd616e8a":
        ("timed", "85e2da32894408ef11a3b109dbc599b4c4929e19ab3fe51d2586730b67c1f6e2"),
}
SYMBOLS = """
mem_malloc_init bird_stream_begin bird_stream_end bird_stream_abort bird_mmc_dma_progress
bird_stream_expect bird_stream_take fat_set_blk_dev fat_read_file fdt_open_into fdt_setprop
fdt_path_offset bird_stream_fdt memcpy memcmp image_decomp_type image_decomp booti_setup
stats mem_malloc_brk bird_safe __bss_start __bss_end part_init part_get_info
bird_safe_begin bird_safe_done bird_safe_fdt fdt_getprop
""".split()


def link(work, folder):
    payload = (folder / "payload.bin").read_bytes()
    nm = (folder / "u-boot.nm").read_bytes()
    key = hashlib.sha256(payload).hexdigest()
    if key not in BUILDS or hashlib.sha256(nm).hexdigest() != BUILDS[key][1]:
        raise ValueError(f"{folder}: unreviewed payload or symbol map")
    (work / "payload").write_bytes(payload)
    lines = nm.decode().splitlines()
    script = ""
    timed = {"timed-v1": 1, "timed": 2}.get(BUILDS[key][0], 0)
    trace = ("sd_total sd_gap_count sd_rows sd_gaps bird_ticks_fdt bird_sd_fdt "
             "fdt_initrd fdt_shrink_to_minimum").split()
    for name in SYMBOLS + (trace if timed else []):
        address, = [int(s.split()[0], 16) for s in lines if s.split()[-1] == name]
        script += f"{name} = {address:#x};\n"
    (work / "entry.ld").write_text(script + """
ENTRY(entry)
SECTIONS {
 . = 0x40080000;
 .text : { *(.text.entry) *(.text*) }
 .rodata : { *(.rodata*) }
}""")
    subprocess.run(["clang", "--target=aarch64-none-elf", "-Os", "-ffreestanding", "-ffixed-x18",
                    "-mstrict-align", "-mgeneral-regs-only", "-fno-stack-protector", "-Wall", "-Werror",
                    f"-DTRACE_PHASES={timed}", "-c", str(HERE / "stream.c"), "-o", "entry.o"],
                   cwd=work, check=True)
    subprocess.run(["ld.lld", "--oformat=binary", "-T", "entry.ld", "entry.o", "-o", "entry"],
                   cwd=work, check=True)
    return BUILDS[key][0]


def volume(files, layout):
    """128 MiB FAT32, 1 KiB clusters, zero-filled suffix supplied by guest RAM."""
    data = BOOT["oracle"]["fat32_prefix"](b"BIRD")
    root = len(data) - 512
    data[13] = data[6 * 512 + 13] = 2
    data.extend(bytes(512))
    cluster = 3
    free = (262144 - 4128) // 2 - 1
    for slot, (name, blob) in enumerate(files, 1):
        count = (len(blob) + 1023) // 1024
        free -= count
        # Keep extents intact but vary their physical order. The first
        # nonconsecutive link must defeat any forward prediction.
        kernel = name == b"KERNEL     "
        groups = [list(range(i, min(i + 128, count))) for i in range(0, count, 128)]
        if kernel and layout == "reverse":
            groups.reverse()
        elif kernel and layout == "shuffle":
            random.Random(912).shuffle(groups)
        gap = kernel and layout == "128KiB"
        chain = [cluster + k + (k // 128 if gap else 0) for group in groups for k in group]
        first = chain[0]
        size = (62 << 20) + 1 if name == b"WIDE    BAD" else len(blob)
        struct.pack_into("<11sB8xH4xHI", data, root + 32 * slot, name, 0x20, first >> 16,
                         first & 0xffff, size)
        end = max(chain) + 1
        data.extend(bytes((end - cluster) * 1024))
        for j, at in enumerate(chain):
            nxt = chain[j + 1] if j + 1 < count else 0xfffffff
            for fat in (32, 32 + 2048):
                struct.pack_into("<I", data, fat * 512 + at * 4, nxt)
            off = root + (at - 2) * 1024
            data[off:off + 1024] = blob[j * 1024:(j + 1) * 1024].ljust(1024, b"\0")
        cluster = end
    for sector in (1, 7):
        struct.pack_into("<II", data, sector * 512 + 488, free, cluster)
    if not len(data) == root + (cluster - 2) * 1024 <= 128 << 20:
        raise ValueError("bad FAT layout")
    return data


def run(work, ram, extra, marker):
    cmd = ["qemu-system-aarch64", "-machine", "virt,gic-version=3", "-cpu", "cortex-a53",
           "-m", str(ram), "-smp", "2", "-nodefaults", "-nographic", "-icount", "shift=0",
           "-serial", "stdio", "-nic", "none", "-kernel", "entry", "-append",
           "rdinit=/bird-check panic=0 boot=LABEL=BIRD disk=FILE=BIRD-STORAGE quiet bird_release=source-test"]
    for name, addr in (("extra", extra), ("payload", 0x4a000000), ("disk", 0x58000000), ("ref", 0x56000000)):
        cmd += ["-device", f"loader,file={name},addr={addr:#x},force-raw=on"]
    result = subprocess.run(cmd, cwd=work, check=True, timeout=90, text=True,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    fields = {k: int(v, 16) for k, v in re.findall(r"^(\w+) ([0-9a-f]{16})$", result.stdout, re.M)}
    if "failure" in result.stdout or fields.get(marker[0]) != marker[1]:
        raise ValueError(result.stdout)
    return {k: fields[k] for k in ("reads", "sectors", "during", "after", "mbr")}


def compare(rows):
    """Match the fast and safe reader on the same images, layouts and RAM."""
    for (codec, layout, ram, size), counts in rows.items():
        if "window" not in counts:
            continue
        for traced in ("timed-v1", "timed"):
            if traced in counts and counts[traced] != counts["window"]:
                raise ValueError(f"{traced} changed reader counts on {codec} {layout} {ram} MiB")
        fast, safe = counts["window"]
        for control in ("exact", "prefix"):
            if control not in counts:
                continue
            old, old_safe = counts[control]
            if safe != old_safe:
                raise ValueError(f"changed safe path on {codec} {layout} {ram} MiB")
            if fast["sectors"] != old["sectors"] or fast["reads"] > old["reads"]:
                raise ValueError(f"additional I/O on {codec} {layout} {ram} MiB")
            # Only assert a win for frames filling several cache lines and
            # fitting the bounded FAT window on this fixture.
            if layout == "linear" and 4 << 20 <= size <= 11 << 20 and fast["reads"] == old["reads"]:
                raise ValueError(f"no batching on {codec} {ram} MiB")


def check(guest, folders, sizes):
    image = BOOT["validate"](guest)
    release, overlay = BOOT["release_overlay"](guest, guest / "fixture", guest)
    card = guest / "fixture/card"
    cfg = (card / "extlinux/extlinux.conf").read_bytes()
    raw = (card / "bird-initramfs.cpio.gz").read_bytes()
    dtb = (card / "dtb.img").read_bytes()
    base = (guest / "early/base.cpio.gz").read_bytes()
    full = base + bytes(-len(base) % 512) + overlay
    prefix = raw + bytes(-len(raw) % 512)
    if release != "source-test" or not full.startswith(prefix) or len(full) >= 0x06100000:
        raise ValueError("expected source guest with matching archive and appended check files")
    reference = image + cfg + raw + dtb
    if len(reference) + 56 > 32 << 20 or len(cfg) > 1 << 20 or len(dtb) > 2 << 20:
        raise ValueError("guest inputs overlap")
    zstd = subprocess.check_output(["zstd", "-q", "-T1", "-18", "-c", guest / "linux/Image"])
    rows = {}
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        (work / "extra").write_bytes(full[len(prefix):])
        for folder in folders:
            build = link(work, folder)
            for codec, frame in (("lz4", (guest / "linux/Image.lz4").read_bytes()), ("zstd", zstd)):
                files = ((b"MENU    CFG", cfg), (b"KERNEL     ", frame), (b"INITRD  GZ ", raw), (b"BOARD   DTB", dtb))
                for layout in ("linear", "128KiB", "reverse", "shuffle"):
                    (work / "disk").write_bytes(volume(files, layout))
                    for mode, label in enumerate(("fast", "safe", "faults", "safe-stop")):
                        if mode == 2 and layout != "128KiB":
                            continue
                        if mode == 3 and layout != "linear":
                            continue
                        if mode == 2:
                            bad = ((b"SHORT   BAD", frame[:-1]), (b"LONG    BAD", frame + b"\0"),
                                   (b"WIDE    BAD", bytes(1024)))
                            (work / "disk").write_bytes(volume(files + bad, layout))
                        header = struct.pack("<7Q", len(frame), len(image), len(cfg), len(raw),
                                             len(dtb), mode, len(full) - len(raw))
                        (work / "ref").write_bytes(header + reference)
                        marker = ("faults", len(frame)) if mode == 2 else ("handoff", len(image))
                        for ram in (sizes[:1] if mode >= 2 else sizes):
                            stats = run(work, ram, 0x4ff00000 + len(prefix), marker)
                            if mode < 2:
                                counts = rows.setdefault((codec, layout, ram, len(frame)), {})
                                counts.setdefault(build, [None, None])[mode] = stats
                            if mode == 3 and stats != rows[codec, layout, ram, len(frame)][build][1]:
                                raise ValueError("unarmed safe start changed the read path")
                            summary = " ".join(f"{k}={v}" for k, v in stats.items())
                            print(f"PASS {build} {codec} {layout} {label} {ram}MiB {summary}", flush=True)
    compare(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("guest", type=Path, help="tools/system source-test check-boot guest")
    parser.add_argument("builds", type=Path, nargs="+", help="jump/build.sh result directories")
    parser.add_argument("--ram", type=int, choices=(512, 1024, 2048), help="only boot this size")
    args = parser.parse_args()
    check(args.guest, args.builds, [args.ram] if args.ram else [512, 1024, 2048])
