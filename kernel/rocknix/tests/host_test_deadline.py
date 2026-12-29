# SPDX-License-Identifier: GPL-2.0-or-later
"""One watchdog for all host tests. Each test owns a process group and a scratch folder."""
from contextlib import ExitStack
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import tempfile
import time


# Its own mounts, and its folder in memory. The others see neither.
IN_MEMORY = ("unshare", "-m", "--propagation", "slave", "/bin/sh", "-c",
             'mount -t tmpfs -o mode=700 bird-test "$TMPDIR" || exit 125; exec "$@"', "sh")


def command(test, network=(), first=(), memory=()):
    """network: the names that get one of their own (host_network.py).
    first: those that go ahead of the others at the processor.
    memory: those whose folder is kept in memory."""
    if test.suffix == ".py":
        words = "python3", test
    else:
        with test.open("rb") as script:
            words = "/bin/sh" if script.readline().rstrip(b"\n") == b"#!/bin/sh" else "bash", test
    if test.name in network:
        words = "python3", "-B", Path(__file__).with_name("host_network.py"), *words
    if test.name in memory:
        words = *IN_MEMORY, *words
    if test.name in first:
        words = "chrt", "-f", "1", *words
    return words


def terminate(child, name, log, seconds, canceled):
    if canceled:
        print(f"Canceled test process {name}", file=log, flush=True)
    else:
        print(f"FAIL: timed out waiting for test process {name} after {seconds}s", file=log, flush=True)
    # Keep the leader's PID reserved until the last signal to its group.
    try:
        os.killpg(child.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    except PermissionError:
        # macOS can return EPERM for a group with only a zombie. Keep
        # the PID reserved and check the leader after the final signal.
        if sys.platform != "darwin":
            raise


def kill(child, name, log):
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except PermissionError:
        if sys.platform != "darwin" or child.poll() is None:
            raise
    try:
        child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        print(f"FAIL: timed out reaping test process {name}", file=log)


def run(groups, seconds, logs, environment, finished, room=lambda test, active, jobs: len(active) < jobs,
        network=(), first=(), memory=()):
    """Wake on exit, cancellation or the nearest deadline. No per-test Python wrapper.
    A test starts once there is room for it beside those that are active."""
    canceled = 0

    def wake(signum, _frame):
        nonlocal canceled
        if signum != signal.SIGCHLD:
            canceled = 130 if signum == signal.SIGINT else 143

    # A signal just before select() also leaves the pipe readable.
    active = {}
    stopping = {}
    with ExitStack() as cleanup:
        read, write = os.pipe()
        cleanup.callback(os.close, read)
        cleanup.callback(os.close, write)
        os.set_blocking(write, False)
        cleanup.callback(signal.set_wakeup_fd, signal.set_wakeup_fd(write, warn_on_full_buffer=False))
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGCHLD):
            cleanup.callback(signal.signal, sig, signal.signal(sig, wake))
        try:
            for jobs, pending in groups:
                while pending or active:
                    while pending and not canceled:
                        now = [test for test, _, _, _ in active.values()]
                        test = next((test for test in pending if room(test, now, jobs)), None)
                        if test is None:
                            break
                        pending.remove(test)
                        started = time.monotonic()
                        with ExitStack() as files:
                            log = files.enter_context((logs / (test.name + ".log")).open("w"))
                            try:
                                tmp = files.enter_context(tempfile.TemporaryDirectory(prefix="bird-test."))
                                child = subprocess.Popen(command(test, network, first, memory), stdin=subprocess.DEVNULL, stdout=log,
                                                         stderr=subprocess.STDOUT, env=environment(test, tmp),
                                                         start_new_session=True)
                            except OSError as error:
                                print(f"Cannot start {test}: {error}", file=log, flush=True)
                                finished(test, 125, time.monotonic() - started)
                                continue
                            active[child] = test, started, log, files.pop_all()
                    if canceled:
                        return canceled
                    if not active:
                        break
                    due = min(stopping.get(child, started + seconds)
                              for child, (_, started, _, _) in active.items())
                    if select.select([read], [], [], max(0, due - time.monotonic()))[0]:
                        os.read(read, 4096)
                    for child, (test, started, log, files) in list(active.items()):
                        if canceled:
                            return canceled
                        if child in stopping:
                            if time.monotonic() < stopping[child]:
                                continue
                            kill(child, str(test), log)
                            del stopping[child]
                            status = 124
                        else:
                            status = child.poll()
                            if status is None:
                                if time.monotonic() >= started + seconds:
                                    terminate(child, str(test), log, seconds, False)
                                    # Give cleanup a second without extending other tests' deadlines.
                                    stopping[child] = time.monotonic() + 1
                                continue
                        del active[child]
                        files.close()
                        finished(test, status if status >= 0 else 128 - status, time.monotonic() - started)
        finally:
            for child, (test, _, log, _) in active.items():
                terminate(child, str(test), log, seconds, True)
            if active:
                time.sleep(1)  # All groups are stopping. Allow their cleanup handlers to run.
            for child, (test, _, log, files) in active.items():
                kill(child, str(test), log)
                files.close()
    return canceled
