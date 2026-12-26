#!/bin/sh
# Writes the screen's brightness as fast as possible for 15 seconds and looks for
# a program that slept inside a spinlock (docs/CRASH_LOG.md, "The brightness lock").
# Runs on the handheld as root, for example over USB SSH: sh -s <check-pwm-lock.sh
#
# A build WITHOUT h700-pwm-lock.patch (20, 21 and older) restarts within seconds.
# Nothing may be running that has something to save.
set -u
light=$(ls -d /sys/class/backlight/*)
old=$(cat "$light/brightness")
grep -o 'bird_release=[^ ]*' /proc/cmdline
sync
python3 -B - "$light/brightness" "$old" <<'P'
import os, sys, time
path, old = sys.argv[1], int(sys.argv[2])
fd = os.open(path, os.O_WRONLY)
end, writes, slowest = time.time() + 15, 0, 0
while time.time() < end:
    begin = time.time()
    os.pwrite(fd, str(old - (writes & 1)).encode(), 0)
    slowest = max(slowest, time.time() - begin)
    writes += 1
os.pwrite(fd, str(old).encode(), 0)
print(f"{writes} writes, slowest {slowest * 1000:.2f} ms")
P
if dmesg | grep -q 'scheduling while atomic'; then echo "FAIL: slept inside a spinlock"; exit 1; fi
echo PASS
