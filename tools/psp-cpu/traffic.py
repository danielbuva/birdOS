#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Group libc copy and fill work by thread, entry point and calling instruction."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
import re
import subprocess

from report import INTERVALS, collect, timing
from run import CHOICES, CONFIG, FRAMES, LOADS, differences, invoke, read_checks, read_times, require, sha

NAMES = {1: "memcpy", 2: "memmove", 3: "memcpy/memmove", 4: "memset"}
COLUMNS = "picture thread role mask entry site calls bytes largest large_calls large_bytes insns".split()
LARGE = 16384


def read(path):
    with path.open() as source:
        reader = csv.DictReader(source)
        require(reader.fieldnames == COLUMNS, "bad traffic columns")
        rows = list(reader)
    keys, threads, targets, entries = set(), {}, {}, {}
    for row in rows:
        require(set(row) == set(COLUMNS) and None not in row.values(), "malformed traffic row")
        for key in ("entry", "site"):
            require(re.fullmatch("[0-9a-f]+", row[key]) and int(row[key], 16) % 4 == 0, "bad offset")
        for key in COLUMNS:
            if key not in ("role", "entry", "site"):
                row[key] = int(row[key])
        f, cpu, role, mask, entry, site, n, size, peak, count, big, insns = row.values()
        key = f, cpu, mask, site
        require(key not in keys and f in FRAMES and 0 <= cpu < 256 and role in ("emu", "render")
                and threads.setdefault(cpu, role) == role, "bad traffic thread or duplicate")
        keys.add(key)
        require(mask in NAMES and int(entry, 16) and targets.setdefault(mask, entry) == entry
                and entries.setdefault(entry, mask) == mask and not (3 in targets and (1 in targets or 2 in targets)),
                "inconsistent libc entry")
        require(n > 0 and insns >= n and 0 <= peak <= size <= n * peak and 0 <= count <= n
                and count * LARGE <= big <= count * peak and 0 <= size - big <= (n - count) * (LARGE - 1)
                and (peak < LARGE if not count else LARGE <= peak <= big), "bad transfer totals")
    require(list(threads.values()).count("emu") == 1, "expected one emulation thread")
    require({r["picture"] for r in rows if r["role"] == "emu"} == set(FRAMES), "missing traffic")
    return rows


def symbols(rows, binary, prefix):
    sites = sorted({r["site"] for r in rows} - {"0"})
    require(sites, "no callers in executable")
    names = subprocess.check_output([prefix + "addr2line", "-fC", "-e", binary, *sites],
                                    text=True).splitlines()
    require(len(names) == len(sites) * 2 and any(s != "??" for s in names[::2]), "missing symbols")
    return {"0": "outside executable", **dict(zip(sites, names[::2]))}


def summarize(rows, names, pictures):
    groups = defaultdict(lambda: [0] * 6)
    for r in rows:
        if r["picture"] not in pictures:
            continue
        key = r["thread"], r["role"], NAMES[r["mask"]], names[r["site"]]
        totals = groups[key]
        for i, key in enumerate(COLUMNS[6:]):
            totals[i] = max(totals[i], r[key]) if key == "largest" else totals[i] + r[key]
    return sorted(groups.items(), key=lambda p: (p[0][:2], -p[1][-1], p[0][2:]))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("binary", "plugin", "control", "loads", "out"):
        p.add_argument("--" + arg, type=lambda s: Path(s).resolve(), required=True)
    p.add_argument("--only", choices=CHOICES, nargs="+", default=LOADS)
    p.add_argument("--qemu", default="qemu-aarch64")
    p.add_argument("--prefix", default="aarch64-linux-gnu-")
    args = p.parse_args()
    require(len(set(args.only)) == len(args.only), "duplicate load")
    controls = collect([args.control], args.only)
    args.out.mkdir(parents=True)
    record = dict(binary=sha(args.binary), plugin=sha(args.plugin), inputs={}, traces={})
    args.graphics = "gles"
    for name, builds in controls.items():
        data, _ = builds[args.control.name]
        elf = args.loads / (name + ".elf")
        require(data["inputs"] == dict(elf=sha(elf), config=sha(CONFIG), graphics=args.graphics),
                "different load, renderer or settings")
        record["inputs"][name] = data["inputs"]
        checks = read_checks(invoke(args, name, "check", [elf], BIRD_CHECK="1", BIRD_TRAFFIC="1"))
        require(not differences(data["check"], checks), "different captures for " + name)
        path = args.out / (name + ".csv")
        times = read_times(invoke(args, name, "traffic", [elf], plugin=path, BIRD_MEASURE="1", BIRD_TRAFFIC="1"))
        rows = read(path)
        names = symbols(rows, args.binary, args.prefix)
        record["traces"][name] = sha(path)
        for pictures in INTERVALS:
            print(f"{name} pictures {pictures[0]}–{pictures[-1]}   emu CPU ms {timing([times], 1, pictures)}")
            print("thread role function calls bytes largest calls>=16KiB bytes>=16KiB instructions caller")
            for key, values in summarize(rows, names, pictures):
                print(*key[:3], *values, key[3])
    (args.out / "traffic.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    main()
