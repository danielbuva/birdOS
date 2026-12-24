#!/usr/bin/env python3
"""Repeat what C was doing when it restarted on 2026-12-14 (docs/C_RESTART.md).

    ./bird-usb.sh ssh 'python3 -B - clock 300' <tools/system/core-stress.py

clock  CPU and GPU to powersave and back, all cores on
cores  cores 1 to 3 off and on, clocks held at powersave
both   in standby's own order: clocks down, cores off, clocks back, cores on

This cycles CPU cores for real: only for a run dani agreed to, with nothing
else going on. Before every step it writes the step's name to the card, because
C's memory does not survive a restart. After one, `core-stress.py last` says how
far it got. It stops by itself when a game starts, on low battery, on heat, when a
core or a clock does not come back and on a kernel error, and always puts back
what it found. birdOS leaves the chip's watchdog off, so a hang would last until
someone holds the power button. This holds it: 16 s after a hang C starts again.
"""
# SPDX-License-Identifier: GPL-2.0-or-later
import glob
import os
import signal
import subprocess
import sys
import time

CPU = "sys/devices/system/cpu"
GOVERNORS = CPU + "/cpufreq/policy0/scaling_governor", "sys/devices/platform/soc/1800000.gpu/devfreq/1800000.gpu/governor"
CORES = [f"{CPU}/cpu{n}/online" for n in (1, 2, 3)]
WATCHDOG = "dev/watchdog"
NOTE = "storage/bird-data/Bird/log/core-stress.txt"
LINE, LINES = 64, 1024
MIN_BATTERY, MAX_HEAT = 20, 75000
BAD = "Oops", "BUG:", "Internal error", "rcu:", "soft lockup", "WARNING:", "failed to come online"


class Stop(Exception):
    pass


class Unit:
    def __init__(self, root="/", pause=0.7, kernel=lambda: subprocess.run(["dmesg"], capture_output=True, text=True).stdout):
        self.root, self.pause, self.kernel, self.at = root, pause, kernel, 0
        # The room is made once. Each step then overwrites its own line, so the
        # card's tables are at rest whenever the power goes.
        with open(self.path(NOTE), "wb") as f:
            f.write((b" " * (LINE - 1) + b"\n") * LINES)
            f.flush()
            os.fsync(f.fileno())
        self.note = os.open(self.path(NOTE), os.O_WRONLY | os.O_DSYNC)
        self.dog = None

    def path(self, name):
        return os.path.join(self.root, name)

    def get(self, name):
        with open(self.path(name)) as f:
            return f.read().strip()

    def put(self, name, value):
        with open(self.path(name), "w") as f:
            f.write(value)

    def say(self, text):
        os.pwrite(self.note, f"{self.at:07d} {text}"[:LINE - 1].ljust(LINE - 1).encode() + b"\n", self.at % LINES * LINE)
        self.at += 1
        if self.dog is not None:
            os.write(self.dog, b"1")

    def hold_watchdog(self):
        self.dog = os.open(self.path(WATCHDOG), os.O_WRONLY)

    def release_watchdog(self):
        dog, self.dog = self.dog, None
        os.write(dog, b"V")  # Without it, closing leaves the watchdog running.
        os.close(dog)

    def errors(self):
        return sum(any(b in line for b in BAD) for line in self.kernel().splitlines())

    def check(self):
        if glob.glob(self.path("run/bird/content-runner-*.state")):
            raise Stop("a game is running")
        if int(self.get("sys/class/power_supply/battery/capacity")) < MIN_BATTERY:
            raise Stop("battery")
        for zone in glob.glob(self.path("sys/class/thermal/thermal_zone*/temp")):
            if int(self.get(zone)) > MAX_HEAT:
                raise Stop("heat")

    def cores(self, on):
        for core in CORES:
            self.say(f"{core[-11:-7]} {'on' if on == '1' else 'off'}")
            self.put(core, on)
            if self.get(core) != on:
                raise Stop(f"{core} stayed")

    def clocks(self, values):
        for name, value in zip(GOVERNORS, values):
            self.say(f"{'cpu' if name is GOVERNORS[0] else 'gpu'} clock {value}")
            self.put(name, value)
            if self.get(name) != value:
                raise Stop(f"{name} stayed")


def run(unit, kind, rounds):
    """Rounds done. Raises Stop, with everything put back, when something is wrong."""
    low, before = ["powersave"] * 2, [unit.get(g) for g in GOVERNORS]
    if [unit.get(c) for c in CORES] != ["1"] * 3:
        raise Stop("a core is off already")
    errors, done = unit.errors(), 0
    unit.hold_watchdog()
    unit.say(f"start {kind} {rounds}")
    try:
        if kind == "cores":
            unit.clocks(low)
        while done < rounds:
            unit.check()
            unit.say(f"round {done + 1}")
            if kind != "cores":
                unit.clocks(low)
            if kind != "clock":
                unit.cores("0")
            time.sleep(unit.pause)
            if kind != "cores":
                unit.clocks(before)
            if kind != "clock":
                unit.cores("1")
            time.sleep(unit.pause)
            done += 1
            if done % 20 == 0 or done == rounds:
                if unit.errors() > errors:
                    raise Stop(f"a kernel error by round {done}")
                print(f"{kind} {done}/{rounds}", flush=True)
    finally:
        for name, value in [*zip(GOVERNORS, before), *((c, "1") for c in CORES)]:
            if unit.get(name) != value:
                unit.put(name, value)
        unit.say(f"end after {done}")
        unit.release_watchdog()
    return done


def last(root="/"):
    with open(os.path.join(root, NOTE)) as f:
        lines = [line.strip() for line in f if line.strip()]
    return max(lines, default="nothing noted")


def main():
    if sys.argv[1:] == ["last"]:
        print(last())
        return
    kind, rounds = sys.argv[1], int(sys.argv[2])
    if kind not in ("clock", "cores", "both"):
        sys.exit(__doc__)
    for s in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(s, lambda *a: sys.exit("stopped"))
    try:
        run(Unit(), kind, rounds)
    except Stop as why:
        sys.exit(f"stopped: {why}")


if __name__ == "__main__":
    main()
