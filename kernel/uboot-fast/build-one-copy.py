#!/usr/bin/env python3
"""Remove the second Linux Image copy from the accepted fixed-XOR U-Boot."""

import argparse
import hashlib
from importlib import import_module
from pathlib import Path
import struct
import sys

ROCKNIX = Path(__file__).resolve().parents[1] / "rocknix"
sys.path.insert(0, str(ROCKNIX))
lz4 = import_module("verify-lz4-kernel-candidate")
fixed_xor = import_module("verify-fixed-xor-pair-build")

BASE_LOAD = 0x40080000
LINUX_LOAD = 0x40200000
ALIGNMENT = 2 << 20
LINUX_MAGIC = b"ARM\x64"


def validate_kernel(frame: bytes, temporary: int, compressed_bound: int) -> int:
    if not 0 < len(frame) <= compressed_bound or LINUX_LOAD + compressed_bound > temporary:
        raise ValueError("compressed kernel does not fit the accepted staging window")
    return validate_image(lz4.parse_lz4_frame(frame, output_limit=temporary - LINUX_LOAD).output, temporary)


def validate_image(image: bytes, temporary: int) -> int:
    if len(image) < 64 or image[56:60] != LINUX_MAGIC:
        raise ValueError("kernel has no ARM64 Image header")
    text_offset, image_size, flags = struct.unpack_from("<QQQ", image, 8)
    # U-Boot keeps a kernel that permits arbitrary aligned placement at
    # ALIGN(image - text_offset, 2 MiB) + text_offset.
    if text_offset != 0 or not flags & 8 or LINUX_LOAD % ALIGNMENT:
        raise ValueError("kernel cannot run at the existing aligned entry address")
    if not len(image) <= image_size <= temporary - LINUX_LOAD:
        raise ValueError("uncompressed kernel does not fit before the staging buffer")
    return image_size


def build(base: bytes, frame: bytes) -> tuple[bytes, int]:
    size, digest = fixed_xor.EXPECTED["combined"]
    if len(base) != size or hashlib.sha256(base).hexdigest() != digest:
        raise ValueError("U-Boot differs from the accepted fixed-XOR image")
    env = lz4.parse_environment(base)
    image_size = validate_kernel(frame, env["kernel_comp_addr_r"], env["kernel_comp_size"])
    old = b"\0kernel_addr_r=0x%08x\0" % BASE_LOAD
    new = b"\0kernel_addr_r=0x%08x\0" % LINUX_LOAD
    if base.count(old) != 1:
        raise ValueError("expected one fixed-XOR kernel_addr_r entry")
    return base.replace(old, new), image_size


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path, help="accepted fixed-xor-pair.bin")
    parser.add_argument("kernel", type=Path, help="the selected release's LZ4 KERNEL")
    parser.add_argument("output", type=Path, help="new raw U-Boot image")
    args = parser.parse_args()
    try:
        base = args.base.read_bytes()
        frame = args.kernel.read_bytes()
        image, saved_copy = build(base, frame)
        with args.output.open("xb") as output:
            output.write(image)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
    print(f"base-sha256\t{hashlib.sha256(base).hexdigest()}")
    print(f"kernel-sha256\t{hashlib.sha256(frame).hexdigest()}")
    print(f"image-sha256\t{hashlib.sha256(image).hexdigest()}")
    print(f"removed-copy-bytes\t{saved_copy}")


if __name__ == "__main__":
    main()
