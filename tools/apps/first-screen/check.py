#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare two birdOS source trees with a generated card, panel and buttons."""
import argparse
import contextlib
import ctypes
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import select
import signal
import socket
from statistics import median
import struct
import subprocess
import sys
import tempfile
import time

from fixtures import compile_tree, example, export_media, module, MEDIA, SOURCES

PANEL = 720 * 480 * 4
HERE = Path(__file__).resolve().parent
MARK = re.compile(r'^write\(\d+<UNIX-STREAM:.*>, "([PI])", 1\) += 1')
READ = re.compile(r'^(read|pread64|readv|getdents64)\(\d+<(/[^>]+)>.* = ([1-9]\d*)$')
SPAWN = re.compile(r'^(clone3?|vfork|fork)\(.* = [1-9]\d*$')


def proc(path):
    lines = Path(path).read_text().splitlines()
    return {k.strip(): v.strip().split()[0] for k, _, v in (line.partition(":") for line in lines) if v.strip()}


def regular_pages():
    """Keep Linux from backing one touched byte with a whole huge page.

    This process setting survives fork and exec. Leave the system alone.
    """
    if proc("/proc/self/status").get("THP_enabled") == "1":
        pr_set_thp_disable = 41  # linux/prctl.h
        if ctypes.CDLL(None).prctl(pr_set_thp_disable, 1, 0, 0, 0):
            raise RuntimeError("could not turn off transparent huge pages in the test process")


def memory(pid, verified):
    """At a paused frame, before the reader acknowledges the marker."""
    smaps = proc(f"/proc/{pid}/smaps_rollup")
    status = proc(f"/proc/{pid}/status")
    if int(smaps.get("AnonHugePages", 0)):
        raise ValueError("the test process used huge pages")
    sample = {"rss": int(smaps["Rss"]), "dirty": int(smaps["Private_Dirty"]),
              "pss": int(smaps["Pss"]), "hwm": int(status["VmHWM"]), "virtual": int(status["VmSize"])}
    if verified:
        sample["wakes"] = wake_count(proc(f"/proc/{pid}/sched"))
    return sample


def wake_count(data):
    return next((int(v) for k, v in data.items() if k.split(".")[-1] == "nr_wakeups"), -1)


def wake_control():
    """A zero counter is inconclusive unless a known sleep increments it."""
    try:
        first = wake_count(proc("/proc/self/sched"))
    except (FileNotFoundError, PermissionError):
        return False
    for _ in range(3):
        time.sleep(.01)
    return first >= 0 and wake_count(proc("/proc/self/sched")) - first >= 3


def sleepers(pid, verified):
    """Read the kernel's own count, including helpers and their threads."""
    tasks, children = {}, [pid]
    while children:
        for folder in Path(f"/proc/{children.pop()}/task").iterdir():
            wakes = wake_count(proc(folder / "sched")) if verified else -1
            cpu = int((folder / "schedstat").read_text().split()[0])
            tasks[folder.name] = (wakes, cpu, int(proc(folder / "status")["voluntary_ctxt_switches"]))
            children.extend((folder / "children").read_text().split())
    return tasks


def draws(channel, duration):
    deadline = time.monotonic() + duration
    updates = 0
    while (left := deadline - time.monotonic()) > 0 and select.select([channel], [], [], left)[0]:
        data = channel.recv(4096)
        if not data or data.strip(b"D"):
            raise ValueError(f"unexpected draw message {data!r}")
        updates += len(data)
    return updates


