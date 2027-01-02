#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CE: compare core consumer rows and full choice output on ordinary metadata.

Optional --measure replays seven alternating host CPU samples and traced
allocation peaks; the default gate only compares output. No releases,
card writes, updater, hardware, or actual content; only fictional catalogue
metadata and the checked-in public generated option catalogue.
"""
import argparse
import gc
import hashlib
import importlib.util
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time
import tracemalloc

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("bird_configurator_core_rows", ROOT / "configurator/build-catalog.py")
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

# Independent direct-membership reference. Preserve ordering of the input
# dictionaries and of each part's users, including shared BIOS labels.
def reference(built, by_id):
    sizes = {fields[0]: int(fields[1]) for line in module.DOWNLOADS.read_text().splitlines()
             if line and not line.startswith("#") for fields in [line.split("\t")]}
    rows = []
    for part in built:
        if not part.startswith("core-"):
            continue
        users = [option for option in by_id.values() if part in option["packs"]]
        assert users
        names = [option["name"] for option in users]
        name = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
        rows.append(dict(id=part, part=part, bytes=sizes[part], name=name, desc="",
                         covers=[o["id"] for o in users],
                         bios=sorted({b for option in users for b in option["bios"]})))
    return sorted(rows, key=lambda row: row["name"].lower())


def choices_with(fn, hand, by_id, shared, built):
    actual = module.core_rows
    try:
        module.core_rows = fn
        return module.choices(hand, by_id, shared, built)
    finally:
        module.core_rows = actual


def timed(fn, loops):
    gc.collect()
    start = time.process_time_ns()
    for _ in range(loops):
        fn()
    return (time.process_time_ns() - start) / 1e6 / loops


def peak(fn):
    gc.collect()
    tracemalloc.start()
    fn()
    result = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return result


def compare(label, functions, loops, measure):
    values = [json.dumps(fn(), ensure_ascii=False, separators=(",", ":")).encode()
              for fn in functions]
    assert values[0] == values[1], label
    print(label, "bytes", len(values[0]), "sha256", hashlib.sha256(values[0]).hexdigest())
    if measure:
        samples = [[], []]
        for trial in range(7):
            for i in ((0, 1) if trial % 2 == 0 else (1, 0)):
                samples[i].append(timed(functions[i], loops))
        print("CPU ms", *(round(statistics.median(x), 5) for x in samples),
              "peak traced bytes", *(peak(fn) for fn in functions))


def fixture(n, directory):
    coreparts = [f"core-diagnostic-{i:03}" for i in range(65)]
    sizes = {p: 10000 + i * 100 for i, p in enumerate(coreparts)}
    downloads = directory / "pack-downloads.tsv"
    downloads.write_text("".join(f"{p}\t{size}\t0\n" for p, size in sizes.items()))
    module.DOWNLOADS = downloads
    by_id = {f"fictional-{i:05}": {
        "id": f"fictional-{i:05}", "name": f"Original system {i:05}",
        "packs": [coreparts[i % len(coreparts)]],
        "bios": [f"bios-{i%3}.bin"] if i % 3 else []} for i in range(n)}
    # Include one ordinary non-core hand row, a shared runtime and kept parts.
    by_id["player"] = {"id": "player", "name": "Original player",
                       "packs": ["mpv"], "bios": []}
    built = {p: (i % 5 != 0, None, ["shared-runtime"]) for i, p in enumerate(coreparts)}
    built["shared-runtime"] = (True, None, [])
    built["mpv"] = (True, None, ["shared-runtime"])
    hand = [{"id": "player", "part": "mpv", "bytes": 2048, "name": "Original player",
             "covers": ["player"], "desc": "", "bios": []}]
    shared = {"shared-runtime": 1024, "shared-kept": 1024}
    return hand, by_id, shared, built


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--measure", action="store_true")
    args = parser.parse_args()
    actual = module.core_rows
    catalog = json.loads((ROOT / "site/catalog.json").read_text())
    offer = catalog["offer"]
    parts = [r["part"] for r in offer["choices"] if r["part"].startswith("core-")]
    parts += [r["id"] for r in offer["emulators"] if r["id"].startswith("core-")]
    built = dict.fromkeys(parts)
    options = {o["id"]: o for o in catalog["options"]}
    compare(f"public metadata {len(parts)} core parts {len(options)} options",
            [lambda fn=fn: fn(built, options) for fn in (reference, actual)], 100, args.measure)
    save_downloads = module.DOWNLOADS
    try:
        with tempfile.TemporaryDirectory(prefix="bird-core-rows-") as tmp:
            for n in (500, 2000, 5000, 20000):
                hand, options, shared, built = fixture(n, Path(tmp))
                loops = max(2, 10000 // n)
                compare(f"core_rows {n}", [lambda fn=fn: fn(built, options) for fn in
                                          (reference, actual)], loops, args.measure)
                compare(f"choices {n}", [lambda fn=fn: choices_with(fn, hand, options,
                          shared, built) for fn in (reference, actual)], loops, args.measure)
    finally:
        module.DOWNLOADS = save_downloads
    print("PASS exact core row and full choice output including kept and shared parts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
