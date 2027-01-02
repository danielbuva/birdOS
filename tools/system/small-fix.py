#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A small change, such as a text or a color, from a commit on main to a signed update file.

usage: small-fix.py OUT NUMBER FOLLOWS KEYS     (the words of release.sh)
       small-fix.py --plan                      only say what it would do

Every check of a release runs. Only waiting and repeating go away: the host tests on GitHub
run beside the build, and release.sh builds just the steps that read a changed file
(changed-steps.py), in the volume pair BIRD_SOURCE_VOLUME, which a whole build left behind.
It stops if the base has changed: that is no small change and needs release.sh alone.

The commit has to be the newest one on main, because GitHub tests a branch's newest commit.
The update file is usable once this has ended well. It gets the end ".untested" until the host
tests of this very commit have passed, and keeps it if they fail. Nothing is published, and
the checks on a handheld come after it (configurator/README.md, "Later builds").
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
IMAGE = "bird-source:2025.02.21"
RUNS = "repos/danielbuva/birdOS/actions/workflows/host-tests.yml"
WAIT = float(os.environ.get("BIRD_SMALL_FIX_WAIT", "20"))   # seconds between two looks at GitHub
LONGEST = 90 * 60


def said(*command):
    done = subprocess.run(command, cwd=REPO, capture_output=True, text=True)
    if done.returncode:
        sys.exit(f"{' '.join(command[:3])}: {done.stderr.strip() or done.returncode}")
    return done.stdout.strip()


def steps_to_run(commit):
    """The steps whose files have changed since the volume's outputs were made, in release.sh's order."""
    spec = importlib.util.spec_from_file_location("changed_steps", HERE/"changed-steps.py")
    steps = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(steps)
    volume = os.environ.get("BIRD_SOURCE_VOLUME") or sys.exit("BIRD_SOURCE_VOLUME names the volume pair of the last build")
    # A mount would make a volume that isn't there.
    said("docker", "volume", "inspect", volume)
    told = said("docker", "run", "--rm", "--network", "none", "-v", volume+":/work:ro", IMAGE, "bash", "-c",
                'cd /work/built && for step; do echo "$step $(cat "$step" 2>/dev/null)"; done', "built", *steps.STEPS)
    built = dict((line.split()+[""])[:2] for line in told.splitlines())
    wanted = {}
    for step in steps.STEPS:
        if not built.get(step):
            wanted[step] = "the volume has no finished one"
        elif files := steps.changed(built[step], commit).get(step):
            wanted[step] = files[0]+(f" and {len(files)-1} more" if files[1:] else "")
    if "base" in wanted:
        sys.exit(f"Not a small change: the base has to be built again ({wanted['base']}). Use release.sh with new volumes.")
    return wanted


def newest_run(commit):
    """The newest run that was asked to test this commit, or None. An hourly run doesn't count: it
    ends well, without a test, when an earlier run has seen the commit, even one that failed."""
    runs = json.loads(said("gh", "api", f"{RUNS}/runs?head_sha={commit}&per_page=100"))["workflow_runs"]
    return max((r for r in runs if r["head_sha"] == commit and r["event"] == "workflow_dispatch"),
               key=lambda r: r["id"], default=None)


def start_tests(commit):
    """The address of this commit's run on GitHub. One that failed is never taken for a new one."""
    run = newest_run(commit)
    if run is None:
        said("gh", "api", "-X", "POST", RUNS+"/dispatches", "-f", "ref=main")
        for _ in range(30):
            time.sleep(WAIT/4)
            if run := newest_run(commit):
                break
        else:
            sys.exit("GitHub did not start the host tests of this commit. Has main moved on?")
    print("host tests:", run["html_url"], flush=True)


def tests_passed(commit):
    began = time.monotonic()
    while (run := newest_run(commit)) and run["status"] != "completed":
        if time.monotonic()-began > LONGEST:
            print("the host tests did not end")
            return False
        time.sleep(WAIT)
    print("host tests:", run and run["conclusion"])
    return bool(run) and run["conclusion"] == "success"


def main(args):
    if args != ["--plan"] and (len(args) != 4 or args[0].startswith("-")):
        sys.exit(__doc__.split("\n\n")[1])
    said("git", "fetch", "-q", "origin", "main")
    commit = said("git", "rev-parse", "HEAD")
    if said("git", "status", "--porcelain", "--untracked-files=no"):
        sys.exit("commit or drop the local changes first")
    if commit != said("git", "rev-parse", "origin/main"):
        sys.exit("this is not the newest commit on main")
    wanted = steps_to_run(commit)
    for step, why in wanted.items():
        print(f"{step:10} {why}")
    print("system     always\nsign       always", flush=True)
    if args == ["--plan"]:
        return 0
    out, number, follows, keys = args
    if list(Path(out).glob(f"*-build{number}.birdupdate*")):
        sys.exit(f"{out} already holds build {number}")
    began = time.monotonic()
    start_tests(commit)
    for first, last in [("fetch", "fetch"), *((step, step) for step in wanted), ("system", "sign")]:
        if subprocess.run(["bash", HERE/"release.sh", out, number, follows, keys, first, last]).returncode:
            sys.exit(f"the build stopped in {first}; the host tests go on")
    made = list(Path(out).glob(f"*-build{number}.birdupdate"))
    if len(made) != 1:
        sys.exit(f"expected one update file in {out}, found {len(made)}")
    held = made[0].with_name(made[0].name+".untested")
    made[0].rename(held)
    print(f"built after {(time.monotonic()-began)/60:.0f} min", flush=True)
    if not tests_passed(commit):
        sys.exit(f"FAILED: don't hand this build on. It is {held}")
    held.rename(made[0])
    print(f"ready for a handheld after {(time.monotonic()-began)/60:.0f} min: {made[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