def idle(pid, channel, seconds, verified):
    """Count wakes, CPU time, voluntary switches and panel updates in one window."""
    settle = draws(channel, .6)
    start = sleepers(pid, verified)
    shows = draws(channel, seconds)
    end = sleepers(pid, verified)
    if not start or start.keys() != end.keys():
        raise ValueError("threads changed during the idle sample")
    wakes, ns, switches = (sum(end[k][i] - v[i] for k, v in start.items()) for i in range(3))
    data = dict(cpu_us=ns // 1000, switches=switches, shows=shows, threads=len(start), settle=settle)
    if all(v[0] >= 0 for v in start.values()):
        data["wakes"] = wakes
    return data


def reads(directory):
    # Keep the screen's reads apart from workers, shell startup and the
    # generated player. strace prints one file per thread, timestamped at entry.
    data = {}
    calls = size = dirs = opened = maps = spawns = 0
    traces = list(directory.glob("trace.*"))
    main, = [t for t in traces if any(MARK.search(s.partition(" ")[2]) for s in t.read_text().splitlines())]
    others = []
    for path in traces:
        if path != main:
            for event in path.read_text().splitlines():
                when, _, line = event.partition(" ")
                if (m := READ.search(line)) and m[1] != "getdents64":
                    others.append(float(when))
    for event in main.read_text().splitlines():
        when, _, line = event.partition(" ")
        if m := MARK.search(line):
            if m[1] != ("I" if "P" in data else "P"):
                raise ValueError("unexpected sequence of strace markers")
            data[m[1]] = dict(reads=calls, bytes=size, dirs=dirs, opens=opened, maps=maps,
                              spawns=spawns, other_reads=sum(t <= float(when) for t in others))
            if m[1] == "I":
                return data
        elif m := READ.search(line):
            if m[1] == "getdents64":
                dirs += 1
            else:
                calls += 1
                size += int(m[3])
        elif line.startswith("openat("):
            opened += 1
        elif line.startswith("mmap(") and " = 0x" in line:
            maps += 1
        elif SPAWN.search(line):
            spawns += 1
    raise ValueError("missing input marker in strace")


def instructions(directory):
    values = {}
    total = 0
    for n, (tag, phase) in enumerate([("panel", "P"), ("input", "I")], 1):
        text = (directory / f"cg.{n}").read_text()
        if f"Client Request: {tag}" not in text or "\nevents: Ir\n" not in text:
            raise ValueError(f"unexpected Callgrind dump at {tag}")
        total += int(re.search(r"^summary:\s+(\d+)", text, flags=re.M)[1])
        values[phase] = dict(ir=total)
    return values


def press(pad, key):
    for value in (1, 0):
        os.write(pad, struct.pack("<qqHHi", 0, 0, 1, key, value) + bytes(24))


def check_panel(panel):
    if len(panel) != PANEL or b"\xa5" in panel[3::4]:
        raise ValueError("incomplete panel")
    pixels = memoryview(panel).cast("I")
    if not any(pixel != pixels[0] for pixel in pixels):
        raise ValueError("one-color panel")


def start_menu(stack, tmp, cmd, fds):
    """Use the same fixed file descriptors as the host of the Game Menu."""
    sender, target = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    stack.enter_context(sender)
    stack.enter_context(target)
    panel = stack.enter_context((tmp / "panel").open("r+b"))
    fds.extend([panel.fileno(), target.fileno()])
    messages = [f"game\t{tmp}/roms/GB/Example.gb",
                "row\treset\tRESTART GAME\t\t!\tUNSAVED PROGRESS WILL BE LOST",
                "row\tsettings\tALL SETTINGS\t\t\tEVERYTHING ELSE", "go"]
    for message in messages:
        sender.sendall(message.encode())
    # Copy both first in case one occupies the other's destination.
    wrapper = """import fcntl, os, sys
p,s = (fcntl.fcntl(int(a), fcntl.F_DUPFD_CLOEXEC, 5) for a in sys.argv[1:3])
for a in sys.argv[1:3]:
    os.close(int(a))
os.dup2(p,3)
os.dup2(s,4)
os.execvp(sys.argv[3], sys.argv[3:])
"""
    return [sys.executable, "-c", wrapper, str(fds[1]), str(fds[2]), *cmd], sender


def check_menu(sender):
    """The Game Menu's host has to know which rectangle to display."""
    if not select.select([sender], [], [], 0)[0]:
        raise ValueError("no Game Menu show request")
    fields = sender.recv(512).split(b"\t")
    if len(fields) != 5 or fields[0] != b"show":
        raise ValueError("expected Game Menu show request")
    x, y, w, h = map(int, fields[1:])
    if not (0 <= x < x + w <= 720 and 0 <= y < y + h <= 480):
        raise ValueError("bad Game Menu rectangle")
    return [x, y, w, h]


def exercise(app, pid, tmp, parent, pad, data, panels, verified):
    """After the idle window, require a response to each press on the saved card."""
    steps = {"radio": [(545, "favorites"), (545, "country"), (305, "countries"), (305, "stations")],
             "tv": [(545, "favorites"), (545, "all"), (305, "channels")],
             "warbler-deck": [(307, "equalizer")]}
    previous = panels["idle"]
    for key, label in steps[app]:
        press(pad, key)
        if not select.select([parent], [], [], 3)[0] or not draws(parent, .08):
            raise ValueError(f"no update at {label}")
        panels[label] = (tmp / "panel").read_bytes()
        check_panel(panels[label])
        if panels[label] == previous:
            raise ValueError(f"no change at {label}")
        previous = panels[label]
        data[label] = memory(pid, verified)


def capture(app, root, out, scratch, mode, seconds, case, verified):
    with contextlib.ExitStack() as stack:
        tmp = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=out.parent)))
        scratch.symlink_to(tmp)
        stack.callback(scratch.unlink)
        env, args = example(app, root, out, tmp, case)
        os.mkfifo(tmp / "pad")
        pad = os.open(tmp / "pad", os.O_RDWR | os.O_NONBLOCK)
        stack.callback(os.close, pad)
        (tmp / "panel").write_bytes(b"\xa5" * PANEL)
        parent, child = socket.socketpair()
        stack.enter_context(parent)
        stack.enter_context(child)
        fd = fcntl.fcntl(child, fcntl.F_DUPFD_CLOEXEC, 10)
        env["PROBE_FD"] = str(fd)
        fds = [fd]
        cmd = [str(out / app), *args]
        if mode == "trace":
            cmd = ["strace", "-qq", "-ff", "-ttt", "-yy", "-o", "trace", "-e",
                   "trace=read,pread64,readv,getdents64,openat,mmap,write,%process", *cmd]
        elif mode == "count":
            cmd = ["valgrind", "--quiet", "--tool=callgrind", "--callgrind-out-file=cg", *cmd]
        if app == "game-menu":
            cmd, menu = start_menu(stack, tmp, cmd, fds)
        log = stack.enter_context((tmp / "messages").open("w+"))
        child.close()
        try:
            task = subprocess.Popen(cmd, cwd=tmp, start_new_session=True, env=env, pass_fds=fds,
                                    stdout=log, stderr=log, stdin=subprocess.DEVNULL)
        finally:
            os.close(fd)
        data, panels = {}, {}
        try:
            for mark in ("P", "I"):
                limit = 90 if mode == "count" else 15
                deadline = time.monotonic() + limit
                while True:
                    left = deadline - time.monotonic()
                    if left <= 0:
                        raise TimeoutError(f"no {mark} after {limit} seconds")
                    parent.settimeout(left)
                    message = parent.recv(1)
                    if message != b"D":
                        break
                if message != mark.encode():
                    raise ValueError(f"wanted {mark}, got {message!r}")
                panels[mark] = (tmp / "panel").read_bytes()
                check_panel(panels[mark])
                if mode == "native":
                    data[mark] = memory(task.pid, verified)
                if mark == "P" and app == "game-menu":
                    panels["show"] = check_menu(menu)
                parent.sendall(b"+")
            if mode == "count":
                if task.wait(10):
                    raise ValueError(f"Callgrind exited with {task.returncode}")
                return instructions(tmp), panels
            if mode == "native":
                data["idle"] = idle(task.pid, parent, seconds, verified)
                panels["idle"] = (tmp / "panel").read_bytes()
                check_panel(panels["idle"])
                if case == "saved":
                    if not (tmp / "home/connected").exists():
                        raise ValueError("the player never accepted a connection")
                    exercise(app, task.pid, tmp, parent, pad, data, panels, verified)
                if app in ("playtime", "scraper") and panels["P"] == panels["idle"]:
                    raise ValueError("still showing the title")
                if app == "terminal" and panels["I"][:720*24*4] == panels["P"][:720*24*4]:
                    raise ValueError("no shell prompt")
            if task.poll() is not None:
                raise ValueError("screen closed before a button arrived")
            # Prove an ordinary button can still leave the screen.
            for code in ({"terminal": [316, 305], "warbler-deck": [304, 304]}.get(app, [304, 304, 304])):
                press(pad, code)
                try:
                    task.wait(.5)
                    break
                except subprocess.TimeoutExpired:
                    continue
            if task.wait(6):
                raise ValueError(f"exit {task.returncode} after Back")
            if mode == "trace":
                data = reads(tmp)
            return data, panels
        except Exception as exc:
            # Never include a shell transcript or traced file contents in a report.
            raise RuntimeError(f"{app} {out.name} {mode}: {exc} (status {task.poll()})") from exc
        finally:
            # Include only helpers in this run's private process group.
            with contextlib.suppress(ProcessLookupError):
                os.killpg(task.pid, signal.SIGKILL)
            task.wait(5)


