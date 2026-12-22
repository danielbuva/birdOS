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
HEADER = struct.Struct("<8Q")  # struct reference in stream.c
# The C stub supplies a synthetic blk_desc, gd, device and driver. Refuse to
# guess their layout for a different build, even one with matching symbols.
BUILDS = {
    "5ebbb35a861324c5c5488c8a0870abf248a0a47e29c9bffa1f6de808289597ea":
        ("exact", "fa65e1a0c53cef7266c6ff46b5dd29cdd4c565068d722e673f2638d46a516b44"),
    "285ee7dd0a815b6697b4e0cec89eedd108f9fad7325543e0d7924bb4811b1292":
        ("exact-timed", "8cbee53ee7be2939fa2fde75cbd07aa9b6d06aa9f32f7f15499b3482ccd0887b"),
    "6ef6172dfad61bd35681671251a065cf3c965994fc7edcca34b222892fdeb38b":
        ("prefix", "c70c958fd1aa140d3c73b69a09ca28d8b930506ff57ad764d3e1d4444001abec"),
    "2f68978f8456446efdb0a16f674d7054ef92b2b89f1753a109e3831aa5ac6c5a":
        ("tail", "b067273b39e6830946da178eaee7f4c65c4a9e47fc8d797714861d3800a5cda0"),
    "f42c40ab0a05e40005cd17ae35d6132b353c8a28bf61f78bfe8abd77ba388108":
        ("tail-timed", "59e751072c15482279ee6f8922c24511ad2224f1a5820be4596140a03ba8020c"),
    "a29650a3834b9620d8f4f893d12b1ea6dc18822d7da54afa385367ca1404773e":
        ("predict", "8c7adef664a9561402f1a7cdc43eca34d07f4c68414926a509fdb30dbf2d2bb7"),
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


def link(work, folder, controller=False):
    payload = (folder / "payload.bin").read_bytes()
    nm = (folder / "u-boot.nm").read_bytes()
    key = hashlib.sha256(payload).hexdigest()
    if key not in BUILDS or hashlib.sha256(nm).hexdigest() != BUILDS[key][1]:
        raise ValueError(f"{folder}: unreviewed payload or symbol map")
    (work / "payload").write_bytes(payload)
    lines = nm.decode().splitlines()
    script = ""
    timed = {"timed-v1": 1, "timed": 2, "tail-timed": 2, "exact-timed": 2}.get(BUILDS[key][0], 0)
    trace = ("sd_total sd_gap_count sd_rows sd_gaps bird_ticks_fdt bird_sd_fdt "
             "fdt_initrd fdt_shrink_to_minimum").split()
    options = []
    if controller:
        if BUILDS[key][0] not in ("exact", "exact-timed", "prefix", "tail", "tail-timed"):
            raise ValueError("controller replay expects the ordinary or tail reader")
        mmc = runpy.run_path(str(HERE.parents[1] / "rocknix/tests/test-uboot-mmc.py"))
        mock = work / ("timed" if timed else "plain")
        if not mock.exists():
            compiled = mmc["prepare"](mock, mmc["ARCHIVE"], "sd-phases" if timed else "mmc-bounds")
            mmc["headers"](compiled)
        trace = "memset fdt_setprop_placeholder bird_ticks_fdt fdt_initrd fdt_shrink_to_minimum".split()
        options = mmc["guest_options"](mock / "drivers/mmc")
    # The loader as installed has no stream-size.patch. stream-card.py names it.
    installed = BUILDS[key][0] == "installed"
    names = [n for n in SYMBOLS if n not in ("bird_stream_expect", "bird_stream_take")] + ["bird_stream_ready"]
    if installed:
        options = options + ["-DINSTALLED=1"]
    for name in (names if installed else SYMBOLS) + (trace if timed else []) + (["bird_stream_note"] if controller else []):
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
                    f"-DTRACE_PHASES={timed}", *options, "-c", str(HERE / "stream.c"), "-o", "entry.o"],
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
    tail = None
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
        if kernel:
            if layout == "late":
                # A contiguous first 769 KiB triggers the predictor. Skip
                # 24,000 clusters. The next six-sector FAT buffer (44–49)
                # is inside both predictions but beyond the first run.
                chain = chain[:769] + [k + 24000 for k in chain[769:]]
                used = {32 + k // 128 for k in chain[:-1]}
                if len(chain) <= 769 or 38 not in used or used.intersection(range(44, 50)):
                    raise ValueError("fixture lacks required and unused FAT sectors")
            tail = root // 512 + 2 * (chain[-1] - 2) + (len(blob) - 1) % 1024 // 512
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
    return data, tail


def run(work, ram, extra, marker, controller=False):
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
    keys = ("progress", "waits", "restarts", "commands", "script_us") if controller else ()
    if marker[0] == "read_error":
        if "handoff" in fields:
            raise ValueError("continued after read failure")
    else:
        keys += ("reads", "sectors", "during", "after", "mbr")
    return {k: fields[k] for k in keys}


def compare(rows):
    """Match the fast and safe reader on the same images, layouts and RAM."""
    for (codec, layout, ram, size), counts in rows.items():
        for control, pair in (("prefix", "tail"), ("predict", "window")):
            if control not in counts or pair not in counts:
                continue
            fast, safe = counts[pair]
            original, old_safe = counts[control]
            saved = original["reads"] - fast["reads"]
            if (safe != old_safe or fast["sectors"] != original["sectors"] or
                    not 0 <= saved <= int(size % 512 != 0) or
                    (layout == "linear" and size > 512 and size % 512 and saved != 1)):
                raise ValueError(f"tail changed more than the last request on {codec} {layout} {ram} MiB")
        for control, timed in (("exact", "exact-timed"), ("tail", "tail-timed"),
                               ("window", "timed-v1"), ("window", "timed")):
            if timed in counts and control in counts and counts[timed] != counts[control]:
                raise ValueError(f"{timed} changed reader counts on {codec} {layout} {ram} MiB")
        if "window" not in counts:
            continue
        fast, safe = counts["window"]
        for control in ("exact", "prefix"):
            if control not in counts:
                continue
            old, old_safe = counts[control]
            if safe != old_safe:
                raise ValueError(f"changed safe path on {codec} {layout} {ram} MiB")
            if layout == "late":
                # Negative control. Prediction may require unrelated sectors.
                if fast["sectors"] <= old["sectors"]:
                    raise ValueError(f"late split did not trigger extra FAT reads on {codec}")
                continue
            if fast["sectors"] != old["sectors"] or fast["reads"] > old["reads"]:
                raise ValueError(f"additional I/O on {codec} {layout} {ram} MiB")
            # Only assert a win for frames filling several cache lines and
            # fitting the bounded FAT window on this fixture.
            if layout == "linear" and 4 << 20 <= size <= 11 << 20 and fast["reads"] == old["reads"]:
                raise ValueError(f"no batching on {codec} {ram} MiB")


def exercise_card(work, sizes, fields, reference, extra, label):
    results = {}
    for case, name in enumerate(("ordinary", "pause", "regions", "mbr", "fat", "retry", "repeat",
                                 "expire", "archive", "dtb", "then-archive", "then-dtb")):
        stop = name in ("repeat", "expire", "then-archive", "then-dtb")
        mark = ("read_error", case) if stop else ("handoff", fields[1])
        (work / "ref").write_bytes(HEADER.pack(*fields, case) + reference)
        for ram in sizes:
            stats = run(work, ram, extra, mark, controller=True)
            results[ram, case] = stats
            summary = " ".join(f"{k}={v}" for k, v in stats.items())
            print(f"PASS {label} {name} {ram}MiB {mark[0]} {summary}".rstrip(), flush=True)
    return results


def check(guest, folders, sizes, late=False, card_replay=False):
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
    if len(reference) + HEADER.size > 32 << 20 or len(cfg) > 1 << 20 or len(dtb) > 2 << 20:
        raise ValueError("guest inputs overlap")
    # The frame the build stores as KERNEL, when the guest has it.
    built = guest / "linux/Image.zst"
    zstd = built.read_bytes() if built.exists() else subprocess.check_output(
        ["zstd", "-q", "-T1", "-19", "--check", "-c", guest / "linux/Image"])
    rows = {}
    replays = {}
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        (work / "extra").write_bytes(full[len(prefix):])
        for folder in folders:
            build = link(work, folder, card_replay)
            for codec, frame in (("lz4", (guest / "linux/Image.lz4").read_bytes()), ("zstd", zstd)):
                files = ((b"MENU    CFG", cfg), (b"KERNEL     ", frame), (b"INITRD  GZ ", raw), (b"BOARD   DTB", dtb))
                for layout in (("late",) if late else ("linear", "128KiB", "reverse", "shuffle")):
                    if card_replay and layout not in ("linear", "late"):
                        continue
                    disk, tail = volume(files, layout)
                    (work / "disk").write_bytes(disk)
                    del disk
                    for mode, label in enumerate(("fast", "safe", "faults", "safe-stop")):
                        fields = (len(frame), len(image), len(cfg), len(raw), len(dtb), mode, len(full) - len(raw))
                        if card_replay:
                            if mode == 2:
                                continue
                            data = exercise_card(work, sizes, fields, reference, 0x4ff00000 + len(prefix),
                                                 f"{build} {codec} {layout} {label}")
                            # RTC counts one and two both select safe mode.
                            # Only count two should leave the timer unarmed.
                            key = (build.removesuffix("-timed"), codec, layout, bool(mode))
                            if replays.setdefault(key, data) != data:
                                raise ValueError(f"controller replay changed on {key} with {build} {label}")
                            continue
                        if late and mode >= 2:
                            continue
                        if mode == 2 and layout != "128KiB":
                            continue
                        if mode == 3 and layout != "linear":
                            continue
                        if mode == 2:
                            bad = ((b"SHORT   BAD", frame[:-1]), (b"LONG    BAD", frame + b"\0"),
                                   (b"WIDE    BAD", bytes(1024)))
                            (work / "disk").write_bytes(volume(files + bad, layout)[0])
                        (work / "ref").write_bytes(HEADER.pack(*fields, 0) + reference)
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
                        if late:
                            predicts = build in ("window", "timed", "timed-v1", "predict")
                            for sector in (44, 38, tail):
                                error = sector != 44 or (predicts and not mode)
                                mark = ("read_error", sector) if error else marker
                                (work / "ref").write_bytes(HEADER.pack(*fields, sector) + reference)
                                result = run(work, sizes[0], 0x4ff00000 + len(prefix), mark)
                                if not error and result != rows[codec, layout, sizes[0], len(frame)][build][mode]:
                                    raise ValueError("unused sector changed read path")
                                print(f"PASS {build} {codec} {layout} {label} {sizes[0]}MiB "
                                      f"sector={sector} {mark[0]}", flush=True)
    compare(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("guest", type=Path, help="tools/system source-test check-boot guest")
    parser.add_argument("builds", type=Path, nargs="+", help="jump/build.sh result directories")
    parser.add_argument("--ram", type=int, choices=(512, 1024, 2048), help="only boot this size")
    parser.add_argument("--late-split", action="store_true", help="only test a late gap and final block errors")
    parser.add_argument("--controller", action="store_true", help="boot through scripted MMC stalls and retries")
    args = parser.parse_args()
    check(args.guest, args.builds, [args.ram] if args.ram else [512, 1024, 2048],
          args.late_split, args.controller)
