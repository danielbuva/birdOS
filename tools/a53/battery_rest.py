#!/usr/bin/env python3
"""The battery's resting voltage at several percents, on the handheld, without touching the cable (check B31).

    systemd-run --unit=bird-battery-rest python3 /tmp/battery_rest.py run /storage/battery-rest.tsv
    python3 battery_rest.py report battery-rest.tsv     # on any computer, afterwards

The cable stays in the whole time. bird-powerstate is stopped where it stands
(SIGSTOP), the charger is paused with the kernel driver's inhibit-charge, and:

    rest    the cable's input as it was: the handheld runs from it, the battery
            neither charges nor discharges. After --rest minutes, one reading.
    drain   the input at 100 mA: a running handheld takes the rest from the
            battery. --load busy loops make it faster. Until --step percent less.

Rest, drain, rest, and so on for --points points, or until --floor percent or 3.6 V.
A guard process puts the input limit and the charger back and continues
bird-powerstate however this one ends, killed too. Nothing is written to the card
but the log, and nothing to the gauge. A restart also puts everything back.
It never enables the charger above what was there, so the 70% cap holds.
"""
import argparse
import os
from pathlib import Path
import signal
import sys
import time

BATTERY = "sys/class/power_supply/battery/"
USB = "sys/class/power_supply/axp20x-usb/"
SOC = "sys/class/thermal/thermal_zone0/temp"
LOW_INPUT = 100000
FLOOR_UV = 3600000
HOT = 70000  # millidegrees: the busy loops stop above it
GROUP = "sys/fs/cgroup/cgroup.procs"
HEAD = "seconds\tphase\tpercent\tmillivolts\tstatus\tinput_ua\n"


class Board:
    def __init__(self, root):
        self.root = Path(root)

    def read(self, name):
        return (self.root / name).read_text().strip()

    def write(self, name, value):
        with open(self.root / name, "w") as f:
            f.write(value + "\n")


