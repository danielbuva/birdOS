#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read record.so's output for a steady game that draws one picture per run."""
import argparse
from bisect import bisect_right
from collections import Counter
import json
import math
from pathlib import Path
import statistics

from replay import COLUMNS, costs


def ms(samples):
    s = sorted(samples)
    return dict(median=round(statistics.median(s) / 1e6, 3),
                p99=round(s[math.ceil(.99 * len(s)) - 1] / 1e6, 3),
                maximum=round(s[-1] / 1e6, 3))


def checked(condition, message):
    if not condition:
        raise ValueError(message)


def read_trace(path):
    lines = path.read_text().splitlines()
    checked(2 <= len(lines) <= 65537 and lines[-1] == f"end {len(lines)-1}", "incomplete trace")
    for line in lines[:-1]:
        k, t, a = line.split()
        checked(len(k) == 1 and k in "SQVDBIURCGZ" and int(t) > 0 and int(a) >= 0,
                f"invalid event or display error {k}")
        yield k, int(t), int(a)


def responses(events, edges, flips, code, refreshes):
    """For generated button games, match a core's new color to its actual swap.

    A down or up can miss a run. Do not assume the next swap is the answer.
    With a panel observer, also require its changed framebuffer and sequence.
    """
    runs, pixels, reads, keys = [], [], [], []
    q = 0
    for kind, t, arg in events:
        if kind == "R":
            checked(arg == len(runs), "missing core run")
            runs.append(t)
        elif kind == "C":
            checked(len(reads) + 1 == len(runs) and arg <= 1, "missing or duplicate A read")
            reads.append((t, arg))
        elif kind == "G":
            checked(q == len(pixels) and q + 1 == len(runs), "unpaired game picture")
            pixels.append((t, arg))
        elif kind == "Q":
            q += 1
        elif kind in ("I", "U") and arg == code:
            keys.append((t, int(kind == "I")))
    checked(q == len(flips) == len(reads) == len(pixels) == len(runs), "expected one picture per run")
    checked(keys and len(keys) % 2 == 0 and len(keys) == len(edges), "missing key edges")
    colors = {}
    shown = [v for _, v, _, _ in flips]
    bins = {k: [] for k in ("to_pad", "pad_to_core", "core_to_color", "color_to_queue",
                            "queue_to_flip", "to_flip")}
    older, extra, writes, before_run = [], [], [], 0
    for i, (edge, (pad, down)) in enumerate(zip(edges, keys)):
        checked(len(edge) in (3, 7) and down == edge[0] == 1 - i % 2, "ambiguous button")
        start = edge[1]
        end = edges[i+1][1] if i + 1 < len(edges) else shown[-1] + 1
        checked(0 < start <= pad < end, "pad outside tap")
        if len(edge) == 3:
            checked(start <= edge[2] < end, "bad injection time")
            writes.append(edge[2] - start)
        r = next((n for n, (t, a) in enumerate(reads) if pad <= t < end and a == down), None)
        checked(r and reads[r-1][1] != down, "no new core read")
        read = reads[r][0]
        before_run += pad < runs[r]
        base = pixels[r-1][1]
        z = next((n for n in range(r, len(pixels)) if pixels[n][1] != base), None)
        checked(z is not None, "no change in game output")
        color, pixel = pixels[z]
        queued, flip, seq, fb = flips[z]
        checked(read <= color <= queued <= flip < end, "missing or reordered response")
        checked(colors.setdefault(down, pixel) == pixel and colors.setdefault(1-down, base) == base,
                "expected two stable colors")
        if len(edge) == 7:
            checked((edge[2], edge[3], edge[4]) == (flip, seq, fb) and edge[5] != edge[6],
                    "panel and game disagree")
        first = bisect_right(shown, start)
        older.append(z - first)
        extra.append(z - r)
        for key, x in zip(bins, (pad - start, read - pad, color - read, queued - color, flip - queued, flip - start)):
            bins[key].append(x)
    # Model only. The kernel event is assumed to mark the start of blank.
    # 53 blank lines then 480 visible lines, as in AHEAD_OF_LIGHT.md.
    line_ns = 813 * 1000000000 / (26000000 * refreshes)
    scan = {str(y): ms([x + (53 + y) * line_ns for x in bins["to_flip"]]) for y in (0, 240, 479)}
    return dict(edges=len(edges), pad_before_run=before_run, estimated_scan_ms=scan,
                older_pictures=dict(Counter(older)), extra_game_runs=dict(Counter(extra)),
                write_ms=ms(writes) if writes else None, milliseconds={k: ms(v) for k, v in bins.items()})


