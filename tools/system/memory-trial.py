#!/usr/bin/env python3
"""One game session under memory pressure, on a handheld, over SSH.

    memory-trial.py run none|zram [--1gb] --game PATH [--do ACTIONS] [--seconds N]
    memory-trial.py report [FILE]

With --game it needs nobody: it stops the menu, starts the game, plays the
ACTIONS, leaves after --seconds and brings the menu back. Without --game it
waits for someone to start one. It records the session in one JSON line: peak memory, major page faults, swap
traffic, memory kills and late pictures. `zram` adds compressed swap for this
session only and times each step. `--1gb` locks away what a 1 GB handheld
does not have. Docs: docs/IDLE_MEMORY.md, "Full memory".

ACTIONS run in order from the moment the game starts, for example
`wait:25,state,wait:5,press:start`. `state` loads RetroArch's current save
state slot; `press:NAME` taps a gamepad button (south, east, north, west, l,
r, l2, r2, select, start, up, down, left, right).

A guard process owns the locked memory, the menu it stopped and every changed
setting. It puts them back when this script ends for any reason, including
SIGKILL, or when its own time limit passes. It ends the game if free memory
stays almost gone, so SSH over USB keeps answering. If the guard dies, its
memory is freed with it.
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
import socket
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
FLOOR_KIB = 30_000     # this little free for FLOOR_S ends the game
FLOOR_S = 10
CONTENT = "/usr/bin/bird-scope"
RECORD = "/run/bird/content-session.pid"
REQUEST = "/run/bird/memory-trial.request"
SCOPES = "/sys/fs/cgroup/system.slice/bird-content-*.scope"
PAD = "H700 Gamepad"
BUTTONS = {"south": 0x130, "east": 0x131, "north": 0x133, "west": 0x134, "l": 0x136,
           "r": 0x137, "l2": 0x138, "r2": 0x139, "select": 0x13A, "start": 0x13B,
           "up": 0x220, "down": 0x221, "left": 0x222, "right": 0x223}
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


def systemctl(*args):
    program = os.environ.get("MEMTRIAL_SYSTEMCTL", "systemctl")
    return subprocess.run([program, *args], timeout=30).returncode


def stop_game():
    """As the exit chord does; kill the scope if that fails."""
    record = dict(line.split("=", 1) for line in read(RECORD).splitlines() if "=" in line)
    if game_pids() and record.get("unit") and record.get("invocation_id"):
        try:
            subprocess.run([CONTENT, "stop", record["unit"], record["invocation_id"]], timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            pass
    if game_pids():
        kill_game()


def kill_game():
    for scope in glob.glob(rooted(SCOPES)):
        try:
            with open(scope + "/cgroup.kill", "w") as f:
                f.write("1")
        except OSError:
            pass


def watch(life, limit_s):
    """Block until the owner is gone or the limit passes. Meanwhile end a game
    that has left no memory: thrashing would stall SSH and the USB link."""
    deadline, low_since = time.monotonic() + limit_s, None
    starved = False
    while (now := time.monotonic()) < deadline:
        if select.select([life], [], [], min(0.5, deadline - now))[0]:
            break
        available = table(read("/proc/meminfo")).get("MemAvailable", FLOOR_KIB)
        low_since = (low_since or now) if available < FLOOR_KIB else None
        if low_since and now - low_since >= FLOOR_S and not starved:
            starved = True
            kill_game()
    return starved


def guard(size_kib, limit_s, saved, zram, menu):
    """Fork the owner of the reservation and of everything to put back. Returns
    a function that ends it and says whether it had to end the game. The pipe
    closes when this process dies, however it dies."""
    life_r, life_w = os.pipe()
    ready_r, ready_w = os.pipe()
    done_r, done_w = os.pipe()
    pid = os.fork()
    if not pid:
        for end in (life_w, ready_r, done_r):
            os.close(end)
        os.setsid()
        for number in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM, signal.SIGPIPE):
            signal.signal(number, signal.SIG_IGN)
        answer, held, starved = b"ok", None, False
        try:
            try:  # the OOM killer must never free the reservation first
                write("/proc/self/oom_score_adj", -1000)
            except OSError:
                if not ROOT:
                    raise
            if size_kib:
                held = mmap.mmap(-1, size_kib * 1024,
                                 flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS)
                for offset in range(0, size_kib * 1024, mmap.PAGESIZE):
                    held[offset] = 1
            # The reservation, and the guard itself so thrashing cannot stall it.
            if libc.mlockall(1) and not ROOT:
                raise OSError(ctypes.get_errno(), "mlockall")
        except (OSError, ValueError, MemoryError) as error:
            answer = f"reservation failed: {error}".encode()
        os.write(ready_w, answer)
        os.close(ready_w)
        try:
            if answer == b"ok":
                starved = watch(life_r, limit_s)
            if menu:
                stop_game()
        finally:
            if held is not None:
                held.close()  # free first: swapoff needs the room
            restore(saved, zram)
            if menu:
                systemctl("start", "essway")
            try:
                os.write(done_w, b"1" if starved else b"0")
            except OSError:
                pass  # the owner is gone
            os._exit(0)
    for end in (life_r, ready_w, done_w):
        os.close(end)
    answer = os.read(ready_r, 200)
    os.close(ready_r)

    def end():
        os.close(life_w)
        starved = os.read(done_r, 1) == b"1"
        os.close(done_r)
        os.waitpid(pid, 0)
        return starved

    if answer != b"ok":
        end()
        raise SystemExit(answer.decode() or "guard died")
    return end


def actions(text):
    """`wait:5,press:a,state` as (seconds after game start, action)."""
    at, out = 0.0, []
    for step in filter(None, text.split(",")):
        kind, _, value = step.partition(":")
        if kind == "wait":
            at += float(value)
        elif kind == "state" and not value or kind == "press" and value in BUTTONS:
            out.append((at, step))
            at += 0.3
        else:
            raise SystemExit(f"unknown action {step!r}")
    return out


def pad_node():
    for name in glob.glob("/sys/class/input/event*/device/name"):
        with open(name) as f:
            if f.read().strip() == PAD:
                return "/dev/input/" + name.split("/")[4]
    raise SystemExit("no gamepad found")


def act(step, pad):
    if step == "state":
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.sendto(b"LOAD_STATE\n", ("127.0.0.1", 55355))
        return
    code = BUTTONS[step.partition(":")[2]]
    fd = os.open(pad, os.O_WRONLY)
    try:
        for value in (1, 0):  # an event written to the node reaches its readers
            os.write(fd, struct.pack("llHHi", 0, 0, 1, code, value) +
                     struct.pack("llHHi", 0, 0, 0, 0, 0))
            time.sleep(0.08)
    finally:
        os.close(fd)


def launch(game):
    """Start a game as the menu would, with the menu stopped."""
    with open(rooted(REQUEST), "w") as f:
        f.write(f"{3 if game.endswith('.sh') else 1}\n\n{os.path.basename(game)}\n{game}\n")
    log = open("/tmp/memory-trial-game.log", "a")
    return subprocess.Popen([CONTENT, "run", REQUEST], stdout=log, stderr=log,
                            start_new_session=True)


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


def session(screen, seconds, wait_s, steps=(), pad=None, owner=None):
    """Wait for a game, then watch it until it ends or `seconds` pass."""
    deadline = time.monotonic() + wait_s
    steps = list(steps)
    while not game_pids():
        if owner and owner.poll() is not None:
            raise SystemExit(f"the game did not start (exit {owner.returncode}); "
                             "see /tmp/memory-trial-game.log")
        if time.monotonic() > deadline:
            raise SystemExit("no game started")
        time.sleep(0.02)
    began = time.monotonic()
    before = table(read("/proc/vmstat"))
    shown, pictures = screen.read(), []
    lowest, peak_rss, name, next_sample = None, 0, "", 0.0
    while (now := time.monotonic()) - began < seconds:
        if steps and now - began >= steps[0][0]:
            act(steps.pop(0)[1], pad)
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
    return {"game": name, "actions_left": len(steps), "seconds": round(time.monotonic() - began, 1),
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
    if args.game and not os.path.exists(rooted(args.game)):
        raise SystemExit(f"no such game: {args.game}")
    steps = actions(args.do)
    pad = pad_node() if any(a.startswith("press:") for _, a in steps) else None
    screen = Screen()
    saved = {name: read("/proc/sys/vm/" + name).strip() for name in SYSCTLS}
    zram = args.arm == "zram"
    end = guard(reserve, args.wait + args.seconds + 60, saved, zram, bool(args.game))
    owner = None
    try:
        record = {"arm": args.arm, "total_kib": total, "reserved_kib": reserve,
                  "build": [line for line in read("/etc/os-release").splitlines()
                            if line.startswith(("VERSION=", "BUILD_ID="))]}
        if args.game and systemctl("stop", "essway"):
            raise SystemExit("could not stop the menu")
        if zram:
            record["zram_ms"] = zram_on((total - reserve) // 2, args.swappiness)
            record["zram_algorithm"] = read("/sys/block/zram0/comp_algorithm").strip()
        write("/proc/sys/vm/drop_caches", 3)  # every session starts cold
        if args.game:
            owner = launch(args.game)
        else:
            print("ready: start the game", flush=True)
        record.update(session(screen, args.seconds, args.wait, steps, pad, owner))
        if zram:
            fields = read("/sys/block/zram0/mm_stat").split()
            record["zram_stored_bytes"], record["zram_used_bytes"] = int(fields[0]), int(fields[2])
        if args.label:
            record["game"] = args.label
        record["peak_used_kib"] = total - reserve - record["lowest_available_kib"]
        # A game that ended by itself was killed or crashed.
        record["ended_early"] = record["seconds"] < args.seconds - 1
        if owner:
            stop_game()
            record["exit"] = owner.wait(60)
    finally:
        starved = end()
    record["starved"] = starved
    line = json.dumps(record)
    with open(rooted(args.output), "a") as f:
        f.write(line + "\n")
    print(line)


def report(lines):
    groups = {}
    for line in lines:
        r = json.loads(line)
        ram = "1GB" if r["total_kib"] - r["reserved_kib"] <= SMALL_KIB else "2GB"
        groups.setdefault((r["game"], ram, r["arm"]), []).append(r)
    out = ["game | RAM | swap | n | peak MiB | lowest free MiB | major faults | late start/play | "
           "pictures/s | first picture ms | kills | ended early"]
    for key, rows in sorted(groups.items()):
        def middle(value):
            seen = [v for v in map(value, rows) if v is not None]
            return f"{statistics.median(seen):g}" if seen else "-"
        out.append(" | ".join([*key, str(len(rows)),
                               middle(lambda r: round(r["peak_used_kib"] / 1024)),
                               middle(lambda r: round(r["lowest_available_kib"] / 1024)),
                               middle(lambda r: r["pgmajfault"]),
                               middle(lambda r: r["start"]["late"]) + "/" +
                               middle(lambda r: r["play"]["late"]),
                               middle(lambda r: r["play"]["per_second"]),
                               middle(lambda r: r["first_picture_ms"]),
                               str(sum(r["oom_kill"] + r.get("starved", False) for r in rows)),
                               str(sum(r.get("ended_early", False) for r in rows))]))
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("run")
    one.add_argument("arm", choices=("none", "zram"))
    one.add_argument("--1gb", dest="one_gb", action="store_true")
    one.add_argument("--game", help="start this game unattended")
    one.add_argument("--do", default="", help="actions once it has started")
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
