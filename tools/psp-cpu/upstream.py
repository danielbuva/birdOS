#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use PPSSPP's own reference files and ARM64 CPU tests from the same source archive."""
import argparse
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
}
UNIT = ["Arm64Emitter", "VertexJit", "IRPassSimplify", "CPUEquivalence", "CPURoundingMode", "VFPUDotJit"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("src", type=Path)
    p.add_argument("build", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--qemu", default="qemu-aarch64")
    args = p.parse_args()
    config = Path(__file__).resolve().with_name("bird.ini")
    root = args.src.resolve() / "pspautotests"
    build = args.build.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    cases = [root / "tests" / folder / (name + ".prx")
             for folder, group in TESTS.items() for name in group.split()]
    for case in cases:
        if not case.is_file() or not case.with_suffix(".expected").is_file():
            raise FileNotFoundError(case)
    prefix = [args.qemu, "-cpu", "cortex-a53"]
    with (out / "unit.log").open("xb") as log:
        unit = subprocess.run([*prefix, build / "PPSSPPUnitTest", *UNIT],
                              cwd=build, stdout=log, stderr=subprocess.STDOUT, timeout=3600,
                              env=dict(os.environ, PPSSPP_CPUFUZZ_STRICT="1"))
    results = out / "tests.tsv"
    with (out / "tests.log").open("xb") as log, tempfile.TemporaryDirectory(dir=out) as stick:
        suite = subprocess.run([*prefix, build / "PPSSPPHeadless", "--cpu=jit", "--graphics=software",
                                f"--appendconfig={config}", "--compare", "--max-mse=0", "--timeout-emulated=15",
                                f"--root={root}", f"--memstick={stick}", f"--results={results}", *cases],
                               cwd=build, stdout=log, stderr=subprocess.STDOUT, timeout=3600)
    rows = [line.split("\t") for line in results.read_text().splitlines()]
    failed = [r[0] for r in rows if r[1] != "ok" or int(r[3])]
    print(f"unit exit {unit.returncode}, pspautotests {len(rows) - len(failed)}/{len(cases)}")
    if failed:
        print(*failed, sep="\n")
    if unit.returncode or suite.returncode or failed or [Path(r[0]) for r in rows] != cases:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
