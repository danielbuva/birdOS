#!/usr/bin/env python3
"""Measure exit-to-menu latency (Stage 12 L4) on the RG34XX-SP over USB.

    ./bird-return-latency.py -n 10                 press Select+Start in a game
    ./bird-return-latency.py -n 10 --auto-exit 8   the probe exits for you

Start a game, then (in the default mode) press the exit chord, Select+Start.
With --auto-exit SECONDS the probe runs the same exit helper the controls
daemon runs for the chord, SECONDS after each game starts, so you only start
the game again each time the menu is back.
With --open PRESSES it needs nobody: it opens the game from the menu with these
buttons, such as a,down,a, and again with A after --rest seconds in the menu.
A second before its own exit it also counts what is left from earlier: mounts,
apps' mounts, loop devices, processes, hooks and memory (`left` in each record).

For every return it reports, in ms after the chord (the evdev timestamp of
the second key, or the moment the probe runs the helper):

  helper       the exit helper started (content-exit-latest.log)
  provider     the game's process returned (session log provider-returned)
  cleanup      the runner finished its cleanup (session log cleanup-complete)
  supervisor   the supervisor saw the runner's result
  menu         the replacement launcher's first interactive frame
               (mtime of /run/bird/bird-first-frame-ready)

`menu` is L4. The gaps between the columns show where the time goes.
"""

import argparse
from datetime import datetime, timezone
import importlib.util
import json
import math
from pathlib import Path
import re
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
STEPS = ("helper", "provider", "cleanup", "supervisor", "menu")

