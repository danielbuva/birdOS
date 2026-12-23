#!/usr/bin/env python3
"""Offline reports from boot samples and traces taken on a handheld."""
import argparse
from importlib import import_module
import json
import math
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]


def compare_first_stage(bench, before, after):
    """Compare validated clocked groups. Re-read the cells, never saved SPL metrics."""
    def samples(rows):
        return [bench.parse_uboot_ticks(row["uboot_ticks"], row["sysboot_sizes"]) for row in rows]

    old, new = samples(before), samples(after)
    print(f"Counter to proper's first marker, ms. Before n={len(old)}, after n={len(new)}")
    results = {}
    for key in ("uboot_init_f", *bench.SPL_INTERVALS):
        if not all(key in sample for sample in old + new):
            print("  SPL comparison unavailable, need all six marks on every boot in both groups.")
            break
        a, b = ([row[key] for row in group] for group in (old, new))
        delta = median(b) - median(a)
        relation = "earlier" if max(b) < min(a) else "later" if min(b) > max(a) else "overlap"
        results[key] = dict(delta_ms=delta, ranges=relation)
        print(f"  {key:22} {median(a):8.3f} [{min(a):.3f}, {max(a):.3f}] -> "
              f"{median(b):8.3f} [{min(b):.3f}, {max(b):.3f}] {delta:+.3f}  {relation}")
    return results


def profile(path, after=None):
    """Rank observed intervals. They can overlap and are not pure CPU costs."""
    sys.path.insert(0, str(ROOT))
    bench = import_module("bird-bench")
    rows = bench.read_samples(path)
    stats = bench.boot_stats(rows)
    if after:
        candidate = bench.read_samples(after)
        if {r["boot_id"] for r in candidate} & {r["boot_id"] for r in rows}:
            raise ValueError("comparison reuses boot IDs")
        bench.compare_boots(candidate, dict(
            stats, profile="local", conditions="operator-matched conditions"))
    # A counter offset includes firmware and SD. Never label it decoder time.
    signals = {"decode": ("counter_minus_boottime", None, "pre-Linux proxy"),
               "early": ("launcher_start", None, "kernel start to launcher start"),
               "render": ("usable", "launcher_start", "launcher start to usable"),
               "storage": ("storage_ready", "usable", "usable menu to storage ready"),
               "apps": ("application_ready", "storage_ready", "storage ready to application ready")}
    firmware = any(any((r.get("uboot_ticks") or {}).values()) for r in rows)
    if firmware:
        bench.stage_report(rows)
        signals.update(loader=("uboot_init_f", None, "counter to proper's first marker"),
                       decode=("uboot_booti_to_decompressed", None, "booti through decode"),
                       pipeline=("uboot_kernel_load", None, "kernel file interval"))
    if after and any(any((r.get("uboot_ticks") or {}).values()) for r in candidate):
        bench.stage_report(candidate)
        if firmware:
            compare_first_stage(bench, rows, candidate)
    costs = {}
    for name, (key, since, label) in signals.items():
        timings = []
        for row in rows:
            m = row["metrics"]
            if m.get(key) is None or (since and m.get(since) is None):
                break
            duration = m[key] - (m[since] if since else 0)
            if since and since != "launcher_start":
                duration = max(0, duration)    # storage can win the race
            if not math.isfinite(duration) or duration < 0:
                raise ValueError("invalid profile interval")
            timings.append(duration)
        else:
            costs[name] = median(timings)
    order = sorted(costs, key=costs.get, reverse=True)
    for name in order:
        print(f"{name:8} {costs[name]:9.3f} ms  {signals[name][2]}  n={len(rows)}")
    return order


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workload", choices=["profile", "journey", "pacing", "runtime", "core", "reader", "pad", "settings", "power", "standby", "memory"])
    parser.add_argument("--boots", type=Path, help="matched clocked bird-bench JSONL for ranking")
    parser.add_argument("--trace", type=Path, help="one journey design or pacing, core, reader, pad, settings, power, standby, memory or runtime trace")
    parser.add_argument("--launches", type=Path, help="direct KMS launch traces for journey")
    parser.add_argument("--after", type=Path, help="matched comparison JSONL for profile")
    args = parser.parse_args()
    if args.workload in ("core", "reader", "pad", "settings", "power", "standby", "memory"):
        if not args.trace or args.launches or args.after or args.boots:
            parser.error(f"{args.workload} requires only --trace")
        import journey
        report = getattr(journey, args.workload + "_report")
        print(json.dumps(report(args.trace.read_text()), indent=2))
        return
    if args.workload == "runtime":
        if not args.trace or not args.launches or args.after or args.boots:
            parser.error("runtime requires --trace inventory and one --launches record")
        import journey
        print(json.dumps(journey.runtime(json.loads(args.trace.read_text()),
                                         json.loads(args.launches.read_text())), indent=2))
        return
    if args.workload == "pacing":
        if not args.trace or not args.launches or args.after or args.boots:
            parser.error("pacing requires one --trace and its single --launches record")
        import journey
        print(json.dumps(journey.pacing(args.trace.read_text(), json.loads(args.launches.read_text())),
                         indent=2))
        return
    if args.workload == "journey":
        if not args.boots or not args.launches or args.after:
            parser.error("journey requires --boots and --launches, with optional --trace block design")
        import journey
        sys.path.insert(0, str(ROOT))
        bench = import_module("bird-bench")
        boots, launches = bench.read_samples(args.boots), bench.read_samples(args.launches)
        if args.trace:
            print(json.dumps(journey.matched_report(
                bench, boots, launches, json.loads(args.trace.read_text())), indent=2))
        else:
            journey.report(bench, boots, launches)
        return
    if args.trace:
        parser.error("--trace requires journey, pacing, core, reader, pad, settings, power, standby, memory or runtime")
    if args.launches:
        parser.error("--launches requires journey")
    if not args.boots:
        parser.error("profile requires --boots")
    profile(args.boots, args.after)


if __name__ == "__main__":
    main()
