#!/usr/bin/env python3
"""Run the independently linked decoder, kernel and early tools with a release test fixture."""
import argparse
from importlib import import_module
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import tempfile

KERNEL = Path(__file__).resolve().parents[2] / "kernel"
sys.path.insert(0, str(KERNEL / "uboot-fast"))
headroom = import_module("headroom")
oracle = runpy.run_path(str(KERNEL / "rocknix/trim/check-release-boot.py"))


def validate(boot):
    fw = boot / "firmware"
    fit = (fw / "u-boot.itb").read_bytes()
    proper = (fw / "u-boot.bin").read_bytes()
    headroom.fit.verify_fit(fit, proper, (fw / "bl31.bin").read_bytes(), (fw / "u-boot.dtb").read_bytes())
    env = headroom.one.lz4.parse_environment(proper)
    staging, entry = headroom.STAGING, headroom.one.LINUX_LOAD
    bound = staging - entry
    if (env["kernel_addr_r"], env["kernel_comp_addr_r"], env["kernel_comp_size"]) != (staging, entry, bound):
        raise ValueError("guest and firmware placement differ")
    frame = (boot / "linux/Image.lz4").read_bytes()
    if not 0 < len(frame) <= bound or staging + bound > env["fdt_addr_r"]:
        raise ValueError("invalid frame window")
    image = headroom.one.lz4.parse_lz4_frame(frame, output_limit=bound).output
    headroom.one.validate_image(image, staging)
    if image != (boot / "linux/Image").read_bytes():
        raise ValueError("decoded Image mismatch")
    return image


def release_overlay(boot, fixture, system=None, handoff=None):
    with tempfile.TemporaryDirectory() as working:
        # Reuse only the release loader test's synthetic FAT contents.
        # Always boot the new overlay, never the fixture's own initramfs.
        tmp = Path(working)
        (tmp / "card").mkdir()
        for name in ("deploy-manifest.tsv", "card/bird", "card/post-flash.sh", "card/mount-storage.sh"):
            (tmp / name).symlink_to((fixture / name).resolve())
        archive = "card/bird-initramfs.cpio.gz"
        (tmp / archive).symlink_to((boot / "overlay" / archive).resolve())
        release, overlay = oracle["make_overlay"](tmp, system_root=system, handoff=handoff)
    if system:
        # The reference fixture carries libc and libm. Supply the source
        # SYSTEM's other dependencies only inside the new root, including
        # the interpreter for the pre-switch_root repair path.
        record = oracle["record"]
        for name in ("usr/lib/libresolv.so.2", "usr/lib/ld-linux-aarch64.so.1"):
            overlay.extend(record("sysroot/" + name, (system / name).read_bytes(), 0o100755))
        overlay.extend(record("TRAILER!!!"))
        overlay.extend(bytes(-len(overlay) % 512))
    return release, overlay


def check(boot, fixture, ram, system):
    image = validate(boot)
    release, overlay = release_overlay(boot, fixture, system)
    base = (boot / "early/base.cpio.gz").read_bytes()
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        (tmp / "initrd").write_bytes(base + bytes(-len(base) % 512) + overlay)
        (tmp / "reference").write_bytes(struct.pack("<Q", len(image)) + image)
        cmd = ["qemu-system-aarch64", "-machine", "virt,gic-version=3", "-cpu", "cortex-a53",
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
    parser.add_argument("--system", type=Path)
    args = parser.parse_args()
    check(args.boot, args.fixture, args.ram, args.system)
