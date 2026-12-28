#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Change one source of raster work at a time on a perspective grid."""
import argparse
import os
from pathlib import Path
from statistics import mean
import subprocess

import count


def sweep():
    # width, height, layers, horizontal pitch
    yield "lines", ((w, 64 // w, 1, w) for w in (32, 16, 8, 4, 2))
    yield "polygons", ((8, h, 1, 8) for h in (64, 32, 16, 8, 4, 2))
    yield "dots", ((w, 8, 1, 32) for w in (4, 8, 16, 24, 32))
    yield "hidden", ((8, 8, n, 8) for n in (1, 2, 3))


def census(args, binary, shape):
    env = {k: v for k, v in os.environ.items() if not k.startswith("DS_")}
    env.update(DS_HOST_CORES="1", DS_GX_THREAD="0", DS_PROFILE="2")
    cmd = [args.qemu, "-R", "256G", binary, str(args.last), *map(str, shape)]
    run = subprocess.run(cmd, env=env, capture_output=True)
    if run.returncode:
        raise SystemExit(f"census failed for {binary} {shape} with {run.returncode}\n"
                         f"{run.stdout[-256:]!r}\n{run.stderr[-256:]!r}")
    rows = run.stdout.splitlines(keepends=True)
    w, h, layers, pitch = shape
    lines = 192 // pitch * 128 * layers
    work = dict(polygons=lines // h, lines=lines, dots=lines * w, hidden=lines - lines // layers)
    expected = " ".join(f"{name} {n * args.last}" for name, n in work.items())
    if len(rows) != args.last + 1 or rows[-1] != (expected + "\n").encode():
        raise SystemExit(f"{cmd} expected {expected}, got {rows[-1:]!r}")
    return work, rows[:-1]


def measure(args, shape):
    work, reference = census(args, args.before, shape)
    if (work, reference) != census(args, args.after, shape):
        raise SystemExit(f"census or picture mismatch for {shape}")
    pair = []
    for binary in (args.before, args.after):
        costs = []
        for i in range(args.first, args.last + 1):
            result, witness = count.measure(args, binary, [str(i), *map(str, shape)])
            if witness != b"".join(reference[:i]):
                raise SystemExit(f"{binary} picture mismatch for {shape} at {i}")
            costs.append(result["cycles"])
        pair.append(mean(costs))
    return work, reference, pair


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plugin", required=True, type=Path)
    parser.add_argument("--qemu", default="qemu-aarch64")
    parser.add_argument("--first", type=int, default=2)
    parser.add_argument("--last", type=int, default=4)
    parser.add_argument("--bins", choices=["fwd", "each"])
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.set_defaults(top=0, families=0)
    args = parser.parse_args()
    if not 1 <= args.first <= args.last <= 3600:
        parser.error("expected 1 <= first <= last <= 3600")
    measured = {}
    print("vary         W   H   N   pitch   polygons   lines    dots  hidden      before       after    change")
    for axis, shapes in sweep():
        samples = []
        for shape in shapes:
            if shape not in measured:
                measured[shape] = measure(args, shape)
            work, pictures, pair = measured[shape]
            if axis == "hidden" and pictures != measured[8, 8, 1, 8][1]:
                raise SystemExit(f"hidden layer changed a visible picture for {shape}")
            a, b = pair
            w, h, n, pitch = shape
            print(f"{axis:10} {w:3} {h:3} {n:3} {pitch:7}   {work['polygons']:8} {work['lines']:7} "
                  f"{work['dots']:7} {work['hidden']:7} {a:11,.0f} {b:11,.0f} {b / a - 1:+9.2%}", flush=True)
            samples.append((work[axis], a, b))
        x, a, b = samples[0]
        y, c, d = samples[-1]
        unit = {"polygons": "polygon", "lines": "line", "dots": "dot", "hidden": "hidden line"}[axis]
        print(f"  End-to-end slope in cycles per {unit} "
              f"{(c - a) / (y - x):.2f} -> {(d - b) / (y - x):.2f}")


if __name__ == "__main__":
    main()
