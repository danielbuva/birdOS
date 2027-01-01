#!/usr/bin/env python3
"""Check the ARM counter's reset origin over USB, without a stopwatch.

Each round:
  1. On a read-only test system the device streams CLOCK_BOOTTIME heartbeats
     over SSH every millisecond, prints a final RESET line and warm-resets
     with sysrq b. The Mac stamps every line on
     arrival, so the RESET line's arrival is the reset instant on the Mac's
     clock, to within the USB link's one-way delay.
  2. After the new boot answers, the device prints CLOCK_BOOTTIME a few times
     and the Mac stamps those too. Mac elapsed time minus the device's
     boot-clock value is the true reset-to-Linux time (both stamps cross the
     same link, so the one-way delay cancels).
  3. bird-bench's boot-clock probe gives the counter-minus-boot-clock offset,
     which is what the counter claims reset-to-Linux took.

counter_origin_error_ms = counter claim - Mac-measured truth. Near zero means
the counter starts at SoC reset and every U-Boot timestamp is trustworthy.
This covers warm resets; the PMIC power-key path of a cold boot is outside it.

Only for a controlled RAM or read-only setup with no other writers. This
skips PID 1's shutdown. A forced remount can strand clusters of deleted
files that are still open, even after sync. Refuse writable disks. For
ordinary restarts use bird-bench.py boot -n 1 --clock.
"""

import argparse
import importlib.util
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("bird_bench", ROOT / "bird-bench.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)

CHECK_MOUNTS = r'''
def refuse(why):
    print("REFUSED", why, flush=True)
    raise SystemExit(1)

def require_readonly():
    # A read-only bind can still have a writable superblock. Use the options
    # after the separator in PID 1's mount namespace. Memory filesystems on
    # this board have anonymous device numbers (major zero).
    try:
        with open("/proc/1/mountinfo", "rb") as table:
            mounts = table.readlines()
        if not mounts:
            refuse("empty mount table")
        memory = (b"tmpfs", b"devtmpfs", b"ramfs", b"rootfs", b"proc", b"sysfs",
                  b"devpts", b"debugfs", b"tracefs", b"configfs", b"cgroup2")
        for row in mounts:
            left, _, right = row.partition(b" - ")
            fields = left.split()
            if len(fields) < 6 or not fields[0].isdigit() or not fields[1].isdigit():
                refuse("invalid mount record")
            device = fields[2]
            major, minor = device.split(b":")
            fs, source, options = right.split()
            mode = options.split(b",")[0]
            if not (major.isdigit() and minor.isdigit() and mode in (b"ro", b"rw")):
                refuse("invalid mount record")
            if mode == b"rw" and (int(major) or source.startswith(b"/dev/") or fs not in memory):
                refuse("writable disk or unknown mount, use bird-bench.py boot -n 1 --clock for an ordinary restart")
    except (OSError, ValueError):
        refuse("cannot check the mount table")
'''

HEARTBEAT = CHECK_MOUNTS + r'''
import os, time
require_readonly()
clock = time.CLOCK_BOOTTIME
def beat(tag, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        print(tag, time.clock_gettime_ns(clock), flush=True)
        time.sleep(0.001)
beat("beat", 0.3)
os.sync()
require_readonly()
print("RESET", time.clock_gettime_ns(clock), flush=True)
with open("/proc/sysrq-trigger", "w") as trigger:
    trigger.write("b")
time.sleep(5)
'''

PROBE = r'''
import time
for _ in range(8):
    print("now", time.clock_gettime_ns(time.CLOCK_BOOTTIME), flush=True)
    time.sleep(0.05)
'''


def stream(script, timeout):
    """Run a Python script on the device, stamping each stdout line on arrival."""
    program = bench.os.environ.get("BIRD_BENCH_USB", str(ROOT / "bird-usb.sh"))
    process = subprocess.Popen([program, "ssh", "LC_ALL=C /usr/bin/python3 -u -B -"],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, bufsize=0)
    process.stdin.write(script.encode())
    process.stdin.close()
    lines = []
    deadline = time.monotonic() + timeout
    buffer = b""
    while time.monotonic() < deadline:
        chunk = bench.os.read(process.stdout.fileno(), 4096)
        now = time.monotonic_ns()
        if not chunk:
            break
        buffer += chunk
        while b"\n" in buffer:
            line, buffer = buffer.split(b"\n", 1)
            lines.append((now, line.decode(errors="replace").split()))
        if lines and lines[-1][1][:1] == ["RESET"]:
            break
    process.kill()
    process.wait()
    return lines


def one_round(timeout):
    previous = bench.require_success(bench.usb("ssh", f"cat {bench.BOOT_ID}")).strip()
    lines = stream(HEARTBEAT, 30)
    resets = [(t, int(fields[1])) for t, fields in lines if fields[:1] == ["RESET"]]
    for _, fields in lines:
        if fields[:1] == ["REFUSED"]:
            raise RuntimeError("reset refused: " + " ".join(fields[1:]))
    if not resets:
        raise RuntimeError("no RESET timestamp, check the device before repeating")
    reset_mac_ns, _ = resets[-1]
    new_boot = bench.wait_for_boot(previous, timeout)
    probe = [(t, int(fields[1])) for t, fields in stream(PROBE, 30) if fields[:1] == ["now"]]
    if not probe:
        raise RuntimeError("no boot-clock lines after reboot")
    # The smallest Mac-minus-device difference has the least link delay.
    linux_zero_mac_ns = min(t - boottime for t, boottime in probe)
    true_ms = (linux_zero_mac_ns - reset_mac_ns) / 1e6
    clock = bench.collect_boot_clock()
    if clock["boot_id"] != new_boot:
        raise RuntimeError("device rebooted again during the round")
    counter_ms = (clock["counter_minus_boottime_min_ns"] + clock["counter_minus_boottime_max_ns"]) / 2e6
    return dict(boot_id=new_boot, release_id=clock["release_id"],
                reset_to_linux_true_ms=round(true_ms, 3),
                reset_to_linux_counter_ms=round(counter_ms, 3),
                counter_origin_error_ms=round(counter_ms - true_ms, 3),
                probe_link_spread_ms=round((max(t - b for t, b in probe) - linux_zero_mac_ns) / 1e6, 3))


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-n", type=int, default=5, help="rounds (default 5)")
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--out", type=Path, help="append JSON lines here")
    args = parser.parse_args()
    rows = []
    for index in range(args.n):
        row = one_round(args.timeout)
        rows.append(row)
        print(json.dumps(row), flush=True)
        if args.out:
            with args.out.open("a") as output:
                output.write(json.dumps(row) + "\n")
    for key in ("reset_to_linux_true_ms", "reset_to_linux_counter_ms", "counter_origin_error_ms"):
        values = [row[key] for row in rows]
        print(f"{key}: median={statistics.median(values):.1f} min={min(values):.1f} max={max(values):.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
