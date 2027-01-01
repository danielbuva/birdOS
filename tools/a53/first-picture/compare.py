#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare complete runs of the H700 game picture test."""
import argparse
from pathlib import Path
import re

CASES = [(s, cache) for s in ("GB", "SNES", "PS", "N64") for cache in ("cold", "again")]


def one(key, lines, recovery):
    # A matching picture can also come from an ordinary launch with
    # no fault injection. Require all three events in this very case.
    faults = re.findall(r"^bird-start (?:simulated|recovered) .*", lines, re.M)
    expected = [
        "bird-start simulated graphics allocation failure",
        "bird-start simulated refused page flip",
        "bird-start recovered by initial commit",
    ] if recovery else []
    if faults != expected:
        raise ValueError(f"{key} unexpected failure or missing recovery: {faults}")

    def match(pattern):
        hits = re.findall(pattern, lines, re.M)
        if len(hits) != 1:
            raise ValueError(f"{key} needs one {pattern}, found {len(hits)}")
        return hits[0]

    last, old = match(r"^press \d+ menu=([1-9]\d*) digest=([0-9a-f]{8})$")
    instructions, waits = match(r"^INSTRUCTIONS (\d+) waits=(\d+) sample=[1-9]\d*$")
    us, sample, signature = match(r"^picture (\d+) sampled=(\d+) sig=([0-9a-f]{8})$")
    if old == signature:
        raise ValueError(f"{key} still shows the menu")
    new, scan = match(rf"^scan {us} at={sample} seq=\d+ buffer=([1-9]\d*) sig={signature} (.*)$")
    if int(new) == int(last):
        raise ValueError(f"{key} is still on the menu buffer")
    menu, play = [int(match(rf"^MEM {where} Rss: +\d+\nPss: +(\d+)$")) for where in ("menu", "play")]
    if min(int(us), int(instructions), int(waits), menu, play) <= 0 or int(sample) < int(us):
        raise ValueError(f"{key} has an invalid clock or memory count")
    if key[0] in ("N64", "PS"):
        row = re.match(r"colors=([0-9a-f]{6},[0-9a-f]{6},[0-9a-f]{6}) ", scan)
        if not row or not scan.endswith(" wrong=0"):
            raise ValueError(f"{key} has no RGB sample")
        colors = [int(c, 16) for c in row[1].split(",")]
        if any(
            not (value >= 160 if i == j else value <= 80)
            for i, rgb in enumerate(colors)
            for j, value in enumerate(rgb.to_bytes(3, "big"))
        ):
            raise ValueError(f"{key} does not show the test bands")
    else:
        inner = re.search(r" inner=(\d+) lit=(\d+)", scan)
        if not inner or int(inner[1]) < 36 or int(inner[2]) < 4:
            raise ValueError(f"{key} has no game picture")
    return signature, int(instructions), int(us), menu, play


def read(text, *, recovery=False):
    result, block, active, done = {}, [], None, False
    for line in text.splitlines():
        if line.startswith("FAIL") or "Kernel panic" in line:
            raise ValueError(line)
        if line == "DONE":
            if active or done:
                raise ValueError("unexpected end of run")
            done = True
        elif line.startswith("BEGIN "):
            case = tuple(line.split()[1:])
            if done or active or case not in CASES or case in result:
                raise ValueError(line)
            if case[1] == "again" and (not result or next(reversed(result)) != (case[0], "cold")):
                raise ValueError(f"{case} needs the cold start first")
            block, active = [], case
        elif line.startswith("END "):
            if not active or line.split()[1:] != [*active, "0"]:
                raise ValueError(line)
            result[active] = one(active, "\n".join(block), recovery)
            active = None
        elif active:
            block.append(line)
    if not done or set(result) != set(CASES):
        raise ValueError("incomplete run")
    return result


def compare(before, after):
    if list(before) != list(after):
        raise ValueError("run order changed")
    for case in CASES:
        if before[case][0] != after[case][0]:
            raise ValueError(f"{case} changed the first sampled pixels")
    print("system cache signature   instructions A/B     virtual us A/B   menu PSS KiB A/B   play PSS KiB A/B")
    for case in CASES:
        a, b = before[case], after[case]
        print(*case, a[0], *(f"{x}/{y}" for x, y in zip(a[1:], b[1:])))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    p.add_argument("--recovery", action="store_true",
                   help="require graphics preparation failure, refused flip and fallback in every after case")
    args = p.parse_args()
    compare(read(args.before.read_text()), read(args.after.read_text(), recovery=args.recovery))
