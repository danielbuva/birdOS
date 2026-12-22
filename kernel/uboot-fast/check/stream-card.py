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
import runpy
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import headroom  # noqa: E402

STREAM = runpy.run_path(str(HERE / "stream.py"))
RAMDISK = 0x4ff00000


def check(loader, build, card, image, kernels, sizes, label):
    blob = loader.read_bytes()
    proper = headroom.parse_fit(blob[headroom.SLOT:])["/images/uboot"]["data"]
    payload = (build / "payload.bin").read_bytes()
    # The guest runs payload.bin. It proves something about this loader only
    # if the loader carries the same U-Boot proper.
    if proper not in payload and payload not in proper:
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
                        stats = STREAM["run"](work, ram, RAMDISK + len(raw) + (-len(raw) % 512),
                                              ("handoff", len(reference_image)))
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
    parser.add_argument("--label", default="exact", help="which reviewed stub layout the build shares")
    args = parser.parse_args()
    check(args.loader, args.build, args.card, args.image, args.kernels,
          [args.ram] if args.ram else [512, 1024, 2048], args.label)