def observe(root, refreshes=1, code=305):
    events = list(read_trace(root / "trace"))
    flips, pulls = [], []
    pending = None
    for k, t, a in events:
        if k == "Q":
            checked(pending is None, "two swaps pending")
            pending = t, a
        elif k == "V":
            checked(pending and pending[0] <= t and (not flips or (flips[-1][1] < t and flips[-1][2] < a)),
                    "missing or out of order flip")
            flips.append((pending[0], t, a, pending[1]))
            pending = None
        elif k == "B":
            pulls.append(a)
    checked(len(flips) >= 2 and pending is None and pulls, "missing flips or sound pulls")
    intervals = [b[2] - a[2] for a, b in zip(flips, flips[1:])]
    report = dict(frames=len(flips), refreshes=refreshes, intervals=dict(Counter(intervals)),
                  late=sum(x > refreshes for x in intervals), held=sum(max(0, x-refreshes) for x in intervals),
                  early=sum(x < refreshes for x in intervals), pulls=len(pulls),
                  short=sum(x > 0 for x in pulls), missing_bytes=sum(pulls),
                  queue_ms=ms([v-q for q, v, _, _ in flips]))
    path = root / "costs"
    if path.read_text() != COLUMNS + "\nend 0\n":
        rows = list(costs(path))
        checked({r[5] for r in rows} <= {v for _, v, _, _ in flips}, "unmatched cost")
        report.update(measured=len(rows), delay_ms=ms([r[6] for r in rows]),
                      read_to_flip_ms=ms([r[5] - r[1] for r in rows]),
                      work_ms=ms([max(r[2], r[3]) - r[0] for r in rows]),
                      reserve_ms=ms([r[7] for r in rows]))
    if (root / "edges").exists():
        report["response"] = responses(events, json.loads((root / "edges").read_text()), flips, code, refreshes)
    return report


def failures(control, new):
    checked(control["frames"] == new["frames"] and control["refreshes"] == new["refreshes"],
            "different length or refresh setting")
    bad = [k for k in ("late", "early", "held", "short", "missing_bytes") if new[k] > control[k]]
    if new.get("measured", 0) < new["frames"] - 5 or not new.get("measured"):
        bad.append("missing timing")
    if "response" in control or "response" in new:
        checked(control["response"]["edges"] == new["response"]["edges"], "unequal taps")
        before, after = [x["response"]["milliseconds"]["to_flip"] for x in (control, new)]
        bad.extend(key for key in ("median", "p99") if after[key] > before[key])
    return bad


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directories", type=Path, nargs="+")
    p.add_argument("--control", type=Path)
    p.add_argument("--code", type=int, default=305)
    p.add_argument("--refreshes", type=int, choices=(1, 2), default=1)
    args = p.parse_args()
    base = observe(args.control, args.refreshes, args.code) if args.control else None
    bad = False
    for root in args.directories:
        report = observe(root, args.refreshes, args.code)
        if base:
            checked(not root.samefile(args.control), "control must be independent")
            report["failed"] = failures(base, report)
            bad |= bool(report["failed"])
        print(json.dumps(dict(run=root.name, **report)))
    return int(bad)


if __name__ == "__main__":
    raise SystemExit(main())
