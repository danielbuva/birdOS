#!/usr/bin/env python3
"""One game session under memory pressure, on a handheld, over SSH.

    memory-trial.py run none|zram [--1gb] [--seconds N] [--label NAME]
    memory-trial.py report [FILE]

Start it at the menu, then start a game, play the scene and leave it. It
records the session in one JSON line: peak memory, major page faults, swap
traffic, memory kills and late pictures. `zram` adds compressed swap for this
session only and times each step. `--1gb` locks away what a 1 GB handheld
does not have. Docs: docs/IDLE_MEMORY.md, "Full memory".

A guard process owns the locked memory and every changed setting. It puts
them back when this script ends for any reason, including SIGKILL, or when
its own time limit passes. If the guard dies, its memory is freed with it.
"""
import argparse
import ctypes
import fcntl
import glob
import json
import mmap
import os
import select
import signal
import statistics
import struct
import subprocess
import sys
import time

ROOT = os.environ.get("MEMTRIAL_ROOT", "")  # host tests
OUTPUT = "/storage/memory-trial.jsonl"
# MemTotal of a 1 GB handheld, kB: a 2 GB unit reports about 2038500, and the
# page records for the second gigabyte (16 MB) would not exist there.
ONE_GB_KIB = 1_000_000
SMALL_KIB = 1_500_000  # at or below this the handheld has 1 GB already
LATE_US = 25_000       # as docs/GAMING_STACK.md counts late frames
POLL_S = 0.004
SYSCTLS = ("swappiness", "page-cluster")
VMSTAT = ("pgmajfault", "pswpin", "pswpout", "oom_kill", "workingset_refault_anon",
          "workingset_refault_file", "allocstall_dma", "allocstall_dma32",
          "allocstall_normal", "allocstall_movable")

libc = ctypes.CDLL(None, use_errno=True)


def rooted(path):
    return ROOT + path


def read(path, default=""):
    try:
        with open(rooted(path)) as f:
            return f.read()
    except OSError:
        return default


def write(path, value):
    with open(rooted(path), "w") as f:
        f.write(str(value))


def table(text):
    """/proc/meminfo, /proc/vmstat and /proc/PID/status: name -> first number."""
    out = {}
    for line in text.splitlines():
        parts = line.replace(":", " ").split()
        if len(parts) > 1 and parts[1].isdigit():
            out[parts[0]] = int(parts[1])
    return out


def reserve_kib(total_kib):
    """What to lock so this handheld has a 1 GB one's memory. Nothing on 1 GB."""
    return 0 if total_kib <= SMALL_KIB else total_kib - ONE_GB_KIB


def frame_stats(times_us):
    """Gaps between new pictures on screen."""
    gaps = [b - a for a, b in zip(times_us, times_us[1:])]
    if not gaps:
        return {"pictures": len(times_us), "per_second": 0.0, "late": 0, "longest_ms": 0.0}
    return {"pictures": len(times_us),
            "per_second": round(len(gaps) * 1e6 / (times_us[-1] - times_us[0]), 1),
            "late": sum(g > LATE_US for g in gaps),
            "longest_ms": round(max(gaps) / 1000, 1)}


class Screen:
    """Which framebuffer each display plane shows. Read only, never master."""
    DROP_MASTER, SET_CAP = 0x641F, 0x4010640D
    PLANES, PLANE = 0xC01064B5, 0xC02064B6

    def __init__(self):
        for path in sorted(glob.glob("/dev/dri/card*")):
            fd = os.open(path, os.O_RDWR | os.O_CLOEXEC)
            # The first opener of an unowned card becomes its master, which
            # would take the screen from the game about to start.
            try:
                fcntl.ioctl(fd, self.DROP_MASTER)
            except OSError:
                pass
            try:
                fcntl.ioctl(fd, self.SET_CAP, struct.pack("QQ", 2, 1))  # all planes
                ids = (ctypes.c_uint32 * 32)()
                request = bytearray(struct.pack("QI4x", ctypes.addressof(ids), 32))
                fcntl.ioctl(fd, self.PLANES, request)
                count = struct.unpack("QI4x", request)[1]
            except OSError:
                count = 0
            if count:
                self.fd, self.ids = fd, list(ids[:min(count, 32)])
                return
            os.close(fd)
        raise SystemExit("no display planes found")

    def read(self):
        shown = []
        for plane in self.ids:
            request = bytearray(struct.pack("6IQ", plane, 0, 0, 0, 0, 0, 0))
            fcntl.ioctl(self.fd, self.PLANE, request)
            shown.append(struct.unpack("6IQ", request)[2])
        return tuple(shown)


