#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Count the instructions and 64-byte regions visited in JIT blocks or fixed helpers."""
import argparse
from collections import Counter
import csv
from pathlib import Path

from report import INTERVALS, collect, totals
from run import CHOICES, CONFIG, LOADS, invoke, read_times, require, sha


def counts(path, arguments=False, fixed=False):
    with path.open() as f:
        reader = csv.reader(f)
        original = "region offset count first later b tbz br mov".split()
        if fixed:
            original[0] = "fixed"
        header = next(reader, [])
        require(header == original + "context wide relative call".split() or
                (header == original and not arguments and not fixed), "wrong block columns")
        blocks = [tuple(map(int, row)) for row in reader]
    for part in range(2):
        addresses = set()
        regions = Counter()
        instructions = [0] * 4
        for row in blocks:
            require(len(row) == len(header), "incomplete block")
            region, offset, length, first, later, *forms = row
            require(0 <= region < 8 and offset >= 0 and offset % 4 == 0 and 0 < length <= 4096
                    and min(first, later, *forms) >= 0 and first + later > 0
                    and sum(forms) <= length, "invalid translated block")
            hits = (first, later)[part]
            if not hits:
                continue
            for i, n in enumerate(forms[4:] if arguments else forms[:4]):
                instructions[i] += n * hits
            for pc in range(offset, offset + length * 4, 4):
                addresses.add((region, pc))
                regions[region, pc // 64] += hits
        total = sum(regions.values())
        require(total > 0, "missing translated code")
        covered = 0
        for n, (_, hits) in enumerate(regions.most_common(), 1):
            covered += hits
            if 10 * covered >= 9 * total:
                break
        yield (total, 4 * len(addresses), len(regions), n, *instructions)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("binary", "loads", "plugin", "out", "control"):
        p.add_argument("--" + arg, type=lambda s: Path(s).resolve(), required=True)
    p.add_argument("--qemu", default="qemu-aarch64")
    p.add_argument("--arguments", action="store_true", help="show context moves, wide immediates, ADR/P and calls")
    p.add_argument("--fixed", action="store_true", help="measure the dispatcher and fixed helpers, including dot products")
    p.add_argument("--only", nargs="+", choices=CHOICES, default=LOADS)
    args = p.parse_args()
    require(len(set(args.only)) == len(args.only), "duplicate load")
    controls = collect([args.control], args.only)
    args.out.mkdir(parents=True)
    binary = sha(args.binary)
    areas = ("fixed", "dot", "multi") if args.fixed else ("block",)
    if args.fixed:
        args.plugin = f"{args.plugin},area=fixed"
    rows = []
    for name, builds in controls.items():
        data, reference = builds[args.control.name]
        inputs = data["inputs"]
        elf = args.loads / (name + ".elf")
        require(data["binary"] == binary and sha(CONFIG) == inputs["config"] and sha(elf) == inputs["elf"],
                "unmatched binary, configuration or ELF")
        args.graphics = inputs["graphics"]
        path = args.out / (name + ".csv")
        read_times(invoke(args, name, "blocks", [elf], plugin=path, BIRD_MEASURE="1"))
        expected = totals([r for r in reference if r["part"] in areas], "insns")
        for window, label, result in zip(INTERVALS, ("1", "2–16"), counts(path, args.arguments, args.fixed)):
            # The same executable can emit different sequences for different
            # host addresses. Retain and flag the difference on every run.
            delta = result[0] - sum(expected[i-1] for i in window)
            rows.append(f"| {name} | {label} | " + " | ".join(f"{v:,}" for v in result) + f" | {delta:+,} |")
    columns = "MOV from X27 | Wide | ADR/P | BL/R" if args.arguments else "B | TBZ W25, #31 | BR | MOV W"
    work = "Fixed instructions" if args.fixed else "Instructions"
    print(f"| Load | Pictures | {work} | Bytes touched | Regions | 90% | {columns} | Repeat difference |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    print(*rows, sep="\n")


if __name__ == "__main__":
    main()
