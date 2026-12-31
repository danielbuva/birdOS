#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Count the stages of a tap in a probe3.c recording from kgame.py.

A swap queued after SDL reported a button can still contain an older picture.
This measures presentation order. A visible response needs a pixel check.
"""
import argparse
import bisect
import collections
import json
import statistics
from pathlib import Path


def distribution(items):
    return dict(sorted(collections.Counter(items).items()))


def refresh_count(press, times, sequences, i, target):
    """Estimate the phase between presentations, including held refreshes."""
    if not 0 < i < len(times):
        raise ValueError("no presentation on either side of tap")
    phase = (press - times[i-1]) * (sequences[i] - sequences[i-1]) // (times[i] - times[i-1])
    return target - sequences[i-1] - phase


def measure(run, button):
    rows = [s.split() for s in run["trace"]]
    if not rows or rows[-1] != ["end", str(sum(r[0] != "V" for r in rows[:-1]))]:
        raise ValueError("missing trace records")
    if len(rows) >= 2 * 65536 or int(rows[-1][1]) >= 65536:
        raise ValueError("trace full")
    presses = run["presses"]
    a, b = run["window"]
    if not presses or presses != sorted(set(presses)) or not a <= presses[0] < presses[-1] < b:
        raise ValueError("bad press times or window")
    swaps, presented, events = {}, {}, []
    for row in rows[:-1]:
        if len(row) != (4 if row[0] == "V" else 3):
            raise ValueError("bad trace row")
        what, ns, arg = row[:3]
        t, n = int(ns), int(arg)
        if what == "Q":
            if n in swaps or t <= 0:
                raise ValueError("bad swap")
            swaps[n] = t
        elif what == "V":
            if n in presented:
                raise ValueError("duplicate presentation")
            presented[n] = t, int(row[3])
        elif what + arg == button and a <= t < b:
            events.append(t)
        elif what == "N":
            raise ValueError("presentation feedback unavailable")
    if len(events) != len(presses):
        raise ValueError("expected one controller event per tap")
    ids = sorted(swaps)
    q = [swaps[i] for i in ids]
    if q != sorted(set(q)) or not presented.keys() <= swaps.keys():
        raise ValueError("bad swap order")
    shown = [presented[i] for i in ids if i in presented and presented[i][0]]
    v = [t for t, _ in shown]
    sequences = [s for _, s in shown]
    if not v or v != sorted(set(v)) or any(r[1] <= l[1] for l, r in zip(shown, shown[1:])):
        raise ValueError("missing or unordered presentation")
    if any(t and t < swaps[i] for i, (t, _) in presented.items()):
        raise ValueError("presentation precedes swap")
    # The tail can still be in flight when the lab closes the trace.
    if any(i not in presented for i, t in swaps.items() if t < b):
        raise ValueError("missing presentation in measurement window")
    counts, refreshes, poll, draw, display, total = [], [], [], [], [], []
    for press, event, end in zip(presses, events, presses[1:] + [b]):
        if not press <= event < end:
            raise ValueError("ambiguous button")
        pos = bisect.bisect_right(q, event)
        if pos == len(ids) or ids[pos] not in presented:
            raise ValueError("no swap after event")
        swap = q[pos]
        flip, seq = presented[ids[pos]]
        if not swap <= flip < end:
            raise ValueError("first swap discarded or outside tap")
        i = bisect.bisect_right(v, press)
        counts.append(bisect.bisect_left(v, flip) - i)
        refreshes.append(refresh_count(press, v, sequences, i, seq))
        poll.append(event - press)
        draw.append(swap - event)
        display.append(flip - swap)
        total.append(flip - press)
    names = ("tap_to_sdl", "sdl_to_swap", "swap_to_flip", "tap_to_flip")
    return dict(arm=run["arm"], taps=len(presses), older_pictures=distribution(counts),
                estimated_refreshes=distribution(refreshes),
                median_ms={key: round(statistics.median(x) / 1e6, 3)
                           for key, x in zip(names, (poll, draw, display, total))},
                max_ms=round(max(total) / 1e6, 3))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    parser.add_argument("--button", default="C10", help="one probe3 controller code, e.g. C10")
    args = parser.parse_args()
    n = 0
    with args.runs.open() as f:
        for line in f:
            if line.startswith("{"):
                print(json.dumps(measure(json.loads(line), args.button)))
                n += 1
    if not n:
        parser.error("no runs")


if __name__ == "__main__":
    main()
