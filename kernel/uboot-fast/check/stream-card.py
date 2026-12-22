#!/usr/bin/env python3
"""Read a real build's boot files with the installed loader's own code, in a guest.

stream.py boots a source-test guest. This takes the files as they are on BIRD
and one or more stored kernels, LZ4 or zstd, and runs the FAT reader, the
overlapped decoder and booti's checks that are linked into the given loader.
Every run must end with the Image, the archive and the device tree byte for
byte at their final addresses, on the fast and the safe path.

  stream-card.py LOADER BUILD CARD IMAGE KERNEL...

LOADER  the loader file as written to a card
BUILD   its jump/build.sh result folder (payload.bin and u-boot.nm)
CARD    a folder with extlinux/extlinux.conf, bird-initramfs.cpio.gz, dtb.img
IMAGE   the uncompressed kernel every KERNEL must decode to
"""
import argparse
import hashlib
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
import threading

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import headroom  # noqa: E402

STREAM = runpy.run_path(str(HERE / "stream.py"))
RAMDISK = 0x4ff00000


def run(work, ram, extra, image_bytes):
    """stream.py's guest, stopped at the handoff. The stub prints that line only
    after it compared the Image, selector, archive and device tree in place and
    booti accepted the Image. A real build's kernel then starts on a machine
    that is not a handheld, so there is nothing more to wait for."""
    cmd = ["qemu-system-aarch64", "-machine", "virt,gic-version=3", "-cpu", "cortex-a53",
           "-m", str(ram), "-smp", "2", "-nodefaults", "-nographic", "-icount", "shift=0",
           "-serial", "stdio", "-nic", "none", "-kernel", "entry"]
    for name, addr in (("extra", extra), ("payload", 0x4a000000), ("disk", 0x58000000), ("ref", 0x56000000)):
        cmd += ["-device", f"loader,file={name},addr={addr:#x},force-raw=on"]
    fields = {}
    with subprocess.Popen(cmd, cwd=work, text=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE) as guest:
        timer = threading.Timer(120, guest.kill)
        timer.start()
        try:
            for line in guest.stdout:
                found = re.fullmatch(r"(\w+) ([0-9a-f]{16})\n", line)
                if "failure" in line or not found:
                    raise ValueError(line)
                fields[found[1]] = int(found[2], 16)
                if found[1] == "handoff":
                    break
        finally:
            timer.cancel()
            guest.kill()
    if fields.get("handoff") != image_bytes:
        raise ValueError(f"no handoff: {fields}")
    return {k: fields[k] for k in ("reads", "sectors", "during", "after", "mbr")}


def check(loader, build, card, image, kernels, sizes, label):
    blob = loader.read_bytes()
    proper = headroom.parse_fit(blob[headroom.SLOT:])["/images/uboot"]["data"]
    payload = (build / "payload.bin").read_bytes()
    # The guest runs payload.bin. It proves something about this loader only
    # if the loader carries the same U-Boot proper.
    if not payload.startswith(proper):
        raise ValueError("payload.bin is not this loader's U-Boot proper")
    env = headroom.parse_environment(proper)
    if env["ramdisk_addr_r"] != RAMDISK:
        raise ValueError("unexpected archive address")
    reference_image = image.read_bytes()
    cfg = (card / "extlinux/extlinux.conf").read_bytes()
    raw = (card / "bird-initramfs.cpio.gz").read_bytes()
    dtb = (card / "dtb.img").read_bytes()
    for ram in (512, 1024, 2048):
        headroom.check_map(env, ram, dtb=len(dtb), initrd=len(raw), selector=len(cfg))
    key = hashlib.sha256(payload).hexdigest()
    nm = hashlib.sha256((build / "u-boot.nm").read_bytes()).hexdigest()
    STREAM["BUILDS"].setdefault(key, (label, nm))
    print(f"loader {hashlib.sha256(blob).hexdigest()} proper {hashlib.sha256(proper).hexdigest()}")
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        (work / "extra").write_bytes(bytes(512))
        name = STREAM["link"](work, build)
        for kernel in kernels:
            frame = kernel.read_bytes()
            codec = "zstd" if frame[:4] == headroom.ZSTD_MAGIC else "lz4"
            if headroom.validate_kernel(frame, headroom.STAGING, env["kernel_comp_size"]) > headroom.WINDOW:
                raise ValueError("kernel does not fit")
            if headroom.decode_kernel(frame, headroom.WINDOW) != reference_image:
                raise ValueError(f"{kernel} does not decode to {image}")
            files = ((b"MENU    CFG", cfg), (b"KERNEL     ", frame), (b"INITRD  GZ ", raw), (b"BOARD   DTB", dtb))
            reference = reference_image + cfg + raw + dtb
            for layout in ("linear", "128KiB", "reverse", "shuffle"):
                disk, _ = STREAM["volume"](files, layout)
                (work / "disk").write_bytes(disk)
                for mode, path in ((0, "fast"), (1, "safe"), (3, "safe, watchdog off")):
                    fields = (len(frame), len(reference_image), len(cfg), len(raw), len(dtb), mode, 0)
                    (work / "ref").write_bytes(STREAM["HEADER"].pack(*fields, 0) + reference)
                    for ram in sizes:
                        stats = run(work, ram, RAMDISK + len(raw) + (-len(raw) % 512), len(reference_image))
                        summary = " ".join(f"{k}={v}" for k, v in stats.items())
                        print(f"PASS {name} {kernel.name} {codec} {len(frame)} B {layout} {path} "
                              f"{ram} MiB {summary}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("loader", type=Path)
    parser.add_argument("build", type=Path)
    parser.add_argument("card", type=Path)
    parser.add_argument("image", type=Path)
    parser.add_argument("kernels", type=Path, nargs="+")
    parser.add_argument("--ram", type=int, choices=(512, 1024, 2048))
    parser.add_argument("--label", default="installed", help="installed: a loader without stream-size.patch")
    args = parser.parse_args()
    check(args.loader, args.build, args.card, args.image, args.kernels,
          [args.ram] if args.ram else [512, 1024, 2048], args.label)
