#!/usr/bin/env python3
"""Read play-trace.c's JSON lines, offline.

    play_trace.py report FILE            each run as a short table
    play_trace.py compare FILE           each trial against the control, round by round

compare groups the runs of one file by --arm and --place. The runs with
neither are the control, or name one with --control. Take them alternating in
the same scene (README.md). It prints numbers and never picks a winner.
"""
import argparse
import json
from pathlib import Path
from statistics import median


def rows(text):
    found = [json.loads(line) for line in text.splitlines() if line.startswith("{")]
    found = [r for r in found if r.get("play_trace") == 1]
    if not found:
        raise ValueError("no play-trace lines")
    for r in found:
        trace = r["trace"]
        if trace["lost"] or trace["out_of_order"] or trace["threads_dropped"]:
            raise ValueError(f"{r['label'] or 'a run'} lost switch records")
        if r.get("stopped_early"):
            raise ValueError(f"{r['label'] or 'a run'} was stopped early")
    return found


def spins(thread):
    """Worth a look, not a verdict: never sleeping, or waking for nothing."""
    if thread["cpu_pct"] > 90 and thread["wakes_per_s"] < 5:
        return "never sleeps"
    if thread["wakes_per_s"] > 1000:
        return "over 1000 wakeups a second"
    return ""


def arm(r):
    """What this run tried. Empty for the control."""
    return " ".join([w for w in [r.get("arm", "")] if w] + r["place"])


def translation(r):
    """From a --tlb run: thousands of first-level TLB misses a second, over all
    threads listed. Most still hit the main TLB, so it bounds the page walks."""
    total = 0
    for t in r["threads"]:
        if t.get("dtlb_miss_per_kinst") is None or not t.get("ipc"):
            continue
        total += t["mcycles"] * 1e3 * t["ipc"] * (t["dtlb_miss_per_kinst"] + (t.get("itlb_miss_per_kinst") or 0))
    return total / 1e3 / r["seconds"] if total else None


def metrics(r):
    """What a trial could change. Lower is better but for shown and voltage.
    Stays are in ms, so a 120 Hz run compares with a 60 Hz one."""
    p, cpu, gpu = r["pictures"] or {}, r["cpu"], r.get("gpu") or {}
    down = cpu.get("powered_down_pct")  # missing in runs from before 2026-12-22
    tables = r.get("page_tables") or {}
    out = {"refresh Hz": p.get("mode_hz"),
           "shown a second": p.get("per_second"),
           "late a minute": p["late"] * 60 / r["seconds"] if p else None,
           "longest stay ms": p["longest_stay"] * 1000 / p["mode_hz"] if p else None,
           "GPU awake %": gpu.get("awake_pct"),
           "GPU MHz": gpu.get("mhz_mean"),
           "waiting %": cpu["waiting_pct"],
           "cores without power %": sum(down) / len(down) if down else None,
           "whole chip woken a second": cpu["all_idle_exits_per_s"],
           "switches a second": cpu["switches_per_s"],
           "TLB misses, thousand a second": translation(r),
           "page tables KiB": tables.get("kb"),
           "energy index (model)": (r["energy_model"] or {}).get("index"),
           "battery mV": r["battery"]["mv_mean"] if r["battery"]["status"] == "Discharging" else None,
           "CPU zone C": r["celsius_mean"]}
    return {k: v for k, v in out.items() if v is not None}


def report(found):
    lines = []
    for r in found:
        cpu, p = r["cpu"], r["pictures"]
        lines.append(f"{r['label'] or 'run'}, {r['seconds']:.0f} s" + (f", {arm(r)}" if arm(r) else ""))
        if p:
            lines.append(f"  pictures  {p['per_second']} a second, {p['late']} late, longest "
                         f"{p['longest_stay']} refreshes at {p['mode_hz']:.2f} Hz ({p['client']})")
        lines.append(f"  CPUs      busy % {cpu['busy_pct']}, leave idle a second {cpu['idle_exits_per_s']}")
        if cpu.get("powered_down_pct"):
            lines.append(f"  power     off % {cpu['powered_down_pct']}, times a second {cpu['power_downs_per_s']}")
        if r["energy_model"]:
            lines.append(f"  energy    {r['energy_model']['index']} (model, 1 = one core flat out)")
        tables = r.get("page_tables")
        if tables:
            lines.append(f"  memory    page tables {tables['kb']} KiB, {tables['busiest_kb']} of them for the busiest "
                         f"thread's process, {tables['address_bits']}-bit addresses")
        if translation(r):
            lines.append(f"  TLB       {translation(r):.0f} thousand first-level misses a second")
        lines.append(f"  tracing   {r['trace']['cpu_pct']}% of a core")
        lines.append(f"  {'thread':16} {'process':16} {'class':10} {'cpus':4} {'CPU %':>6} {'wakes/s':>8} "
                     f"{'every ms':>8} {'p99 us':>7} {'moves/s':>7} {'ipc':>5}")
        for t in r["threads"]:
            ipc = "" if t.get("ipc") is None else f"{t['ipc']:.2f}"
            lines.append(f"  {t['name']:16} {t['process']:16} {t['class']:10} {t['cpus']:4} {t['cpu_pct']:6.2f} "
                         f"{t['wakes_per_s']:8.1f} {t['every_ms']:8.2f} {t['burst_us_p99']:7.0f} "
                         f"{t['moves_per_s']:7.1f} {ipc:>5} {spins(t)}".rstrip())
    return "\n".join(lines)


def compare(found, control="none"):
    arms = {}
    for r in found:
        arms.setdefault(arm(r) or "none", []).append(metrics(r))
    if control not in arms or len(arms) < 2:
        raise ValueError(f"needs runs of a trial and of the control, {control}")
    if len({len(v) for v in arms.values()}) > 1:
        raise ValueError("uneven rounds: " + ", ".join(f"{k} {len(v)}" for k, v in arms.items()))
    if len({r["label"] for r in found}) > 1:
        raise ValueError("compare one game at a time")
    out = {}
    for name, runs in arms.items():
        out[name] = {}
        for key in runs[0]:
            values = [m[key] for m in runs if key in m]
            base = [m[key] for m in arms[control] if key in m]
            if len(values) != len(runs):
                continue
            entry = {"median": round(median(values), 3), "range": [round(min(values), 3), round(max(values), 3)]}
            if name != control and len(base) == len(values):
                over = [a - b for a, b in zip(values, base)]
                entry["over_control"] = [round(min(over), 3), round(median(over), 3), round(max(over), 3)]
            out[name][key] = entry
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=["report", "compare"])
    p.add_argument("file", type=Path)
    p.add_argument("--control", default="none", help="the arm to compare with, instead of the runs without one")
    args = p.parse_args()
    found = rows(args.file.read_text())
    print(report(found) if args.what == "report" else json.dumps(compare(found, args.control), indent=1))


if __name__ == "__main__":
    main()
