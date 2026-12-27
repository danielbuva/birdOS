#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Produce comparable work and timing tables from the local traces."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from statistics import mean
from run import CHOICES, EVENTS, FRAMES, LOADS, PARTS, check_activity, differences, read_counts, read_checks, read_times, require

INTERVALS = ((1,), range(2, 17))
GROUPS = {
    "Blocks + dot": ("block", "dot", "multi"),
    "Dispatch + helpers": ("fixed",),
    "Translate": ("compile",),
    "Vertex": ("vertex", "skin", "transform"),
    "Bounds": ("bounds",),
    "Software transform": ("software", "project", "clip"),
    "Draw + state": ("draw", "state", "flush", "submit"),
    "Texture + palette": ("texture", "palette", "texhash", "cluthash"),
    "Audio + SAS": ("mix", "voice", "sas", "vag"),
    "Depth": ("depth",),
    "HLE dispatch": ("syscall",),
    "CPU callouts": ("interpret", "quad", "ir", "kernel_load", "kernel_store"),
    "Remaining": ("other", "render"),
}


def validated(folder, name):
    result = json.loads((folder / (name + ".json")).read_text())
    check = read_checks((folder / (name + "-check.log")).read_text(errors="replace"))
    require(check == result["check"], "capture does not match " + name)
    require(len(result["times"]) > 0, "no timings for " + name)
    for i, run in enumerate(result["times"]):
        raw = (folder / f"{name}-time{i}.log").read_text(errors="replace")
        require(read_times(raw) == run, "timing does not match " + name)
    rows = read_counts(folder / (name + ".csv"))
    check_activity(rows, name, result["inputs"]["graphics"], result.get("sas_vag", 0),
                   result.get("expect_decoder", False))
    read_times((folder / (name + "-profile.log")).read_text(errors="replace"))
    return result, rows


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
    def peak(values, milliseconds=False):
        i = max(pictures, key=lambda i: values[i - 1])
        n = values[i - 1]
        if not n:
            return "–"
        value = f"{n/1e6:.3f}" if milliseconds else f"{n:,}"
        return f"{value} (#{i})"

    by_thread = defaultdict(list)
    for r in rows:
        if r["picture"] in pictures:
            by_thread[r["thread"]].append(r)
    for thread, group in sorted(by_thread.items()):
        label = "emu" if group[0]["emu"] else "worker"
        for part in (None, *PARTS, *EVENTS):
            counts = totals(group, "insns", False, part)
            calls = sum(totals(group, "calls", False, part)) if part else None
            if not sum(counts) and not calls:
                continue
            ns = totals(group, "cpu_ns", False, part)
            mem = totals(group, "mem_ops", False, part)
            entries = "–" if calls is None else f"{calls:,}"
            ms = sum(ns) / 1e6
            print(f"| {label} {thread} | {part or 'Total'} | {entries} | {sum(counts):,} | "
                  f"{peak(counts)} | {sum(mem):,} | {ms:.3f} | {ms/len(pictures):.3f} | {peak(ns, True)} |")


def collect(folders, loads):
    results = {}
    binaries = {}
    for name in loads:
        builds = {}
        for folder in folders:
            data, rows = validated(folder, name)
            require(folder.name not in builds, "duplicate label")
            identity = data["binary"], data["inputs"]["graphics"], data["inputs"]["config"], len(data["times"])
            require(identity == binaries.setdefault(folder.name, identity), f"mixed runs in {folder}")
            if not builds:
                ref = data
            require(ref["inputs"] == data["inputs"], "unmatched load or renderer")
            require(len(ref["times"]) == len(data["times"]), "unmatched repetitions")
            diff = differences(ref["check"], data["check"])
            require(not diff, f"{folder} {name}: {diff[:10]}")
            builds[folder.name] = data, exclude_renderer(rows, data["inputs"]["graphics"])
        results[name] = builds
    return results


