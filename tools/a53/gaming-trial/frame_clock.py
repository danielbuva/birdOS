#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read the per-run clock from frame-clock.c, including a section of a longer game."""
import argparse
import json
import math
from pathlib import Path
import struct


HEADER = struct.Struct("<8Q")
FRAME = struct.Struct("<4Q2I")
LIMIT = 65536
SIZE = HEADER.size + LIMIT * FRAME.size


def create(path):
    with Path(path).open("xb") as f:
        f.truncate(SIZE)


def progress(path):
    with Path(path).open("rb", buffering=0) as f:
        version, n, lost, *_ = HEADER.unpack(f.read(HEADER.size))
    if version not in (0, 1) or n > LIMIT or lost:
        raise ValueError("wrong or full clock file")
    return n


def report(path, skip=0, runs=None):
    data = Path(path).read_bytes()
    if len(data) != SIZE:
        raise ValueError("wrong clock file size")
    version, n, lost, other, opening, loaded, ending, ended = HEADER.unpack_from(data)
    if version != 1 or not 0 < n <= LIMIT or lost or not 0 < opening <= loaded <= ending <= ended:
        raise ValueError("incomplete run")
    if runs is None:
        runs = n - skip
    if skip < 0 or runs < 1 or skip + runs > n:
        raise ValueError("requested frames outside the recording")
    first = HEADER.size + skip * FRAME.size
    last = first + runs * FRAME.size
    previous = FRAME.unpack_from(data, first - FRAME.size)[1] if skip else loaded
    cpu, video, wall, intervals = [], [], [], []
    pictures = repeats = empty = 0
    for start, end, busy, drawing, made, copied in FRAME.iter_unpack(data[first:last]):
        if not previous <= start <= end <= ending or drawing > busy:
            raise ValueError("inconsistent clock")
        cpu.append(busy)
        video.append(drawing)
        wall.append(end - start)
        intervals.append(end - previous)
        pictures += made
        repeats += copied
        empty += int(not made and not copied)
        previous = end
    if not sum(intervals) or not sum(cpu):
        raise ValueError("no elapsed time")

    def ms(times):
        times = sorted(times)
        return {k: round(v / 1e6, 4) for k, v in (
            ("mean", sum(times) / runs), ("p95", times[math.ceil(.95 * runs) - 1]), ("max", times[-1]))}

    return dict(total=n, skipped=skip, runs=runs, load_ms=round((loaded - opening) / 1e6, 3),
                pictures=pictures, repeats=repeats, no_callback=empty, outside_total=other,
                pictures_per_second=round(pictures * 1e9 / sum(intervals), 3),
                interval_ms=ms(intervals), run_ms=ms(wall), cpu_ms=ms(cpu), video_cpu_ms=ms(video),
                other_cpu_ms=ms([x - y for x, y in zip(cpu, video)]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "progress", "report"))
    parser.add_argument("path", type=Path)
    parser.add_argument("--skip", type=int, default=0, help="ignore the first N runs")
    parser.add_argument("--runs", type=int, help="take the next N runs")
    args = parser.parse_args()
    if args.action == "create":
        create(args.path)
    elif args.action == "progress":
        print(progress(args.path))
    else:
        print(json.dumps(report(args.path, args.skip, args.runs)))


if __name__ == "__main__":
    main()
