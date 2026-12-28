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
from audit import locations, verify_record
from report import INTERVALS, collect, timing
from run import CHOICES, CONFIG, FRAMES, LOADS, invoke, require, sha


# Each symbol pair identifies a single direct BL in the pinned executable.
# The final two columns give calls per swap and applicable homebrew inputs.
SITES = {
    "voices": ("_ZN11SasInstance3MixEjjiib", "_ZN11SasInstance8MixVoiceER8SasVoice", 32, ("sas", "vag")),
    "samples": ("_ZN11SasInstance8MixVoiceER8SasVoice", "_ZN8SasVoice11ReadSamplesEPsi", 32, ("sas", "vag")),
    "atrac3": ("_ZN11Atrac3Audio6DecodeEPKhiPiiPsS2_", "_Z19atrac3_decode_frameP13ATRAC3ContextPPfPiPKhi",
               1, ("atrac",)),
}


def direct_site(binary, prefix, name):
    parent, target, calls, _ = SITES[name]
    listing = subprocess.check_output([prefix + "objdump", "-d", "--disassemble=" + parent, binary], text=True)
    branches = re.findall(r"^\s*([0-9a-f]+):\s+[0-9a-f]+\s+bl\s+[0-9a-f]+ <" + target + ">$", listing, re.M)
    require(len(branches) == 1, f"expected exactly one direct call to {target} in {parent}")
    return f",site={branches[0]}:{calls}"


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


def read_manifest(folder):
    manifest = json.loads((folder / "window.json").read_text())
    require(manifest["loads"] and set(manifest["loads"]) <= set(CHOICES), "invalid window loads")
    require(manifest["repeat"] >= 2 and manifest["repeat"] % 2 == 0, "invalid window repetitions")
    # Older runs only recorded the input and executable hashes.
    if "traces" in manifest:
        tags = ["count"] + [f"time{i}" for i in range(manifest["repeat"])]
        names = {f"{name}-{label}-{tag}.csv" for name in manifest["loads"]
                 for label in ("off", "on") for tag in tags}
        require(set(manifest["traces"]) == names, "wrong set of window traces")
        for name in names:
            require(sha(folder / name) == manifest["traces"][name], f"changed window trace {name}")
    return manifest


def measure(args):
    require(args.repeat >= 2 and args.repeat % 2 == 0, "use an even number of timing runs")
    require(len(set(args.only)) == len(args.only), "duplicate load")
    # Require matching captures from the corresponding measurement builds.
    # The optional external captures bind these results to the raw executables.
    checks = collect(args.checks, args.only)
    builds = dict(zip(("off", "on"), args.binaries))
    options = {k: locations(v, args.prefix) for k, v in builds.items()}
    manifest = dict(binaries={k: sha(v) for k, v in builds.items()}, plugin=sha(args.plugin),
                    repeat=args.repeat, loads={}, traces={})
    sites = {k: "" for k in builds}
    if args.call:
        require(set(args.only) <= set(SITES[args.call][3]), "choose matching inputs with --only")
        sites = {k: direct_site(v, args.prefix, args.call) for k, v in builds.items()}
        manifest.update(call=args.call, sites=sites)
    if args.audits:
        manifest["audits"] = {
            k: verify_record(audit, manifest["binaries"][k], control, args.only)
            for k, audit, control in zip(builds, args.audits, args.checks)
        }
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
                trial.plugin = f"{args.plugin},{options[label]},mode={mode}{sites[label]}"
                tag = f"{label}-count" if i < 0 else f"{label}-time{i}"
                path = args.out / f"{name}-{tag}.csv"
                invoke(trial, name, tag, [elf], plugin=path, symbols=True)
                read_window(path, mode)
                manifest["traces"][path.name] = sha(path)
    (args.out / "window.json").write_text(json.dumps(manifest, indent=2) + "\n")


def report(folder):
    manifest = read_manifest(folder)
    if "call" in manifest:
        site = manifest["call"]
        count = SITES[site][2]
        print(f"Measured {count} call{'s' if count != 1 else ''} per picture at `{site}`, including nested calls.\n")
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
    run.add_argument("--only", choices=CHOICES, nargs="+", default=LOADS)
    run.add_argument("--call", choices=SITES, help="measure one direct call with site.so")
    for arg in ("loads", "plugin", "out"):
        run.add_argument("--" + arg, type=lambda s: Path(s).resolve(), required=True)
    for arg in ("binaries", "checks"):
        run.add_argument("--" + arg, type=lambda s: Path(s).resolve(), nargs=2, required=True,
                         metavar=("OFF", "ON"))
    run.add_argument("--audits", type=lambda s: Path(s).resolve(), nargs=2, metavar=("OFF", "ON"),
                     help="also require external audit.py captures of both timing executables")
    sub.add_parser("report").add_argument("out", type=Path)
    args = parser.parse_args()
    if args.action == "measure":
        measure(args)
    report(args.out)


if __name__ == "__main__":
    main()
