#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare every result with a full inline redraw from a reference build."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys


MODES = {
    "whole": dict(DS_HOST_CORES=1, DS_GX_THREAD=0),
    "fwd": dict(DS_HOST_CORES=1, DS_GX_THREAD=0, DS_DEBUG_R3D_BINS="fwd"),
    "each": dict(DS_HOST_CORES=1, DS_GX_THREAD=0, DS_DEBUG_R3D_BINS="each"),
    "geometry": dict(DS_HOST_CORES=1, DS_GX_THREAD=1),
    "pool1": dict(DS_HOST_CORES=1, DS_R3D_BANDS=1, DS_GX_THREAD=0),
    "pool3": dict(DS_HOST_CORES=4, DS_R3D_BANDS=3, DS_GX_THREAD=1, DS_2D_BWORKER=1),
}


def check_bins(log):
    """Require evidence that the renderer actually used the requested bin walk."""
    seen = 0
    for line in log.splitlines():
        if not line.startswith(b"[bins]"):
            continue
        fields = line.split()
        if (len(fields) != 12 or fields[1] != b"frame" or
                not all(v.isdigit() for v in fields[2:])):
            raise SystemExit(f"Malformed raster bin record {line!r}")
        cuts = [int(v) for v in fields[3:]]
        if cuts[0] or cuts[-1] != 192 or cuts != sorted(cuts):
            raise SystemExit(f"Invalid raster bin cuts {cuts}")
        seen += len(set(cuts)) > 2
    if not seen:
        raise SystemExit("No picture was split into multiple raster bins")
    return seen


def run(args, build, mode, command, lines, redraw=False):
    env = {k: v for k, v in os.environ.items() if not k.startswith("DS_")}
    env.update({k: str(v) for k, v in MODES[mode].items()})
    if redraw:
        env["DS_3D_KEEP"] = "0"
    if command[0] == "texture_cases":
        env["DS_TEXCACHE_VERIFY"] = "1"
    trace = command[0] == "render3d_scenes" and mode in ("each", "fwd")
    if trace:
        env["DS_DEBUG_R3D_BINS_LOG"] = "1"
    process = subprocess.run([*args.runner, build / "tests" / command[0], *map(str, command[1:])],
                             env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE if trace else None)
    if trace:
        for line in process.stderr.splitlines():
            if not line.startswith(b"[bins]"):
                print(line.decode(errors="replace"), file=sys.stderr)
    process.check_returncode()
    if trace:
        check_bins(process.stderr)
    pixels = command[-1] == "--pixels"
    rows = process.stdout if pixels else process.stdout.splitlines()
    label = f"{build} {mode} {' '.join(map(str, command))}"
    if len(rows) != lines:
        unit = "bytes" if pixels else "lines"
        raise SystemExit(f"{label} printed {len(rows)} {unit}, expected {lines}")
    if command[0] == "test_gpu" and rows != [b"gpu: ok"]:
        raise SystemExit(f"{label} did not report success")
    print(label, lines, hashlib.sha256(process.stdout).hexdigest()[:16], flush=True)
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference", type=Path, help="control CMake build folder")
    p.add_argument("builds", type=Path, nargs="+", help="CMake build folders to check, including control")
    p.add_argument("--qemu", help="path to qemu-aarch64 (set QEMU_LD_PREFIX for dynamic binaries)")
    p.add_argument("--first", type=int, default=1)
    p.add_argument("--seeds", type=int, default=200)
    p.add_argument("--again", type=int, default=14)
    p.add_argument("--modes", nargs="+", choices=MODES, default=list(MODES))
    suite = p.add_mutually_exclusive_group()
    suite.add_argument("--switch-checks", action="store_true",
                       help="run just test_gpu, render3d_scenes and again_scenes")
    suite.add_argument("--extra", action="store_true", help="also compare kernel, geometry and 2D results")
    args = p.parse_args()
    if min(args.seeds, args.again, args.first) <= 0:
        p.error("use positive seed counts and first seed")
    args.runner = [args.qemu] if args.qemu else []
    tests = [
        (("test_gpu",), 1),
        (("render3d_scenes", args.first, args.seeds), args.seeds * 6),
        (("again_scenes", args.first, args.again), args.again * 90),
    ]
    if not args.switch_checks:
        tests.extend([(("raster_cost", 4, shape), 4) for shape in ("short", "long")])
    checks = [(cmd, lines, args.modes) for cmd, lines in tests]
    if args.extra:
        for shape in ("short", "long"):
            checks.append((("varied_cost", 24, shape, "--pixels"), 24 * 256 * 192 * 4, args.modes))
        # Direct calls. Varying the number of band workers would only
        # repeat the same work. test_gpu3d includes its own threaded test.
        extra = [
            (("test_gpu3d",), 2),
            (("test_kernels",), 1),
            (("texture_cases",), 1),
            (("geometry_cost", 4, "short"), 4),
            (("geometry_cost", 4, "long"), 4),
            (("geometry_cost", 4, "strip"), 4),
            (("geometry_cost", 4, "wide"), 4),
            (("layers_cost", 4), 8),
            (("display_cost", 64), 1),
            (("layers_cost", 1200, 0, 7305), 2400),
        ]
        checks.extend((cmd, lines, ["whole"]) for cmd, lines in extra)
    for cmd, lines, modes in checks:
        expected = run(args, args.reference, "whole", cmd, lines, redraw=True)
        for build in args.builds:
            for mode in modes:
                actual = run(args, build, mode, cmd, lines)
                if actual != expected:
                    i = next(i for i, row in enumerate(actual) if row != expected[i])
                    unit = "byte" if cmd[-1] == "--pixels" else "line"
                    raise SystemExit(f"{build} {mode} {cmd[0]} {unit} {i+1} differs\n"
                                     f"expected {expected[i]!r}\nreceived {actual[i]!r}")


if __name__ == "__main__":
    main()
