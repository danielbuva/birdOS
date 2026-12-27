#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the Go installer on synthetic card files, then replay the observations in Blood."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=500)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("provide a positive number of runs")
    result = subprocess.run(
        ["go", "test", "-count=1", "-v", "-run", "^TestInstallerReplay$", "."],
        cwd=HERE.parents[1]/"converter", text=True, capture_output=True,
        env=dict(os.environ, BIRD_REPLAY_RUNS=str(args.runs), BIRD_REPLAY_SEED=str(args.seed)))
    if result.returncode:
        raise SystemExit(result.stdout[-3000:] + result.stderr)
    logs = re.findall(r"^REPLAY ([a-l]+)$", result.stdout, re.M)
    if len(logs) != args.runs or any(len(log) % 8 for log in logs):
        raise SystemExit("missing or incomplete Go history")
    events = [log[i:i+8] for log in logs for i in range(0, len(log), 8)]
    print(f"{len(logs)} histories from seed {args.seed}, {len(events)} operations, "
          f"{sum(e[1]=='b' for e in events)} cuts, {sum(e[1]=='c' for e in events)} pulls, "
          f"{sum(e[1]=='d' for e in events)} refusals")
    print("Cut and pull counts by interruption point", [
        (sum(e[1:3]=="b"+p for e in events), sum(e[1:3]=="c"+p for e in events))
        for p in "bcdefghijkl"])
    with tempfile.TemporaryDirectory(prefix="installer-replay-") as folder:
        dest = Path(folder)
        for name in ("package.blood", "package.lock", "order.blood", "replay.blood"):
            shutil.copyfile(HERE/name, dest/name)
        out = ["namespace converter"]
        # Keep the generated functions small even on long runs.
        for i, log in enumerate(logs):
            if i % 50 == 0:
                out.append(f'test "replay Go from seed {args.seed+i}" {{')
            out.append(f'    assert replay_order("{log}", true)')
            if i % 50 == 49 or i == len(logs)-1:
                out.append("}")
        # Change an observation, never the controls. A half-written card
        # without its mark must be refused. Also try a false success.
        out += ['test "replay refuses changed observations" {',
                '    assert replay_order("abgbbbba", true)',
                '    assert !replay_order("abgbabba", false)',  # no unfinished mark
                '    assert !replay_order("abgbbbaa", false)',  # no registered path
                '    assert replay_order("edaaaaaa", true)',
                '    assert !replay_order("eaaaaaaa", false)', "}"]
        (dest/"logs_tests.blood").write_text("\n".join(out)+"\n")
        subprocess.run(["blood", "pkg", "lock"], cwd=dest, check=True)
        subprocess.run(["blood", "test", "-k", "replay", "--show-output", "--timeout=600"], cwd=dest, check=True)


if __name__ == "__main__":
    main()
