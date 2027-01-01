#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Follow a button through psp-probe.patch. Without feedback stop at the swap."""
import argparse
from bisect import bisect_left, bisect_right
import collections
import json
import math
from pathlib import Path
import statistics

from swaps import refresh_count


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def values(path, cap):
    lines = path.read_text().splitlines()
    require(2 <= len(lines) <= cap+1 and lines[-1] == f"end {len(lines)-1}", "missing or incomplete recording")
    for line in lines[:-1]:
        kind, *numbers = line.split()
        yield kind, tuple(map(int, numbers))


def timing(ns):
    a = sorted(ns)
    require(a and a[0] >= 0, "missing or reversed interval")
    return dict(median=round(statistics.median(a)/1e6, 3),
                p99=round(a[math.ceil(len(a)*.99)-1]/1e6, 3), maximum=round(a[-1]/1e6, 3))


def panel(path, swaps, headless=False):
    feedback = list(values(path, 32768))
    require(len(feedback) == len(swaps), "need feedback for every SDL swap")
    last = seq = 0
    pending = False
    for (status, (issued, flip, frame, flags)), (swap, returned) in zip(feedback, swaps):
        require(swap <= issued <= returned, "feedback outside matching swap")
        if status in ("Q", "D"):
            require(not (flip or frame or flags), "discard or pending with presentation")
            require(not pending or status == "Q", "feedback gap")
            pending = status == "Q"
            continue
        require(not pending, "feedback gap")
        require(status == "V" and flip >= issued and flip > last, "invalid presentation")
        if headless:
            require(frame == 0 and flags == 0, "expected a headless presentation without a refresh counter")
        else:
            require(frame > seq, "missing or repeated refresh counter")
        last, seq = flip, frame
    return [row[1][1] for row in feedback], [row[1][2] for row in feedback], [row[0] for row in feedback]


def next_point(data, t, end, match=None):
    for index in range(bisect_left(data, (t,)), len(data)):
        stamp, arg = data[index]
        if stamp >= end:
            break
        if match is None or match == arg:
            return stamp, arg, index
    raise ValueError("missing stage or response outside tap")


def trend(blanks):
    """Estimate speed from all timestamps, alongside the exact elapsed time.

    Regress elapsed time on cumulative emulated time. Subtract the first
    timestamp to keep precision. This reduces the effect of a single late
    wake at either end. A long stall in the middle will still count.
    """
    emulated, elapsed = [], []
    total = 0
    for ns, period in blanks:
        emulated.append(total)
        elapsed.append(ns - blanks[0][0])
        total += period
    center = sum(emulated) / len(emulated)
    divisor = sum((x - center) * y for x, y in zip(emulated, elapsed))
    require(divisor > 0, "no progress")
    return 100 * sum((x - center) ** 2 for x in emulated) / divisor