def restore(saved, zram):
    if zram:
        if libc.swapoff(b"/dev/zram0") and ctypes.get_errno() != 22:
            print("swapoff failed; a restart clears it", file=sys.stderr)
        try:
            write("/sys/block/zram0/reset", 1)
        except OSError:
            pass
    for name, value in saved.items():
        try:
            write("/proc/sys/vm/" + name, value)
        except OSError as error:
            print(f"could not restore vm.{name}: {error}", file=sys.stderr)


def guard(size_kib, limit_s, saved, zram):
    """Fork the owner of the reservation and the restore. Returns a function
    that ends it. The pipe closes when this process dies, however it dies."""
    life_r, life_w = os.pipe()
    ready_r, ready_w = os.pipe()
    pid = os.fork()
    if not pid:
        os.close(life_w)
        os.close(ready_r)
        os.setsid()
        for number in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM, signal.SIGPIPE):
            signal.signal(number, signal.SIG_IGN)
        answer, held = b"ok", None
        try:
            if size_kib:
                try:  # the OOM killer must never free the reservation first
                    write("/proc/self/oom_score_adj", -1000)
                except OSError:
                    if not ROOT:
                        raise
                held = mmap.mmap(-1, size_kib * 1024,
                                 flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS)
                for offset in range(0, size_kib * 1024, mmap.PAGESIZE):
                    held[offset] = 1
                start = ctypes.addressof(ctypes.c_char.from_buffer(held))
                if libc.mlock(ctypes.c_void_p(start), ctypes.c_size_t(size_kib * 1024)):
                    raise OSError(ctypes.get_errno(), "mlock")
        except (OSError, ValueError, MemoryError) as error:
            answer = f"reservation failed: {error}".encode()
        os.write(ready_w, answer)
        os.close(ready_w)
        if answer == b"ok":
            select.select([life_r], [], [], limit_s)
        if held is not None:
            held.close()  # free first: swapoff needs the room
        restore(saved, zram)
        os._exit(0)
    os.close(life_r)
    os.close(ready_w)
    answer = os.read(ready_r, 200)
    os.close(ready_r)

    def end():
        os.close(life_w)
        os.waitpid(pid, 0)

    if answer != b"ok":
        end()
        raise SystemExit(answer.decode() or "guard died")
    return end


