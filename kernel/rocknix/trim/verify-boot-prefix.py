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
FIXED_XOR = "48cc625cb10b4d286937dd9dd856e3a5149cbd2ec4313f699aa5cec052ea9008"
# Original fixed-XOR prefix with the verified dd89f16c… SPL + one-copy FIT
# at byte 8192. This pins the partition table, padding and all other bytes.
EMPTY_CACHE = "e207d2fac54ca2f662b696d103e317183465490d2f56847dec0d5bb05cdcf18c"
TIER1_KERNEL = "d47d5a74235153449a94c18aeac5894cb87bcfec5ccb3bdc4e496e025dc480c3"
CACHE_OFFSET = 36928
EMPTY_RECORD = dram.MAGIC + struct.pack("<I", 1) + bytes(28)


def verify(prefix: bytes, kernel: bytes) -> str:
    if len(prefix) != PREFIX_BYTES or hashlib.sha256(kernel).hexdigest() != TIER1_KERNEL:
        raise ValueError("expected a complete prefix and the pinned Tier 1 LZ4 kernel")
    digest = hashlib.sha256(prefix).hexdigest()
    if digest == FIXED_XOR:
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

    normalized = hashlib.sha256(prefix[:start])
    normalized.update(EMPTY_RECORD)
    normalized.update(memoryview(prefix)[end:])
    if normalized.hexdigest() != EMPTY_CACHE:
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
