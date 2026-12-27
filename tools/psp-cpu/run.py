#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the seven known homebrew loads in private headless processes."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

LOADS = ("integer", "vector", "skin", "draws", "textures", "sas", "calls")
FRAMES = range(1, 17)
FIELDS = ("picture", "sound", "ram", "vram", "scratch", "gpr", "fpr", "vfpu", "prefix", "control")
PARTS = ("other", "block", "fixed", "compile", "vertex", "skin", "transform", "draw", "state", "mix", "render", "dot", "multi",
         "texture", "palette", "sas", "voice", "syscall")
CONFIG = Path(__file__).resolve().with_name("bird.ini")


def require(test, reason):
    if not test:
        raise ValueError(reason)


def read_checks(log):
    records = {i: {} for i in FRAMES}
    for line in log.splitlines():
        if line.startswith("BIRD_HASH "):
            _, num, kind, size, digest = line.split()
            row = records[int(num)]
            require(kind in FIELDS and kind not in row, line)
            require(int(size) > 0 and re.fullmatch("[0-9a-f]{32}", digest), line)
            row[kind] = [int(size), digest]
        if line.startswith("BIRD_PCM "):
            _, num, fmt, active = line.split()
            row = records[int(num)]
            require("format" not in row and active in ("0", "1"), line)
            row.update(format=int(fmt), active=int(active))
    for i, row in records.items():
        require(set(row) == set(FIELDS) | {"format", "active"}, f"incomplete picture {i}")
        require(row["picture"][0] == 480 * 272 * 4 and row["sound"][0] % 8 == 0, f"bad AV {i}")
        require(row["ram"][0] >= 32 << 20 and row["vram"][0] == 2 << 20, f"bad memory {i}")
    require(sum(r["active"] for r in records.values()) >= 12, "missing stereo signal")
    require(len({r["picture"][1] for r in records.values()}) >= 8, "static pictures")
    return list(records.values())


def differences(before, after):
    require(len(before) == len(after) == len(FRAMES), "wrong picture count")
    return [(i, k) for i, a, b in zip(FRAMES, before, after)
            for k in (*FIELDS, "format", "active") if a[k] != b[k]]


def read_times(log):
    rows = [[int(v) for v in line.split()[1:]] for line in log.splitlines()
            if line.startswith("BIRD_TIME ")]
    require([r[0] for r in rows] == list(FRAMES), "missing or duplicate picture time")
    require(all(len(r) == 3 and min(r[1:]) > 0 for r in rows), "bad time")
    return [r[1:] for r in rows]


def read_counts(path):
    with path.open() as f:
        rows = list(csv.DictReader(f))
    seen = set()
    for r in rows:
        for k in r.keys() - {"part"}:
            r[k] = int(r[k])
        key = r["picture"], r["thread"], r["part"]
        require(key not in seen and key[0] in FRAMES and key[2] in PARTS, str(key))
        seen.add(key)
        require(0 <= r["mem_ops"] <= r["insns"] and r["cpu_ns"] >= 0, str(key))
    for i in FRAMES:
        emu = [r for r in rows if r["picture"] == i and r["emu"]]
        require(len({r["thread"] for r in emu}) == 1, f"no unique emulation thread {i}")
        require({"block", "mix", "draw", "vertex"} <= {r["part"] for r in emu},
                f"missing ARM64, mixer or graphics work {i}")
    require(any(r["part"] == "compile" for r in rows), "no translation measured")
    return rows


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def invoke(args, name, label, files, flags=(), plugin=None, **env):
    prefix = [args.qemu, "-cpu", "cortex-a53"]
    if plugin:
        prefix.extend(["-plugin", f"{args.plugin},out={plugin}"])
    output = args.out / (name + "-" + label + ".log")
    with tempfile.TemporaryDirectory(dir=args.out) as stick, output.open("xb") as log:
        settings = {k: v for k, v in os.environ.items() if not k.startswith("BIRD_")}
        settings.update(env, HOME=stick, XDG_CONFIG_HOME=stick, XDG_CACHE_HOME=stick)
        command = [*prefix, args.binary, "--cpu=jit", "--graphics=" + args.graphics,
                   f"--appendconfig={CONFIG}", "--memstick=" + stick, "--timeout-emulated=10", *flags, *files]
        print(name, label, flush=True)
        result = subprocess.run(command, env=settings, cwd=args.binary.parent,
                                stdout=log, stderr=subprocess.STDOUT, timeout=1800)
    require(result.returncode == 0, f"exit {result.returncode}, see {output}")
    return output.read_text(errors="replace")


def run(args, name):
    files = [args.loads / (name + ".elf")]
    inputs = {"elf": sha(files[0]), "graphics": args.graphics, "config": sha(CONFIG)}
    check = read_checks(invoke(args, name, "check", files, BIRD_CHECK="1"))
    if args.control:
        prev = json.loads((args.control / (name + ".json")).read_text())
        require(prev["inputs"] == inputs, "different inputs")
        diff = differences(prev["check"], check)
        require(not diff, f"{name}: mismatches {diff[:10]}")
    if args.faults and name == "integer":
        for fault in FIELDS:
            bad = read_checks(invoke(args, name, fault, files, BIRD_CHECK="1", BIRD_FAULT=fault))
            diff = differences(check, bad)
            require(diff == [(3, fault)], f"fault {fault}: {diff[:10]}")
    counts = args.out / (name + ".csv")
    read_times(invoke(args, name, "profile", files, plugin=counts, BIRD_MEASURE="1"))
    rows = read_counts(counts)
    for i in FRAMES:
        calls = {k: sum(r["calls"] for r in rows if r["picture"] == i and r["part"] == k)
                 for k in ("sas", "voice", "syscall", "texture", "palette")}
        if name == "sas":
            require(calls["sas"] == 1 and calls["voice"] == 32, f"missing SAS voices {i}: {calls}")
        if name == "textures" and args.graphics == "gles":
            require(min(calls["texture"], calls["palette"]) >= 256, f"missing texture switches {i}: {calls}")
        if name == "calls":
            require(calls["syscall"] >= 2048, f"missing syscall dispatches {i}: {calls}")
    times = [read_times(invoke(args, name, f"time{n}", files, BIRD_MEASURE="1"))
             for n in range(args.repeat)]
    result = dict(inputs=inputs, binary=sha(args.binary), check=check, times=times)
    (args.out / (name + ".json")).write_text(json.dumps(result, indent=1) + "\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--qemu", default="qemu-aarch64")
    for arg in ("binary", "loads", "plugin", "out", "control"):
        p.add_argument("--" + arg, type=lambda s: Path(s).resolve(), required=arg != "control")
    p.add_argument("--graphics", choices=["gles", "software"], default="gles")
    p.add_argument("--repeat", type=int, default=3)
    p.add_argument("--faults", action="store_true")
    p.add_argument("--only", choices=LOADS, nargs="+", default=LOADS)
    args = p.parse_args()
    require(args.repeat >= 1, "need a timing run")
    args.out.mkdir(parents=True, exist_ok=True)
    for name in args.only:
        run(args, name)


if __name__ == "__main__":
    main()
