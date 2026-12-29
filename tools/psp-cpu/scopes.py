#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Inclusive GPU function counts and callers of XXH3 on the emulation thread."""
import argparse
import csv
import json
from pathlib import Path
import subprocess

from audit import verify_record
from report import INTERVALS, collect
from run import CONFIG, FRAMES, invoke, require, sha

FUNCTIONS = {
    "swap": "_Z21sceDisplaySetFramebufP9MIPSStatejiii",
    "xxh3": "XXH3_64bits",
    "vs": "_ZN17ShaderManagerGLES17ApplyVertexShaderE",
    "fs": "_ZN17ShaderManagerGLES19ApplyFragmentShaderE",
    "state": "_ZN14DrawEngineGLES14ApplyDrawStateEi",
    "load": "_ZN18TextureCacheCommon8LoadClutE",
    "palette": "_ZN16TextureCacheGLES17UpdateCurrentClutE",
    "texture": "_ZL18ComputeTextureHash",
    "scan": "_Z15ScanBoundingBoxI",
    "transform": "_Z20RunSoftwareTransform",
    "run": "_ZN11GPUCommonHW11FastRunLoopE",
    "transfer": "_ZN9GPUCommon15DoBlockTransferEj",
    "flush": "_ZN14DrawEngineGLES5FlushEv",
}

MEMINFO = {
    "tag": "_Z19FormatMemWriteTagAtPcmPKcmjj",
    "notify": "_Z17NotifyMemInfoCopyjjjPKcm",
    "pending": "_Z19FlushPendingMemInfov",
    "mark": "_ZN10MemSlabMap4MarkE",
    "heads": "_ZN10MemSlabMap9FillHeadsE",
}


def options(binary, prefix, copies=False, meminfo=False):
    listing = subprocess.check_output([prefix + "nm", "-S", binary], text=True)
    require("birdSamples" not in listing, "use the executable without source probes")
    functions = {**FUNCTIONS, **MEMINFO} if meminfo else FUNCTIONS
    found = {key: [] for key in ("entry", *functions)}
    limit = 0
    for line in listing.splitlines():
        parts = line.split()
        if len(parts) != 4 or parts[2] not in ("T", "W", "t"):
            continue
        address, size, _, symbol = parts
        limit = max(limit, int(address, 16) + int(size, 16))
        if symbol == "_start":
            found["entry"].append(address)
        for key, name in functions.items():
            if (symbol == name if key == "xxh3" else symbol.startswith(name)):
                found[key].append(address)
    for key, values in found.items():
        require(len(values) > 0 and (key == "scan" or len(values) == 1), f"check symbols for {key}")
    args = ["entry=" + found["entry"][0], f"limit={limit:x}"]
    args.extend(f"{key}={pc}" for key in functions if copies or meminfo or key not in ("transfer", "flush")
                for pc in found[key])
    return ",".join(args)


def transfer_work(rows):
    """Remove the two immediate memory-tracking children once per transfer interval."""
    parents = {"tag": "transfer", "notify": "transfer", "pending": "tag", "mark": "pending", "heads": "mark"}
    results = []
    for i in FRAMES:
        group = {}
        for r in rows:
            part = r["part"]
            if r["picture"] != i or part not in parents and part != "transfer":
                continue
            require(r["parent"] == parents.get(part, "run") and part not in group,
                    f"unexpected {part} parent at {i}")
            group[part] = r
        require("transfer" in group and all(parents[k] in group for k in group if k in parents),
                f"incomplete transfer stack at {i}")
        require(group.get("tag", {}).get("calls") == 2 and group.get("notify", {}).get("calls") == 6,
                f"missing transfer notifications at {i}")
        for part, row in group.items():
            children = [v for k, v in group.items() if parents.get(k) == part]
            rest = {key: row[key] - sum(child[key] for child in children)
                    for key in ("instructions", "memory")}
            require(rest["instructions"] >= rest["memory"] >= 0, f"impossible {part} counts at {i}")
            if part == "transfer":
                results.append(rest)
    return results


