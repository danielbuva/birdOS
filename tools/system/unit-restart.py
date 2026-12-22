#!/usr/bin/env python3
"""Restart a development unit N times and time what bird-bench.py can't see.

unit-restart.py N

"off to kernel" is the Mac's time from the reboot command to the start of the
next kernel: shutdown, reset and loader together. The menu and storage times
come from the unit's own start-up log. Select the unit as for bird-usb.sh.
Writes nothing to the card itself.
"""
from pathlib import Path
import statistics
import subprocess
import sys
import time

USB = Path(__file__).resolve().parents[2]/"bird-usb.sh"
BOOT = "cat /proc/sys/kernel/random/boot_id"


def ssh(command, timeout=20):
    try:
        r = subprocess.run([str(USB), "ssh", command], stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return ""
    return r.stdout if r.returncode == 0 else ""


def kernel_start():
    """Host time at which the unit's clock read zero, from the quickest of five replies."""
    best = None
    for _ in range(5):
        a = time.time()
        reply = ssh("cat /proc/uptime")
        b = time.time()
        if reply and (best is None or b - a < best[0]):
            best = b - a, (a + b)/2 - float(reply.split()[0])
    if best is None:
        sys.exit("lost the unit after it came back")
    return best[1]


def logged(log, event):
    line = next(x for x in log.splitlines() if x.startswith(event))
    return int(line.split("boot_ms=")[1].split()[0])


def main(argv):
    if len(argv) != 1 or not argv[0].isdigit() or int(argv[0]) < 1:
        sys.exit(__doc__)
    rows = []
    for n in range(int(argv[0])):
        old = ssh(BOOT).strip()
        if not old:
            sys.exit("no answer from the unit")
        start = time.time()
        ssh("sync; reboot", 8)
        while ssh(BOOT, 4).strip() in ("", old):
            if time.time() - start > 90:
                sys.exit("the unit did not come back within 90 s")
            time.sleep(.3)
        gap = kernel_start() - start
        time.sleep(12)
        log = ssh("cat /storage/bird-data/Bird/log/early-initramfs-latest.log")
        rows.append((gap, logged(log, "first_frame boot"), logged(log, "storage_ready ")))
        print(n + 1, "off to kernel %.2f s, menu %d ms, storage %d ms" % rows[-1], flush=True)
    for name, values in zip(("off to kernel s", "menu ms", "storage ms"), zip(*rows)):
        print(name, "median %.2f, range %.2f to %.2f, n=%d" % (
            statistics.median(values), min(values), max(values), len(values)))


if __name__ == "__main__":
    main(sys.argv[1:])
