#!/usr/bin/env python3
"""Bound one host check, including children in its process group. POSIX, no dependencies."""
# SPDX-License-Identifier: GPL-2.0-or-later
import os
import resource
import signal
import subprocess
import sys
import time

SECONDS = 60
MIB = 512


def group_kib(group):
    # ps reports KiB on both Linux and macOS. Count shared pages conservatively.
    rows = subprocess.check_output(["ps", "-axo", "pgid=,rss="], text=True, timeout=3)
    return sum(int(rss) for pgid, rss in (r.split() for r in rows.splitlines() if r.strip())
               if int(pgid) == group)


def budget():
    # On Darwin, RLIMIT_AS is unsuitable for programs using the shared cache.
    if sys.platform.startswith("linux"):
        ceiling = MIB << 20
        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        if hard != resource.RLIM_INFINITY:
            ceiling = min(ceiling, hard)
        resource.setrlimit(resource.RLIMIT_AS, (ceiling, ceiling))


def run(argv):
    if not argv:
        sys.exit("usage: limit.py COMMAND [ARG ...]")
    stop = time.monotonic() + SECONDS
    check = subprocess.Popen(argv, start_new_session=True, preexec_fn=budget)
    try:
        while check.poll() is None:
            if time.monotonic() >= stop:
                sys.exit(f"no result within {SECONDS} seconds")
            if group_kib(check.pid) > MIB * 1024:
                sys.exit(f"check exceeded {MIB} MiB")
            try:
                check.wait(timeout=0.1)
            except subprocess.TimeoutExpired:
                continue
        return check.returncode
    finally:
        if check.returncode is None:
            try:
                os.killpg(check.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            check.wait()


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
