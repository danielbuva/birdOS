#!/usr/bin/env python3
"""The real power service, launcher/bird-powerstate.c, and `step` in model.blood through the same random events.

usage: replay.py [--runs N] [--seed N]    needs Blood and a C compiler; seconds"""
# SPDX-License-Identifier: GPL-2.0-or-later
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def main():
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--runs", type=int, default=300)
    ask.add_argument("--seed", type=int, default=1)
    args = ask.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        top = Path(folder)
        source = (ROOT/"launcher/bird-powerstate.c").read_text()
        source = re.sub(r"^static long syscall6\(.*?^}\n", "", source, count=1, flags=re.M | re.S)
        (top/"worker.inc").write_text(source[:source.index("\n__attribute__((naked")] + "\n")
        subprocess.run(["cc", "-std=gnu11", "-O1", "-w", "-I", top, "-I", ROOT/"launcher", HERE/"replay.c", "-o", top/"power"], check=True)
        model = top/"model"
        shutil.copytree(HERE, model, ignore=shutil.ignore_patterns(".blood", "*_tests.blood", "replay.*"))
        with (model/"replay_tests.blood").open("w") as tests:
            subprocess.run([top/"power", str(args.runs), str(args.seed)], stdout=tests, check=True)
        done = subprocess.run(["blood", "test", "--show-output", "--timeout=580"], cwd=model, text=True, capture_output=True)
        said = (done.stdout + done.stderr).splitlines()
        end = [line for line in said if "executed=" in line][-1:] or said[-40:]
        print("\n".join([line for line in said if "assert failed" in line][:8] + end))
        if done.returncode and os.environ.get("KEEP"):
            shutil.copy(model/"replay_tests.blood", os.environ["KEEP"])
    return done.returncode


if __name__ == "__main__":
    sys.exit(main())