DEVICE_PROBE = r'''
import fcntl, json, os, re, select, struct, subprocess, sys, time

COUNT = int(sys.argv[1])
AUTO = float(sys.argv[2])
OPEN = [b for b in (sys.argv[3] if len(sys.argv) > 3 else "").split(",") if b]
REST = float(sys.argv[4]) if len(sys.argv) > 4 else 0
LOG = "/storage/bird-data/Bird/log"
RUN = "/run/bird"
SESSION = RUN + "/content-session.pid"
MARKER = "/run/bird/bird-first-frame-ready"
HELPER = ["/flash/bird/bird-fixed-control-exit.sh"]
PROGRAM = "/usr/bin/bird-scope"
try:  # builds after 19 end a game without the script
    with open(PROGRAM, "rb") as handle:
        if b"/content-exit-latest.log" in handle.read():
            HELPER = [PROGRAM, "exit"]
except OSError:
    pass
EVIOCGNAME = (2 << 30) | (256 << 16) | (ord("E") << 8) | 0x06
EVIOCSCLOCKID = (1 << 30) | (4 << 16) | (ord("E") << 8) | 0xA0
EVENT = struct.Struct("llHHi")
SELECT, START = 314, 315
BUTTONS = dict(a=305, b=304, up=544, down=545, left=546, right=547)


def emit(**record):
    print(json.dumps(record), flush=True)


def boot_offset():
    # realtime - boottime, in seconds; log uptimes are CLOCK_BOOTTIME.
    return time.clock_gettime(time.CLOCK_REALTIME) - time.clock_gettime(time.CLOCK_BOOTTIME)


def open_input(write=False):
    for name in sorted(os.listdir("/dev/input")):
        if name.startswith("event"):
            fd = os.open("/dev/input/" + name, (os.O_RDWR if write else os.O_RDONLY) | os.O_NONBLOCK)
            label = fcntl.ioctl(fd, EVIOCGNAME, bytes(256)).split(b"\0", 1)[0].decode()
            if label == "H700 Gamepad":
                fcntl.ioctl(fd, EVIOCSCLOCKID, struct.pack("i", time.CLOCK_REALTIME))
                return fd
            os.close(fd)
    raise SystemExit("no H700 Gamepad input")


def wait_chord(fd):
    held = set()
    while True:
        select.select([fd], [], [])
        try:
            data = os.read(fd, EVENT.size * 64)
        except BlockingIOError:
            continue
        for offset in range(0, len(data) - EVENT.size + 1, EVENT.size):
            sec, usec, kind, code, value = EVENT.unpack_from(data, offset)
            if kind != 1 or code not in (SELECT, START):
                continue
            if value:
                held.add(code)
                if held == {SELECT, START}:
                    return sec + usec / 1e6
            else:
                held.discard(code)


def uptime_after(path, pattern, start, end):
    try:
        with open(path, errors="replace") as handle:
            text = handle.read()
    except OSError:
        return None
    # Shared helper/supervisor logs may contain older or newer sessions.
    # /proc/uptime rounds down to centiseconds.
    found = re.findall(pattern + r".*?uptime=([0-9]+[.][0-9]+)", text)
    # A helper starting within the chord's own clock tick can otherwise
    # appear to start before the chord. Report the lower bound of the
    # overlapping interval, preserving ambiguity detection for repeated logs.
    points = [max(start, float(t)) for t in found if start - 0.01 < float(t) <= end]
    return points[0] if len(points) == 1 else None


def mtime(path):
    try:
        return os.stat(path).st_mtime_ns / 1e9
    except OSError:
        return None


def field(path, key):
    try:
        with open(path, errors="replace") as handle:
            values = [line.rstrip("\n").partition("=")[2] for line in handle
                      if line.startswith(key + "=")]
    except FileNotFoundError:
        return None
    return values[0] if len(values) == 1 else None


def current_session():
    token = field(SESSION, "session_token")
    if not token or not re.fullmatch(r"[a-f0-9]{8}-[0-9]+-[0-9]+", token):
        return None
    state = RUN + "/content-runner-" + token + ".state"
    # The native lease carries only the runner identity. Match its open
    # log against the scope tick, which can differ from the PID start tick.
    # Keep this lookup in the probe, off the launch path.
    if field(state, "version") == "3":
        boot, pid, _ = token.split("-")
        unit = field(SESSION, "unit") or ""
        scope = re.fullmatch(r"bird-content-" + boot + "-" + pid + r"-([0-9]+)[.]scope", unit)
        if not scope or field(state, "session_token") != token:
            return None
        try:
            path = os.readlink("/proc/" + pid + "/fd/1")
        except OSError:
            return None
        suffix = scope[1] + r"-kind[0-9]+[.]log"
    else:
        path = field(state, "session_log")
        suffix = r"[0-9]+-(?:kind[0-9]+|portmaster)[.]log"
    prefix = LOG + "/stock-root-content-" + token[:8] + "-"
    if not path or not re.fullmatch(re.escape(prefix) + suffix, path):
        return None
    if field(SESSION, "session_token") != token:
        return None
    return token, path


def auto_exit(token):
    if field(SESSION, "session_token") != token:
        raise SystemExit("game ended or changed before automatic exit")
    # The script also checks the token under the real session lock.
    env = dict(os.environ, BIRD_EXPECTED_SESSION_TOKEN=token, BIRD_REQUIRE_SESSION_RECORD="1")
    chord = time.clock_gettime(time.CLOCK_REALTIME)
    subprocess.Popen(HELPER, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    return chord


def press(names):
    fd = open_input(write=True)
    for name in names:
        for value in (1, 0):
            os.write(fd, EVENT.pack(0, 0, 1, BUTTONS[name], value) + EVENT.pack(0, 0, 0, 0, 0))
            time.sleep(0.06)
        time.sleep(0.5)
    os.close(fd)


def left():
    """What earlier games and apps left. Before the exit, never inside it."""
    with open("/proc/self/mountinfo") as handle:
        places = [line.split()[4] for line in handle]
    with open("/proc/meminfo") as handle:
        memory = {line.split(":")[0]: int(line.split()[1]) for line in handle}
    return dict(mounts=len(places), apps=sum(p.startswith("/run/bird/apps/") for p in places),
                loops=sum(os.path.exists("/sys/block/" + d + "/loop/backing_file")
                          for d in os.listdir("/sys/block")),
                processes=sum(d.isdigit() for d in os.listdir("/proc")),
                hooks=sum(d.startswith("bird-hook-") for d in os.listdir("/sys/fs/cgroup/system.slice")),
                **{key.lower(): memory[key] for key in ("MemFree", "MemAvailable", "Cached", "Slab")})


emit(kind="ready", auto=AUTO)
for index in range(COUNT):
    if OPEN:
        time.sleep(REST)
        press(OPEN if not index else ["a"])
    active = current_session()
    while active is None:
        time.sleep(0.05)
        active = current_session()
    token, session = active
    emit(kind="session", index=index, session_token=token)
    remains = None
    if AUTO:
        time.sleep(max(0, AUTO - 1))
        remains = left()
        time.sleep(min(1, AUTO))
        chord = auto_exit(token)
    else:
        # A chord from the preceding game must not be queued for this one.
        inp = open_input()
        try:
            chord = wait_chord(inp)
        finally:
            os.close(inp)
    deadline = time.monotonic() + 30
    menu = None
    while time.monotonic() < deadline:
        stamp = mtime(MARKER)
        if stamp is not None and stamp > chord:
            menu = stamp
            break
        time.sleep(0.002)
    time.sleep(1.0)  # let the runner publish its session log
    offset = boot_offset()
    window = (chord - offset, (menu or time.time()) - offset)
    points = dict(
        helper=uptime_after(LOG + "/content-exit-latest.log", r"Bird foreground exit request", *window),
        provider=uptime_after(session, r"Bird content stage=provider-returned", *window),
        cleanup=uptime_after(session, r"Bird content stage=cleanup-complete", *window),
        supervisor=uptime_after(LOG + "/stock-root-supervisor.log", r"bird content result=", *window),
    )
    record = {name: None if value is None else round((value + offset - chord) * 1000, 2)
              for name, value in points.items()}
    record["menu"] = None if menu is None else round((menu - chord) * 1000, 2)
    record.update(kind="return", index=index, left=remains, session_log=os.path.basename(session),
                  session_token=token, auto=bool(AUTO))
    emit(**record)
    while field(SESSION, "session_token") == token:
        time.sleep(0.05)
emit(kind="done")
'''


