#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check whether the direction of a change holds across fresh scene seeds."""
import argparse
import hashlib
from pathlib import Path
from statistics import mean

import count
from table import checked_builds


def check_versions(versions):
    binaries = {}
    for name, pair in checked_builds(versions).items():
        for build, path in pair:
            build = build.lower()
            print(name, build, "sha256", hashlib.sha256(path.read_bytes()).hexdigest())
            binaries[build, name] = path
    return binaries


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--plugin", type=Path, required=True)
    p.add_argument("--qemu", default="qemu-aarch64")
    p.add_argument("--bins", choices=("fwd", "each"))
    p.add_argument("--samples", type=int, default=12)
    p.add_argument("--shape", choices=("short", "long", "town", "race", "flat"))
    p.add_argument("suite", choices=("raster", "geometry"))
    p.add_argument("control")
    p.add_argument("versions", nargs="+")
    p.set_defaults(top=0, families=0)
    args = p.parse_args()
    if not 2 <= args.samples <= 1000:
        p.error("use 2 to 1000 independent pairs")
    if args.suite == "geometry" and args.bins:
        p.error("bins apply only to raster")
    binaries = check_versions([args.control, *args.versions])
    for shape in [args.shape] if args.shape else ["short", "long"]:
        costs = {k: [] for k in binaries}
        images = set()
        for i in range(args.samples):
            # Unique nonzero seeds, separate from training and the original census.
            seed = 17541311 + 1000003 * i
            cmd = [args.suite, "2", shape]
            ref = None
            for key, binary in binaries.items():
                stats, out = count.measure(args, binary, cmd, seed=seed)
                if len(out.splitlines()) != 2 or (ref is not None and ref != out):
                    raise SystemExit(f"output mismatch for {key}, seed {seed}, {cmd}")
                ref = out
                costs[key].append(stats["cycles"])
            if ref in images:
                raise SystemExit(f"repeated output for seed {seed} in {shape}")
            images.add(ref)
            print(shape, seed, *(v[-1] for v in costs.values()), flush=True)
        for name in args.versions:
            for build in ("plain", "pgo"):
                a = costs[build, args.control]
                b = costs[build, name]
                saved = [1 - y / x for x, y in zip(a, b)]
                wins = sum(amount > 0 for amount in saved)
                print(f"{name} {build} {shape} {mean(a):,.0f} -> {mean(b):,.0f} "
                      f"saved {1 - sum(b)/sum(a):+.2%}, range {min(saved):+.2%} to {max(saved):+.2%}, "
                      f"wins {wins}/{len(saved)}", flush=True)


if __name__ == "__main__":
    main()
