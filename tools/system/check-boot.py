#!/usr/bin/env python3
"""Run the independently linked decoder, kernel and early tools with a release test fixture."""
import argparse
import hashlib
from importlib import import_module
from pathlib import Path
import re
import runpy
import struct
import subprocess
import sys
import tempfile

KERNEL = Path(__file__).resolve().parents[2] / "kernel"
sys.path.insert(0, str(KERNEL / "uboot-fast"))
headroom = import_module("headroom")
sys.path.insert(0, str(KERNEL / "rocknix/provision"))
offline = import_module("offline")
oracle = runpy.run_path(str(KERNEL / "rocknix/trim/check-release-boot.py"))
pair = runpy.run_path(str(KERNEL / "bird-boot/pair.py"))


def early_commands(boot):
    """Every BusyBox command an early script names must be in the early BusyBox.
    A missing one fails quietly on the device: chmod once kept the first start
    from filling the card and rescue from loading."""
    names = (boot / "early/busybox").read_bytes()
    stock = KERNEL / "rocknix/stock-root"
    for path in (*sorted(stock.glob("bird-card-*.sh")), stock / "bird-early.sh", stock / "bird-release-loader.sh"):
        for name in sorted(set(re.findall(r"\$\w*BUSYBOX\"?\s+([a-z][a-z0-9_]*)", path.read_text()))):
            if b"\0" + name.encode() + b"\0" not in names:
                raise ValueError(f"{path.name} uses {name}, which the early BusyBox lacks")


def validate(boot):
    early_commands(boot)
    fw = boot / "firmware"
    fit = (fw / "u-boot.itb").read_bytes()
    proper = (fw / "u-boot.bin").read_bytes()
    headroom.verify_fit(fit, proper, (fw / "bl31.bin").read_bytes(), (fw / "u-boot.dtb").read_bytes())
    env = headroom.parse_environment(proper)
    staging, entry = headroom.STAGING, headroom.LINUX_LOAD
    bound = staging - entry
    if (env["kernel_addr_r"], env["kernel_comp_addr_r"], env["kernel_comp_size"]) != (staging, entry, bound):
        raise ValueError("guest and firmware placement differ")
    frame = (boot / "linux/Image.lz4").read_bytes()
    if not 0 < len(frame) <= bound or staging + bound > env["fdt_addr_r"]:
        raise ValueError("invalid frame window")
    image = headroom.lz4.parse_lz4_frame(frame, output_limit=bound).output
    headroom.validate_image(image, staging)
    if image != (boot / "linux/Image").read_bytes():
        raise ValueError("decoded Image mismatch")
    # The LZ4 frame above only starts this guest, whose test firmware has no zstd decoder.
    stored = (boot / "linux/Image.zst").read_bytes()
    if stored[:4] != headroom.ZSTD_MAGIC or not len(stored) < len(frame) <= bound:
        raise ValueError("stored kernel is not the smaller zstd frame")
    if headroom.decode_kernel(stored, bound) != image:
        raise ValueError("decoded zstd Image mismatch")
    # The card's KERNEL is that frame or the same Image in two halves for two cores.
    # pair.py has unpacked those again as it wrote them. Here: whole, and of this size.
    # With kernel_split it is another link of the same objects, and its late part has to be there.
    whole, fast = boot / "linux/names/KERNEL", boot / "linux/names/FAST"
    if fast.exists():
        # The whole one of two: linked again with the archive's second part inside. U-Boot reads it as it reads any zstd frame.
        frame = whole.read_bytes()
        if not (len(stored) < len(frame) <= bound):
            raise ValueError("the whole kernel is smaller than one without its files, or too large")
        headroom.validate_image(headroom.decode_kernel(frame, bound), staging)
    card = (fast if fast.exists() else whole).read_bytes()
    late = boot / "linux/names/late-code"
    late = late.read_bytes() if late.exists() else None
    size = pair["known"](card)
    if card != stored and (not size or size != len(image) and late is None):
        raise ValueError("the card's kernel is neither")
    if not offline.belong(card[:64], hashlib.sha256(card).hexdigest(), late):
        raise ValueError("the card's kernel and its late part don't belong together")
    return image


def release_overlay(boot, fixture, handoff=None):
    with tempfile.TemporaryDirectory() as working:
        # Reuse only the release loader test's synthetic FAT contents.
        # Always boot the new overlay, never the fixture's own initramfs.
        tmp = Path(working)
        (tmp / "card").mkdir()
        packed = [name for name in ("card/bird.sqfs", "card/launcher-base.xrgb") if (fixture / name).is_file()]
        for name in ("deploy-manifest.tsv", *(packed or ["card/bird"]), "card/post-flash.sh", "card/mount-storage.sh"):
            (tmp / name).symlink_to((fixture / name).resolve())
        archive = "card/bird-initramfs.cpio.gz"
        (tmp / archive).symlink_to((boot / "overlay" / archive).resolve())
        return oracle["make_overlay"](tmp, handoff=handoff)


def check(boot, fixture, ram):
    image = validate(boot)
    release, overlay = release_overlay(boot, fixture)
    base = (boot / "early/base.cpio.gz").read_bytes()
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        (tmp / "initrd").write_bytes(base + bytes(-len(base) % 512) + overlay)
        (tmp / "reference").write_bytes(struct.pack("<Q", len(image)) + image)
        cmd = ["qemu-system-aarch64", "-machine", "virt,gic-version=2", "-cpu", "cortex-a53",
               "-m", str(ram), "-smp", "2", "-nodefaults", "-nographic", "-icount", "shift=0",
               "-serial", "stdio", "-nic", "none", "-kernel", str(boot / "firmware/test-inline.bin"),
               "-initrd", str(tmp / "initrd"), "-append",
               "rdinit=/bird-check panic=0 boot=LABEL=BIRD disk=FILE=BIRD-STORAGE quiet bird_release=" + release]
        for path, addr in ((boot / "firmware/u-boot.bin", 0x4a000000),
                           (boot / "linux/Image.lz4", headroom.STAGING), (tmp / "reference", 0x56000000)):
            cmd += ["-device", f"loader,file={str(path).replace(',', ',,')},addr={addr:#x},force-raw=on"]
        result = subprocess.run(cmd, check=True, timeout=60, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
        count = oracle["decoder_instructions"](result.stdout)
        print(f"PASS {release} {ram} MiB, ~{count} virtual decoder instructions, FAT and damage checks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("boot", type=Path)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--ram", type=int, choices=(512, 1024, 2048), default=1024)
    args = parser.parse_args()
    check(args.boot, args.fixture, args.ram)
