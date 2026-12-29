#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure linked entries, branch directions and MIPS register traffic in JIT code."""
import argparse
import csv
from pathlib import Path

from report import INTERVALS, collect, totals
from run import CHOICES, CONFIG, FRAMES, LOADS, invoke, read_times, require, sha


PATHS = ("picture insns b checked near middle far br16 t25 t25_jump t25_next "
         "c16 c16_jump c16_next c16_fixed c16_stub").split()
WORDS = [f"{direction}{i}" for direction in ("load", "store") for i in range(32)]


def read(path):
    with path.open() as f:
        reader = csv.DictReader(f)
        require(reader.fieldnames == PATHS + WORDS, "wrong flow columns")
        rows = []
        for row in reader:
            require(None not in row and None not in row.values(), "wrong flow field count")
            r = {k: int(v) for k, v in row.items()}
            require(min(r.values()) >= 0 and r["insns"] > 0, "invalid flow count")
            require(r["near"] + r["middle"] + r["far"] == r["checked"] <= min(r["b"], r["t25"]),
                    "invalid link reach counts")
            for key in ("t25", "c16"):
                require(r[key + "_jump"] + r[key + "_next"] <= r[key], "inconsistent branch outcomes")
            require(r["c16_fixed"] + r["c16_stub"] <= r["c16_jump"] and r["c16_stub"] <= r["b"],
                    "invalid CBZ destinations")
            branches = r["b"] + r["t25"] + r["c16"] + r["br16"]
            require(sum(r[k] for k in WORDS) <= 2 * (r["insns"] - branches), "impossible register traffic")
            rows.append(r)
    require([r["picture"] for r in rows] == list(FRAMES), "missing or duplicate picture")
    return rows


def summary(rows, interval):
    return {k: sum(r[k] for r in rows if r["picture"] in interval) for k in PATHS[1:] + WORDS}


def compare_timeout(before, after):
    """Check two complete traces that differ only by the indirect timeout layout."""
    require(len(before) == len(after) and before, "different or empty frame windows")
    expired = []
    for a, b in zip(before, after):
        require(all(a[k] == b[k] for k in a if k not in ("t25_jump", "t25_next")),
                "different blocks, register traffic or lookup counts")
        for row in (a, b):
            for key in ("t25", "c16"):
                require(row[key + "_jump"] + row[key + "_next"] == row[key],
                        "incomplete branch outcomes")
        # In the unmodified emitter each W25 test guards a linked entry
        # or an indirect exit. Only unexpired exits reach the W16 lookup.
        slow = a["t25"] - a["checked"] - a["c16"]
        require(0 <= slow <= a["t25_next"] and a["c16"] <= a["t25_jump"],
                "inconsistent indirect exits")
        require(a["t25_jump"] - b["t25_jump"] == a["c16"] - slow,
                "unexpected change in taken W25 tests")
        expired.append(slow)
    return expired


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("binary", "loads", "plugin", "control", "out"):
        parser.add_argument("--" + arg, type=lambda s: Path(s).resolve(), required=True)
    parser.add_argument("--qemu", default="qemu-aarch64")
    parser.add_argument("--timeout-reference", type=Path, metavar="FOLDER",
                        help="check --timeout alone against matching unmodified flow traces")
    parser.add_argument("--only", nargs="+", choices=CHOICES, default=LOADS)
    args = parser.parse_args()
    require(len(set(args.only)) == len(args.only), "duplicate load")
    controls = collect([args.control], args.only)
    args.out.mkdir(parents=True)
    binary = sha(args.binary)
    lines = []
    exits = []
    for name, builds in controls.items():
        data, reference = builds[args.control.name]
        elf = args.loads / (name + ".elf")
        args.graphics = data["inputs"]["graphics"]
        require(data["binary"] == binary and data["inputs"] ==
                dict(config=sha(CONFIG), graphics=args.graphics, elf=sha(elf)), "different binary, load or settings")
        path = args.out / (name + ".csv")
        read_times(invoke(args, name, "flow", [elf], plugin=path, BIRD_MEASURE="1"))
        rows = read(path)
        if args.timeout_reference:
            expired = compare_timeout(read(args.timeout_reference / path.name), rows)
            exits.append(f"{name} expired indirect exits on 1 / 2–16: {expired[0]} / {sum(expired[1:])}")
        base = totals(reference, "insns", part="block")
        for interval in INTERVALS:
            t = summary(rows, interval)
            delta = t["insns"] - sum(base[i - 1] for i in interval)
            hot = sorted(range(32), key=lambda i: t[f"load{i}"] + t[f"store{i}"], reverse=True)[:3]
            regs = ", ".join(f'r{i} {t[f"load{i}"]:,}/{t[f"store{i}"]:,}' for i in hot)
            label = "1" if interval[0] == 1 else "2–16"
            lines.append(f'| {name} | {label} | {t["insns"]:,} | {delta:+,} | '
                         f'{t["near"]:,} / {t["middle"]:,} / {t["far"]:,} | '
                         f'{t["t25_jump"]:,} / {t["t25_next"]:,} | '
                         f'{t["c16_jump"]:,} / {t["c16_next"]:,} | '
                         f'{t["c16_fixed"]:,} / {t["c16_stub"]:,} | {t["br16"]:,} | {regs} |')
    print("| Load | Pictures | Blocks | Repeat difference | Linked B by reach | W25 jump / next | "
          "W16 jump / next | CBZ fixed / stub | BR X16 | Top three GPR words read/written |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---|")
    print("\n".join(lines))
    if exits:
        print()
        print("\n".join(exits))


if __name__ == "__main__":
    main()