def report(path, feedback=None, skip=60, span=None, *, headless=False):
    require(not headless or feedback, "headless measurements need compositor feedback")
    points = collections.defaultdict(list)
    for kind, (ns, arg) in values(path, 131072):
        require(len(kind) == 1 and kind in "ICKGFLBEWHPSTV" and ns > 0 and arg >= 0, "invalid trace event")
        points[kind].append((ns, arg))
    for series in points.values():
        require(series == sorted(series), "event order")
    require(skip >= 0, "invalid startup count")
    blanks = points["B"][skip:]
    if span is not None:
        require(2 <= span < len(blanks), "not enough intervals for matched duration")
        blanks = blanks[:span+1]
    require(len(blanks) > 2 and all(0 < period < 100000000 for _, period in blanks), "insufficient emulated time")
    require(blanks[-1][0] > blanks[0][0], "no elapsed time")
    nominal = sum(x[1] for x in blanks[:-1])
    elapsed = blanks[-1][0] - blanks[0][0]
    speed = nominal / elapsed
    intervals = [right[0] - left[0] for left, right in zip(blanks, blanks[1:])]
    require(points["P"] and len(points["P"]) == len(points["T"]), "incomplete render queue")
    require(len(points["S"]) == len(points["V"]), "unfinished swap")
    swaps = []
    tasks = {}
    for i, ((queued, slot), (taken, other)) in enumerate(zip(points["P"], points["T"])):
        require(slot == other and queued <= taken, "render task order")
        end = points["T"][i+1][0] if i+1 < len(points["T"]) else math.inf
        n = len(swaps)
        if n < len(points["S"]) and points["S"][n][0] < end:
            s, a = points["S"][n]
            v, b = points["V"][n]
            require(taken <= s <= v <= end and a == b == slot, "swap outside task")
            tasks[i] = n
            swaps.append((s, v))
    require(swaps and len(swaps) == len(points["S"]), "unpaired swap")
    flips, sequences, statuses = panel(feedback, swaps, headless) if feedback else ([], [], [])
    require(len(points["W"]) == len(points["H"]) == len(points["E"]), "incomplete wait")
    overlap, deferred, submitted, during, tested = 0, 0, [], 0, 0
    for (e, wait), (w, early), (h, after) in zip(points["E"], points["W"], points["H"]):
        require(e <= w <= h and after == early and early <= wait <= 1, "misplaced limiter")
        if not wait:
            continue
        p, _, idx = next_point(points["P"], w, h + 1)
        deferred += 1
        overlap += early
        if blanks[0][0] <= e and h <= blanks[-1][0]:
            tested += early
        submitted.append(p - e)
        if idx in tasks:
            during += swaps[tasks[idx]][0] < h
    result = dict(vblanks=len(blanks), speed_percent=round(speed * 100, 5), interval_ms=timing(intervals),
                  trend_percent=round(trend(blanks), 5),
                  nominal_ns=nominal, elapsed_ns=elapsed,
                  presented_tasks=len(tasks), skipped_swaps=len(points["P"]) - len(swaps),
                  frame_slots=sorted({slot for _, slot in points["P"]}),
                  deferred=deferred, early=overlap, early_in_window=tested, swaps_before_wait_end=during,
                  end_to_present_ms=timing(submitted) if submitted else None)
    if feedback:
        result.update(headless=headless, panel_reports=statuses.count("V"), discarded=statuses.count("D"),
                      pending=statuses.count("Q"))
    # Only the generated game has one button read per SetFrameBuf
    # and the same two buffers alternating. Do not infer a response in
    # another game from its first swap after a controller event.
    if not points["I"]:
        return result
    times = collections.defaultdict(list)
    older, ticks, refreshes = [], [], []
    swaps_at = [s for s, _ in swaps]
    shown = [v for v in flips if v]
    seq = [s for s in sequences if s]
    require(len(points["I"]) % 2 == 0, "incomplete taps")
    for i, (start, down) in enumerate(points["I"]):
        require(down == 1 - i % 2, "button order")
        stop = points["I"][i+1][0] if i+1 < len(points["I"]) else points["V"][-1][0]
        c, mask, _ = next_point(points["C"], start, stop)
        require(bool(mask) == bool(down), "wrong mapped button")
        latch, _, _ = next_point(points["K"], c, stop, mask)
        read, _, _ = next_point(points["G"], latch, stop, mask)
        post, address, _ = next_point(points["F"], read, stop)
        require(address in (0x04000000, 0x04088000), "unexpected game buffer")
        draw, used, _ = next_point(points["L"], post, stop)
        require(address == used, "wrong buffer at flip")
        submit, _, _ = next_point(points["E"], draw, stop)
        queue, _, idx = next_point(points["P"], submit, stop)
        require(idx in tasks, "response skipped")
        n = tasks[idx]
        swap = swaps[n][0]
        require(swap < stop, "response outside tap")
        steps = dict(input=start, mapped=c, latch=latch, read=read, post=post,
                     draw=draw, end=submit, queue=queue, swap=swap)
        if feedback:
            require(swap <= flips[n] < stop, "missing visible response")
            steps["panel"] = flips[n]
            first = bisect_right(shown, start)
            older.append(bisect_left(shown, flips[n]) - first)
            if not headless:
                refreshes.append(refresh_count(start, shown, seq, first, sequences[n]))
        else:
            older.append(n - bisect_right(swaps_at, start))
        ticks.append(bisect_right(points["B"], (swap, math.inf)) - bisect_right(points["B"], (start, math.inf)))
        for left, right in zip(steps, list(steps)[1:]):
            times[left + "_to_" + right].append(steps[right] - steps[left])
        times["total"].append(steps.get("panel", swap) - start)
    if feedback and not headless:
        result["estimated_refreshes"] = dict(collections.Counter(refreshes))
    end = "headless" if headless else "presentation" if feedback else "swap"
    result.update(edges=len(older), end=end,
                  older=dict(collections.Counter(older)), emulated_vblanks=dict(collections.Counter(ticks)),
                  milliseconds={k: timing(v) for k, v in times.items()})
    return result


def speed_failures(control, trial):
    """One slower run vetoes the change, including a late final wake."""
    require(not control["early"], "the speed control used early presentation")
    for key in ("vblanks", "nominal_ns", "frame_slots", "headless"):
        require(control.get(key) == trial.get(key), "different " + key)
    failed = []
    if not trial["early_in_window"]:
        failed.append("no early present in the speed window")
    if trial["elapsed_ns"] > control["elapsed_ns"]:
        failed.append("elapsed_ns")
    if trial["trend_percent"] < control["trend_percent"]:
        failed.append("trend_percent")
    # A different pace of swaps outside the matched window can hide
    # dropped frames. Require clean recordings all the way to exit.
    for key in ("skipped_swaps", "discarded"):
        if trial.get(key) or control.get(key):
            failed.append(key)
    return failed


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("runs", type=Path, nargs="+", help="directories with a psp file")
    p.add_argument("--control", type=Path, help="compare speed to an independent stock run with --span")
    surface = p.add_mutually_exclusive_group()
    surface.add_argument("--panel", action="store_true", help="also require presentations and refresh counters")
    surface.add_argument("--headless", action="store_true", help="require timestamp-only headless presentations")
    p.add_argument("--skip", type=int, default=60, help="skip startup vblanks in speed only")
    p.add_argument("--span", type=int, help="compare speed over exactly this many vblank intervals")
    a = p.parse_args()
    if a.skip < 0:
        p.error("invalid startup count")
    if a.control and not a.span:
        p.error("speed comparison needs a matched --span")

    def read(root):
        feedback = root / "presented" if a.panel or a.headless else None
        return report(root / "psp", feedback, a.skip, a.span, headless=a.headless)

    control = read(a.control) if a.control else None
    failed = False
    for root in a.runs:
        result = read(root)
        if control:
            require(not (a.control / "psp").samefile(root / "psp"), "control must be independent")
            result["elapsed_change_ns"] = result["elapsed_ns"] - control["elapsed_ns"]
            result["failed"] = speed_failures(control, result)
            failed |= bool(result["failed"])
        print(json.dumps(dict(run=root.name, **result)))
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
