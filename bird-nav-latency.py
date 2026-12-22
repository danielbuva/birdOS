#!/usr/bin/env python3
"""Measure menu navigation latency (Stage 12 L5) on the RG34XX-SP over USB.

    ./bird-nav-latency.py -n 40        then tap the D-pad 40 times, slowly
    ./bird-nav-latency.py --button menu    tap Menu: the recent games open and close

A probe on the device opens the same evdev node as the launcher (no grab, so
the launcher still gets every event) and maps /dev/fb0 read-only. For each
D-pad press it takes the kernel's evdev timestamp, then reads the screen
region the menu redraws until it stops changing. It reports:

  first_pixel_ms  evdev timestamp -> first changed pixel in scanout memory
  complete_ms     evdev timestamp -> last changed pixel of that response

The launcher draws straight into the scanned-out buffer (no page flip), so
`complete_ms` is when the new frame is fully in memory. What the eye sees adds
two parts this probe cannot see, reported as fixed context, not measured:
  - before the evdev timestamp: the button driver, 5 ms plus any contact
    bounce on kernels older than docs/INPUT_LATENCY.md, near zero after it;
  - after it: the panel scan reaching the changed rows (0 to one refresh,
    16.7 ms at 60 Hz, 8.3 ms on average) plus LCD response. A 240 fps video
    checks that part once.

The first three presses calibrate which rows and columns change (full-screen
reads, slow but only once); later presses read only that region, a few
hundred microseconds per pass on one CPU.
"""

import argparse
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent

DEVICE_PROBE = r'''
import fcntl, json, mmap, os, select, struct, sys, time

DPAD = {544: "up", 545: "down", 546: "left", 547: "right"}
WATCHED = {316: "menu"} if sys.argv[2:] == ["menu"] else DPAD
FBIOGET_VSCREENINFO, FBIOGET_FSCREENINFO = 0x4600, 0x4602
EVIOCGNAME = (2 << 30) | (256 << 16) | (ord("E") << 8) | 0x06
EVIOCSCLOCKID = (1 << 30) | (4 << 16) | (ord("E") << 8) | 0xA0
EVENT = struct.Struct("llHHi")


def emit(**record):
    print(json.dumps(record), flush=True)


def open_input():
    for name in sorted(os.listdir("/dev/input")):
        if not name.startswith("event"):
            continue
        fd = os.open("/dev/input/" + name, os.O_RDONLY | os.O_NONBLOCK)
        label = fcntl.ioctl(fd, EVIOCGNAME, bytes(256)).split(b"\0", 1)[0].decode()
        if label == "H700 Gamepad":
            fcntl.ioctl(fd, EVIOCSCLOCKID, struct.pack("i", time.CLOCK_MONOTONIC))
            return fd, name
        os.close(fd)
    raise SystemExit("no H700 Gamepad input")


fb = os.open("/dev/fb0", os.O_RDONLY)
var = fcntl.ioctl(fb, FBIOGET_VSCREENINFO, bytes(160))
xres, yres, _, yvirt, xoff, yoff, bpp = struct.unpack_from("7I", var)
fix = fcntl.ioctl(fb, FBIOGET_FSCREENINFO, bytes(80))
smem_len = struct.unpack_from("I", fix, 24)[0]
stride = struct.unpack_from("I", fix, 48)[0]
pixel = bpp // 8
screen = mmap.mmap(fb, smem_len, mmap.MAP_SHARED, mmap.PROT_READ)
origin = yoff * stride + xoff * pixel
row_bytes = xres * pixel
emit(kind="screen", xres=xres, yres=yres, bpp=bpp, stride=stride)

# Pin to one CPU so the busy read while a response settles occupies at most
# one of the four cores.
try:
    os.sched_setaffinity(0, {max(os.sched_getaffinity(0))})
except OSError:
    pass

inp, node = open_input()
emit(kind="input", node=node)


def full():
    return [screen[origin + y * stride: origin + y * stride + row_bytes] for y in range(yres)]


def changed_box(before, after):
    rows = [y for y in range(yres) if before[y] != after[y]]
    if not rows:
        return None
    left, right = row_bytes, 0
    for y in rows:
        a, b = before[y], after[y]
        first = next(i for i in range(row_bytes) if a[i] != b[i])
        last = next(i for i in range(row_bytes - 1, -1, -1) if a[i] != b[i])
        left, right = min(left, first), max(right, last + 1)
    left -= left % pixel
    right += (-right) % pixel
    return rows[0], rows[-1], left, right


PRESSES = int(sys.argv[1])
CALIBRATE = 3
SETTLE = 0.06     # no change for this long ends a response
GIVE_UP = 0.5     # no change at all within this long is a miss
box = None
rows = []


def signature():
    _, _, left, right = box
    return b"".join(screen[origin + y * stride + left: origin + y * stride + right] for y in rows)


def read_presses():
    presses = []
    while True:
        try:
            data = os.read(inp, EVENT.size * 64)
        except BlockingIOError:
            return presses
        for offset in range(0, len(data) - EVENT.size + 1, EVENT.size):
            sec, usec, kind, code, value = EVENT.unpack_from(data, offset)
            if kind == 1 and value == 1 and code in WATCHED:
                presses.append((sec + usec / 1e6, WATCHED[code]))


calibration = []
emit(kind="ready", calibrate=CALIBRATE)
before = full()
while len(calibration) < CALIBRATE:
    if not select.select([inp], [], [], 1.0)[0]:
        before = full()
        continue
    if not read_presses():
        continue
    time.sleep(0.3)
    after = full()
    found = changed_box(before, after)
    before = after
    if found:
        calibration.append(found)
        emit(kind="calibration", box=found)
top = min(b[0] for b in calibration)
bottom = max(b[1] for b in calibration)
box = (top, bottom, min(b[2] for b in calibration), max(b[3] for b in calibration))
rows = list(range(top, bottom + 1, max(1, (bottom - top + 1) // 96)))
if rows[-1] != bottom:
    rows.append(bottom)
emit(kind="region", box=box, rows=len(rows))

baseline = signature()
measured = 0
while measured < PRESSES:
    if not select.select([inp], [], [], 1.0)[0]:
        baseline = signature()
        continue
    woke = time.clock_gettime(time.CLOCK_MONOTONIC)
    presses = read_presses()
    if not presses:
        continue
    stamp, direction = presses[0]
    first = last = None
    previous = baseline
    passes = 0
    while True:
        now_sig = signature()
        now = time.clock_gettime(time.CLOCK_MONOTONIC)
        passes += 1
        if now_sig != previous:
            first = first or now
            last = now
            previous = now_sig
        if first is None and now - stamp > GIVE_UP:
            break
        if first is not None and now - last > SETTLE:
            break
    baseline = previous
    extra = read_presses()
    measured += 1
    emit(kind="press", direction=direction, woke_ms=(woke - stamp) * 1000,
         first_pixel_ms=None if first is None else (first - stamp) * 1000,
         complete_ms=None if last is None else (last - stamp) * 1000,
         passes=passes, overlapped=len(presses) + len(extra) - 1)
emit(kind="done")
'''


