#!/usr/bin/env python3
"""Compact the pinned Tier 1 CPIO before linking the kernel.

Image mode is for offline comparisons only. NUL padding after TRAILER!!!
preserves the original linker-defined offsets in that experiment.
"""

import argparse
import hashlib
from pathlib import Path
import runpy


entries = runpy.run_path(str(Path(__file__).with_name("prune-embedded-initramfs.py")))["entries"]

# The Tier 1 source builder records this span in embedded-initramfs.txt.
OFFSET = 14894360
LENGTH = 5459456
IMAGE_SHA = "446d0dfa608582ad0a0dbdc1e0f5b5740aa185ec1bca85b372fb7d5ad21debaf"
CPIO_SHA = "49d3e90b65f51e8cde93cba3bac1535b805766124e69e8e0f8627ec5d6101925"
LEAN_IMAGE_SHA = "eaf7f3754359a4b194c107506cef5dbd5c74a0a60aab5b07342c783f5facebd7"
LEAN_CPIO_SHA = "7a430f326f7154ae926e1b2118ec6d34894c9e4591f8c67ae7bd49b829274ae8"

FAT_CPIO_SHA = "eadfbcad75d941105a4ca7b774a1526f14f565110f1cb9da302da3c38756feb5"

# The only early fsck target is BIRD (vfat). The ext storage image is
# loop-mounted after SYSTEM, which has the identical e2fsck binary.
EXT_TOOLS = {"usr/sbin/e2fsck", "usr/sbin/fsck.ext2", "usr/sbin/fsck.ext3", "usr/sbin/fsck.ext4"}
DROP = {
    "usr/lib/libm.so", "usr/lib/libm.so.6",
    "usr/lib/libpthread.so", "usr/lib/libpthread.so.0",
    "usr/lib/librt.so", "usr/lib/librt.so.1",
    "usr/share/consolefonts/spleen-16x32.psfu",
    "usr/share/consolefonts/spleen-32x64.psfu",
}


def compact(archive: bytes, *, fat_only=False) -> bytes:
    excluded = DROP | EXT_TOOLS if fat_only else DROP
    kept = []
    removed = []
    for name, raw in entries(archive):
        if name in excluded:
            removed.append(name)
        else:
            kept.append(raw)
    if sorted(removed) != sorted(excluded):
        raise SystemExit("unexpected initramfs inventory")
    result = b"".join(kept)
    # A retained ELF DT_NEEDED string, symlink or script naming any
    # removed file invalidates this experiment.
    for name in excluded:
        if Path(name).name.encode() in result:
            raise SystemExit(f"retained initramfs references {name}")
    return result + bytes(-len(result) % 512)


def transform(data: bytes, *, fat_only=False) -> bytes:
    image = hashlib.sha256(data).hexdigest() == IMAGE_SHA
    if image and fat_only:
        raise SystemExit("FAT-only fsck requires a source build from the pruned CPIO")
    archive = data[OFFSET:OFFSET + LENGTH] if image else data
    if hashlib.sha256(archive).hexdigest() != CPIO_SHA:
        raise SystemExit("expected the pinned Tier 1 Image or pruned initramfs")
    result = compact(archive, fat_only=fat_only)
    if hashlib.sha256(result).hexdigest() != (FAT_CPIO_SHA if fat_only else LEAN_CPIO_SHA):
        raise SystemExit("unexpected lean initramfs")
    if image:
        result = data[:OFFSET] + result.ljust(LENGTH, b"\0") + data[OFFSET + LENGTH:]
        if hashlib.sha256(result).hexdigest() != LEAN_IMAGE_SHA:
            raise SystemExit("unexpected lean Image")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fat-only", action="store_true",
                        help="keep only the FAT checker in early userspace")
    args = parser.parse_args()
    if args.source.is_symlink() or not args.source.is_file():
        parser.error("expected a regular input file")
    data = transform(args.source.read_bytes(), fat_only=args.fat_only)
    with args.output.open("xb") as output:
        output.write(data)
    print(hashlib.sha256(data).hexdigest(), len(data), args.output)
