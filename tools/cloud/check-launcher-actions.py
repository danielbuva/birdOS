#!/usr/bin/env python3
"""Measure isolated launcher action fixtures (host or QEMU user, not hardware).

Example native: python3 tools/cloud/check-launcher-actions.py --cc clang
Example virtual: python3 tools/cloud/check-launcher-actions.py --cc     'clang --target=aarch64-linux-gnu --sysroot=/path/to/arm64/sysroot'     --cflags=-static --qemu qemu-aarch64
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import selectors
import shlex
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
ACTIONS = ("move", "wrap", "page", "select", "back")
FRAME_BYTES = 720 * 480 * 4
# One trace at a time. A failed/truncated trace is not a count.
MAX_TRACE_BYTES = 1024 * 1024 * 1024
MAX_TRACE_RECORDS = 10_000_000
MAX_TRACE_LINE = 4096
MAX_STDOUT_BYTES = 16384
TRACE_TIMEOUT = 90
# QEMU -d exec log: Trace <vcpu>: <host address> [<cs base>/<guest PC>/...]
TRACE_LINE = re.compile(rb"^Trace\s+\d+:\s+\S+\s+\[[0-9a-fA-F]+/([0-9a-fA-F]+)/")
MARKERS = ("measure_begin", "measure_end")


def run(args, **kwargs):
    return subprocess.run(args, check=True, timeout=TRACE_TIMEOUT, **kwargs)


def marker_addresses(nm, executable, symbols=MARKERS):
    found = {}
    for line in run([nm, "-n", executable], stdout=subprocess.PIPE,
                    text=True).stdout.splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[2] in symbols:
            found[fields[2]] = int(fields[0], 16)
    if len(found) != len(symbols) or len(set(found.values())) != len(symbols):
        raise ValueError("distinct action marker symbols required")
    return found


def trace_count(source, marks, barrier=None):
    """Count complete one-instruction TB log records between marker entries."""
    visits = [0, 0]
    active = False
    instructions = 0
    to_barrier = None
    for line in source:
        if not line.endswith(b"\n"):
            raise ValueError("incomplete QEMU trace record")
        if not line.startswith(b"Trace "):
            continue
        match = TRACE_LINE.match(line)
        if not match:
            raise ValueError("unrecognized QEMU exec trace record")
        pc = int(match[1], 16)
        if pc == marks[MARKERS[0]]:
            if active or visits[0]:
                raise ValueError("multiple begin marker executions")
            visits[0] += 1
            active = True
        elif pc == marks[MARKERS[1]]:
            if not active or visits[1]:
                raise ValueError("end marker without one begin")
            visits[1] += 1
            active = False
        elif active:
            if barrier is not None and pc == barrier and to_barrier is None:
                to_barrier = instructions
            instructions += 1
    if visits != [1, 1] or active or not instructions:
        raise ValueError("incomplete marked instruction interval")
    if barrier is not None and to_barrier is None:
        raise ValueError("no barrier marker in action interval")
    return instructions, to_barrier


def stream_trace(command, marks, barrier=None, *, timeout=TRACE_TIMEOUT,
                 max_bytes=MAX_TRACE_BYTES, max_records=MAX_TRACE_RECORDS):
    """Read QEMU stderr incrementally; require complete output and child exit."""
    deadline = time.monotonic() + timeout
    stdout = bytearray()
    stderr_tail = bytearray()
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(child.stdout, selectors.EVENT_READ, "stdout")
                selector.register(child.stderr, selectors.EVENT_READ, "trace")

                def records():
                    size = count = 0
                    pending = b""
                    while selector.get_map():
                        remaining = deadline - time.monotonic()
                        if remaining <= 0 or not (ready := selector.select(remaining)):
                            raise subprocess.TimeoutExpired(command, timeout)
                        for key, _ in ready:
                            chunk = os.read(key.fd, 65536)
                            if not chunk:
                                selector.unregister(key.fileobj)
                                continue
                            if key.data == "stdout":
                                stdout.extend(chunk)
                                if len(stdout) > MAX_STDOUT_BYTES:
                                    raise RuntimeError("QEMU fixture stdout at size limit")
                                continue
                            size += len(chunk)
                            if size >= max_bytes:
                                raise RuntimeError("QEMU trace at byte limit; no count accepted")
                            stderr_tail.extend(chunk)
                            del stderr_tail[:-4096]
                            lines = (pending + chunk).split(b"\n")
                            pending = lines.pop()
                            if len(pending) >= MAX_TRACE_LINE:
                                raise ValueError("QEMU trace line at size limit")
                            for line in lines:
                                count += 1
                                if count >= max_records:
                                    raise RuntimeError("QEMU trace at record limit; no count accepted")
                                if len(line) >= MAX_TRACE_LINE:
                                    raise ValueError("QEMU trace line at size limit")
                                yield line + b"\n"
                    if pending:
                        raise ValueError("incomplete QEMU trace record")

                result = trace_count(records(), marks, barrier)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(command, timeout)
            status = child.wait(timeout=remaining)
            if status:
                raise subprocess.CalledProcessError(status, command,
                                                    output=bytes(stdout), stderr=bytes(stderr_tail))
            return result, bytes(stdout)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default=os.environ.get("CC", "clang"),
                        help="compiler and target options, shell-like quoting")
    parser.add_argument("--cflags", default="", help="additional compiler flags")
    parser.add_argument("--qemu", help="QEMU user binary supporting -one-insn-per-tb")
    parser.add_argument("--nm", default="nm")
    parser.add_argument("--action", choices=ACTIONS, action="append",
                        help="measure only selected actions (default: all five)")
    parser.add_argument("--barrier-proxy", action="store_true",
                        help="also count a no-inline profiled trace to barrier entry")
    args = parser.parse_args()
    if args.barrier_proxy and not args.qemu:
        parser.error("--barrier-proxy requires --qemu")
    cc = shlex.split(args.cc)
    flags = ["-std=c11", "-O1", "-Wno-unused-function", "-Wno-unused-variable",
             *shlex.split(args.cflags)]
    if args.qemu:
        flags += ["-static", "-fno-pie", "-no-pie"]  # marker PCs match nm
    source = ROOT / "kernel/rocknix/tests/launcher-action-host.c"
    print("compile:", shlex.join([*cc, *flags]), flush=True)
    with tempfile.TemporaryDirectory(prefix="bird-launcher-actions-") as directory:
        tmp = Path(directory)
        release = tmp / "release"
        profile = tmp / "profile"
        for exe, extra in ((release, []), (profile, ["-DBIRD_PROFILE"])):
            run([*cc, *flags, *extra, source, "-o", exe])
        runner = [args.qemu] if args.qemu else []
        marks = marker_addresses(args.nm, release) if args.qemu else None
        proxy = tmp / "barrier-proxy"
        if args.barrier_proxy:
            # Host fixture suppresses physical store barrier. Existing profile
            # callback gives a separate, explicit instrumentation boundary.
            run([*cc, *flags, "-DBIRD_PROFILE", "-fno-inline-functions",
                 source, "-o", proxy])
            proxy_marks = marker_addresses(
                args.nm, proxy, (*MARKERS, "bird_profile_note_barrier"))
        def trace_action(exe, action, output, symbols, barrier=None):
            return stream_trace([args.qemu, "-one-insn-per-tb", "-d", "exec,nochain",
                                 exe, action, output], symbols, barrier)
        for action in args.action or ACTIONS:
            profile_raw = tmp / "profile.raw"
            release_raw = tmp / "release.raw"
            run([*runner, profile, action, profile_raw])
            ordinary = run([*runner, release, action, release_raw], stdout=subprocess.PIPE)
            pixels = release_raw.read_bytes()
            if len(pixels) != FRAME_BYTES or pixels != profile_raw.read_bytes():
                raise RuntimeError(f"{action}: profile/release pixels differ")
            if args.qemu:
                traced_raw = tmp / "traced.raw"
                (instructions, _), traced_stdout = trace_action(release, action, traced_raw, marks)
                if pixels != traced_raw.read_bytes() or traced_stdout != ordinary.stdout:
                    raise RuntimeError(f"{action}: traced/ordinary fixture output differs")
                traced_raw.unlink()
                print(f"{action} marked_guest_instruction_dispatches={instructions}", flush=True)
            if args.barrier_proxy:
                proxy_raw = tmp / "proxy.raw"
                proxy_plain = run([*runner, proxy, action, proxy_raw], stdout=subprocess.PIPE)
                if pixels != proxy_raw.read_bytes():
                    raise RuntimeError(f"{action}: ordinary barrier proxy pixels differ")
                proxy_raw.unlink()
                (_, before), proxy_stdout = trace_action(proxy, action, proxy_raw, proxy_marks,
                                                        proxy_marks["bird_profile_note_barrier"])
                if pixels != proxy_raw.read_bytes() or proxy_stdout != proxy_plain.stdout:
                    raise RuntimeError(f"{action}: barrier proxy pixels differ")
                proxy_raw.unlink()
                print(f"{action} profiled_noinline_to_barrier_guest_instruction_dispatches={before}",
                      flush=True)
            print(f"{action} pixels_sha256={hashlib.sha256(pixels).hexdigest()}",
                  flush=True)
            profile_raw.unlink()
            release_raw.unlink()
    print("all selected actions passed exact framebuffer comparison")


if __name__ == "__main__":
    main()
