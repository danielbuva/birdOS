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
import sys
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
DISPATCH_PREFIX = b"bird-action-dispatch:"
DISPATCH_RESULT = re.compile(rb"^bird-action-dispatch: 1 1 ([0-9]{1,8}) (-|[0-9]{1,8})\n$")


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


def dispatch_count(source, marks, barrier=None):
    """Require one bounded plugin report from the single ordinary fixture action."""
    del marks  # The plugin receives the same distinct nm addresses at launch.
    result = None
    for line in source:
        if not line.startswith(DISPATCH_PREFIX):
            continue
        match = DISPATCH_RESULT.fullmatch(line)
        if not match or result is not None:
            raise ValueError("invalid or multiple marked dispatch reports")
        count = int(match[1])
        before = None if match[2] == b"-" else int(match[2])
        if not 0 < count < MAX_TRACE_RECORDS:
            raise ValueError("marked dispatch count outside record limit")
        if ((barrier is None) != (before is None) or
                (before is not None and not 0 <= before < count)):
            raise ValueError("invalid barrier dispatch count")
        result = count, before
    if result is None:
        raise ValueError("missing marked dispatch report")
    return result


def stream_trace(command, marks, barrier=None, *, timeout=TRACE_TIMEOUT,
                 max_bytes=MAX_TRACE_BYTES, max_records=MAX_TRACE_RECORDS,
                 parser=trace_count, cwd=None, env=None):
    """Read QEMU stderr incrementally; require complete output and child exit."""
    deadline = time.monotonic() + timeout
    stdout = bytearray()
    stderr_tail = bytearray()
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          cwd=cwd, env=env) as child:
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

                result = parser(records(), marks, barrier)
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
    parser.add_argument("--screen", choices=("720x480","640x480","720x720"), default="720x480",
                        help="build the original fixture for this existing device contract")
    parser.add_argument("--qemu", help="QEMU user binary supporting the selected trace or dispatch plugin")
    parser.add_argument("--dispatch-plugin", type=Path,
                        help="locally built launcher-action-dispatch.so from matching QEMU header")
    parser.add_argument("--nm", default="nm")
    parser.add_argument("--action", action="append",
                        help="measure selected actions: move, wrap, page, select, back, page:<key>, app-page:<key>, or library:<key>")
    parser.add_argument("--page-moves", action="store_true",
                        help="measure Down once on every reachable generated menu page")
    parser.add_argument("--library-moves",action="store_true",
                        help="measure ordinary list movement with generated original catalog metadata")
    parser.add_argument("--budget-file", type=Path,
                        help="check marked dispatch limits listed as action<TAB>maximum")
    parser.add_argument("--barrier-proxy", action="store_true",
                        help="also count a no-inline profiled trace to barrier entry")
    args = parser.parse_args()
    if sum(bool(x) for x in (args.page_moves,args.library_moves,args.action))>1:
        parser.error("choose --page-moves, --library-moves, or individual --action values")
    if args.action and any(a not in ACTIONS and not re.fullmatch(r"(?:(?:app-)?page|library):[a-z0-9-]+",a) for a in args.action):
        parser.error("unknown action")
    if args.barrier_proxy and not args.qemu:
        parser.error("--barrier-proxy requires --qemu")
    budgets = {}
    if args.budget_file:
        if not args.qemu or not (args.page_moves or args.library_moves):
            parser.error("--budget-file requires --qemu and --page-moves or --library-moves")
        for line in args.budget_file.read_text().splitlines():
            if not line or line.startswith("#"):
                continue
            name, maximum = line.split("\t")
            if name in budgets or not 0 < int(maximum) < MAX_TRACE_RECORDS:
                raise ValueError("invalid or repeated budget entry")
            budgets[name] = int(maximum)
        if not budgets:
            raise ValueError("empty dispatch budget")
    if args.dispatch_plugin:
        if not args.qemu:
            parser.error("--dispatch-plugin requires --qemu")
        args.dispatch_plugin = args.dispatch_plugin.resolve()
        if not args.dispatch_plugin.is_file() or "," in str(args.dispatch_plugin):
            parser.error("--dispatch-plugin requires an existing path without commas")
    cc = shlex.split(args.cc)
    flags = ["-std=c11", "-O1", "-Wno-unused-function", "-Wno-unused-variable",
             *shlex.split(args.cflags)]
    frame_bytes = FRAME_BYTES
    if args.screen != "720x480":
        width, height = map(int,args.screen.split("x"))
        frame_bytes = width * height * 4
        folder = ROOT / "devices" / ("rg35xxsp" if width == 640 else "rgcubexx")
        flags += [f'-DBIRD_CONTRACT_HEADER="{folder / "bird-device-contract.h"}"',
                  f'-DBIRD_THEME_HEADER="{folder / "theme.generated.h"}"']
    if args.qemu:
        flags += ["-static", "-fno-pie", "-no-pie"]  # marker PCs match nm
    source = ROOT / "kernel/rocknix/tests/launcher-action-host.c"
    with tempfile.TemporaryDirectory(prefix="bird-launcher-actions-") as directory:
        tmp = Path(directory)
        if args.library_moves or any(a.startswith("library:") for a in args.action or ()):
            if args.action and any(not a.startswith("library:") for a in args.action):
                parser.error("measure library actions separately from the empty-catalogue fixture")
            header=tmp/"made-up.h"
            run([sys.executable,"-B",ROOT/"kernel/rocknix/tests/made-up-library.py",header])
            flags += ["-DBIRD_Q8_LIBRARY",f'-DBIRD_CATALOG_HEADER="{header}"']
        print("compile:", shlex.join([*cc, *flags]), flush=True)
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
            if args.dispatch_plugin:
                options = (f"{args.dispatch_plugin},begin={symbols[MARKERS[0]]:#x},"
                           f"end={symbols[MARKERS[1]]:#x}")
                if barrier is not None:
                    options += f",barrier={barrier:#x}"
                return stream_trace([args.qemu, "-plugin", options, exe, action, output],
                                    symbols, barrier, parser=dispatch_count,
                                    max_bytes=MAX_STDOUT_BYTES, max_records=32)
            return stream_trace([args.qemu, "-one-insn-per-tb", "-d", "exec,nochain",
                                 exe, action, output], symbols, barrier)
        selected = args.action or ACTIONS
        if args.page_moves:
            inventory = run([*runner,release,"--list-pages"],stdout=subprocess.PIPE,text=True).stdout.splitlines()
            selected = []
            for line in inventory:
                if line.startswith("held page:"):
                    print(line,flush=True)
                    continue
                action, rows = line.split()
                if not re.fullmatch(r"(?:app-)?page:[a-z0-9-]+",action) or int(rows)<=0 or action in selected:
                    raise RuntimeError(f"invalid generated page inventory: {line}")
                selected.append(action)
                print(f"{action} rows={rows}",flush=True)
            if not selected:
                raise RuntimeError("no reachable generated pages")
        if args.library_moves:
            inventory=run([*runner,release,"--list-library-moves"],stdout=subprocess.PIPE,text=True).stdout.splitlines()
            if not inventory or len(inventory)!=len(set(inventory)) or any(not re.fullmatch(r"library:[a-z0-9-]+",a) for a in inventory):
                raise RuntimeError("invalid library-move inventory")
            selected=inventory
        if budgets and set(selected)!=set(budgets):
            raise RuntimeError("action inventory differs from dispatch budget; review coverage")
        for action in selected:
            profile_raw = tmp / "profile.raw"
            release_raw = tmp / "release.raw"
            run([*runner, profile, action, profile_raw])
            ordinary = run([*runner, release, action, release_raw], stdout=subprocess.PIPE)
            pixels = release_raw.read_bytes()
            if len(pixels) != frame_bytes or pixels != profile_raw.read_bytes():
                raise RuntimeError(f"{action}: profile/release pixels differ")
            if args.qemu:
                traced_raw = tmp / "traced.raw"
                (instructions, _), traced_stdout = trace_action(release, action, traced_raw, marks)
                if pixels != traced_raw.read_bytes() or traced_stdout != ordinary.stdout:
                    raise RuntimeError(f"{action}: traced/ordinary fixture output differs")
                traced_raw.unlink()
                print(f"{action} marked_guest_instruction_dispatches={instructions}", flush=True)
                if budgets and instructions > budgets[action]:
                    raise RuntimeError(f"{action}: {instructions} dispatches exceed budget {budgets[action]}")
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