def compare(app, label, old, new):
    if old != new:
        changed = [i for i in range(0, PANEL, 4) if old[i:i+4] != new[i:i+4]]
        y, x = divmod(changed[0] // 4, 720)
        what = "1 pixel differs" if len(changed) == 1 else f"{len(changed)} pixels differ"
        raise ValueError(f"{app} {label}: {what}, starting at {x},{y}")


def measure(app, trees, scratch, runs, seconds, profiles, output, verified, case):
    result = [{}, {}]
    references = {}
    for mode in profiles:
        samples = [[], []]
        for i in range(runs):
            panels = [None, None]
            for j in (i % 2, 1 - i % 2):
                metrics, panels[j] = capture(app, *trees[j], scratch, mode, seconds, case, verified)
                samples[j].append(metrics)
            if panels[0].keys() != panels[1].keys():
                raise ValueError("different checkpoints")
            for mark in panels[0]:
                if mark == "show":
                    if any(rect != references.setdefault(mark, rect) for rect in (p[mark] for p in panels)):
                        raise ValueError("different Game Menu rectangles")
                    continue
                if output and i == 0 and mode == "native":
                    kit = module(trees[1][0] / "apps/kit/try_app.py")
                    for bank in (0, 1):
                        kit.png(output / f"{app}-{case}-{trees[bank][1].name}-{mark}.png", panels[bank][mark])
                if mark == "idle" and app == "clock":  # the second can change between samples
                    continue
                compare(app, f"{mode}/{mark}", panels[0][mark], panels[1][mark])
                compare(app, f"repeat/{mode}/{mark}", references.setdefault(mark, panels[0][mark]), panels[0][mark])
        for j in (0, 1):
            result[j].setdefault("samples", {})[mode] = samples[j]
            for phase, keys in samples[j][0].items():
                result[j].setdefault(phase, {}).update(
                    {k: median(s[phase][k] for s in samples[j]) for k in keys})
    result[0]["matched"] = {k: hashlib.sha256(v).hexdigest() if isinstance(v, bytes) else v
                            for k, v in references.items()}
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument("--before", type=Path)
    source.add_argument("--git", nargs=2, metavar=("OLD", "NEW"), help="export two commits for the media checks")
    ap.add_argument("--after", type=Path, help="second directory, defaults to this tree")
    ap.add_argument("--sources", type=Path, help="local source dependencies for Terminal or Achievements")
    ap.add_argument("--case", choices=("first", "saved"), default="first")
    ap.add_argument("--revisions", nargs=2, metavar=("OLD", "NEW"), help="identify two exported trees")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--idle", type=float, default=3)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--panels", type=Path, help="write pictures from the first pair for inspection")
    ap.add_argument("--quick", action="store_true", help="skip strace and Callgrind")
    ap.add_argument("apps", nargs="*")
    args = ap.parse_args()
    regular_pages()
    verified = wake_control()
    if not verified:
        print("skip - could not verify wake counters, reporting voluntary switches separately", file=sys.stderr)
    names = args.apps or MEDIA
    if set(names) - SOURCES.keys() or args.runs < 1 or args.idle <= 0:
        ap.error(f"need positive runs, idle time and apps from {', '.join(SOURCES)}")
    if (args.case == "saved" or args.git) and set(names) - set(MEDIA):
        ap.error("--git and the saved case cover Radio, TV and Warbler Deck")
    if args.git and (args.after or args.revisions):
        ap.error("use --after and --revisions only with --before")
    if not args.sources and set(names) & {"terminal", "achievements"}:
        ap.error("pass --sources for Terminal or Achievements")
    results, failed = {}, []
    if args.panels:
        args.panels.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="bird-first-") as folder:
        home = Path(folder)
        if args.git:
            args.before, args.after = home / "before", home / "after"
            args.revisions = [export_media(ref, dest) for ref, dest in zip(args.git, (args.before, args.after))]
        if not args.after:
            args.after = HERE.parents[2]
        scratch = home / "current"
        trees = [(args.before.resolve(), home / "old"), (args.after.resolve(), home / "new")]
        for source, out in trees:
            compile_tree(source, out, args.sources and args.sources.resolve(), names, scratch)
        for name in names:
            try:
                profiles = ["native"] if args.quick else ["native", "trace", "count"]
                results[name] = measure(name, trees, scratch, args.runs, args.idle, profiles, args.panels,
                                        verified, args.case)
                print(name, json.dumps([{k: v for k, v in entry.items() if k in ("P", "I", "idle")}
                                        for entry in results[name]]), flush=True)
            except Exception as exc:
                failed.append(name)
                print("FAIL", name, exc, file=sys.stderr, flush=True)
    if args.json:
        args.json.write_text(json.dumps({"case": args.case, "runs": args.runs, "seconds": args.idle, "apps": results,
                                         "wake_control": verified, "failed": failed, "machine": platform.machine(),
                                         "kernel": platform.release(), "page_bytes": os.sysconf("SC_PAGE_SIZE"),
                                         "revisions": args.revisions}, indent=2) + "\n")
    if failed:
        sys.exit(f"failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
