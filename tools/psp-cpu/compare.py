#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare complete snapshots from two --probe --bytes builds one load at a time."""
import argparse
from copy import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from run import CHOICES, CONFIG, FIELDS, FRAMES, LOADS, differences, invoke, read_checks, require, sha


def compare_bytes(left, right, samples, fault=None):
    """Check the framing too. For the negative test require the exact injected bit."""
    total = 0
    seen = []
    with left.open("rb") as a, right.open("rb") as b:
        for i in FRAMES:
            for field in FIELDS:
                size = samples[i - 1][field][0]
                header = f"{i} {field} {size}\n".encode("ascii")
                where = f"picture {i}, {field}"
                require(a.read(len(header)) == b.read(len(header)) == header, "bad header at " + where)
                for start in range(0, size, 1 << 20):
                    n = min(size - start, 1 << 20)
                    x, y = a.read(n), b.read(n)
                    require(len(x) == len(y) == n, "short read at " + where)
                    if x != y:
                        seen.append((i, field))
                        pos = size // 2 - start
                        require(fault and field == fault and i == 3 and 0 <= pos < n,
                                f"difference at {where}, offset {start}..{start+n-1}")
                        changed = bytearray(x)
                        changed[pos] ^= 1
                        require(changed == y, "unexpected fault at " + where)
                    total += n
        require(a.read(1) == b.read(1) == b"", "trailing data in capture")
    require(seen == ([(3, fault)] if fault else []), f"unexpected differences {seen}")
    return total


def check(args, name):
    elf = args.loads / (name + ".elf")
    original = json.loads((args.control / (name + ".json")).read_text())
    require(original["inputs"] == dict(elf=sha(elf), graphics=args.graphics, config=sha(CONFIG)),
            "different inputs for " + name)
    expected = read_checks((args.control / (name + "-check.log")).read_text(errors="replace"))
    require(expected == original["check"], "inconsistent control for " + name)

    def capture(binary, path, label, fault=None):
        trial = copy(args)
        trial.binary = binary
        env = dict(BIRD_CHECK="1", BIRD_BYTES=str(path))
        if fault:
            env["BIRD_FAULT"] = fault
        samples = read_checks(invoke(trial, name, label, [elf], **env))
        diff = differences(expected, samples)
        require(diff == ([(3, fault)] if fault else []), f"{name} {label} hashes differ {diff[:10]}")
        require(path.is_file(), "missing --bytes in " + str(binary))

    with TemporaryDirectory(dir=args.out) as directory:
        ref = Path(directory) / "reference"
        trial = Path(directory) / "trial"
        capture(args.binaries[0], ref, "off")
        capture(args.binaries[1], trial, "on")
        total = compare_bytes(ref, trial, expected)
        print(f"{name} matched {total:,} bytes", flush=True)
        if args.faults and name == "integer":
            for field in FIELDS:
                trial.unlink()
                capture(args.binaries[1], trial, field, field)
                compare_bytes(ref, trial, expected, field)
            print(f"Detected {len(FIELDS)} isolated one-bit faults", flush=True)
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qemu", default="qemu-aarch64")
    for arg in ("loads", "out", "control"):
        parser.add_argument("--" + arg, type=lambda s: Path(s).resolve(), required=True)
    parser.add_argument("--binaries", nargs=2, type=lambda s: Path(s).resolve(), required=True)
    parser.add_argument("--graphics", choices=["gles", "software"], default="gles")
    parser.add_argument("--faults", action="store_true")
    parser.add_argument("--only", choices=CHOICES, nargs="+", default=LOADS)
    args = parser.parse_args()
    require(len(set(args.only)) == len(args.only), "duplicate load")
    require(not args.faults or "integer" in args.only, "--faults needs the integer load")
    args.out.mkdir(parents=True)
    result = dict(binaries=[sha(b) for b in args.binaries], graphics=args.graphics,
                  faults=list(FIELDS) if args.faults else [], bytes={})
    for name in args.only:
        result["bytes"][name] = check(args, name)
    (args.out / "matched.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
