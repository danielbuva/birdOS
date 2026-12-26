#!/usr/bin/env python3
"""The real menu, launcher/bird-launcher.c, and light.blood through the same random hours.

usage: light-replay.py [--runs N] [--seed N]    needs Blood and clang; seconds"""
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
    ask.add_argument("--runs", type=int, default=300)
    ask.add_argument("--seed", type=int, default=1)
    args = ask.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        top = Path(folder)
        host = (TESTS/"menu-dim-host.c").read_text()
        for old, new in (("\nint main(void)", "\nint tests_main(void)"), ('"../../../launcher/', f'"{ROOT}/launcher/'),
                         ('        if (ends(path, "axp20x-usb/online")) return USB;', """
        if (ends(path, "bird-data/Bird/state/screensaver")) return saver_on ? SAVER_SETTING : -ENOENT;
        if (ends(path, "axp20x-usb/online")) return USB;"""),
                         ("    if (n == 63 && a0 == USB)", """
    if (n == 63 && a0 == SAVER_SETTING) return give("on", (char *)a1, (u64)a2);
    if (n == 63 && a0 == USB)"""), ("USB, STANDBY };", "USB, STANDBY, SAVER_SETTING };\nstatic int saver_on;")):
            if old not in host:
                sys.exit(f"menu-dim-host.c has changed: {old!r}")
            host = host.replace(old, new)
        (top/"dim-host.inc").write_text(host)
        subprocess.run([sys.executable, "-B", TESTS/"made-up-library.py", top/"made-up.h", top/"same.catalog"], check=True)
        subprocess.run(["clang", "-std=c11", "-O1", "-w", f'-DBIRD_CATALOG_HEADER="{top}/made-up.h"', "-I", top, "-I", TESTS,
                        "-I", ROOT/"launcher", HERE/"light-replay.c", "-o", top/"menu"], check=True)
        model = top/"model"
        model.mkdir()
        for name in ("light.blood", "package.blood", "package.lock"):
            shutil.copy(HERE/name, model)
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
