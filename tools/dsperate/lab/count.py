#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Price a marked region with tools/a53/cycles.c. Only the calling CPU counts."""
import argparse
import bisect
from collections import Counter
import json
import os
from pathlib import Path
import re
from statistics import mean
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "a53"))
import cycles


def families(prefix, total, count):
    """Combine the specializations and clones of a function in a marked run."""
    by_name = Counter()
    for path, lines in cycles.read(prefix).items():
        names = cycles.functions(path)
        starts = [addr for addr, _ in names]
        for addr, (_, cost, _, _) in lines.items():
            i = bisect.bisect_right(starts, addr) - 1
            name = names[i][1] if i >= 0 else "?"
            name = name.replace("(anonymous namespace)::", "").replace("ds::gpu::", "")
            name = name.replace("Renderer3D::", "").replace("kern::neon::", "")
            name = re.sub(r"^(void|bool|unsigned int|int) ", "", name)
            by_name[re.split(r"[<(]", name, maxsplit=1)[0]] += cost
    for name, cost in by_name.most_common(count):
        print(f"{cost:>11,} {cost / total:>6.1%} {name}")


def measure(args, binary, arguments, *, seed=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("DS_")}
    env.update(DS_HOST_CORES="1", DS_GX_THREAD="0")
    if seed is not None:
        if (binary.name != "drawing" or len(arguments) < 3 or arguments[0] not in ("raster", "geometry")
                or arguments[2] in ("strip", "wide") or not 1 <= seed < 2**32):
            raise SystemExit("use a nonzero 32-bit seed with a generated shape in drawing raster or geometry")
        env["DS_LAB_SEED"] = str(seed)
    if binary.name in ("dispatch", "workers", "mixed_workers"):
        if args.bins:
            raise SystemExit(f"{binary.name} uses the real worker pool and does not take --bins")
        env.update(DS_HOST_CORES="3", DS_R3D_BANDS="3")
    if args.bins:
        env["DS_DEBUG_R3D_BINS"] = args.bins
    with tempfile.TemporaryDirectory() as folder:
        prefix = Path(folder) / "run"
        # The A53 predictor indexes by address. Reserve a fixed guest
        # address space large enough for both 16 GiB fastmem mappings.
        cmd = [args.qemu, "-R", "256G", "-0", binary.name, "-plugin",
               f"{args.plugin.resolve()},out={prefix},window=on",
               binary.resolve(), *arguments]
        output = subprocess.check_output(cmd, env=env)
        result = json.loads(prefix.with_suffix(".json").read_text())
        if result.get("window_markers") != 2 or not result["instructions"] or not output:
            raise SystemExit(f"missing measurement or witness for {binary} {arguments}")
        if args.top:
            cycles.report(prefix, args.top)
        if args.families:
            families(prefix, result["cycles"], args.families)
        return result, output


def compare(args, index, first, last):
    before, after = [], []
    for n in range(first, last + 1):
        case = args.arguments.copy()
        case[index] = str(n)
        a, expected = measure(args, args.against, case, seed=args.seed)
        b, actual = measure(args, args.binary, case, seed=args.seed)
        if expected != actual:
            raise SystemExit(f"output differs for {case}\n{expected!r}\n{actual!r}")
        before.append(a)
        after.append(b)
        print(f"{n:4d} {a['cycles']:12,} -> {b['cycles']:12,}", flush=True)
    print("Mean per marked region")
    for field in ("cycles", "instructions", "l1i_misses", "l1d_misses", "l2_misses"):
        old, new = (mean(r[field] for r in runs) for runs in (before, after))
        delta = f"{new / old - 1:+8.2%}" if old else ""
        print(f"{field:<16} {old:12,.0f} -> {new:12,.0f} {delta}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plugin", required=True, type=Path)
    parser.add_argument("--qemu", default="qemu-aarch64")
    parser.add_argument("--bins", choices=["fwd", "each"])
    parser.add_argument("--seed", type=int, help="set the seed for drawing raster or drawing geometry")
    parser.add_argument("--top", type=int, default=0)
    parser.add_argument("--families", type=int, default=0, help="top functions, combining template variants")
    parser.add_argument("--against", type=Path, help="compare outputs and counts with this reference binary")
    parser.add_argument("--through", type=int, help="last picture or batch count, inclusive")
    parser.add_argument("binary", type=Path)
    parser.add_argument("arguments", nargs="+")
    args = parser.parse_args()
    if args.against:
        index = int(args.arguments[0] in ("raster", "geometry", "layers", "display"))
        try:
            first = int(args.arguments[index])
        except (ValueError, IndexError):
            parser.error("expected a picture or batch count")
        last = first if args.through is None else args.through
        if not 1 <= first <= last:
            parser.error("use positive counts in ascending order")
        compare(args, index, first, last)
    else:
        if args.through is not None:
            parser.error("--through requires --against")
        result, output = measure(args, args.binary, args.arguments, seed=args.seed)
        sys.stdout.flush()
        sys.stdout.buffer.write(output)
        print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
