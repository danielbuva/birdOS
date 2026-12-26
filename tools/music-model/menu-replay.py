#!/usr/bin/env python3
"""The real bird-chime (tools/system/bird-chime.c) and menu.blood through the same random events.

usage: menu-replay.py [--runs N] [--seed N]    needs Linux, Blood, clang and libpulse's headers; seconds"""
# SPDX-License-Identifier: GPL-2.0-or-later
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def main():
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--runs", type=int, default=300)
    ask.add_argument("--seed", type=int, default=1)
    args = ask.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        top = Path(folder)
        for name in ("storage/bird-data/Bird/state", "storage/bird-data/Bird/music", "run/bird", "proc/123", "model"):
            (top/name).mkdir(parents=True)
        player = top/"player"
        player.write_text("#!/bin/sh\nexec sleep 100\n")
        player.chmod(0o755)
        subprocess.run(["clang", "-std=gnu11", "-O1", "-w", f'-DROOT="{top}"', f'-DPROCESSES="{top}/proc"', f'-DPLAYER="{player}"',
                        f'-DMIXER="{top}/no-mixer"', f'-DADDRESS="chime-model-{os.getpid()}"', HERE/"menu-replay.c",
                        "-o", top/"chime"], check=True)
        model = top/"model"
        for name in ("menu.blood", "package.blood", "package.lock"):
            shutil.copy(HERE/name, model)
        with (model/"replay_tests.blood").open("w") as tests:
            subprocess.run([top/"chime", str(args.runs), str(args.seed)], stdout=tests, check=True)
        done = subprocess.run(["blood", "test", "--show-output", "--timeout=580"], cwd=model, text=True, capture_output=True)
        said = (done.stdout + done.stderr).splitlines()
        end = [line for line in said if "executed=" in line][-1:] or said[-40:]
        print("\n".join([line for line in said if "assert failed" in line][:8] + end))
        if done.returncode and os.environ.get("KEEP"):
            shutil.copy(model/"replay_tests.blood", os.environ["KEEP"])
    return done.returncode


if __name__ == "__main__":
    sys.exit(main())
