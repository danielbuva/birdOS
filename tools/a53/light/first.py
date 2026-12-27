#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Count from retro_load_game to the first nonempty software picture."""
import argparse
import json
from pathlib import Path
import re
import struct
import subprocess

import frames
import measure


def split(data, instructions, calls):
    if not 0 <= calls <= 120 or len(data) % 16:
        raise ValueError("Invalid first picture or incomplete mark")
    records = list(struct.iter_unpack("<IIQ", data))
    tags = [tag for tag, _, _ in records]
    if tags != ([1, 2, 3, 4] if calls else [1, 2, 4]):
        raise ValueError(f"Missing or misplaced startup marks {tags}")
    if any(i for _, i, _ in records[:-1]) or records[-1][1] != max(0, calls - 1):
        raise ValueError("Unexpected frame number at startup")
    points = [point for _, _, point in records]
    if not points[0] or any(lo >= hi for lo, hi in zip(points, points[1:])):
        raise ValueError("Counts did not advance at startup")
    # The outer counter includes two HINTs and the instructions for
    # mark(4, frame). GCC 14 emits six instructions in all here.
    gap = points[-1] - points[1] - instructions
    if not 3 <= gap <= 12:
        raise ValueError(f"The two counters disagree by {gap} instructions")
    load = points[2] - points[1] - 1 if len(points) == 4 else instructions
    if not 0 < load <= instructions or (calls and load == instructions):
        raise ValueError("Invalid load count")
    return dict(read=points[1] - points[0], load=load, draw=instructions - load,
                total=instructions, mark_overhead=gap)


def run(a, system, lib, rom, hashes):
    out = a.out / rom.name
    out.mkdir()
    base = out.resolve() / "run"
    cmd = [a.qemu.resolve(), "-cpu", "cortex-a53",
           "-plugin", f"{a.model.resolve()},out={base},window=on",
           "-plugin", f"{a.counter.resolve()},out=marks",
           a.play.resolve(), lib.resolve(), rom.resolve(), "start", "120"]
    result = subprocess.run(cmd, cwd=out, capture_output=True, text=True, timeout=600)
    (out / "stderr").write_text(result.stderr)
    if result.returncode:
        raise RuntimeError(f"{rom.name} exited {result.returncode}\n{result.stderr[-1024:]}")
    match, = re.finditer(r"^First picture at call (\d+), [1-9]\d* pixels$", result.stdout, re.M)
    profile = measure.summarize(base, lib.resolve())
    stages = split((out / "marks").read_bytes(), profile["totals"]["instructions"], int(match[1]))
    functions = sorted(profile["functions"], key=lambda x: x["instructions"], reverse=True)
    big = {row["name"]: row["instructions"] for row in functions if row["instructions"] > 5_000_000}
    summary = dict(rom=rom.name, system=system, output=match[0], **stages, over_5m=big,
                   sha256=dict(hashes, rom=frames.digest(rom), core=frames.digest(lib)))
    if a.before:
        old = json.loads((a.before / rom.name / "result.json").read_text())
        for key in ("system", "rom", "output"):
            if summary[key] != old[key]:
                raise ValueError(f"{rom.name} differs in {key}")
        for key in (*hashes, "rom"):
            if summary["sha256"][key] != old["sha256"][key]:
                raise ValueError(f"{rom.name} differs in {key} hash")
        if summary["sha256"]["core"] == old["sha256"]["core"]:
            raise ValueError(f"{rom.name} compared the same library twice")
    (out / "profile.json").write_text(json.dumps(profile, indent=2) + "\n")
    (out / "result.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"{rom.name}  load {stages['load']:,}  draw {stages['draw']:,}  total {stages['total']:,}  {big}", flush=True)
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("qemu", "model", "counter", "play", "libraries", "games", "extra", "assets", "out"):
        p.add_argument(name, type=Path)
    p.add_argument("--system", action="append", choices=frames.SYSTEMS)
    p.add_argument("--before", type=Path)
    a = p.parse_args()
    a.out.mkdir()
    hashes = {key: frames.digest(getattr(a, key)) for key in ("qemu", "model", "counter", "play")}
    results = []
    for system in a.system or frames.SYSTEMS:
        library = a.libraries / (frames.SYSTEMS[system] + "_libretro.so")
        for rom in frames.programs(system, a.games, a.extra, a.assets):
            results.append(run(a, system, library, rom, hashes))
    (a.out / "results.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
