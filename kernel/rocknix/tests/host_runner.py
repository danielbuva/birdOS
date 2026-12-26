#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Select host tests and report in discovery order, regardless of completion order."""
from collections import deque
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time

from host_test_deadline import run

# Only reviewed, disposable fixtures may overlap. Unknown tests run alone.
PARALLEL = set("""
test-albatross.sh test-bellbird.sh test-bird-library-index.py test-birdcube.sh test-birdtext.sh
test-bladebird.sh test-bowerbird.sh test-cardinal.sh test-cart-theme.py test-chorus.sh
test-condor.sh test-core-options.sh test-cormorant.sh test-courser.sh test-crossbill.sh
test-dipper.sh test-duckling.sh test-dunnock.sh test-egret.sh test-fantail.sh
test-fetch-cart-labels.py test-finch.sh test-fixed-controls-c.sh test-gannet.sh test-goldcrest.sh
test-goshawk.sh test-halcyon.sh test-heron.sh test-hummingbird.sh test-jay.sh test-jotter.sh
test-kestrel.sh test-kingfisher.sh test-lark.sh test-launcher-boot-frame.sh test-launcher-catalog.py
test-launcher-runtime-c.sh test-launcher-theme.py test-lifelist.sh test-linnet.sh test-lorikeet.sh
test-lovebird.sh test-merlin.sh test-nightingale.sh test-nightjar.sh test-nuthatch.sh test-oriole.sh
test-owlet.sh test-peacock.sh test-pigeonholes.sh test-plover.sh test-post-flash-transactions.sh
test-puffin.sh test-raven.sh test-roadrunner.sh test-robin.sh test-roller.sh test-roost.sh
test-sandpiper.sh test-shearwater.sh test-shrike.sh test-siskin.sh test-skylark.sh test-stopover.sh
test-swift.sh test-tanager.sh test-tern.sh test-toucan.sh test-treecreeper.sh test-tumbler.sh
test-turnstone.sh test-uboot-fel.py test-violetear.sh test-warbler.sh test-waxbill.sh
test-waxwing.sh test-weaver.sh test-xmbird.sh
""".split())


def discover(words):
    for folder, pattern in (("kernel/rocknix/tests", "test-*"), ("configurator", "test_*.py")):
        for test in sorted(Path(folder).glob(pattern)):
            if test.is_file() and (not words or any(word in test.name for word in words)):
                yield test


def groups(tests, jobs):
    if jobs == 1:
        yield 1, deque(tests)
    else:
        yield jobs, deque(t for t in tests if t.name in PARALLEL)
        yield 1, deque(t for t in tests if t.name not in PARALLEL)


def report(tests, results, logs, elapsed):
    failed, skipped, partial = [], [], []
    passed = 0
    for test in tests:
        name = test.name
        status, duration = results[test]
        lines = (logs / (name + ".log")).read_text(errors="replace").splitlines()
        label = f"{duration:3.0f}s  {name}"
        if status == 0:
            print("ok   " + label)
            passed += 1
            partial.extend(f"{name}: {line[7:]}" for line in lines if line.startswith("skip - "))
            for line in lines:
                match = re.match(r"OK \(.*skipped=(\d+)", line)
                if match:
                    partial.append(f"{name}: {match[1]} of its cases (run it with -v for the reasons)")
        elif status == 77:
            reason = next((line[5:].strip() for line in lines if line.startswith("SKIP:")), "")
            reason = reason or "no reason given"
            print(f"SKIP {label}: NOT TESTED ({reason})")
            skipped.append(f"{name}: {reason}")
        else:
            print(f"FAIL {label} (exit {status})")
            failed.append(name)

    what = f"{len(skipped)} SKIPPED (NOT TESTED)" if skipped else "0 skipped"
    if partial:
        what += f", parts left out: {len(partial)},"
    print(f"\n{passed} passed, {len(failed)} failed, {what} in {elapsed:.0f}s on {os.uname().sysname}")
    if skipped or partial:
        print("\nNOT TESTED on this host:")
        for item in skipped + partial:
            print("  " + item)
    if failed:
        print(f"\nFailed (logs in {logs}):")
        for name in failed:
            print("  " + name)
            for line in (logs / (name + ".log")).read_text(errors="replace").splitlines()[-15:]:
                print("    | " + line)
        return 1
    if not passed:
        print("\nNOTHING WAS TESTED: every chosen test was skipped.")
        return 77
    return 0


def error(message):
    print(message, file=sys.stderr)
    return 2


def main(words):
    jobs = os.environ.get("BIRD_TEST_JOBS") or "1"
    part = os.environ.get("BIRD_TEST_PART") or "1/1"
    deadline = os.environ.get("BIRD_TEST_DEADLINE_SECONDS") or "21600"
    if jobs not in ("1", "2", "3", "4"):
        return error("BIRD_TEST_JOBS must be 1, 2, 3 or 4")
    if part not in ("1/1", "1/2", "2/2", "1/4", "2/4", "3/4", "4/4"):
        return error("BIRD_TEST_PART must be a half (1/2, 2/2) or a quarter (1/4 to 4/4)")
    if not re.fullmatch("[0-9]{1,9}", deadline) or not int(deadline):
        return error("BIRD_TEST_DEADLINE_SECONDS must be a positive integer")

    tests = list(discover(words))
    if not tests:
        return error("NOTHING WAS TESTED: no test has a name with: " + " ".join(words))
    if len({t.name for t in tests}) != len(tests):
        return error("Each test needs a unique file name for its log.")
    # Preserve the existing halves and quarters, including after a name filter.
    which, total = map(int, part.split("/"))
    tests = [test for i, test in enumerate(tests, 1) if i // 2 % total + 1 == which]

    dest = os.environ.get("BIRD_TEST_LOGS")
    logs = Path(dest) if dest else Path(tempfile.mkdtemp(prefix="bird-host-tests."))
    logs.mkdir(exist_ok=True, parents=True)
    overrides = {"DATA", "OUTPUT", "CLANG", "LLD", "READELF", "CC", "CFLAGS", "CPPFLAGS", "LDFLAGS"}
    env = {k: v for k, v in os.environ.items() if not k.startswith("BIRD_") and k not in overrides}
    results = {}

    def finished(test, status, duration):
        results[test] = status, duration

    start = time.monotonic()
    if int(jobs) > 1:
        print(f"Running reviewed host fixtures with up to {jobs} workers; all other tests serially.", flush=True)
    canceled = run(groups(tests, int(jobs)), int(deadline), logs, env, finished)
    if canceled:
        return canceled
    times = os.environ.get("BIRD_TEST_TIMES")
    if times:
        with open(times, "w") as out:
            print("test\texit\tseconds", file=out)
            for test in tests:
                status, duration = results[test]
                print(f"{test}\t{status}\t{duration:.6f}", file=out)
    status = report(tests, results, logs, time.monotonic() - start)
    if not dest and status != 1:
        shutil.rmtree(logs)
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
