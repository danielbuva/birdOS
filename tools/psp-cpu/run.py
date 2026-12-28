#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run bounded homebrew loads in private headless processes."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

LOADS = ("integer", "vector", "skin", "draws", "textures", "sas", "calls", "geometry", "vag", "atrac")
CHOICES = LOADS + ("transfer", "upload", "sprites", "limits")
FRAMES = range(1, 17)
FIELDS = ("picture", "sound", "ram", "vram", "scratch", "gpr", "fpr", "vfpu", "prefix", "control")
SIZES = dict(picture=480 * 272 * 4, vram=2 << 20, scratch=16384, gpr=128,
             fpr=128, vfpu=512, prefix=64, control=24)
PARTS = ("other", "block", "fixed", "compile", "vertex", "skin", "transform", "draw", "state", "mix", "render", "dot", "multi",
         "texture", "palette", "sas", "voice", "syscall",
         "interpret", "quad", "ir", "kernel_load", "kernel_store",
         "bounds", "software", "project", "clip", "flush", "submit",
         "texhash", "cluthash", "depth", "vag")
EVENTS = ("empty", "through", "simple", "flat", "clipped", "fallback")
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
        for kind, size in SIZES.items():
            require(row[kind][0] == size, f"truncated {kind} on picture {i}")
        require(row["sound"][0] % 8 == 0 and row["active"], f"bad stereo signal {i}")
        require(row["ram"][0] in (32 << 20, 64 << 20), f"bad memory {i}")
    for part in ("picture", "sound"):
        require(len({r[part][1] for r in records.values()}) == len(FRAMES), f"repeated {part} buffer")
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
        reader = csv.DictReader(f)
        require(reader.fieldnames == "picture thread tid emu part insns mem_ops cpu_ns calls".split(),
                "bad counter columns")
        rows = list(reader)
    seen = set()
    threads = {}
    for r in rows:
        for k in r.keys() - {"part"}:
            r[k] = int(r[k])
        key = r["picture"], r["thread"], r["part"]
        require(key not in seen and key[0] in FRAMES and key[2] in PARTS + EVENTS, str(key))
        seen.add(key)
        require(0 <= r["mem_ops"] <= r["insns"] and (r["insns"] > 0 or r["calls"] > 0) and
                r["cpu_ns"] >= 0 and r["calls"] >= 0, str(key))
        require(key[2] not in EVENTS or (r["insns"] == r["cpu_ns"] == 0), f"event has work {key}")
        identity = r["tid"], r["emu"]
        require(r["emu"] in (0, 1) and r["tid"] > 0 and r["thread"] >= 0 and
                identity == threads.setdefault(r["thread"], identity), f"bad thread {key}")
    require(sum(emu for _, emu in threads.values()) == 1, "ambiguous emulation thread")
    for i in FRAMES:
        emu = [r for r in rows if r["picture"] == i and r["emu"]]
        require(len({r["thread"] for r in emu}) == 1, f"no unique emulation thread {i}")
        require({"block", "mix", "draw", "vertex"} <= {r["part"] for r in emu},
                f"missing ARM64, mixer or graphics work {i}")
    require(any(r["emu"] and r["picture"] == 1 and r["part"] == "compile" for r in rows),
            "no first-picture translation measured")
    return rows


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def vag_probe(binary):
    # Same AArch64 MOVZ XZR marker as profile/count.c. A missing decoder
    # row on the software renderer must not look like a basic --probe run.
    opcode = 0xd280001f | ((0xb100 + PARTS.index("vag")) << 5)
    return opcode.to_bytes(4, "little") in binary.read_bytes()