def load_bench():
    spec = importlib.util.spec_from_file_location("bird_bench", ROOT / "bird-bench.py")
    bench = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bench)
    return bench


def summarize(records):
    clean = [r for r in records if r["first_pixel_ms"] is not None and not r["overlapped"]]
    out = dict(presses=len(records), clean=len(clean),
               missed=sum(r["first_pixel_ms"] is None for r in records),
               overlapped=sum(bool(r["overlapped"]) for r in records))
    for key in ("first_pixel_ms", "complete_ms", "woke_ms"):
        values = sorted(r[key] for r in clean)
        if not values:
            continue
        if len(values) > 1:
            p25, _, p75 = statistics.quantiles(values, n=4, method="inclusive")
        else:
            p25 = p75 = values[0]
        out[key] = dict(median=statistics.median(values), p25=p25, p75=p75,
                        min=values[0], max=values[-1])
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-n", type=int, default=40, help="presses to measure after calibration")
    parser.add_argument("--button", choices=("dpad", "menu"), default="dpad",
                        help="menu times opening and closing the recent games")
    parser.add_argument("--out", type=Path, metavar="DIR")
    args = parser.parse_args(argv)
    if args.n < 1:
        parser.error("-n must be at least 1")
    bench = load_bench()
    program = bench.os.environ.get("BIRD_BENCH_USB", str(ROOT / "bird-usb.sh"))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    directory = args.out or ROOT / "kernel/work/bench" / stamp
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "nav.jsonl"
    process = subprocess.Popen(
        [program, "ssh", f"LC_ALL=C /usr/bin/python3 -u -B - {args.n} {args.button}"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, errors="replace")
    process.stdin.write(DEVICE_PROBE)
    process.stdin.close()
    presses = []
    with path.open("w", encoding="utf-8") as output:
        for line in process.stdout:
            try:
                record = json.loads(line)
            except ValueError:
                print(line.rstrip(), file=sys.stderr)
                continue
            output.write(json.dumps(record) + "\n")
            kind = record["kind"]
            if kind == "ready":
                keys = "Menu" if args.button == "menu" else "the D-pad (up or down)"
                print(f"Tap {keys} about twice a second. The first "
                      f"{record['calibrate']} taps calibrate, then {args.n} are measured.")
            elif kind == "region":
                print(f"Watching rows {record['box'][0]}-{record['box'][1]} "
                      f"({record['rows']} sampled). Keep tapping.")
            elif kind == "press":
                presses.append(record)
                shown = "miss" if record["first_pixel_ms"] is None else \
                    f"{record['first_pixel_ms']:.2f} / {record['complete_ms']:.2f} ms"
                print(f"  {len(presses):3d} {record['direction']:<5} {shown}")
    status = process.wait()
    summary = summarize(presses)
    (directory / "nav-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    print("Add the button driver before (5 ms on older kernels) and 0-16.7 ms panel scan after for button-to-photon; "
          f"raw records in {path}")
    return status or int(not summary.get("clean"))


if __name__ == "__main__":
    sys.exit(main())
