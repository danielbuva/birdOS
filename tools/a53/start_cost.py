#!/usr/bin/env python3
"""Compare start-cost lines: start_cost.py CONTROL-ARM FILE...

Lines of one arm and command are pooled by the median of their medians, so
alternate the arms and give each at least three lines.
"""
import json
from pathlib import Path
from statistics import median
import sys

FIELDS = ("files", "wall_us", "cpu_us", "minor", "first_us")


def load(paths):
    runs = {}
    for path in paths:
        for line in Path(path).read_text().splitlines():
            row = json.loads(line)
            if row["files"] < 1:
                raise ValueError(f"no mapped files counted: {row['command']}")
            runs.setdefault(" ".join(row["command"]), {}).setdefault(row["arm"], []).append(row)
    return runs


def value(rows, field):
    return median(row[field] if isinstance(row[field], int) else row[field]["p50"] for row in rows)


def compare(control, runs):
    out = ["\t".join(("command", "arm", "lines", *FIELDS))]
    for command, arms in sorted(runs.items()):
        if control not in arms:
            raise ValueError(f"no {control} line for: {command}")
        for arm in [control, *sorted(arms.keys() - {control})]:
            cells = []
            for field in FIELDS:
                now, base = value(arms[arm], field), value(arms[control], field)
                cells.append(f"{now:g}" + (f" ({now - base:+g})" if arm != control else ""))
            out.append("\t".join((command, arm, str(len(arms[arm])), *cells)))
    return "\n".join(out)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    print(compare(sys.argv[1], load(sys.argv[2:])))
