#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Paired whole-picture measurements on executables without source probes."""
import argparse
from copy import copy
import csv
import json
from pathlib import Path
import re
from statistics import mean
import subprocess
from report import INTERVALS, collect, timing
from run import CONFIG, FRAMES, LOADS, invoke, require, sha


def locations(binary, prefix):
    listing = subprocess.check_output([prefix + "nm", binary], text=True)
    require("birdSamples" not in listing, f"rebuild {binary} without --probe")

    def symbol(name):
        result = re.findall(r"^([a-f0-9]+) T " + name + "$", listing, re.M)
        require(len(result) == 1, f"expected one {name} in unstripped {binary}")
        return result[0]

    return f"entry={symbol('_start')},swap={symbol('_Z21sceDisplaySetFramebufP9MIPSStatejiii')}"


def read_window(path, mode):
    with path.open() as f:
        rows = csv.reader(f)
        require(next(rows) == "picture instructions memory cpu_ns wall_ns".split(), "bad columns")
        samples = [[int(v) for v in row] for row in rows]
    require(len(samples) == len(FRAMES), "bad swap count")
    for picture, (i, n, m, cpu, wall) in zip(FRAMES, samples):
        require(picture == i, "out-of-order swaps")
        if mode == "count":
            require(n > m > 0 and cpu == wall == 0, "bad instruction sample")
        else:
            require(mode == "time" and n == m == 0 and min(cpu, wall) > 0, "bad clock sample")
    return [row[1:3] if mode == "count" else row[3:5] for row in samples]


def measure(args):
    require(args.repeat >= 2 and args.repeat % 2 == 0, "use an even number of timing runs")
    require(len(set(args.only)) == len(args.only), "duplicate load")
    # Require matching captures from the corresponding measurement builds.
    # A binary without probes cannot produce RAM, mixer or CPU captures itself.
    checks = collect(args.checks, args.only)
    builds = dict(zip(("off", "on"), args.binaries))
    options = {k: locations(v, args.prefix) for k, v in builds.items()}
    manifest = dict(binaries={k: sha(v) for k, v in builds.items()}, plugin=sha(args.plugin),
                    repeat=args.repeat, loads={})
    args.out.mkdir(parents=True)
    for name, controls in checks.items():
        inputs = next(iter(controls.values()))[0]["inputs"]
        elf = args.loads / (name + ".elf")
        require(sha(elf) == inputs["elf"] and sha(CONFIG) == inputs["config"], "different input")
        manifest["loads"][name] = dict(inputs=inputs, captures=[data["binary"] for data, _ in controls.values()])
        for i in range(-1, args.repeat):
            mode = "count" if i < 0 else "time"
            for label in (reversed(builds) if i > 0 and i % 2 else builds):
                trial = copy(args)
                trial.binary = builds[label]
                trial.graphics = inputs["graphics"]
                trial.plugin = f"{args.plugin},{options[label]},mode={mode}"
                tag = f"{label}-count" if i < 0 else f"{label}-time{i}"
                path = args.out / f"{name}-{tag}.csv"
                invoke(trial, name, tag, [elf], plugin=path, symbols=True)
                read_window(path, mode)
    (args.out / "window.json").write_text(json.dumps(manifest, indent=2) + "\n")


def report(folder):
    manifest = json.loads((folder / "window.json").read_text())
    print("| Load | Build | Pictures | Mean instructions | Peak | Mean memory | CPU ms | Wall ms |")
    print("|---|---|---|---:|---:|---:|---:|---:|")
    for name in manifest["loads"]:
        for pictures, section in zip(INTERVALS, ("1", "2–16")):
            for label in ("off", "on"):
                base = f"{name}-{label}"
                counts = read_window(folder / f"{base}-count.csv", "count")
                runs = [read_window(folder / f"{base}-time{i}.csv", "time") for i in range(manifest["repeat"])]
                peak, index = max((counts[i-1][0], i) for i in pictures)
                n = mean(counts[i-1][0] for i in pictures)
                m = mean(counts[i-1][1] for i in pictures)
                print(f"| {name} | {label} | {section} | {n:,.0f} | {peak:,} (#{index}) | {m:,.0f} | "
                      f"{timing(runs, 0, pictures)} | {timing(runs, 1, pictures)} |")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="action")
    run = sub.add_parser("measure")
    run.add_argument("--qemu", default="qemu-aarch64")
    run.add_argument("--prefix", default="aarch64-linux-gnu-")
    run.add_argument("--repeat", type=int, default=2, help="timings per binary in alternating order")
    run.add_argument("--only", choices=LOADS, nargs="+", default=LOADS)
    for arg in ("loads", "plugin", "out"):
        run.add_argument("--" + arg, type=lambda s: Path(s).resolve(), required=True)
    for arg in ("binaries", "checks"):
        run.add_argument("--" + arg, type=lambda s: Path(s).resolve(), nargs=2, required=True,
                         metavar=("OFF", "ON"))
    sub.add_parser("report").add_argument("out", type=Path)
    args = parser.parse_args()
    if args.action == "measure":
        measure(args)
    report(args.out)


if __name__ == "__main__":
    main()
