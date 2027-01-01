#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the KMS pacing model over a recording. See README.md for the limits of each clock."""
import argparse
import gzip
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

from recording import COLUMNS, costs, covered_costs

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "gaming-trial"))
import frame_clock

METRICS = "p50_ms p99_ms max_ms late held early dropped gaps dry_ns sleeps stopped peak_ns first_picture first_sound".split()
ARMS = "two three late shrink both".split()
PAIRS = [("two", "late"), ("three", "shrink"), ("three", "both")]
DUP, BREAK, FAST, DISPLAY, FENCE, QUIET, RESTORE, AFTER = (1 << n for n in range(8))


def frames(path, kind, gpu_us, wake_us, commit_us, group_redraws=False, require_trace=False):
    """Yield CPU, tail of GPU work, timer error, commit time (ns) and event flags."""
    if kind == "costs":
        rows = covered_costs(path) if require_trace else costs(path)
        for planned, wake, handed, gpu, *_ in rows:
            yield handed - wake, max(0, gpu - handed), wake - planned, commit_us * 1000, 0
        return
    if kind == "clock":
        stats = frame_clock.report(path)
        if stats["outside_total"]:
            raise ValueError("video callbacks on another thread")
        data = path.read_bytes()[frame_clock.HEADER.size:][:stats["total"] * frame_clock.FRAME.size]
        for _, _, cpu, _, made, copied in frame_clock.FRAME.iter_unpack(data):
            flags = 0 if made else DUP
            if made + copied > 1:
                if not group_redraws:
                    raise ValueError("more than one callback per run")
                # No separate callback timestamps. Stress only. Charge
                # every drawing to this run and restart observation.
                flags |= BREAK
            yield cpu, gpu_us * 1000 * made, wake_us * 1000, commit_us * 1000, flags
        return
    if kind == "swaps":
        # gl-replay/swaps.c counts process CPU, potentially on several cores.
        raw = path.read_bytes()
        count, = struct.unpack_from("<Q", raw)
        if len(raw) != 8 + 24 * 40000 or not 2 <= count < 40000:
            raise ValueError("incomplete or full swaps.log")
        records = struct.iter_unpack("<QQII", raw[8:8 + 24 * count])
        last, before, *_ = next(records)
        for now, busy, *_ in records:
            if now <= last or busy < before:
                raise ValueError("unordered swaps")
            yield busy - before, gpu_us * 1000, wake_us * 1000, commit_us * 1000, 0
            last, before = now, busy
        return
    # Intervals already include unknown waits. Use them as a stress load
    # only. Never count both a series of stamps and its rounded intervals.
    with (gzip.open if path.suffix == ".gz" else open)(path, "rt") as f:
        a = json.load(f)
    if not isinstance(a, list) or not all(type(x) in (int, float) and x >= 0 and math.isfinite(x) for x in a):
        raise ValueError("expected a list of nonnegative numbers")
    if kind == "stamps":
        if not all(type(x) is int for x in a):
            raise ValueError("integer timestamps required")
        a = [y - x for x, y in zip(a, a[1:])]
    else:
        a = [round(x * 1e6) for x in a]
    for dt in a:
        if dt < 0:
            raise ValueError("unordered timestamps")
        yield dt, gpu_us * 1000, wake_us * 1000, commit_us * 1000, 0


