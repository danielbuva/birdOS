#!/usr/bin/env python3
"""Check a read-only 16 MiB card prefix against the screened Tier 1 pair."""

import argparse
import hashlib
from importlib import import_module
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "uboot-fast"))
dram = import_module("bird-dram-cache")

PREFIX_BYTES = 16 * 1024 * 1024
# The pins below once hashed all 16 MiB of the one known-good card
# (fixed-XOR prefix 48cc625c…, cache-enabled e207d2fa…), so every other card
# failed on its own partition table. They now hash the prefix with MBR bytes
# 0..509 zeroed: the H700 boot ROM loads SPL from byte 8192 and never runs the
# MBR boot code (which varies by partitioning tool), and the partition entries
# vary with card size; check_partitions() validates their shape instead. The
# 0x55AA signature and every other byte stay pinned (see UBOOT_END below).
MBR_MASKED = 510
# Both accepted images are 411,977 bytes at byte 8192. The rest of the 1 MiB
# U-Boot window is never read by the boot ROM or SPL. On the reference card it
# still holds the tail of an older, longer U-Boot; a card that never had one
# has zeros there. Either exact content is accepted and hashed as zeros.
UBOOT_END = 8192 + 411977
UBOOT_WINDOW_END = 8192 + 1024 * 1024
REFERENCE_TAIL = "40a7990238e378495bafae14e1c8f12eb6277bd5279a51cfa07188caefa41e0b"
# Normalized fixed-XOR prefix (original 48cc625c…).
FIXED_XOR_NORMALIZED = "1af7b88a5290e5800819a06352a9ec61800e26540cebbf670583c068fc32ec63"
# Normalized fixed-XOR prefix with the verified dd89f16c… SPL + one-copy FIT
# at byte 8192 and an empty DRAM record (original e207d2fa…).
EMPTY_CACHE_NORMALIZED = "8d60b373261e9df04db71f533c1b520f6a9a655578844643ab91c9cfbc7bfae9"
SECTOR = 512
PREFIX_SECTORS = 16 * 1024 * 1024 // SECTOR
# Fixed RG34XX-SP layout: BIRD is MBR entry 0, FAT32 LBA, 128 MiB right after
# the 16 MiB boot prefix. The data partition may be any later entry and size.
BIRD_ENTRY = (0x0C, PREFIX_SECTORS, 262144)
TIER1_KERNEL = "658d99c83c42772b557366eb6deec34250d0a065d99822151c060f44038d050c"
CACHE_OFFSET = 36928
EMPTY_RECORD = dram.MAGIC + struct.pack("<I", 1) + bytes(28)


def check_partitions(prefix: bytes) -> None:
    if prefix[510:512] != b"\x55\xaa":
        raise ValueError("MBR signature missing")
    used = []
    for index in range(4):
        status, kind, start, count = struct.unpack_from("<B3xB3xII", prefix, 446 + 16 * index)
        if kind == 0 and count == 0:
            continue
        if status not in (0x00, 0x80) or kind == 0 or count == 0:
            raise ValueError(f"invalid MBR partition entry {index}")
        if start < PREFIX_SECTORS:
            raise ValueError(f"MBR partition entry {index} starts inside the boot prefix")
        used.append((index, kind, start, count))
    if not used or used[0][0] != 0 or used[0][1:] != BIRD_ENTRY:
        raise ValueError("BIRD must be MBR entry 0: type 0x0c, LBA 32768, 262144 sectors")
    if len(used) < 2:
        raise ValueError("no data partition after BIRD")
    spans = sorted((start, start + count) for _, _, start, count in used)
    for (_, end), (start, _) in zip(spans, spans[1:]):
        if start < end:
            raise ValueError("MBR partitions overlap")


def normalize(prefix: bytes) -> bytes:
    tail = prefix[UBOOT_END:UBOOT_WINDOW_END]
    blank = bytes(len(tail))
    if tail != blank and hashlib.sha256(tail).hexdigest() != REFERENCE_TAIL:
        raise ValueError("unknown bytes after the U-Boot image")
    return bytes(MBR_MASKED) + prefix[MBR_MASKED:UBOOT_END] + blank + prefix[UBOOT_WINDOW_END:]


def verify(prefix: bytes, kernel: bytes) -> str:
    if len(prefix) != PREFIX_BYTES or hashlib.sha256(kernel).hexdigest() != TIER1_KERNEL:
        raise ValueError("expected a complete prefix and the pinned Tier 1 LZ4 kernel")
    check_partitions(prefix)
    digest = hashlib.sha256(prefix).hexdigest()
    masked = normalize(prefix)
    if hashlib.sha256(masked).hexdigest() == FIXED_XOR_NORMALIZED:
        return digest

    spl = prefix[dram.PRIMARY:dram.PRIMARY + dram.SPL_SLOT]
    if not dram.egon_valid(spl) or dram.find_record(spl) != CACHE_OFFSET:
        raise ValueError("invalid cache-enabled SPL or record position")
    start = dram.PRIMARY + CACHE_OFFSET
    end = start + dram.RECORD.size
    raw = prefix[start:end]
    if raw != EMPTY_RECORD:
        # Match the SPL's geometry checks. The SPL checks the SID against
        # the live chip. Repacking also verifies the eGON balance word.
        record = dram.parse_record(raw)
        cols, rows, ranks, full = record["geometry"]
        if not (record["valid"] and 8 <= cols <= 11 and 13 <= rows <= 18
                and ranks in (1, 2) and full in (0, 1)
                and raw == dram.pack_record(record["sid"], record["geometry"], EMPTY_RECORD)):
            raise ValueError("invalid DRAM cache record")

    normalized = hashlib.sha256(masked[:start])
    normalized.update(EMPTY_RECORD)
    normalized.update(memoryview(masked)[end:])
    if normalized.hexdigest() != EMPTY_CACHE_NORMALIZED:
        raise ValueError("unknown Tier 1 boot prefix outside the DRAM record")
    return digest  # Bind the updater to the original bytes, including the record.


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix", type=Path)
    parser.add_argument("kernel", type=Path)
    args = parser.parse_args()
    try:
        for path in (args.prefix, args.kernel):
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"expected regular file at {path}")
        print(verify(args.prefix.read_bytes(), args.kernel.read_bytes()))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