def check_activity(rows, name, graphics, sas_vag=0, expect_decoder=False):
    # The synthetic work must actually reach the relevant emulator code.
    require(sas_vag == 0 or (name == "sas" and sas_vag == 16), "unexpected SAS input")
    detailed = any(r["part"] in ("bounds", "flush", "submit", "vag") for r in rows)
    for i in FRAMES:
        calls = {k: sum(r["calls"] for r in rows if r["picture"] == i and r["part"] == k)
                 for k in ("sas", "voice", "syscall", "texture", "palette",
                           "vag", "bounds", "software", "submit", "project", "vertex", *EVENTS)}
        if name in ("sas", "vag"):
            require(calls["sas"] == 1 and calls["voice"] == 32, f"missing SAS voices {i}: {calls}")
            if detailed or expect_decoder:
                expected = 32 if name == "vag" else sas_vag
                require(calls["vag"] == expected, f"expected {expected} VAG decodes at {i}: {calls}")
        if detailed and graphics == "gles":
            require(sum(calls[k] for k in EVENTS if k != "empty") == calls["software"],
                    f"unexplained software transform {i}: {calls}")
            if name == "geometry":
                require(calls["bounds"] and calls["flat"] and calls["submit"],
                        f"missing geometry work {i}: {calls}")
        if name == "textures" and graphics == "gles":
            require(min(calls["texture"], calls["palette"]) >= 256, f"missing texture switches {i}: {calls}")
        if name == "upload" and graphics == "gles":
            strips = 36 if i == 12 else 24
            require(calls["vertex"] >= strips and (not detailed or calls["submit"] >= strips),
                    f"missing weighted strips {i}: {calls}")
        if name == "sprites" and graphics == "gles" and detailed:
            batches = 16 if i == 12 else 8
            require(calls["through"] == calls["submit"] == batches + 1 and calls["project"] == batches,
                    f"missing sprite batches or clear at {i}: {calls}")
        if name == "limits" and graphics == "gles" and detailed:
            # SubmitPrim recursively splits a 32,770-corner draw into two.
            split = int(i in (11, 12))
            require(calls["through"] == calls["project"] == 5 + split and calls["simple"] == 1 and
                    calls["submit"] == 6 + 2 * split, f"wrong rectangle split at {i}: {calls}")
        if name == "calls":
            require(calls["syscall"] >= 2048, f"missing syscall dispatches {i}: {calls}")


def invoke(args, name, label, files, flags=(), plugin=None, symbols=False, **env):
    prefix = [args.qemu, "-cpu", "cortex-a53"]
    if symbols:
        prefix.extend(["-d", "plugin", "-D", os.devnull])
    if plugin:
        prefix.extend(["-plugin", f"{args.plugin},out={plugin}"])
    output = args.out / (name + "-" + label + ".log")
    with tempfile.TemporaryDirectory(dir=args.out) as stick, output.open("xb") as log:
        settings = {k: v for k, v in os.environ.items() if not k.startswith("BIRD_")}
        settings.update(env, HOME=stick, XDG_CONFIG_HOME=stick, XDG_CACHE_HOME=stick)
        if args.graphics == "gles":
            settings.update(EGL_PLATFORM="surfaceless", LIBGL_ALWAYS_SOFTWARE="1", GALLIUM_DRIVER="softpipe")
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
        original = read_checks((args.control / (name + "-check.log")).read_text(errors="replace"))
        require(original == prev["check"], "control does not match its captured samples")
        diff = differences(prev["check"], check)
        require(not diff, f"{name}: mismatches {diff[:10]}")
    if args.faults and name == "integer":
        for fault in FIELDS:
            bad = read_checks(invoke(args, name, fault, files, BIRD_CHECK="1", BIRD_FAULT=fault))
            diff = differences(check, bad)
            require(diff == [(3, fault)], f"fault {fault}: {diff[:10]}")
    if args.check_only:
        return
    counts = args.out / (name + ".csv")
    read_times(invoke(args, name, "profile", files, plugin=counts, BIRD_MEASURE="1"))
    # The mixed SAS ELF imports both setters. Legacy --pcm imports only
    # the PCM setter. Keep the input identity independent of the counts.
    sas_vag = 16 if name == "sas" and b"__sceSasSetVoice\0" in files[0].read_bytes() else 0
    expect_decoder = name in ("sas", "vag") and vag_probe(args.binary)
    check_activity(read_counts(counts), name, args.graphics, sas_vag, expect_decoder)
    times = [read_times(invoke(args, name, f"time{n}", files, BIRD_MEASURE="1"))
             for n in range(args.repeat)]
    result = dict(inputs=inputs, binary=sha(args.binary), check=check, times=times)
    if name == "sas":
        result["sas_vag"] = sas_vag
    if expect_decoder:
        result["expect_decoder"] = True
    (args.out / (name + ".json")).write_text(json.dumps(result, indent=1) + "\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--qemu", default="qemu-aarch64")
    for arg in ("binary", "loads", "plugin", "out", "control"):
        p.add_argument("--" + arg, type=lambda s: Path(s).resolve(), required=arg not in ("plugin", "control"))
    p.add_argument("--graphics", choices=["gles", "software"], default="gles")
    p.add_argument("--repeat", type=int, default=3)
    p.add_argument("--faults", action="store_true")
    p.add_argument("--check-only", action="store_true", help="only repeat captures against --control")
    p.add_argument("--only", choices=CHOICES, nargs="+", default=LOADS)
    args = p.parse_args()
    require(args.repeat >= 1, "need a timing run")
    if args.check_only and not args.control:
        p.error("--check-only needs --control")
    if not args.check_only and not args.plugin:
        p.error("measurement needs --plugin")
    if args.faults and "integer" not in args.only:
        p.error("--faults needs the integer load")
    args.out.mkdir(parents=True, exist_ok=True)
    for name in args.only:
        run(args, name)


if __name__ == "__main__":
    main()
