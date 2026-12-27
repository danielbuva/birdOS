#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use PPSSPP's own reference files and ARM64 CPU tests from the same source archive."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

# Kept explicit so a missing PRX or missing expected output fails the run.
TESTS = {
    "cpu/cpu_alu": "allegrex_encodings cpu_alu cpu_branch cpu_branch2 cpu_div shift_encodings",
    "cpu/lsu": "lsu llsc",
    "cpu/fpu": "denormal fcr fpu fpu_nan rounding roundmode",
    "cpu/vfpu": "callout colors convert convert_scaled exact fcr31 gum matrix minmax minmax_tie "
                "minmax_zero nan_gen overlap overlap_vcrsp prefix_branch prefix_consume prefix_ctrl "
                "prefix_lanes prefix_load prefix_sat prefix_unpack prefixes signed_zero specials "
                "vavg vbranch vector vfim vregs",
    "gpu/displaylist": "state",
    "gpu/vertices": "carry colors morph texcoords",
    "gpu/commands": "basic blend cull",
    "gpu/primitives": "indices rectangles triangles",
    "gpu/clut": "address masks offset shifts",
    "gpu/textures": "mipinvalid mipmap mipunset rotate size",
    "audio/sascore": "adsrcurve getheight keyoff keyon noise outputmode pause pcm setadsr",
    "threads/threads": "change refer",
}
UNIT = ["Arm64Emitter", "VertexJit", "IRPassSimplify", "CPUEquivalence", "CPURoundingMode", "VFPUDotJit"]
UNIT += ["BoundingBoxFast", "DepthRaster", "QuickTexHash", "GEMath", "VFPUDot", "ColorConv"]
BRANCH_TESTS = {
    "cpu/cpu_alu": "branch_link_ra",
    "cpu/delayslot": "branch",
    "cpu/jump": "unaligned",
    "cpu/icache": "icache",
    "cpu/fpu": "fpu_branch fpu_branch_hazard",
    "cpu/vfpu": "vbranch_hazard",
    "cpu/lsu": "cacheop",
}


def signature(root, cases, config, rows, log):
    # The test driver prints full paths and elapsed times. Normalize only
    # the source directory in the verbose log and drop the TSV time column.
    if any(len(r) != 4 for r in rows) or [Path(r[0]) for r in rows] != cases:
        raise ValueError("missing, reordered or malformed test results")
    inputs = hashlib.sha256(config.read_bytes())
    for case in cases:
        for path in (case, case.with_suffix(".expected"), case.with_suffix(".expected.bmp")):
            if path.is_file():
                inputs.update(path.relative_to(root).as_posix().encode())
                inputs.update(hashlib.sha256(path.read_bytes()).digest())
    transcript = log.read_bytes().replace(os.fsencode(root) + b"/", b"pspautotests/")
    return {
        "inputs": inputs.hexdigest(),
        "status": [[str(path.relative_to(root)), r[1], int(r[3])] for path, r in zip(cases, rows)],
        "verbose": hashlib.sha256(transcript).hexdigest(),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("src", type=Path)
    p.add_argument("build", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--qemu", default="qemu-aarch64")
    p.add_argument("--control", type=Path, help="also require identical status and full comparison output")
    p.add_argument("--branches-only", action="store_true", help="run only eight additional branch and cache PRXs")
    args = p.parse_args()
    config = Path(__file__).resolve().with_name("bird.ini")
    root = args.src.resolve() / "pspautotests"
    build = args.build.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    tests = BRANCH_TESTS if args.branches_only else TESTS
    cases = [root / "tests" / folder / (name + ".prx")
             for folder, group in tests.items() for name in group.split()]
    for case in cases:
        if not case.is_file() or not case.with_suffix(".expected").is_file():
            raise FileNotFoundError(case)
    prefix = [args.qemu, "-cpu", "cortex-a53"]
    if not args.branches_only:
        with (out / "unit.log").open("xb") as log:
            unit = subprocess.run([*prefix, build / "PPSSPPUnitTest", *UNIT],
                                  cwd=build, stdout=log, stderr=subprocess.STDOUT, timeout=3600,
                                  env=dict(os.environ, PPSSPP_CPUFUZZ_STRICT="1"))
        unit_log = (out / "unit.log").read_text(errors="replace")
        print(f"unit exit {unit.returncode}", end=", ")
        if (unit.returncode or any(f"**** Running test {name} ****" not in unit_log for name in UNIT)
                or f"{len(UNIT)} tests passed." not in unit_log):
            raise SystemExit(2)
    results = out / "tests.tsv"
    with (out / "tests.log").open("xb") as log, tempfile.TemporaryDirectory(dir=out) as stick:
        suite = subprocess.run([*prefix, build / "PPSSPPHeadless", "--cpu=jit", "--graphics=software",
                                f"--appendconfig={config}", "--compare", "--verbose", "--max-mse=0", "--timeout-emulated=15",
                                f"--root={root}", f"--memstick={stick}", f"--results={results}", *cases],
                               cwd=build, stdout=log, stderr=subprocess.STDOUT, timeout=3600)
    rows = [line.split("\t") for line in results.read_text().splitlines()]
    record = signature(root, cases, config, rows, out / "tests.log")
    (out / "suite.json").write_text(json.dumps(record, indent=1) + "\n")
    failed = [name for name, status, shader_errors in record["status"] if status != "ok" or shader_errors]
    print(f"pspautotests {len(rows) - len(failed)}/{len(cases)}")
    if failed:
        print(*failed, sep="\n")
    if suite.returncode != int(bool(failed)):
        raise SystemExit(2)
    if args.control:
        before = json.loads((args.control / "suite.json").read_text())
        changed = [key for key in record if record[key] != before[key]]
        if changed:
            print("Changed from control:", ", ".join(changed))
            raise SystemExit(2)
        print("Identical inputs, status and full comparison output")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
