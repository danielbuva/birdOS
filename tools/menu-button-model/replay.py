#!/usr/bin/env python3
"""The real controls, bird-fixed-controls.c, and `step` in model.blood through the same random presses in a game.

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
# What replay.c has its own of: these ask Linux or start a program.
OWN = """run_brightness run_volume light_menu run_exit run_emergency run_switch run_clip change_dpad say_twice menu_down
    sys_faccessat find_player tell_player""".split()


def main():
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--runs", type=int, default=300)
    ask.add_argument("--seed", type=int, default=1)
    args = ask.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        top = Path(folder)
        source = (ROOT/"kernel/rocknix/stock-root/bird-fixed-controls.c").read_text()
        for name in OWN:
            source, n = re.subn(rf"^(static [a-z ]*{name}\([^{{;]*\)) \{{.*?^\}}", r"\1;", source, count=1, flags=re.M | re.S)
            if n != 1:
                sys.exit(f"bird-fixed-controls.c has no {name}")
        (top/"controls.inc").write_text(source)
        subprocess.run(["cc", "-std=gnu11", "-O1", "-w", "-I", top, "-I", ROOT/"launcher", "-I", ROOT/"kernel/rocknix/stock-root",
                        HERE/"replay.c", "-o", top/"controls"], check=True)
        model = top/"model"
        shutil.copytree(HERE, model, ignore=shutil.ignore_patterns(".blood", "*_tests.blood", "replay.*"))
        with (model/"replay_tests.blood").open("w") as tests:
            subprocess.run([top/"controls", str(args.runs), str(args.seed)], stdout=tests, check=True)
        done = subprocess.run(["blood", "test", "--show-output", "--timeout=580"], cwd=model, text=True, capture_output=True)
        said = (done.stdout + done.stderr).splitlines()
        end = [line for line in said if "executed=" in line][-1:] or said[-40:]
        print("\n".join([line for line in said if "assert failed" in line][:8] + end))
        if done.returncode and os.environ.get("KEEP"):
            shutil.copy(model/"replay_tests.blood", os.environ["KEEP"])
    return done.returncode


if __name__ == "__main__":
    sys.exit(main())
