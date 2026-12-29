#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reconcile compare.py and both plain executable audits across a set of loads."""
import argparse
from collections import Counter
import json
from pathlib import Path

from audit import verify_record
from report import collect
from run import CHOICES, CONFIG, FIELDS, FRAMES, differences, read_checks, require, sha


def checked_logs(folder, name, samples, faults):
    """The byte comparison itself ran before compare.py discarded its temporary files."""
    for label in ("off", "on", *faults):
        log = (folder / f"{name}-{label}.log").read_text(errors="replace")
        trial = read_checks(log)
        if label in faults:
            require(differences(samples, trial) == [(3, label)] and
                    trial[2][label] == [samples[2][label][0], faults[label]],
                    f"wrong injected fault in {folder} for {name} {label}")
        else:
            require(samples == trial, f"wrong capture in {folder} for {name} {label}")
    return Counter({k: sum(row[k][0] for row in samples) for k in FIELDS})


def reconcile(groups, captures, plain, plugin):
    sizes = Counter()
    injected = 0
    inputs = set()
    for loads, ref, comparison, off, on in groups:
        match = json.loads((comparison / "matched.json").read_text())
        names = list(match["bytes"])
        require(names and set(names) <= set(CHOICES), f"unexpected loads in {comparison}")
        require(match["binaries"] == captures, f"different capture builds in {comparison}")
        require(match["faults"] == (list(FIELDS) if "integer" in names else []),
                f"expected --faults with integer in {comparison}")
        results = collect([ref], names)
        audits = []
        for folder, binary in zip((off, on), plain):
            verify_record(folder, binary, ref, names)
            record = json.loads((folder / "audit.json").read_text())
            require(record["plugin"] == plugin, f"different state plugin in {folder}")
            audits.append(record["faults"])
        for name in names:
            data, _ = results[name][ref.name]
            elf = sha(loads / (name + ".elf"))
            key = match["graphics"], elf
            require(data["inputs"] == dict(graphics=key[0], config=sha(CONFIG), elf=elf),
                    f"different inputs for {name} in {comparison}")
            require(key not in inputs, f"duplicate ELF and renderer for {name} in {comparison}")
            inputs.add(key)
            require(audits[0][name] == audits[1][name], f"different fault results for {name}")
            faults = audits[0][name] if name == "integer" else {}
            lengths = checked_logs(comparison, name, data["check"], faults)
            require(match["bytes"][name] == sum(lengths.values()), f"wrong byte count for {name}")
            sizes.update(lengths)
            injected += len(faults)
    return inputs, sizes, injected


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--captures", type=Path, nargs=2, metavar=("OFF", "ON"), required=True,
                   help="pair of --probe --bytes executables")
    p.add_argument("--plain", type=Path, nargs=2, metavar=("OFF", "ON"), required=True,
                   help="pair of executables without probes")
    p.add_argument("--plugin", type=Path, required=True, help="state.so from the audits")
    p.add_argument("--group", action="append", type=Path, required=True, nargs=5,
                   metavar=("LOADS", "CONTROL", "COMPARISON", "AUDIT_OFF", "AUDIT_ON"))
    p.add_argument("--expect", nargs=2, type=int, metavar=("ELFS", "CASES"),
                   help="reject an incomplete set of ELFs or ELF/renderer pairs")
    args = p.parse_args()
    inputs, sizes, faults = reconcile(args.group, list(map(sha, args.captures)),
                                      list(map(sha, args.plain)), sha(args.plugin))
    count = len({elf for _, elf in inputs})
    require(not args.expect or args.expect == [count, len(inputs)], "unexpected coverage")
    print(f"{count} ELF files, {len(inputs)} cases, {len(inputs) * len(FRAMES)} pictures")
    for field in FIELDS:
        print(f"{field} {sizes[field]:,} bytes")
    print(f"{sum(sizes.values()):,} matched bytes")
    print(f"{faults} in-process and {2 * len(inputs) * len(FIELDS)} external faults detected")


if __name__ == "__main__":
    main()