def budget_us(rows):
    """Peak time to finish, measured from the intended start of each run.

    The CPU can start a new run while the GPU finishes the last one.
    Each can also leave work outstanding into the next run. A series
    of 18 ms CPU times needs more room than just its slowest member.
    Both panel modes give the game 813 * 533 pixels at 26 MHz per run.
    """
    frame = 813 * 533 * 1000000 // 26000
    core = draw = peak = 0
    step = frame
    for cpu, gpu, late, commit, flags in rows:
        core = max(late, core - step) + cpu
        draw = max(core, draw - step) + gpu
        peak = max(peak, draw + max(0, commit - 1500000))
        # No guaranteed time between runs during fast forward.
        step = 0 if flags & FAST else frame
    if not peak:
        raise ValueError("missing work in control")
    return min(100000, (peak + 999) // 1000)


def qualify(peaks):
    """Reserve at least half a refresh for work, plus the driver's lead.

    The peak of a single run is a poor prediction. Allow another observed
    spread, a quarter of peak work or 1.5 ms, whichever is larger. This
    estimate still needs a held-out run. No spare if the bound is too big.
    """
    if len(peaks) < 2 or min(peaks) <= 0:
        raise ValueError("need at least two nonempty controls")
    peak = max(peaks)
    return min(100000, max(8334, peak + max(peak - min(peaks), (peak + 3) // 4, 1500)))


def build(directory):
    exe = Path(directory) / "replay"
    subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror",
                    "-O2", HERE / "replay.c", "-o", exe], check=True)
    return exe


def wake_limit(exe, commit_us):
    """At double refresh the submission timer can wake late even on an idle GPU."""
    span, lead = map(int, subprocess.check_output([exe, "--gate"]).split())
    return span - max(lead, commit_us * 1000)


def encode(rows):
    if not 1 <= len(rows) <= 65536:
        raise ValueError("empty or overlong recording")
    return "".join("%d %d %d %d %d\n" % row for row in rows)


def run(exe, count, body, hz, latency, phase, budget, *, cold=False):
    data = f"{count} {hz} {latency} {phase} {budget * 1000}\n" + body
    command = [exe, "--cold"] if cold else [exe]
    result = subprocess.run(command, input=data, text=True, capture_output=True, check=True, timeout=60)
    lines = result.stdout.splitlines()
    if len(lines) != len(ARMS):
        raise ValueError("incomplete replay")
    arms = {}
    for key, line in zip(ARMS, lines):
        fields = line.split()
        if len(fields) != len(METRICS):
            raise ValueError("incomplete replay row")
        arms[key] = {k: (float(v) if k.endswith("_ms") else int(v)) for k, v in zip(METRICS, fields)}
    failed = [f"{new}.{metric}" for old, new in PAIRS for metric in
              ("late", "held", "early", "dropped", "gaps", "dry_ns", "stopped", "first_picture", "first_sound")
              if arms[new][metric] > arms[old][metric]]
    return dict(hz=hz, ring_ms=latency, phase=phase, cold=cold, budget_us=budget, frames=count, arms=arms, failed=failed)


def verdict(results):
    """One veto rejects this policy for the workload. Report all three.

    Include the full startup and slow scenes. A fallback with no improvement
    is safe but gives no reason to go on to a trial.
    """
    if not results:
        raise ValueError("no comparisons")
    out = {}
    for old, new in PAIRS:
        problems = sorted({k.split(".")[1] for r in results for k in r["failed"] if k.startswith(new + ".")})
        active = sum(r["arms"][new]["sleeps"] > 0 for r in results)
        # Require the gain on each held-out run at the ordinary panel rate
        # and ring size. The smaller rings and doubled mode are stress tests.
        gains = [r["arms"][old]["p50_ms"] - r["arms"][new]["p50_ms"] for r in results
                 if r["hz"] == 60 and r["ring_ms"] == 64 and not r.get("events")]
        if not gains:
            raise ValueError("missing ordinary panel comparison")
        first = {}
        for key in ("first_picture", "first_sound"):
            failures = [r for r in results if r["arms"][new][key]]
            if failures:
                r = min(failures, key=lambda x: x["arms"][new][key])
                first[key] = dict(run=r["arms"][new][key], test=r.get("test"),
                                  hz=r["hz"], ring_ms=r["ring_ms"], phase=r["phase"])
                if r.get("cold"):
                    first[key]["cold"] = True
                if "cpu_scale" in r:
                    first[key]["cpu_scale"] = r["cpu_scale"]
                if "audio" in r:
                    first[key].update(audio=r["audio"], events=r["events"])
        out[new] = dict(failures=problems, comparisons=len(results), active=active, **first,
                        minimum_gain_ms=round(min(gains), 3),
                        decision="reject" if problems else "no gain" if min(gains) < 3 else "trial")
    return out


def matrix(exe, rows, budget):
    body = encode(rows)
    for hz in (60, 120):
        for ms in (40, 48, 64):
            for phase in range(4):
                yield run(exe, len(rows), body, hz, ms, phase, budget)
                if ms == 64:
                    yield run(exe, len(rows), body, hz, ms, phase, budget, cold=True)


def disturbed(rows):
    """Slow down toward the recorded costs. Keep the control budget fixed."""
    n = len(rows)
    if n < 96:
        raise ValueError("too few runs to separate the events")
    for i, (cpu, gpu, wake, commit, flags) in enumerate(rows):
        if i < n // 2:
            cpu = cpu * (n + 4 * i) // (3 * n)
        if i == n // 4:
            flags |= BREAK | RESTORE
            cpu += 7000000
        if n // 2 <= i < n // 2 + 12:
            flags |= FAST
        if i == 2 * n // 3:
            flags |= QUIET
        if i == 5 * n // 6:
            flags |= DISPLAY
        yield cpu, gpu, wake, commit, flags


def exercise(exe, rows, budget):
    """Test both sound orders in normal play and during transitions."""
    for events in (False, True):
        trace = list(disturbed(rows)) if events else rows
        for order in ("before", "after"):
            if order == "after":
                trace = [(cpu, gpu, wake, commit, flags | AFTER) for cpu, gpu, wake, commit, flags in trace]
            for result in matrix(exe, trace, budget):
                yield dict(result, audio=order, events=events)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("costs", "clock", "swaps", "stamps", "intervals"))
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("--gpu-us", type=int, help="assumed GPU work when no fence time was recorded")
    parser.add_argument("--wake-us", type=int, default=100)
    parser.add_argument("--commit-us", type=int, default=300)
    parser.add_argument("--ring-ms", type=int, choices=(40, 48, 64), default=64)
    parser.add_argument("--group-redraws", action="store_true", help="clock stress only, group multiple draws in one run")
    parser.add_argument("--screen", action="store_true", help="summarize all sizes and phases, with separate controls")
    parser.add_argument("--exercise", action="store_true", help="also screen both sound orders and transitions")
    parser.add_argument("--cpu-scale", type=int, action="append",
                        help="multiply clock CPU time, repeat with --screen to test one allowance at several speeds")
    parser.add_argument("--cold", action="store_true", help="use the initial ring fill on opening the stream")
    parser.add_argument("--all-phases", action="store_true", help="try four offsets into a graph cycle")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--control", type=Path, action="append", help="one independent control, supply at least twice")
    group.add_argument("--budget-us", type=int, help="an independent upper bound, 0 to observe")
    group.add_argument("--envelope", action="store_true", help="retrospective peak, for stress testing only")
    a = parser.parse_args()
    scales = sorted(set(a.cpu_scale or [1]))
    if len(scales) > 1 and not a.screen:
        parser.error("multiple CPU speeds need --screen")
    if scales[0] < 1 or scales[-1] > 100 or (scales != [1] and a.kind != "clock"):
        parser.error("CPU scaling requires clock data and a factor in 1..100")
    if a.cold and a.screen:
        parser.error("--screen already checks both starting fills")
    if a.exercise and not a.screen:
        parser.error("--exercise needs --screen")
    if a.screen and (not a.control or a.kind not in ("clock", "costs")):
        parser.error("screening needs independent clock or costs controls")
    if a.group_redraws and a.kind != "clock":
        parser.error("only frame-clock logs can group redraws")
    if (a.gpu_us is None) != (a.kind == "costs"):
        parser.error("specify --gpu-us except for costs, which have their own fence times")
    if any(x < 0 or x > 100000 for x in (a.gpu_us or 0, a.wake_us, a.commit_us, a.budget_us or 0)) or not a.commit_us:
        parser.error("invalid time allowance")

    def load(path, scale):
        data = frames(path, a.kind, a.gpu_us, a.wake_us, a.commit_us, a.group_redraws,
                      require_trace=a.screen)
        try:
            return [(cpu * scale, gpu, wake, commit, flags) for cpu, gpu, wake, commit, flags in data]
        except (OSError, ValueError) as error:
            parser.error(str(error))

    failed = False
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        exe = build(tmp)
        if a.control:
            if len(a.control) < 2 or len({(c.stat().st_dev, c.stat().st_ino) for c in a.control}) != len(a.control):
                parser.error("supply at least two independent controls")
            controls = [load(c, scales[-1]) for c in a.control]
            grouped = any(row[4] & BREAK for rows in controls for row in rows)
            fixed = qualify([budget_us(rows) for rows in controls])
            if a.screen:
                limit = wake_limit(exe, a.commit_us)
                worst = max(row[2] for rows in controls for row in rows)
        else:
            fixed = a.budget_us
        for test, path in enumerate(a.files, 1):
            if a.control and any(path.samefile(c) for c in a.control):
                parser.error("test and controls must be independent")
            rows = load(path, scales[0])
            if a.control and any(len(control) + 1 < len(rows) for control in controls):
                parser.error("controls must cover the entire test, including later scenes")
            if a.screen:
                worst = max(worst, max(row[2] for row in rows))
                grouped |= any(row[4] & BREAK for row in rows)
                compare = exercise if a.exercise else matrix
                for scale in scales:
                    data = rows if scale == scales[0] else load(path, scale)
                    results.extend(dict(r, test=test, cpu_scale=scale) for r in compare(exe, data, fixed))
                continue
            body = encode(rows)
            budget = budget_us(rows) if a.envelope else fixed
            for hz in (60, 120):
                for phase in (range(4) if a.all_phases else (2,)):
                    result = run(exe, len(rows), body, hz, a.ring_ms, phase, budget, cold=a.cold)
                    print(json.dumps(dict(result, source=path.name, kind=a.kind, retrospective=a.envelope,
                                          cpu_scale=scales[0], gpu_us=a.gpu_us, wake_us=None if a.kind == "costs" else a.wake_us,
                                          grouped_redraws=sum(bool(row[4] & BREAK) for row in rows),
                                          commit_us=a.commit_us)))
                    failed |= bool(result["failed"])
    if a.screen:
        policies = verdict(results)
        for policy in policies.values():
            # Keep the raw replay results. A quiet held-out run cannot
            # erase a wake in either control that would miss the gate.
            if worst > limit:
                policy["failures"].append("gate")
                policy["decision"] = "reject"
            ok = a.exercise and not grouped and policy["decision"] == "trial"
            policy["trial_us"] = fixed if ok else 0
        print(json.dumps(dict(kind=a.kind, cpu_scale=scales[-1], tested_scales=scales, budget_us=fixed,
                              controls=len(a.control), tests=len(a.files), grouped=grouped,
                              worst_wake_ns=worst, wake_limit_ns=limit,
                              gpu_us=a.gpu_us, commit_us=a.commit_us, exercise=a.exercise, policies=policies)))
        failed = any(p["decision"] == "reject" for p in policies.values())
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
