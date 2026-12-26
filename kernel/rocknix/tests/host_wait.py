"""Deadline helpers for host test fixtures (not runtime code).

Use the native buffered stream operation in a daemon worker: descriptor
readiness alone does not mean a full line is available, and TextIOWrapper
may already hold bytes which are not present at the descriptor.
"""
import os
import queue
import signal
import socket
import subprocess
import threading
import time


class WaitExpired(AssertionError):
    pass


def expired(what, seconds):
    return WaitExpired(f"timed out waiting for {what} after {seconds:g}s")


def read_with_deadline(operation, what, seconds, *, on_timeout=None):
    result = queue.Queue(maxsize=1)

    def read():
        try:
            result.put((True, operation()))
        except BaseException as error:
            result.put((False, error))

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    try:
        ok, value = result.get(timeout=seconds)
    except queue.Empty:
        if on_timeout is not None:
            on_timeout()
        # Do not close a buffered stream from here: its reader can hold its
        # internal lock. Never issue another read after this terminal failure.
        raise expired(what, seconds) from None
    if not ok:
        raise value
    return value


def stop_process(process, *, group=False):
    """Stop only our Popen child, or its explicitly owned new session."""
    try:
        if group:
            os.killpg(process.pid, signal.SIGKILL)
        elif process.poll() is None:
            process.kill()
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        # The original named deadline still fails, even if cleanup is stuck.
        pass


def process_read(process, operation, what, seconds=20, *, group=False):
    return read_with_deadline(operation, what, seconds,
                              on_timeout=lambda: stop_process(process, group=group))


def process_wait(process, what, seconds=20, *, group=False):
    try:
        return process.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        stop_process(process, group=group)
        raise expired(what, seconds) from None


def process_communicate(process, what, seconds=60, *, group=False):
    try:
        return process.communicate(timeout=seconds)
    except subprocess.TimeoutExpired:
        stop_process(process, group=group)
        raise expired(what, seconds) from None


def wait_until(predicate, what, seconds=20, *, interval=0.02):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = predicate()
        if value:
            return value
        time.sleep(min(interval, max(0, end - time.monotonic())))
    raise expired(what, seconds)


def socket_read_until(sock, complete, what, seconds):
    """Keep native per-receive timeout and bound the entire response.

    complete(buffer) returns (done, value). Do not truncate a receive at the
    expected length: callers must still detect excess or unexpected bytes.
    """
    def receive():
        data = bytearray()
        while True:
            try:
                block = sock.recv(65536)
            except TimeoutError:
                raise expired(what, sock.gettimeout() or seconds) from None
            if not block:
                raise AssertionError(f"{what}: socket closed before completion")
            data += block
            done, value = complete(data)
            if done:
                return value

    def stop_reading():
        try:
            sock.shutdown(socket.SHUT_RD)
        except OSError:
            pass

    return read_with_deadline(receive, what, seconds, on_timeout=stop_reading)
