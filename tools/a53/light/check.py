#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare generated cartridges in two libretro builds and test the reader itself."""
import argparse
import json
from pathlib import Path
import re
import subprocess

from frames import EXTRA, SYSTEMS, TESTS, digest


def run(exe, left, right, game, frames, work, *flags, fault=None):
    work.mkdir()
    args = [exe, left, right, game, str(frames), *flags]
    if fault:
        args += ["--fault", fault]
    p = subprocess.run(args, cwd=work, text=True, capture_output=True, timeout=600)
    (work / "stderr").write_text(p.stderr)
    (work / "stdout").write_text(p.stdout)
    if fault:
        stream = {"boundary": "timing", "reload": "(state|timing|ram|battery)"}.get(fault, fault)
        match = re.search(rf"^mismatch frame=(\d+) stream={stream} offset=\d+ .*$", p.stderr, re.M)
        if (p.returncode == 3 and match and
                (fault != "reload" or (int(match[1]) == 2 * frames // 3 and match[0].endswith("after reload")))):
            return match[0]
    elif not p.returncode:
        row = json.loads(next(line for line in p.stdout.splitlines() if line.startswith('{"frames":')))
        reload = int("--reload" in flags)
        states = 0 if "--plain" in flags else frames + reload
        if (row["frames"], row["states"], row["reload"]) == (frames, states, reload):
            return row
    raise SystemExit(f"{work} exited {p.returncode}\n{p.stderr[-2000:]}\n{p.stdout[-500:]}")


def check(exe, left, right, game, frames, work, others):
    hashes = {key: digest(path)
              for key, path in (("old", left), ("new", right), ("rom", game), ("probe", exe))}
    if hashes["old"] == hashes["new"]:
        raise SystemExit(f"{game.name} needs two different libraries for the comparison")
    work.mkdir()
    # One binary against itself catches varying bytes before we compare builds.
    rows = {"control": run(exe, left, left, game, 240, work / "control", "--reload", "--active"),
            "play": run(exe, left, right, game, frames, work / "play", "--active"),
            "reload": run(exe, left, right, game, frames // 2, work / "reload", "--active", "--reload"),
            "plain": run(exe, left, right, game, frames // 2, work / "plain", "--active", "--plain")}
    faults = ["video", "audio", "state", "timing", "boundary", "reload"]
    for kind in ("ram", "battery"):
        if rows["play"][kind + "_bytes"]:
            faults.append(kind)
    rows["faults"] = {kind: run(exe, left, right, game, 240, work / ("bad-" + kind),
                               *(["--reload"] if kind == "reload" else []), fault=kind)
                      for kind in faults}
    rows["sha256"] = hashes
    print(game.name, rows["play"], "caught", *faults, flush=True)
    for rom, flags in others:
        result = run(exe, left, right, rom.resolve(), frames, work / rom.name, *flags)
        result["rom_sha256"] = digest(rom)
        rows.setdefault("programs", {})[rom.name] = result
        print(rom.name, result, flush=True)
    (work / "results.json").write_text(json.dumps(rows, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("exe", "old", "new", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--frames", type=int, default=3600)
    parser.add_argument("--system", action="append", choices=SYSTEMS)
    parser.add_argument("--extra", type=Path, help="also compare the generated scenes with a reload")
    parser.add_argument("--assets", type=Path, help="also compare the wide accuracy programs")
    a = parser.parse_args()
    if not 480 <= a.frames <= 1000000:
        parser.error("choose 480 to 1000000 frames")
    a.out.mkdir()
    for system in a.system or SYSTEMS:
        library = SYSTEMS[system] + "_libretro.so"
        game = a.old / "games" / ("Frame." + ("sfc" if system == "snes" else system))
        others = []
        if a.extra:
            others.extend((a.extra / name, ("--active", "--reload")) for name in EXTRA[system].split())
        if a.assets:
            # A diagnostic can legitimately stop at one silent result screen.
            others.extend((a.assets / name, ()) for name in TESTS[system].split())
        check(a.exe.resolve(), a.old.resolve() / library, a.new.resolve() / library, game.resolve(),
              a.frames, a.out / system, others)


if __name__ == "__main__":
    main()