def capture_digest(results):
    """Stable across labels, measurement builds and timings, after collect has compared them."""
    records = {}
    for name, builds in results.items():
        data, _ = next(iter(builds.values()))
        records[name] = {"inputs": data["inputs"], "check": data["check"]}
    payload = json.dumps(records, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def summary(results):
    print("| Load | Build | Pictures | Emu instructions | Peak | Memory ops | Emu CPU ms | Wall ms |")
    print("|---|---|---|---:|---:|---:|---:|---:|")
    grouped = []
    for name, builds in results.items():
        for pictures, interval in zip(INTERVALS, ("1", "2–16")):
            for label, (data, rows) in builds.items():
                title = f"| {name} | {label} | {interval} |"
                selected = [r for r in rows if r["picture"] in pictures and r["emu"]]
                n = len(pictures)
                counts = totals(selected, "insns")
                peak = counts.index(max(counts)) + 1
                mem = sum(totals(selected, "mem_ops"))
                times = " | ".join(timing(data["times"], c, pictures) for c in (1, 0))
                print(f"{title} {sum(counts)/n:,.0f} | {max(counts):,} (#{peak}) | {mem/n:,.0f} | {times} |")
                cells = []
                for parts in GROUPS.values():
                    group = [r for r in selected if r["part"] in parts]
                    insns = sum(r["insns"] for r in group)
                    ms = sum(r["cpu_ns"] for r in group) / 1e6
                    cells.append(f"{insns/n:,.0f} / {ms/n:.3f}" if insns else "–")
                grouped.append(title + " " + " | ".join(cells) + " |")
    print("\nMean instructions / instrumented host thread CPU ms per picture.\n")
    print("| Load | Build | Pictures | " + " | ".join(GROUPS) + " |")
    print("|---|---|---|" + "---:|" * len(GROUPS))
    print(*grouped, sep="\n")


def changes(results):
    labels = list(next(iter(results.values())))
    require(len(labels) >= 2, "expected a control and at least one experiment")
    table = []
    for pictures, heading in zip(INTERVALS, ("Picture 1", "Sum of pictures 2–16")):
        table.extend([f"### {heading}", "",
                      "Emulation-thread instructions. First row is the control, subsequent rows give",
                      "each change from that control. Negative values mean fewer instructions.", "",
                      "| Build | " + " | ".join(results) + " |", "|---|" + "---:|" * len(results)])
        reference = {}
        for label in labels:
            cells = []
            for name, builds in results.items():
                counts = totals(builds[label][1], "insns")
                n = sum(counts[p - 1] for p in pictures)
                if label == labels[0]:
                    reference[name] = n
                    cells.append(f"{n:,}")
                else:
                    cells.append(f"{n - reference[name]:+,}" if n != reference[name] else "0")
            table.append(f"| {label} | " + " | ".join(cells) + " |")
        table.append("")
    return "\n".join(table)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+", help="control, then candidates")
    parser.add_argument("--only", choices=CHOICES, nargs="+", default=LOADS)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--threads", action="store_true", help="show every thread for every build")
    group.add_argument("--summary", action="store_true", help="two emulation-thread tables for all loads")
    group.add_argument("--changes", action="store_true", help="instruction differences from the first build")
    group.add_argument("--digest", action="store_true", help="SHA-256 of the checked inputs and captured results")
    args = parser.parse_args()
    require(len(set(args.only)) == len(args.only), "duplicate load")
    results = collect(args.folders, args.only)
    if args.digest:
        print(capture_digest(results))
        return
    if args.changes:
        print(changes(results))
        return
    if args.summary:
        return summary(results)
    for name, builds in results.items():
        print(f"\n## {name}\n")
        ref = next(iter(builds.values()))[0]
        signature = hashlib.sha256(json.dumps(ref["check"], sort_keys=True).encode()).hexdigest()
        print(f"{len(ref['times'])} timing runs per build. Capture SHA-256 "
              f"over all 16 pictures and associated samples and state is `{signature}`.\n")
        for pictures in INTERVALS:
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
                print("| Thread | Part | Scope entries | Instructions | Peak instructions | Memory ops | "
                      "Profile CPU ms | Mean ms | Slowest ms |")
                print("|---|---|---:|---:|---:|---:|---:|---:|---:|")
                threads(rows, pictures)
                print()
                if not args.threads:
                    break


if __name__ == "__main__":
    main()
