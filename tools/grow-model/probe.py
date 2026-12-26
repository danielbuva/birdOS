#!/usr/bin/env python3
"""Interrupt the real host grower on a small synthetic regular file. Never takes a device path."""
# SPDX-License-Identifier: GPL-2.0-or-later
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"kernel/rocknix/provision"))
from growable import checksum, SECTOR  # noqa: E402

START, HEAP, CLUSTER = 32, 32, 8
BASE, REGION = START * SECTOR, 12 * SECTOR


def sample(hurt):
    # Just the fields grow() consumes. Eight clusters must grow to sixteen.
    old = HEAP + 8 * CLUSTER
    data = bytearray((START + HEAP + 16 * CLUSTER) * SECTOR)
    data[510:512] = b"\x55\xaa"
    data[450], data[466] = 12, 7
    struct.pack_into("<II", data, 470, START, old)
    boot = bytearray(REGION)
    boot[3:11] = b"EXFAT   "
    boot[108:111] = bytes([9, 3, 1])
    struct.pack_into("<QQ5I", boot, 64, START, old, 24, 1, HEAP, 8, 2)
    boot[-SECTOR:] = struct.pack("<I", checksum(boot)) * 128
    data[BASE:BASE + REGION * 2] = boot * 2
    if hurt:
        data[BASE + REGION - 1] ^= 1
    struct.pack_into("<II", data, BASE + 24 * SECTOR + 8, 0xffffffff, 0xffffffff)
    root = BASE + HEAP * SECTOR
    data[root] = 0x81
    struct.pack_into("<IQ", data, root + 20, 3, 1)
    data[root + CLUSTER * SECTOR] = 3
    return data


def valid(data, at):
    block = data[at:at + REGION]
    return block[-SECTOR:] == struct.pack("<I", checksum(block)) * 128


def check(tool, file, hurt, cut):
    file.write_bytes(sample(hurt))
    env = os.environ.copy()
    env.pop("BIRD_GROW_STOP", None)
    if cut:
        # grow_map writes the bitmap and directory. Stop halfway through the next write.
        stopped = subprocess.run([tool, file, "-"], env=dict(env, BIRD_GROW_STOP="2"))
        assert stopped.returncode == 99, stopped
    data = file.read_bytes()
    pair = (valid(data, BASE), valid(data, BASE + REGION))
    result = subprocess.run([tool, file, "-"], env=env)
    print(f"damaged primary {hurt}, cut {cut}, valid before retry {pair}, retry exit {result.returncode}")
    return result.returncode == 0


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        tool = Path(tmp)/"grow"
        subprocess.run(["cc", "-DBIRD_GROW_HOST", ROOT/"launcher/bird-grow.c", "-o", tool], check=True)
        if not all([check(tool, Path(tmp)/"fixture", *case)
                    for case in [(True, False), (False, True), (True, True)]]):
            sys.exit("growth left no usable header after the interruption")
