#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare guarded ARM64 vertex loops using two --vertices builds."""
import argparse
import csv
from hashlib import sha256
from itertools import product
from pathlib import Path
from struct import Struct
import subprocess
from run import require


HEADER = Struct("<IIII")
GROUPS = ("no UV", "environment", "paired weights", "prescaled")
CALLS = (2880, 4320, 360, 3960)


def validate(data):
    offset = 0
    alpha_seen = set()
    # All three encodings of weights and positions, four choices for UV
    # and normal including absence, and all four color formats or none.
    for mode, uv, n, w, color, normal, pos in product(
            (0, 2), range(4), range(8), range(1, 4), (0, 4, 5, 6, 7), range(4), range(1, 4)):
        fmt = mode << 24 | n << 14 | w << 9 | pos << 7 | normal << 5 | color << 2 | uv
        stride = 12 + 8 * bool(uv) + 4 * bool(color) + 12 * bool(normal)
        for count in (1, 33):
            end = offset + HEADER.size + stride * count + 16
            require(end <= len(data), f"short record at {offset}")
            meta = HEADER.unpack_from(data, offset)
            require(meta[:3] == (fmt, count, stride) and meta[3] in (0, 1), f"bad record at {offset}")
            alpha_seen.add(meta[3])
            offset = end
            require(data[offset - 12:offset] == b"\xcd" * 12, f"excess store before {offset}")
    require(offset == len(data) and alpha_seen == {0, 1}, "bad coverage")


def read_counts(path):
    counts = {}
    with path.open() as f:
        for row in csv.DictReader(f):
            if row["part"] != "vertex":
                continue
            key = int(row["picture"])
            n, m = int(row["insns"]), int(row["mem_ops"])
            require(key not in counts and key in range(1, 17) and row["emu"] == "1", "unexpected group")
            require(int(row["calls"]) == CALLS[(key - 1) % 4] and n > m > 0, "wrong sample size")
            counts[key] = (n, m)
    require(len(counts) == 16 and all(counts[k] == counts[k + 8] for k in range(1, 9)),
            "counts differ at the two page edges")
    return [counts[i] for i in range(1, 9)]


def same(a, b):
    if a != b:
        i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        raise ValueError(f"mismatch at {i}")


def compare(a, b):
    same(a, b)
    # Metadata (alpha), first vertex, last fourth lane and unused padding.
    for i in (12, HEADER.size, len(b) - 16, len(b) - 1):
        bad = bytearray(b)
        bad[i] ^= 1
        try:
            same(a, bad)
        except ValueError as error:
            require(str(error) == f"mismatch at {i}", str(error))
        else:
            raise ValueError(f"missed fault at {i}")


def report(a, b, step):
    print("Group / vertices per call / off and on instructions / off and on memory operations")
    for i, name in enumerate(GROUPS):
        for j, count in ((i, 1), (i + 4, 33)):
            print(name, count, a[j][0], b[j][0], a[j][1], b[j][1])
            if step:
                require(a[j][1] == b[j][1], "memory operation count changed")
        # Subtract singleton cost to remove alignment NOPs and per-call setup.
        extra = (a[i + 4][0] - b[i + 4][0]) - (a[i][0] - b[i][0])
        if step:
            require(extra == (2 * 32 * CALLS[i] if i == 3 else 0), f"unexpected loop delta for {name}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--qemu", default="qemu-aarch64")
    p.add_argument("--binaries", nargs=2, required=True, type=lambda s: Path(s).resolve())
    p.add_argument("--out", required=True, type=lambda s: Path(s).resolve())
    p.add_argument("--plugin", required=True, type=lambda s: Path(s).resolve())
    p.add_argument("--check-step", action="store_true", help="check for two fewer instructions per eligible vertex")
    args = p.parse_args()
    args.out.mkdir(parents=True)
    outputs, counts = [], []
    for binary, label in zip(args.binaries, ("off", "on")):
        out = args.out / (label + ".bin")
        trace = args.out / (label + ".csv")
        test = subprocess.run([args.qemu, "-cpu", "cortex-a53", "-plugin", f"{args.plugin},out={trace}",
                               binary, "--bird-strides", out], cwd=binary.parent, check=True,
                              stdout=subprocess.PIPE, text=True)
        require("11520 generated formats, 46080 calls" in test.stdout.splitlines(), "incomplete sweep")
        data = out.read_bytes()
        validate(data)
        outputs.append(data)
        counts.append(read_counts(trace))
        print(label, "executable", sha256(binary.read_bytes()).hexdigest())
    compare(*outputs)
    print(len(outputs[0]), "bytes matched, four one-bit changes detected")
    report(*counts, args.check_step)


if __name__ == "__main__":
    main()
