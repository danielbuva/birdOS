#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Locate differences in two individual first-picture diagnostic logs."""
import argparse
from pathlib import Path
import re


def read(text):
    lines = text.splitlines()
    selected = [line for line in lines if line.startswith(("hashes", "picture "))]
    if len(selected) != 2 or not re.fullmatch(r"hashes(?: [0-9a-f]{8}){64}", selected[0]):
        raise ValueError("need exactly one set of 64 row digests and one picture")
    match = re.fullmatch(r"picture ([1-9]\d*) sampled=(\d+) sig=([0-9a-f]{8})", selected[1])
    if not match:
        raise ValueError("missing first picture")
    us, sampled, digest = match.groups()
    scan = rf"scan {us} at={sampled} seq=\d+ buffer=[1-9]\d* sig={digest} .*"
    records = [s for s in lines if s.startswith(("scan ", "hashes", "picture "))]
    if (int(sampled) < int(us) or len(records) < 3 or records[-2:] != selected or
            not re.fullmatch(scan, records[-3])):
        raise ValueError("row record does not follow the selected scan")
    return digest, selected[0].split()[1:]


def differences(before, after):
    a, left = read(before)
    b, right = read(after)
    rows = [80 + i * 5 for i, (u, v) in enumerate(zip(left, right)) if u != v]
    if (a == b) != (not rows):
        raise ValueError("full and per-row digests disagree")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    try:
        changed = differences(args.before.read_text(), args.after.read_text())
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if changed:
        print("Different sampled rows at y =", ", ".join(map(str, changed)))
        raise SystemExit(1)
    print("All 64 sampled rows match")
