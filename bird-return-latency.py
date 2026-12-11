#!/usr/bin/env python3
"""Measure exit-to-menu latency (Stage 12 L4) on the RG34XX-SP over USB.

    ./bird-return-latency.py -n 10                 press Select+Start in a game
    ./bird-return-latency.py -n 10 --auto-exit 8   the probe exits for you

Start a game, then (in the default mode) press the exit chord, Select+Start.
With --auto-exit SECONDS the probe runs the same exit helper the controls
daemon runs for the chord, SECONDS after each game starts, so you only start
the game again each time the menu is back.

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
from pathlib import Path
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
STEPS = ("helper", "provider", "cleanup", "supervisor", "menu")

DEVICE_PROBE = r'''
import fcntl, glob, json, os, re, select, struct, subprocess, sys, time

COUNT = int(sys.argv[1])
AUTO = float(sys.argv[2])
LOG = "/storage/bird-data/Bird/log"
SESSION = "/run/bird/content-session.pid"
MARKER = "/run/bird/bird-first-frame-ready"
HELPER = "/flash/bird/bird-fixed-control-exit.sh"
EVIOCGNAME = (2 << 30) | (256 << 16) | (ord("E") << 8) | 0x06
EVIOCSCLOCKID = (1 << 30) | (4 << 16) | (ord("E") << 8) | 0xA0
EVENT = struct.Struct("llHHi")
SELECT, START = 314, 315


def emit(**record):
    print(json.dumps(record), flush=True)


def boot_offset():
    # realtime - boottime, in seconds; log uptimes are CLOCK_BOOTTIME.
    return time.clock_gettime(time.CLOCK_REALTIME) - time.clock_gettime(time.CLOCK_BOOTTIME)


def open_input():
    for name in sorted(os.listdir("/dev/input")):
        if name.startswith("event"):
            fd = os.open("/dev/input/" + name, os.O_RDONLY | os.O_NONBLOCK)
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


def uptime_after(path, pattern):
    try:
        text = open(path, errors="replace").read()
    except OSError:
        return None
    found = re.findall(pattern + r".*?uptime=([0-9.]+)", text)
    return float(found[-1]) if found else None


def mtime(path):
    try:
        return os.stat(path).st_mtime_ns / 1e9
    except OSError:
        return None


inp = open_input()
emit(kind="ready", auto=AUTO)
for index in range(COUNT):
    while not os.path.exists(SESSION):
        time.sleep(0.05)
    emit(kind="session", index=index)
    if AUTO:
        time.sleep(AUTO)
        chord = time.clock_gettime(time.CLOCK_REALTIME)
        subprocess.Popen([HELPER], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    else:
        chord = wait_chord(inp)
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
    sessions = sorted(glob.glob(LOG + "/stock-root-content-*-*.log"), key=os.path.getmtime)
    session = sessions[-1] if sessions else ""
    points = dict(
        helper=uptime_after(LOG + "/content-exit-latest.log", r"Bird foreground exit request"),
        provider=uptime_after(session, r"Bird content stage=provider-returned"),
        cleanup=uptime_after(session, r"Bird content stage=cleanup-complete"),
        supervisor=uptime_after(LOG + "/stock-root-supervisor.log", r"bird content result="),
    )
    record = {name: None if value is None else round((value + offset - chord) * 1000, 2)
              for name, value in points.items()}
    record["menu"] = None if menu is None else round((menu - chord) * 1000, 2)
    record.update(kind="return", index=index, session_log=os.path.basename(session),
                  auto=bool(AUTO))
    emit(**record)
    while os.path.exists(SESSION):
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
    parser.add_argument("--out", type=Path, metavar="DIR")
    args = parser.parse_args(argv)
    if args.n < 1 or args.auto_exit < 0:
        parser.error("-n must be at least 1 and --auto-exit nonnegative")
    bench = load_bench()
    program = bench.os.environ.get("BIRD_BENCH_USB", str(ROOT / "bird-usb.sh"))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    directory = args.out or ROOT / "kernel/work/bench" / stamp
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "return.jsonl"
    process = subprocess.Popen(
        [program, "ssh", f"LC_ALL=C /usr/bin/python3 -u -B - {args.n} {args.auto_exit:g}"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, errors="replace")
    process.stdin.write(DEVICE_PROBE)
    process.stdin.close()
    returns = []
    with path.open("w", encoding="utf-8") as output:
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
    return status or int("menu" not in summary)


if __name__ == "__main__":
    sys.exit(main())
