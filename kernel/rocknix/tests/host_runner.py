#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Select host tests and report in discovery order, regardless of completion order."""
from collections import deque
from functools import partial
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

from host_schedule import ADDRESSES, DISK, FIRST, GREEDY, LONG, PARALLEL, SHARED, TOUR_NAMES, WAITING
from host_test_deadline import IN_MEMORY, run

TOURS = {f"test-{name}.sh" for name in TOUR_NAMES} | {"test-layout-cursor.py"}


def discover(words):
    for folder, pattern in (("kernel/rocknix/tests", "test-*"), ("configurator", "test_*.py")):
        for test in sorted(Path(folder).glob(pattern)):
            if test.is_file() and (not words or any(word in test.name for word in words)):
                yield test


def groups(tests, jobs, first):
    if jobs == 1:
        yield 1, deque(tests)
    else:
        beside = PARALLEL - (FIRST - first)
        order = {name: i for i, name in enumerate(LONG)}
        yield jobs, deque(sorted((t for t in tests if t.name in beside),
                                 key=lambda t: order.get(t.name, len(order))))
        yield 1, deque(t for t in tests if t.name not in beside)


def room(test, active, jobs, network=()):
    """Whether a test can start now. Four that mostly wait take one job between them,
    but not beside one that takes the processors. Two that need the same thing of the whole
    computer take turns. A network of its own is no longer the computer's."""
    names = {other.name for other in active}
    if any(test.name in users and names & users for users in (SHARED, ADDRESSES - set(network))):
        return False
    if any(test.name in one and names & other for one, other in ((GREEDY, WAITING), (WAITING, GREEDY))):
        return False
    waiting = len(names & WAITING) if jobs > 1 else 0
    if waiting and test.name in WAITING:
        return waiting < 4
    return len(names) - waiting + (waiting > 0) < jobs


def memory(tests):
    """The tests whose folder is kept in memory, where this computer allows it. The updater's
    and the card's tests flush the whole disk hundreds of times, and so waited for what every
    other test had written. The folder keeps its name, and only its test sees what is there.
    BIRD_TEST_DISK=1 keeps them all on the disk."""
    if sys.platform != "linux" or os.geteuid() or os.environ.get("BIRD_TEST_DISK", "").strip():
        return frozenset()
    with open("/proc/meminfo") as told:
        if next((int(line.split()[1]) for line in told if line.startswith("MemAvailable:")), 0) < 6 << 20:
            return frozenset()
    with tempfile.TemporaryDirectory(prefix="bird-memory.") as tmp:
        if subprocess.run([*IN_MEMORY, "true"], env=dict(os.environ, TMPDIR=tmp), capture_output=True).returncode:
            return frozenset()
    return frozenset(test.name for test in tests) - DISK


def networks():
    """The tests that get a network of their own, where this user may make one."""
    probe = [sys.executable, "-B", Path(__file__).with_name("host_network.py"), "true"]
    if sys.platform != "linux" or os.geteuid() or not hasattr(os, "unshare") or \
            subprocess.run(probe, capture_output=True).returncode:
        return frozenset()
    return ADDRESSES


def report(tests, results, logs, start):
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
    elapsed = time.monotonic() - start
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
    start = time.monotonic()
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
    times = os.environ.get("BIRD_TEST_TIMES")
    if times:
        # A canceled run must not leave a previous run's numbers behind.
        Path(times).write_text("test\texit\tseconds\n")
    overrides = {"DATA", "OUTPUT", "CLANG", "LLD", "READELF", "CC", "CFLAGS", "CPPFLAGS", "LDFLAGS"}
    env = {k: v for k, v in os.environ.items() if not k.startswith("BIRD_") and k not in overrides}
    # The guide and game menu can read the same font source. If it is
    # missing, each test must fetch it in its own temporary folder.
    if "SPLEEN" in env and (not env["SPLEEN"] or not Path(env["SPLEEN"]).is_dir()):
        del env["SPLEEN"]
    env["BIRD_NO_COVERS"] = "1"  # no test fetches the sample library's covers (tools/look/library.py)
    results = {}

    def finished(test, status, duration):
        results[test] = status, duration

    def environment(test, tmp):
        child = dict(env, TMPDIR=tmp)
        if test.name in TOURS:
            child["BIRD_TEST_FIXTURES"] = fixtures
        return child

    network = networks()
    ahead = shutil.which("chrt") and not subprocess.run(["chrt", "-f", "1", "true"], capture_output=True).returncode
    first = FIRST if ahead else frozenset()
    if int(jobs) > 1:
        print(f"Running reviewed host fixtures with up to {jobs} workers; all other tests serially.", flush=True)
    with tempfile.TemporaryDirectory(prefix="bird-fixtures.") as fixtures:
        canceled = run(groups(tests, int(jobs), first), int(deadline), logs, environment, finished,
                       partial(room, network=network), network, first, memory(tests))
    if canceled:
        return canceled
    if times:
        with open(times, "a") as out:
            for test in tests:
                status, duration = results[test]
                print(f"{test}\t{status}\t{duration:.6f}", file=out)
    status = report(tests, results, logs, start)
    if not dest and status != 1:
        shutil.rmtree(logs)
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