def zram_on(size_kib, swappiness):
    """Set up compressed swap. Returns each step's time in ms."""
    steps, at = {}, time.monotonic()

    def step(name):
        nonlocal at
        now = time.monotonic()
        steps[name] = round((now - at) * 1000, 2)
        at = now

    subprocess.run(["modprobe", "zram"], check=True)
    step("modprobe")
    try:
        write("/sys/block/zram0/comp_algorithm", "lz4")
    except OSError:
        pass  # the kernel's default is recorded instead
    write("/sys/block/zram0/disksize", size_kib * 1024)
    step("size")
    with open("/dev/zram0", "r+b", buffering=0) as device:
        header = bytearray(mmap.PAGESIZE)
        struct.pack_into("II", header, 1024, 1, size_kib * 1024 // mmap.PAGESIZE - 1)
        header[-10:] = b"SWAPSPACE2"
        device.write(header)
    step("mkswap")
    if libc.swapon(b"/dev/zram0", 0):
        raise OSError(ctypes.get_errno(), "swapon")
    step("swapon")
    write("/proc/sys/vm/page-cluster", 0)  # read one page back, not eight
    write("/proc/sys/vm/swappiness", swappiness)
    return steps


def game_pids():
    pids = []
    for path in glob.glob(rooted("/sys/fs/cgroup/system.slice/bird-content-*.scope/cgroup.procs")):
        try:
            with open(path) as f:
                pids += [int(p) for p in f.read().split()]
        except OSError:
            pass
    return pids


def game_name(pid):
    args = read(f"/proc/{pid}/cmdline").split("\0")
    paths = [a for a in args if a.startswith("/storage/")]
    return os.path.basename(paths[0]) if paths else os.path.basename(args[0])


def session(screen, seconds, wait_s):
    """Wait for a game, then watch it until it ends or `seconds` pass."""
    deadline = time.monotonic() + wait_s
    while not game_pids():
        if time.monotonic() > deadline:
            raise SystemExit("no game started")
        time.sleep(0.02)
    began = time.monotonic()
    before = table(read("/proc/vmstat"))
    shown, pictures = screen.read(), []
    lowest, peak_rss, name, next_sample = None, 0, "", 0.0
    while (now := time.monotonic()) - began < seconds:
        current = screen.read()
        if current != shown:
            shown = current
            pictures.append(int((now - began) * 1e6))
        if now >= next_sample:
            next_sample = now + 0.5
            pids = game_pids()
            if not pids:
                break
            available = table(read("/proc/meminfo"))["MemAvailable"]
            lowest = available if lowest is None else min(lowest, available)
            rss = {p: table(read(f"/proc/{p}/status")).get("VmRSS", 0) for p in pids}
            peak_rss = max(peak_rss, sum(rss.values()))
            name = game_name(max(rss, key=rss.get))
        time.sleep(POLL_S)
    after = table(read("/proc/vmstat"))
    counts = {k: after.get(k, 0) - before.get(k, 0) for k in VMSTAT}
    counts["allocstall"] = sum(counts.pop(k) for k in VMSTAT if k.startswith("allocstall_"))
    return {"game": name, "seconds": round(time.monotonic() - began, 1),
            "first_picture_ms": round(pictures[0] / 1000) if pictures else None,
            "lowest_available_kib": lowest, "game_peak_rss_kib": peak_rss,
            # Loading is where pressure shows first, so it is counted apart.
            "start": frame_stats([t for t in pictures if t < 20e6]),
            "play": frame_stats([t for t in pictures if t >= 20e6]), **counts}


def run(args):
    if os.path.exists(rooted("/proc/swaps")) and len(read("/proc/swaps").splitlines()) > 1:
        raise SystemExit("swap is already on; restart the handheld first")
    if game_pids():
        raise SystemExit("a game is running; start this at the menu")
    memory = table(read("/proc/meminfo"))
    total = memory["MemTotal"]
    reserve = reserve_kib(total) if args.one_gb else 0
    if reserve and memory["MemAvailable"] < reserve + 300_000:
        raise SystemExit("not enough free memory to reserve")
    screen = Screen()
    saved = {name: read("/proc/sys/vm/" + name).strip() for name in SYSCTLS}
    zram = args.arm == "zram"
    end = guard(reserve, args.wait + args.seconds + 60, saved, zram)
    try:
        record = {"arm": args.arm, "total_kib": total, "reserved_kib": reserve,
                  "build": [line for line in read("/etc/os-release").splitlines()
                            if line.startswith(("VERSION=", "BUILD_ID="))]}
        if zram:
            record["zram_ms"] = zram_on((total - reserve) // 2, args.swappiness)
            record["zram_algorithm"] = read("/sys/block/zram0/comp_algorithm").strip()
        write("/proc/sys/vm/drop_caches", 3)  # every session starts cold
        print("ready: start the game", flush=True)
        record.update(session(screen, args.seconds, args.wait))
        if zram:
            fields = read("/sys/block/zram0/mm_stat").split()
            record["zram_stored_bytes"], record["zram_used_bytes"] = int(fields[0]), int(fields[2])
        if args.label:
            record["game"] = args.label
        record["peak_used_kib"] = total - reserve - record["lowest_available_kib"]
        line = json.dumps(record)
        with open(rooted(args.output), "a") as f:
            f.write(line + "\n")
        print(line)
    finally:
        end()


def report(lines):
    groups = {}
    for line in lines:
        r = json.loads(line)
        ram = "1GB" if r["total_kib"] - r["reserved_kib"] <= SMALL_KIB else "2GB"
        groups.setdefault((r["game"], ram, r["arm"]), []).append(r)
    out = ["game | RAM | swap | n | peak MiB | major faults | late start/play | "
           "pictures/s | first picture ms | kills"]
    for key, rows in sorted(groups.items()):
        def middle(value):
            seen = [v for v in map(value, rows) if v is not None]
            return f"{statistics.median(seen):g}" if seen else "-"
        out.append(" | ".join([*key, str(len(rows)),
                               middle(lambda r: round(r["peak_used_kib"] / 1024)),
                               middle(lambda r: r["pgmajfault"]),
                               middle(lambda r: r["start"]["late"]) + "/" +
                               middle(lambda r: r["play"]["late"]),
                               middle(lambda r: r["play"]["per_second"]),
                               middle(lambda r: r["first_picture_ms"]),
                               str(sum(r["oom_kill"] for r in rows))]))
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("run")
    one.add_argument("arm", choices=("none", "zram"))
    one.add_argument("--1gb", dest="one_gb", action="store_true")
    one.add_argument("--seconds", type=int, default=180)
    one.add_argument("--wait", type=int, default=300)
    one.add_argument("--swappiness", type=int, default=100)
    one.add_argument("--label")
    one.add_argument("--output", default=OUTPUT)
    summary = commands.add_parser("report")
    summary.add_argument("file", nargs="?", default=OUTPUT)
    args = parser.parse_args(argv)
    if args.command == "report":
        with open(args.file) as f:
            print(report(f))
    else:
        run(args)


if __name__ == "__main__":
    main()
