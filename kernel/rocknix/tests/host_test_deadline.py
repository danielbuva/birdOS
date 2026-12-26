#!/usr/bin/env python3
"""Last-resort watchdog for an entire host test, including external tools.

Explicit readiness deadlines inside tests give more precise diagnostics.
The deliberately generous whole-test limit catches overlooked waits without
relying on GNU timeout or changing the test's own environment/stdio.
"""
import os
import signal
import subprocess
import sys
import time


def run(seconds, command):
    canceled = None

    def cancel(signum, _frame):
        nonlocal canceled
        canceled = signum

    # Only this small wrapper handles cancellation; the test keeps its normal
    # signal dispositions and runs in a new, owned process group.
    for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, cancel)
    child = subprocess.Popen(command, start_new_session=True)
    deadline = time.monotonic() + seconds
    while canceled is None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            status = child.wait(timeout=min(remaining, 1))
        except subprocess.TimeoutExpired:
            continue
        return status if status >= 0 else 128 - status

    name = command[-1]
    if canceled is None:
        print(f"FAIL: timed out waiting for test process {name} after {seconds:g}s",
              file=sys.stderr, flush=True)
    else:
        print(f"Canceled test process {name}", file=sys.stderr, flush=True)
    # Do not reap the group leader before sending the final signal: its PID
    # remains reserved during cleanup. No signal is sent to a caller's group.
    try:
        os.killpg(child.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    time.sleep(1)
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    try:
        child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        print(f"FAIL: timed out reaping test process {name}", file=sys.stderr)
    return 124 if canceled is None else 128 + canceled


if __name__ == "__main__":
    sys.exit(run(float(sys.argv[1]), sys.argv[2:]))