def read(path, load, meminfo=False):
    with path.open() as f:
        reader = csv.DictReader(f)
        require(reader.fieldnames == "picture part parent calls bytes instructions memory cpu_ns".split(),
                "unexpected columns")
        rows = list(reader)
    functions = {**FUNCTIONS, **MEMINFO} if meminfo else FUNCTIONS
    seen = set()
    for row in rows:
        for k in row.keys() - {"part", "parent"}:
            row[k] = int(row[k])
        i, part, parent = key = row["picture"], row["part"], row["parent"]
        require(key not in seen and i in FRAMES and part in functions and part != "swap", str(key))
        seen.add(key)
        require(parent == "other" or (parent in functions and parent != "swap"), str(key))
        require(row["calls"] > 0 and row["instructions"] >= row["calls"] and
                row["instructions"] >= row["memory"] >= 0 and row["cpu_ns"] >= 0, str(row))
        if part != "xxh3":
            require(row["bytes"] == 0, str(row))
        elif parent in ("vs", "fs"):
            require(row["bytes"] == 8 * row["calls"], "unexpected shader key width")
        else:
            require(row["bytes"] >= 0, str(row))
    for i in FRAMES:
        work = {t: sum(r["calls"] for r in rows if r["part"] == t and r["picture"] == i) for t in FUNCTIONS}
        require(all(work[k] for k in ("vs", "fs", "state", "run")), f"missing draw work at {i}")
        if load == "textures":
            require(min(work[k] for k in ("load", "palette", "texture")) >= 256, f"missing palette work at {i}")
        if load == "geometry":
            require(work["scan"] and work["transform"], f"missing geometry at {i}")
        if load == "transfer":
            require(work["transfer"] == 8 and work["flush"], f"expected eight block transfers at {i}")
        if load == "upload":
            require(work["flush"] >= 20, f"missing vertex batches at {i}")
    if meminfo:
        require(all(any(r["part"] == key for r in rows) for key in MEMINFO), "missing memory tracking scope")
        transfer_work(rows)
    return rows


def report(folder):
    info = json.loads((folder / "scopes.json").read_text())
    for name in info["loads"]:
        rows = read(folder / (name + ".csv"), name, info.get("meminfo", False))
        print(f"\n### {name}\n")
        print("| Part | Parent | Pictures | Calls | Bytes hashed | Instructions | Memory | Peak instructions | Mean / peak CPU ms |")
        print("|---|---|---|---:|---:|---:|---:|---:|---:|")
        for part, parent in sorted({(r["part"], r["parent"]) for r in rows}):
            for interval, label in zip(INTERVALS, ("1", "2–16")):
                group = {r["picture"]: r for r in rows if r["part"] == part and r["parent"] == parent
                         and r["picture"] in interval}
                if not group:
                    continue
                totals = [sum(r[k] for r in group.values()) for k in ("calls", "bytes", "instructions", "memory", "cpu_ns")]
                peak, idx = max((r["instructions"], i) for i, r in group.items())
                slow, frame = max((r["cpu_ns"], i) for i, r in group.items())
                print(f"| {part} | {parent} | {label} | " + " | ".join(f"{n:,}" for n in totals[:-1]) +
                      f" | {peak:,} (#{idx}) | {totals[-1]/len(interval)/1e6:.3f} / {slow/1e6:.3f} (#{frame}) |")
        if info.get("meminfo"):
            rest = transfer_work(rows)
            for interval in INTERVALS:
                work = [rest[i - 1] for i in interval]
                peak, idx = max((rest[i - 1]["instructions"], i) for i in interval)
                print(f"\nPictures {interval[0]}–{interval[-1]} excluding tag and notify, "
                      f"{sum(v['instructions'] for v in work):,} instructions, "
                      f"{sum(v['memory'] for v in work):,} memory operations, peak {peak:,} (#{idx}).")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="action")
    run = sub.add_parser("measure")
    run.add_argument("--qemu", default="qemu-aarch64")
    run.add_argument("--prefix", default="aarch64-linux-gnu-")
    inputs = ["geometry", "draws", "textures"]
    run.add_argument("--only", choices=inputs + ["transfer", "upload", "skin"], nargs="+", default=inputs)
    run.add_argument("--copies", action="store_true", help="also track block transfers and GLES flushes")
    run.add_argument("--meminfo", action="store_true", help="separate memory tracking on --only transfer")
    for key in ("binary", "plugin", "control", "loads", "out", "audit"):
        run.add_argument("--" + key, type=lambda s: Path(s).resolve(), required=key != "audit")
    sub.add_parser("report").add_argument("out", type=Path)
    args = parser.parse_args()
    if args.action == "measure":
        require(len(set(args.only)) == len(args.only), "duplicate load")
        require(not args.meminfo or args.only == ["transfer"], "--meminfo needs --only transfer")
        baseline = collect([args.control], args.only)
        manifest = dict(binary=sha(args.binary), plugin=sha(args.plugin), loads={})
        if args.audit:
            manifest["audit"] = verify_record(args.audit, manifest["binary"], args.control, args.only)
        args.out.mkdir(parents=True)
        args.graphics = "gles"
        copies = args.copies or bool({"transfer", "upload"} & set(args.only))
        if args.meminfo:
            manifest["meminfo"] = True
        args.plugin = f"{args.plugin},{options(args.binary, args.prefix, copies, args.meminfo)}"
        for name, builds in baseline.items():
            inputs = builds[args.control.name][0]["inputs"]
            elf = args.loads / (name + ".elf")
            require(inputs == dict(elf=sha(elf), graphics="gles", config=sha(CONFIG)), "different inputs")
            manifest["loads"][name] = inputs
            path = args.out / (name + ".csv")
            invoke(args, name, "scopes", [elf], plugin=path, symbols=True)
            read(path, name, args.meminfo)
        (args.out / "scopes.json").write_text(json.dumps(manifest, indent=2) + "\n")
    report(args.out)


if __name__ == "__main__":
    main()
