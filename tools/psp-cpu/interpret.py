#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Count how translated calls reach the interpreter. Run separately from timing."""
import argparse
import json
from pathlib import Path
import re
import subprocess

from audit import verify_record
from report import INTERVALS, collect
from run import CHOICES, CONFIG, FRAMES, invoke, require, sha
from window import read_window


def targets(binary, prefix, plain):
    listing = subprocess.check_output([prefix + "nm", "-S", binary], text=True)
    require(plain == ("birdSamples" not in listing),
            "supply --audit for a binary without probes, omit it for a capture build")
    offsets = []
    for name in ("_start", "_Z21sceDisplaySetFramebufP9MIPSStatejiii", "_Z23MIPSInterpretTrampolinejP9MIPSState"):
        found = re.findall(r"^([0-9a-f]+) [0-9a-f]+ T " + name + "$", listing, re.M)
        require(len(found) == 1, f"expected one {name} in {binary}")
        offsets.append(int(found[0], 16))
    return offsets


def forms(log, counts, aligned, name):
    rows = [line.split()[1:] for line in log.splitlines() if line.startswith("BIRD_INTERPRET ")]
    require(len(rows) == len(counts) == len(FRAMES), "incomplete call counts")
    result = []
    for picture, fields, (insns, _) in zip(FRAMES, rows, counts):
        require(len(fields) == 5 and int(fields[0]) == picture, "invalid call row")
        direct, page, add, other = map(int, fields[1:])
        require(min(direct, page, add, other) >= 0, "negative calls")
        require(direct + 2 * page + 3 * add + other <= insns, "impossible call counts")
        require(aligned or not page, "page-only call to an unaligned entry")
        total = direct + page + add + other
        if name == "vector":
            require(total == 32 * 64 * 7 * (2 if picture == 12 else 1), "wrong number of quad fallbacks")
        result.append((direct, page, add, other))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qemu", default="qemu-aarch64")
    parser.add_argument("--prefix", default="aarch64-linux-gnu-")
    for key in ("binary", "plugin", "loads", "control", "out"):
        parser.add_argument("--" + key, required=True, type=Path, metavar=key.upper())
    parser.add_argument("--audit", type=Path, help="required for an executable without --probe")
    parser.add_argument("--only", nargs="+", choices=CHOICES, required=True)
    args = parser.parse_args()
    args.binary, args.out = args.binary.resolve(), args.out.resolve()
    require(len(set(args.only)) == len(args.only), "duplicate load")
    controls = collect([args.control], args.only)
    digest = sha(args.binary)
    entry, swap, trampoline = targets(args.binary, args.prefix, args.audit is not None)
    aligned = not (trampoline & 4095)
    result = dict(binary=digest, aligned=aligned, plugin=sha(args.plugin), loads={})
    if args.audit:
        result["audit"] = verify_record(args.audit, digest, args.control, args.only)
    args.plugin = f"{args.plugin.resolve()},entry={entry:x},swap={swap:x},mode=count,interpret={trampoline:x}"
    args.out.mkdir(parents=True)
    print("Input, pictures, direct BL, page, page + ADD, other")
    for name, builds in controls.items():
        data, _ = builds[args.control.name]
        elf = args.loads.resolve() / (name + ".elf")
        args.graphics = data["inputs"]["graphics"]
        require(args.audit or data["binary"] == digest, "different measurement executable")
        require(data["inputs"] == dict(elf=sha(elf), graphics=args.graphics, config=sha(CONFIG)), "different inputs")
        path = args.out / (name + ".csv")
        env = {} if args.audit else {"BIRD_MEASURE": "1"}
        log = invoke(args, name, "interpret", [elf], plugin=path, symbols=True, **env)
        rows = forms(log, read_window(path, "count"), aligned, name)
        result["loads"][name] = dict(inputs=data["inputs"], capture=data["binary"], calls=rows,
                                     trace=sha(path), log=sha(args.out / (name + "-interpret.log")))
        for interval in INTERVALS:
            label = "1" if len(interval) == 1 else "2–16"
            print(name, label, *(sum(rows[i - 1][j] for i in interval) for j in range(4)))
    (args.out / "calls.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
