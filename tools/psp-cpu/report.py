#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Produce comparable work and timing tables from the local traces."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from statistics import mean
from run import FRAMES, LOADS, PARTS, differences, read_counts, read_checks, read_times, require


def validated(folder, name):
    result = json.loads((folder / (name + ".json")).read_text())
    check = read_checks((folder / (name + "-check.log")).read_text(errors="replace"))
    require(check == result["check"], "capture does not match " + name)
    require(len(result["times"]) > 0, "no timings for " + name)
    for i, run in enumerate(result["times"]):
        raw = (folder / f"{name}-time{i}.log").read_text(errors="replace")
        require(read_times(raw) == run, "timing does not match " + name)
    return result, read_counts(folder / (name + ".csv"))


def totals(rows, key, emu=True, part=None):
    values = [0] * len(FRAMES)
    for r in rows:
        if (not emu or r["emu"]) and (not part or r["part"] == part):
            values[r["picture"] - 1] += r[key]
    return values


def exclude_renderer(rows, graphics):
    if graphics != "gles":
        return rows
    # Exclude the whole softpipe thread, including its unscoped work.
    render = {r["thread"] for r in rows if r["part"] == "render"}
    require(render and not any(r["emu"] and r["thread"] in render for r in rows),
            "cannot isolate the GLES render thread")
    return [r for r in rows if r["thread"] not in render]


def timing(runs, column, pictures=FRAMES):
    samples = [(row[column], i) for run in runs for i, row in zip(FRAMES, run) if i in pictures]
    worst, picture = max(samples)
    return f"{mean(n for n, _ in samples)/1e6:.2f} / {worst/1e6:.2f} (#{picture})"


def threads(rows, pictures):
    by_thread = defaultdict(list)
    for r in rows:
        if r["picture"] in pictures:
            by_thread[r["thread"]].append(r)
    for thread, group in sorted(by_thread.items()):
        label = "emu" if group[0]["emu"] else "worker"
        for part in PARTS:
            counts = totals(group, "insns", False, part)
            if not sum(counts):
                continue
            ns = totals(group, "cpu_ns", False, part)
            calls = totals(group, "calls", False, part)
            mem = totals(group, "mem_ops", False, part)
            print(f"| {label} {thread} | {part} | {sum(calls):,} | {sum(counts):,} | "
                  f"{max(counts):,} | {sum(mem):,} | {sum(ns)/1e6:.3f} |")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+", help="control, then candidates")
    parser.add_argument("--only", choices=LOADS, nargs="+", default=LOADS)
    parser.add_argument("--threads", action="store_true", help="show every thread for every build")
    args = parser.parse_args()
    for name in args.only:
        print(f"\n## {name}\n")
        builds = {}
        for folder in args.folders:
            data, rows = validated(folder, name)
            require(folder.name not in builds, "duplicate label")
            if not builds:
                ref = data
            require(ref["inputs"] == data["inputs"], "unmatched load or renderer")
            require(len(ref["times"]) == len(data["times"]), "unmatched repetitions")
            diff = differences(ref["check"], data["check"])
            require(not diff, f"{folder} {name}: {diff[:10]}")
            builds[folder.name] = data, exclude_renderer(rows, data["inputs"]["graphics"])
        signature = hashlib.sha256(json.dumps(ref["check"], sort_keys=True).encode()).hexdigest()
        print(f"{len(ref['times'])} timing runs per build. Capture SHA-256 "
              f"over all 16 pictures and associated samples and state is `{signature}`.\n")
        for pictures in ((1,), range(2, 17)):
            print("### Picture 1\n" if len(pictures) == 1 else "### Pictures 2–16\n")
            print("| Build | Emu instructions | Mean | Peak | Emu memory ops | Wall ms | Emu CPU ms |")
            print("|---|---:|---:|---:|---:|---:|---:|")
            selected = {}
            for label, (data, rows) in builds.items():
                selected[label] = [r for r in rows if r["picture"] in pictures]
                counts = [totals(rows, "insns")[i-1] for i in pictures]
                peak = pictures[counts.index(max(counts))]
                timings = " | ".join(timing(data["times"], c, pictures) for c in range(2))
                mem = sum(totals(selected[label], "mem_ops"))
                print(f"| {label} | {sum(counts):,} | {mean(counts):,.1f} | "
                      f"{max(counts):,} (#{peak}) | {mem:,} | {timings} |")
            print("\n| Emulation thread | " + " | ".join(builds) + " |")
            print("|---|" + "---:|" * len(builds))
            for part in PARTS:
                counts = [sum(totals(rows, "insns", part=part)) for rows in selected.values()]
                if any(counts):
                    print(f"| {part} | " + " | ".join(f"{n:,}" for n in counts) + " |")
            for label, rows in selected.items():
                print(f"\n#### {label} by thread\n")
                print("| Thread | Part | Scope entries | Instructions | Peak per picture | Memory ops | Profile CPU ms |")
                print("|---|---|---:|---:|---:|---:|---:|")
                threads(rows, pictures)
                print()
                if not args.threads:
                    break


if __name__ == "__main__":
    main()
