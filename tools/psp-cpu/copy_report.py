#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Locate direct emulation-thread calls to libc copying functions, in a separate run."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
import re
import subprocess
from report import INTERVALS, validated
from run import CHOICES, CONFIG, FRAMES, LOADS, invoke, read_times, require, sha


def locations(binary, prefix):
    def listing(tool, *args):
        return subprocess.check_output([prefix + tool, *args, binary], text=True)

    start = re.findall(r"^([0-9a-f]+) T _start$", listing("nm"), re.M)
    require(len(start) == 1, "need an unstripped executable with _start")
    plt = listing("objdump", "-d", "-j.plt")
    targets = re.findall(r"^([0-9a-f]+) <(memcpy|memmove)@plt>:", plt, re.M)
    addresses = {name: addr for addr, name in targets}
    require(len(addresses) == len(targets) == 2, "expected both copy PLT entries")
    return f"memcpy={addresses['memcpy']},memmove={addresses['memmove']},entry={start[0]}"


def read_sites(path):
    with path.open() as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames == "picture site function calls bytes largest".split(), "bad columns")
        rows = list(reader)
    seen = set()
    for row in rows:
        for field in ("picture", "calls", "bytes", "largest"):
            row[field] = int(row[field])
        key = row["picture"], row["site"]
        require(key not in seen and key[0] in FRAMES and re.fullmatch("[0-9a-f]+", key[1])
                and int(key[1], 16) % 4 == 0 and row["function"] in ("memcpy", "memmove"),
                f"bad copy site {key}")
        require(row["calls"] > 0 and 0 <= row["largest"] <= row["bytes"] <= row["calls"] * row["largest"],
                f"inconsistent size {key}")
        seen.add(key)
    require({i for i, _ in seen} == set(FRAMES), "missing picture data")
    return rows


def summarize(rows, symbols, pictures):
    result = defaultdict(lambda: [0, 0, 0])
    for row in rows:
        if row["picture"] in pictures:
            pair = row["function"], symbols[row["site"]]
            aggregate = result[pair]
            aggregate[0] += row["calls"]
            aggregate[1] += row["bytes"]
            aggregate[2] = max(aggregate[2], row["largest"])
    return sorted(result.items(), key=lambda item: (-item[1][1], item[0]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("binary", "plugin", "control", "loads", "out"):
        parser.add_argument("--" + arg, type=lambda p: Path(p).resolve(), required=True)
    parser.add_argument("--qemu", default="qemu-aarch64")
    parser.add_argument("--prefix", default="aarch64-linux-gnu-", help="binutils prefix")
    parser.add_argument("--only", choices=CHOICES, nargs="+", default=LOADS)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    args.plugin = f"{args.plugin},{locations(args.binary, args.prefix)}"
    binary_sha = sha(args.binary)
    for name in args.only:
        data, _ = validated(args.control, name)
        elf = args.loads / (name + ".elf")
        require(binary_sha == data["binary"] and sha(elf) == data["inputs"]["elf"]
                and sha(CONFIG) == data["inputs"]["config"], "different build, load or settings")
        args.graphics = data["inputs"]["graphics"]
        path = args.out / (name + ".csv")
        read_times(invoke(args, name, "copies", [elf], plugin=path, symbols=True, BIRD_MEASURE="1"))
        rows = read_sites(path)
        sites = sorted({row["site"] for row in rows})
        lines = subprocess.check_output([args.prefix + "addr2line", "-fC", "-e", args.binary, *sites],
                                        text=True).splitlines()
        require(len(lines) == len(sites) * 2, "incomplete symbolization")
        symbols = dict(zip(sites, lines[::2]))
        for pictures in INTERVALS:
            ranking = summarize(rows, symbols, pictures)
            print(f"{name} pictures {pictures[0]}–{pictures[-1]}   "
                  f"{sum(r[1] for _, r in ranking):,} bytes on emulation thread")
            for (kind, caller), (calls, size, largest) in ranking:
                print(f"{size:12,} bytes {calls:8,} calls max {largest:10,}  {kind}  {caller}")


if __name__ == "__main__":
    main()