def powerstate_pids(proc="/proc"):
    out = []
    for entry in Path(proc).iterdir():
        if not entry.name.isdigit():
            continue
        try:
            argv = (entry / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if argv[0].endswith(b"/bird-powerstate") and b"--charge-policy" in argv:
            out.append(int(entry.name))
    return out


def put_back(board, limit, behaviour, pids):
    """Everything as found. Each step on its own: one that fails stops no other."""
    steps = [lambda: board.write(USB + "input_current_limit", limit),
             lambda: board.write(BATTERY + "charge_behaviour", behaviour)]
    steps += [lambda pid=pid: os.kill(pid, signal.SIGCONT) for pid in pids]
    for step in steps:
        try:
            step()
        except OSError as error:
            print(f"not put back: {error}", file=sys.stderr)


def guard(board, limit, behaviour, pids):
    """A child that waits for this process to end, in any way, then puts it all back."""
    read_end, write_end = os.pipe()
    ready_end, ready = os.pipe()
    child = os.fork()
    if not child:
        os.close(write_end)
        os.close(ready_end)
        os.setsid()
        for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(number, signal.SIG_IGN)
        # Out of the unit's group: bird-init kills what is left in it as soon
        # as the script ends.
        try:
            if (board.root / GROUP).exists():
                board.write(GROUP, "0")
            os.write(ready, b"1")
        except OSError as error:
            print(f"guard: {error}", file=sys.stderr)
            os._exit(1)
        os.close(ready)
        os.read(read_end, 1)  # returns at the parent's end of the pipe closing
        put_back(board, limit, behaviour, pids)
        os._exit(0)
    os.close(read_end)
    os.close(ready)
    if os.read(ready_end, 1) != b"1":
        sys.exit("no guard: nothing was changed")
    os.close(ready_end)
    return write_end, child


def behaviour_of(text):
    """'[auto] inhibit-charge' -> 'auto'."""
    return text.split("[", 1)[1].split("]", 1)[0]


def busy(count):
    loops = []
    for _ in range(count):
        child = os.fork()
        if not child:
            parent = os.getppid()
            while os.getppid() == parent:
                for _ in range(1000000):
                    pass
            os._exit(0)
        loops.append(child)
    return loops


def stop(loops):
    for child in loops:
        os.kill(child, signal.SIGKILL)
        os.waitpid(child, 0)
    loops.clear()


def run(out, options, board, pids, sleep=time.sleep, clock=lambda: time.clock_gettime(time.CLOCK_BOOTTIME)):
    limit = board.read(USB + "input_current_limit")
    behaviour = behaviour_of(board.read(BATTERY + "charge_behaviour"))
    if board.read(USB + "online") != "1":
        sys.exit("no cable: this needs one in")
    if int(limit) <= LOW_INPUT:
        # Never put the minimum back as if it were the cable's own.
        limit = "500000"
    release, child = guard(board, limit, behaviour, pids)
    loops = []
    for number in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, lambda *_: sys.exit(1))
    try:
        for pid in pids:
            os.kill(pid, signal.SIGSTOP)
        with open(out, "a") as f:
            if not f.tell():
                f.write(HEAD)

            def note(phase):
                percent = int(board.read(BATTERY + "capacity"))
                uv = int(board.read(BATTERY + "voltage_now"))
                f.write(f"{clock():.0f}\t{phase}\t{percent}\t{uv // 1000}\t"
                        f"{board.read(BATTERY + 'status')}\t{board.read(USB + 'input_current_limit')}\n")
                f.flush()
                os.fsync(f.fileno())
                return percent, uv

            def hold(input_ua):
                """Once a minute: a replug lets the chip choose again."""
                if board.read(USB + "online") != "1":
                    sys.exit("the cable went")
                if board.read(BATTERY + "health") != "Good":
                    sys.exit("the battery is not healthy")
                board.write(BATTERY + "charge_behaviour", "inhibit-charge")
                board.write(USB + "input_current_limit", input_ua)
                sleep(60)

            for point in range(options.points):
                for _ in range(options.rest):
                    hold(limit)
                    note("rest")
                percent, uv = note("point")
                if point + 1 == options.points or percent - options.step < options.floor or uv <= FLOOR_UV:
                    break
                target = percent - options.step
                for _ in range(options.drain_limit):
                    hot = int(board.read(SOC)) >= HOT
                    if hot:
                        stop(loops)
                    elif not loops:
                        loops[:] = busy(options.load)
                    hold(str(LOW_INPUT))
                    percent, uv = note("drain")
                    if percent <= target or uv <= FLOOR_UV:
                        break
                else:
                    note("no-drain")  # the cable alone carried the handheld
                    break
                stop(loops)
    finally:
        stop(loops)
        os.close(release)
        os.waitpid(child, 0)


def report(text):
    lines = ["Resting points: percent the gauge showed, millivolts."]
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) == 6 and parts[1] == "point":
            lines.append(f"{int(parts[2]):4}%  {parts[3]}")
    if any("\tno-drain\t" in line for line in text.splitlines()):
        lines.append("It stopped draining: the cable carried the handheld. Try a larger --load.")
    if len(lines) == 1:
        lines.append("None yet.")
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=("run", "report"))
    p.add_argument("file")
    p.add_argument("--points", type=int, default=5)
    p.add_argument("--step", type=int, default=8, help="percent drained between two points")
    p.add_argument("--rest", type=int, default=30, help="minutes of rest before a point")
    p.add_argument("--floor", type=int, default=25, help="never drain below this percent")
    p.add_argument("--load", type=int, default=2, help="busy loops while draining")
    p.add_argument("--drain-limit", type=int, default=240, help="minutes one drain may take")
    a = p.parse_args()
    if a.command == "report":
        print(report(Path(a.file).read_text()))
        return
    pids = powerstate_pids()
    if not pids:
        sys.exit("bird-powerstate is not running: nothing would hold the charge limit afterwards")
    run(a.file, a, Board("/"), pids)


if __name__ == "__main__":
    main()
