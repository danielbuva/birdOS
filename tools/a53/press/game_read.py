#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Count runs between a core accepting a button and the first changed game row."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

# Port zero, libretro joypad IDs.
BUTTONS = "b y select start up down left right a x l r l2 r2 l3 r3".split()


def mask(button):
    return 1 << BUTTONS.index(button)


def record(command, script, first):
    # Always start the core in a new process, with no earlier player's data.
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, HOME=tmp, AHEAD_CORE_DIR=tmp, XDG_CONFIG_HOME=tmp, XDG_DATA_HOME=tmp)
        data = " ".join(str(n) for n in [first, len(script), *script]) + "\n"
        text = subprocess.run(command, input=data, text=True, check=True, stdout=subprocess.PIPE,
                              env=env, cwd=tmp, timeout=120).stdout
    rows = []
    image = None
    for line in text.splitlines():
        run, asked, at_draw, w, h, fmt, *checks = map(int, line.split())
        if run != first + len(rows) or len(checks) != h or at_draw & ~asked or bool(w) != bool(h):
            raise ValueError("inconsistent game trace")
        if h:
            image = (w, h, fmt, checks)
        if not image:
            raise ValueError("choose a run after a visible picture")
        rows.append((asked, at_draw, image))
    if len(rows) != len(script) - first + 1:
        raise ValueError("incomplete game trace")
    return rows


def compare(off, on, bit, hold):
    if len(on) != len(off) or off[0] != on[0]:
        raise ValueError("different starting pictures")
    sampled = next((i for i in range(1, hold + 1) if on[i][0] & bit), None)
    result = dict(sample_offset=None if sampled is None else sampled - 1, extra_runs=None,
                  control_changes=sum(a[2] != b[2] for a, b in zip(off, off[1:])),
                  distinct_rows=max(len(set(frame[2][3])) for frame in off))
    for i in range(1, len(off)):
        base, changed = off[i][2], on[i][2]
        if base == changed:
            continue
        if sampled is None or i < sampled or (i == sampled and not on[i][1] & bit):
            raise ValueError("picture changed before input")
        if base[:3] != changed[:3]:
            raise ValueError("different video modes")
        rows = [y for y, (a, b) in enumerate(zip(base[3], changed[3])) if a != b]
        result.update(extra_runs=i - sampled, first_row=rows[0], last_row=rows[-1],
                      changed_rows=len(rows), width=base[0], height=base[1])
        break
    return result


def measure(command, lead, at, button, hold, window):
    if not 2 <= at <= 100000 - window + 1 or not 1 <= hold <= window <= 64:
        raise ValueError("invalid input run, hold or observation window")
    off = [0] * (at - 1 + window)
    for item in lead:
        start, key, length = item.split(":")
        start, length = int(start), int(length)
        if start < 1 or length < 1 or start + length >= at:
            raise ValueError("leave at least one released run before the probe")
        for n in range(start - 1, start - 1 + length):
            off[n] |= mask(key)
    bit = mask(button)
    on = off.copy()
    on[at-1:at-1+hold] = [bit] * hold
    control, pulse, again, repeat = [record(command, s, at-1) for s in (off, on, on, off)]
    if control != repeat or pulse != again:
        raise ValueError("the same input produced different results")
    return dict(at=at, button=button, hold=hold, window=window, before=lead,
                **compare(control, pulse, bit, hold))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for item in ("probe", "core", "game"):
        p.add_argument(item, type=lambda s: Path(s).resolve(strict=True))
    p.add_argument("--at", type=int, required=True, help="run of the press, counting from one")
    p.add_argument("--button", choices=BUTTONS, default="a")
    p.add_argument("--before", action="append", default=[], help="earlier input, e.g. 180:start:4")
    p.add_argument("--hold", type=int, default=1)
    p.add_argument("--window", type=int, default=16)
    a = p.parse_args()
    print(json.dumps(measure([a.probe, a.core, a.game], a.before, a.at, a.button, a.hold, a.window)))


if __name__ == "__main__":
    main()
