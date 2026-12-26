#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Count AArch64 instructions and rank functions with the Cortex-A53 model."""
import argparse
import bisect
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cycles


def summarize(base, core):
    totals = json.loads(base.with_suffix(".json").read_text())
    if totals.get("window_markers") != 2 or min(totals["instructions"], totals["cycles"]) < 1:
        raise ValueError("Missing or empty instruction window")
    lines = cycles.read(base)
    if str(core) not in lines:
        raise ValueError("Cannot locate the core in the memory map")
    names = cycles.functions(core)
    starts = [a for a, _ in names]
    if len(starts) < 10:
        raise ValueError("Use an unstripped core")
    ranked, counts, cause = Counter(), Counter(), defaultdict(Counter)
    for path, rows in lines.items():
        for address, (runs, cost, lost, why) in rows.items():
            i = bisect.bisect(starts, address) - 1 if path == str(core) else -1
            name = names[i][1] if i >= 0 else "[" + Path(path).name + "]"
            ranked[name] += cost
            counts[name] += runs
            cause[name][why] += lost
    if sum(counts.values()) != totals["instructions"] or sum(ranked.values()) != totals["cycles"]:
        raise ValueError("The address map does not account for the full run")
    rows = []
    for name, cost in ranked.most_common():
        rows.append(dict(name=name, cycles=cost, instructions=counts[name],
                         share=round(100 * cost / totals["cycles"], 3),
                         cause=cause[name].most_common(3)))
    return dict(totals=totals, functions=rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("qemu", "plugin", "play", "core", "rom"):
        p.add_argument(arg, type=Path)
    p.add_argument("warm", type=int)
    p.add_argument("frames", type=int)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    a.out.mkdir()
    base = a.out.resolve() / "run"
    core = a.core.resolve(strict=True)
    cmd = [a.qemu.resolve(), "-cpu", "cortex-a53", "-plugin", f"{a.plugin.resolve()},out={base},window=on",
           a.play.resolve(), core, a.rom.resolve(strict=True), str(a.warm), str(a.frames)]
    result = subprocess.run(cmd, cwd=a.out, text=True, stdout=subprocess.PIPE, check=True)
    report = summarize(base, core)
    report.update(rom=a.rom.name, warm=a.warm, frames=a.frames, output=result.stdout.strip())
    report["sha256"] = {k: hashlib.sha256(getattr(a, k).read_bytes()).hexdigest()
                        for k in ("qemu", "plugin", "play", "core", "rom")}
    (a.out / "profile.json").write_text(json.dumps(report, indent=2) + "\n")
    print(a.rom.name, result.stdout.strip())
    t = report["totals"]
    print(f'{t["instructions"]:,} instructions, {t["cycles"]:,} model cycles')
    for row in report["functions"][:12]:
        print(f'{row["share"]:6.2f}% {row["name"][:92]}')


if __name__ == "__main__":
    main()
