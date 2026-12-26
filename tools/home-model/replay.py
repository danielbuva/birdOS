#!/usr/bin/env python3
"""The real menu, launcher/bird-launcher.c, and `step` in model.blood through the same random presses on Home.

usage: replay.py [--runs N] [--seed N]    needs Blood and clang; a minute"""
# SPDX-License-Identifier: GPL-2.0-or-later
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TESTS = ROOT/"kernel/rocknix/tests"


def main():
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--runs", type=int, default=200)
    ask.add_argument("--seed", type=int, default=1)
    args = ask.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        top = Path(folder)
        host = (TESTS/"launcher-runtime-host.c").read_text()
        for old, new in (("\nlong bird_test_syscall6(", "\nstatic long host_syscall6("), ("\nint main(void)", "\nint tests_main(void)"),
                         ('"../../../launcher/', f'"{ROOT}/launcher/')):
            if old not in host:
                sys.exit(f"launcher-runtime-host.c has changed: {old!r}")
            host = host.replace(old, new)
        (top/"host.inc").write_text(host)
        subprocess.run([sys.executable, "-B", TESTS/"made-up-library.py", top/"made-up.h", top/"same.catalog"], check=True)
        subprocess.run(["clang", "-std=c11", "-O1", "-w", f'-DBIRD_CATALOG_HEADER="{top}/made-up.h"', "-I", top, "-I", TESTS,
                        "-I", ROOT/"launcher", HERE/"replay.c", "-o", top/"menu"], check=True)
        model = top/"model"
        shutil.copytree(HERE, model, ignore=shutil.ignore_patterns(".blood", "*_tests.blood", "replay.*"))
        with (model/"replay_tests.blood").open("w") as tests:
            subprocess.run([top/"menu", str(args.runs), str(args.seed)], stdout=tests, stderr=subprocess.DEVNULL, check=True)
        done = subprocess.run(["blood", "test", "--show-output", "--timeout=580"], cwd=model, text=True, capture_output=True)
        said = (done.stdout + done.stderr).splitlines()
        end = [line for line in said if "executed=" in line][-1:] or said[-40:]
        print("\n".join([line for line in said if "assert failed" in line][:8] + end))
        if done.returncode and os.environ.get("KEEP"):
            shutil.copy(model/"replay_tests.blood", os.environ["KEEP"])
    return done.returncode


if __name__ == "__main__":
    sys.exit(main())