def load_bench():
    spec = importlib.util.spec_from_file_location("bird_bench", ROOT / "bird-bench.py")
    bench = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bench)
    return bench


def summarize(records):
    out = dict(returns=len(records))
    for step in STEPS:
        values = sorted(r[step] for r in records if r.get(step) is not None)
        if not values:
            continue
        if len(values) > 1:
            p25, _, p75 = statistics.quantiles(values, n=4, method="inclusive")
        else:
            p25 = p75 = values[0]
        out[step] = dict(n=len(values), median=statistics.median(values), p25=p25, p75=p75,
                         min=values[0], max=values[-1])
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-n", type=int, default=10, help="returns to measure")
    parser.add_argument("--auto-exit", type=float, default=0, metavar="SECONDS",
                        help="run the exit helper this long after each game starts")
    parser.add_argument("--open", default="", metavar="PRESSES", help="open the game by itself: a,b,up,down,left,right")
    parser.add_argument("--rest", type=float, default=12, metavar="SECONDS",
                        help="with --open: time in the menu, enough for what apps do after a game")
    parser.add_argument("--out", type=Path, metavar="DIR")
    args = parser.parse_args(argv)
    if args.n < 1 or not math.isfinite(args.auto_exit) or args.auto_exit < 0:
        parser.error("-n must be at least 1 and --auto-exit nonnegative")
    if args.open and (not args.auto_exit or not re.fullmatch(r"(a|b|up|down|left|right)(,(a|b|up|down|left|right))*", args.open)):
        parser.error("--open needs --auto-exit and names of buttons")
    bench = load_bench()
    program = bench.os.environ.get("BIRD_BENCH_USB", str(ROOT / "bird-usb.sh"))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    directory = args.out or ROOT / "kernel/work/bench" / stamp
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "return.jsonl"
    process = subprocess.Popen(
        [program, "ssh", f"LC_ALL=C /usr/bin/python3 -u -B - {args.n} {args.auto_exit:g}"
         + (f" {args.open} {args.rest:g}" if args.open else "")],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, errors="replace")
    process.stdin.write(DEVICE_PROBE)
    process.stdin.close()
    returns = []
    with process.stdout, path.open("w", encoding="utf-8") as output:
        for line in process.stdout:
            try:
                record = json.loads(line)
            except ValueError:
                print(line.rstrip(), file=sys.stderr)
                continue
            output.write(json.dumps(record) + "\n")
            if record["kind"] == "ready":
                print("Start a game." + ("" if record["auto"] else
                                         " Press Select+Start to leave it.")
                      + " Start one again each time the menu is back.")
            elif record["kind"] == "return":
                returns.append(record)
                print(f"  {len(returns):3d} " + "  ".join(
                    f"{step}={'-' if record[step] is None else format(record[step], '.0f')}"
                    for step in STEPS))
    status = process.wait()
    summary = summarize(returns)
    (directory / "return-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    print(f"raw records in {path}")
    return status or int(summary.get("menu", {}).get("n", 0) != args.n)


if __name__ == "__main__":
    sys.exit(main())
