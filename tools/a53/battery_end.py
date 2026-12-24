#!/usr/bin/env python3
"""How long the last percents of the battery last, and at what voltage, on the handheld (check B32).

    systemd-run --unit=bird-battery-end python3 /tmp/battery_end.py record /storage/battery-end.tsv
    python3 battery_end.py report battery-end.tsv      # on any computer, afterwards

record writes one line a minute, and one every ten seconds from 20% or 3.6 V down,
until the console goes off. Each line is on the card before the next wait, so the last
one is at most ten seconds old. It reads three files and changes nothing else.
Started again on the same file it goes on below what is there.
"""
import os
from pathlib import Path
import sys
import time

BATTERY = "sys/class/power_supply/battery/"
HEAD = "seconds\tpercent\tmillivolts\tstatus\n"
OFF_IN = 300  # seconds for the readings, the exit, save and copy at their limits, with room (docs/LOW_BATTERY.md)


def record(out, root="/", sleep=time.sleep, clock=lambda: time.clock_gettime(time.CLOCK_BOOTTIME)):
    def read(name):
        return (Path(root) / BATTERY / name).read_text().strip()

    with open(out, "a") as f:
        if not f.tell():
            f.write(HEAD)
        while True:
            percent = int(read("capacity"))
            volts = int(read("voltage_now")) // 1000
            f.write(f"{clock():.0f}\t{percent}\t{volts}\t{read('status')}\n")
            f.flush()
            os.fsync(f.fileno())
            sleep(10 if percent <= 20 or volts <= 3600 else 60)


def runs(text):
    """Unbroken stretches on battery: [[(seconds, percent, millivolts), ...], ...]"""
    out, last = [[]], None
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) != 4 or not parts[0].isdigit():
            continue        # the head, or a line the power cut through
        now, percent, volts = map(int, parts[:3])
        if parts[3] != "Discharging" or (last is not None and not 0 <= now - last < 300):
            out.append([])
        if parts[3] == "Discharging":
            out[-1].append((now, percent, volts))
        last = now
    return [run for run in out if len(run) > 1]


def report(text):
    lines, found = [], runs(text)
    if not found:
        return "No stretch on battery in this file."
    run = found[-1]
    end = run[-1][0]
    lines += [f"Last line: {run[-1][1]}% at {run[-1][2]} mV. Percent, minutes left when it was first shown, millivolts:"]
    first = {}
    for now, percent, volts in run:
        first.setdefault(percent, (end - now, volts))
    for percent, (left, volts) in first.items():
        if percent <= 15:
            lines.append(f"{percent:4}%  {left / 60:6.1f}  {volts}")
    back = sum(b[1] > a[1] for a, b in zip(run, run[1:]))
    if back:
        lines.append(f"The percentage went up {back} times on battery, so one reading is not enough.")
    enough = [percent for percent, (left, _) in first.items() if left >= OFF_IN]
    lines.append(f"Lowest percentage with {OFF_IN // 60} minutes left: {min(enough)}%." if enough else
                 f"Never {OFF_IN // 60} minutes left in this file.")
    # The levels the switch-off needs. The voltage is the middle reading four to six minutes before the end.
    before = sorted(volts for now, _, volts in run if OFF_IN <= end - now <= OFF_IN + 120)
    if enough and before:
        low = before[len(before) // 2]
        high = max(volts for _, percent, volts in run if percent <= min(enough)) + 100
        lines.append(f"Levels: EMPTY_PERCENT {min(enough)}, EMPTY_LOW_MV {low}, EMPTY_HIGH_MV {high}.")
    else:
        lines.append("No levels from this file: it is too short.")
    if run[0][1] < 15:
        lines.append("It started below 15%, so the first row is short.")
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("record", "report"):
        raise SystemExit(__doc__)
    if sys.argv[1] == "record":
        record(sys.argv[2])
    print(report(Path(sys.argv[2]).read_text()))
