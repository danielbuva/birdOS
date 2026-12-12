#!/usr/bin/env python3
"""Build an offline Tier 1 kernel frame with an aligned raw initramfs block."""

import argparse
from importlib import import_module
from pathlib import Path
import struct
import subprocess

one = import_module("build-one-copy")
AUTHORITY = one.ROCKNIX / "source-kernel-trim1-lz4.tsv"
# Standard independent 4 MiB blocks, no dictionary or content size, XXH32 trailer.
HEADER = bytes.fromhex("04 22 4d 18 64 70 b9")


def blocks(data):
    frame = subprocess.check_output(["lz4", "-qc", "-9", "-T1", "-B7"], input=data)
    if not frame.startswith(HEADER) or frame[-8:-4] != bytes(4):
        raise ValueError("unexpected LZ4 framing")
    return frame[len(HEADER):-8]


def pack(image, archive, control):
    offset = image.find(archive)
    if not archive.startswith(b"\x28\xb5\x2f\xfd") or offset < 0 or offset != image.rfind(archive):
        raise ValueError("expected one embedded Zstandard frame")
    if not control.startswith(HEADER) or control[-8:-4] != bytes(4):
        raise ValueError("unexpected control frame")
    end = (offset + len(archive)) & ~7
    # Both U-Boot addresses are aligned. The stored bytes must start at
    # aligned offsets in BOTH the frame and the decoded Image, or memcpy
    # falls back to a byte loop. Move only the cut, never pad the Image.
    # Each 256-byte step typically adds a literal length extension byte.
    for start in range((offset + 7) & ~7, min(offset + 4096, end), 256):
        prefix = HEADER + blocks(image[:start])
        if (len(prefix) + 4) % 8 == 0:
            break
    else:
        raise ValueError("no aligned raw block boundary")
    if end - start > 4 << 20:
        raise ValueError("raw block exceeds 4 MiB")
    # The checksum covers uncompressed content, independent of block cuts.
    raw = struct.pack("<I", 0x80000000 | (end - start)) + image[start:end]
    frame = prefix + raw + blocks(image[end:]) + control[-8:]
    if len(frame) >= len(control):
        raise ValueError("aligned frame does not reduce kernel reads")
    if one.lz4.parse_lz4_frame(frame).output != image:
        raise ValueError("repacked frame changed the Linux Image")
    return frame


def build(source, output):
    def fields(data):
        return dict(line.split("\t") for line in data.decode().splitlines())

    def checked(name, digest):
        data = (source / name).read_bytes()
        if one.lz4.sha256_bytes(data) != digest:
            raise ValueError(f"unexpected Tier 1 input: {name}")
        return data

    pins = fields(AUTHORITY.read_bytes())
    image = checked("Image", pins["raw-kernel-sha256"])
    control = checked("KERNEL.lz4", pins["kernel-sha256"])
    parity = fields(checked("parity.tsv", pins["source-parity-sha256"]))
    archive = checked("lean-initramfs.cpio.zst", parity["embedded-initramfs-zstd-sha256"])
    frame = pack(image, archive, control)
    one.validate_image(image, 0x44000000)
    if len(frame) > int(pins["fixed-xor-kernel-comp-size"]):
        raise ValueError("frame exceeds installed bootloader bound")
    output.mkdir()
    (output / "Image").write_bytes(image)
    (output / "KERNEL.lz4").write_bytes(frame)
    print(f"KERNEL.lz4 {len(control)} -> {len(frame)} bytes, SHA-256 {one.lz4.sha256_bytes(frame)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="pinned Tier 1 build directory")
    parser.add_argument("output", type=Path, help="new directory for QEMU tests")
    args = parser.parse_args()
    build(args.source, args.output)
