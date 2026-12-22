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
import resource
import shlex
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
ACTIONS = ("move", "wrap", "page", "select", "back")
FRAME_BYTES = 720 * 480 * 4
# One trace at a time. A failed/truncated trace is not a count.
MAX_TRACE_BYTES = 128 * 1024 * 1024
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


def trace_count(trace, marks, barrier=None):
    """Count complete one-instruction TB log records between marker entries."""
    visits = [0, 0]
    active = False
    instructions = 0
    to_barrier = None
    with trace.open("rb") as source:
        for line in source:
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


def trace_limit():
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_TRACE_BYTES, MAX_TRACE_BYTES))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default=os.environ.get("CC", "clang"),
                        help="compiler and target options, shell-like quoting")
    parser.add_argument("--cflags", default="", help="additional compiler flags")
    parser.add_argument("--qemu", help="QEMU user binary supporting -one-insn-per-tb")
    parser.add_argument("--nm", default="nm")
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
        if args.qemu and shutil.disk_usage(tmp).free < 2 * MAX_TRACE_BYTES:
            raise RuntimeError("need 256 MiB free temporary space for bounded trace")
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
            trace = tmp / "exec.log"
            run([args.qemu, "-one-insn-per-tb", "-d", "exec,nochain",
                 "-D", trace, exe, action, output], preexec_fn=trace_limit)
            if trace.stat().st_size >= MAX_TRACE_BYTES:
                raise RuntimeError("QEMU trace at size limit; no count accepted")
            result = trace_count(trace, symbols, barrier)
            trace.unlink()
            return result
        for action in ACTIONS:
            profile_raw = tmp / "profile.raw"
            release_raw = tmp / "release.raw"
            run([*runner, profile, action, profile_raw])
            if args.qemu:
                instructions, _ = trace_action(release, action, release_raw, marks)
                print(f"{action} marked_guest_instructions={instructions}", flush=True)
            else:
                run([release, action, release_raw])
            pixels = release_raw.read_bytes()
            if len(pixels) != FRAME_BYTES or pixels != profile_raw.read_bytes():
                raise RuntimeError(f"{action}: profile/release pixels differ")
            if args.barrier_proxy:
                proxy_raw = tmp / "proxy.raw"
                _, before = trace_action(proxy, action, proxy_raw, proxy_marks,
                                         proxy_marks["bird_profile_note_barrier"])
                if pixels != proxy_raw.read_bytes():
                    raise RuntimeError(f"{action}: barrier proxy pixels differ")
                proxy_raw.unlink()
                print(f"{action} profiled_noinline_to_barrier_guest_instructions={before}",
                      flush=True)
            print(f"{action} pixels_sha256={hashlib.sha256(pixels).hexdigest()}",
                  flush=True)
            profile_raw.unlink()
            release_raw.unlink()
    print("all five actions passed exact framebuffer comparison")


if __name__ == "__main__":
    main()
