#!/usr/bin/env python3
"""Run every program of a kit from variants.py on a handheld, for hours, without anyone there.

    python3 -B try_all.py [--hours H] [--rounds N]      beside kit.json and why, in a folder under /tmp

Each round runs every program once in a new random order, and the present form after every
tenth. Each run is one line of runs.jsonl, written at once, so a stop loses one run. Started
again it goes on after the last whole round. Before every run it looks at the battery, the heat and whether a game
is running, and waits while something is wrong. The clock is held and put back at the end.
Nothing is installed, no sound is made, no voltage and no charge limit is touched.
"""
# SPDX-License-Identifier: GPL-2.0-or-later
import argparse
import glob
import json
import os
import random
import signal
import subprocess
import sys
import time
from pathlib import Path

CLOCK = 'sys/devices/system/cpu/cpufreq/policy0/scaling_governor'
SPEED = 'sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq'
BATTERY = 'sys/class/power_supply/*bat*/capacity'      # birdOS says battery, PaperPlane axp20x-battery
CORE = 3
LOW, ENOUGH = 22, 30            # percent. The rule is 20: stop above it, go on once there is some room
HOT, COOL = 72000, 62000        # thousandths of a degree. The rule is 75


class Unit:
    def __init__(self, root='/'):
        self.root = root

    def path(self, name):
        return os.path.join(self.root, name)

    def get(self, name):
        return Path(self.path(name)).read_text().strip()

    def battery(self):
        return int(Path(glob.glob(self.path(BATTERY))[0]).read_text())

    def heat(self):
        return max(int(Path(zone).read_text()) for zone in glob.glob(self.path('sys/class/thermal/thermal_zone*/temp')))

    def trouble(self, waiting):
        """Why no run may start now. After a wait the limits ask for some room."""
        if glob.glob(self.path('run/bird/content-runner-*.state')):
            return 'a game is running'
        if self.battery() < (ENOUGH if waiting == 'battery' else LOW):
            return 'battery'
        if self.heat() > (COOL if waiting == 'heat' else HOT):
            return 'heat'
        if self.get(f'sys/devices/system/cpu/cpu{CORE}/online') != '1':
            return 'the core is asleep'
        return None


def note(log, **row):
    text = json.dumps(row)
    log.write(text + '\n')
    log.flush()
    print(text, flush=True)


def rounds_done(path):
    if not path.exists():
        return 0
    done = 0
    for line in path.read_text().splitlines():
        try:
            done = max(done, json.loads(line).get('round_done', 0))
        except ValueError:
            pass                # the line a stop cut in half
    return done


def one(here, form, unit, log, round_):
    """One program, all three sets of counters."""
    made = subprocess.run([here / 'why', '--core', str(CORE), '--rounds', '1', form['id'], here / form['id'], *form['run']],
                          cwd=here, capture_output=True, text=True)
    facts = {'round': round_, 'id': form['id'], 'khz': int(unit.get(SPEED)), 'heat': unit.heat(), 'battery': unit.battery()}
    if made.returncode:
        note(log, **facts, failed=made.stderr.strip()[-200:])
    else:
        note(log, **facts, **json.loads(made.stdout))


def order(forms, round_):
    """The first form is the present one. It also stands after every tenth of the others."""
    first, rest = forms[0], forms[1:]
    random.Random(round_).shuffle(rest)
    runs = [first]
    for n, form in enumerate(rest, 1):
        runs.append(form)
        if n % 10 == 0:
            runs.append(first)
    return runs


def main(unit=Unit(), pause=30):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--hours', type=float, default=1)
    parser.add_argument('--rounds', type=int, default=1000)
    a = parser.parse_args()
    here = Path(__file__).resolve().parent
    if not str(here).startswith('/tmp/') and unit.root == '/':
        sys.exit('run it from a folder in /tmp')
    forms, path, end = json.loads((here / 'kit.json').read_text())['forms'], here / 'runs.jsonl', time.monotonic() + a.hours * 3600
    for s in signal.SIGTERM, signal.SIGHUP, signal.SIGINT:
        signal.signal(s, lambda *_: sys.exit('stopped'))
    before, done = unit.get(CLOCK), rounds_done(path)
    with path.open('a') as log:
        if done == 0 and path.stat().st_size == 0:
            note(log, unit={n: unit.get(f'proc/device-tree/{n}').strip('\0') for n in ('model', 'serial-number') if os.path.exists(unit.path(f'proc/device-tree/{n}'))},
                 kernel=os.uname().release, governor=before)
        elif path.read_bytes()[-1:] != b'\n':
            log.write('\n')
        try:
            Path(unit.path(CLOCK)).write_text('performance')
            for round_ in range(done + 1, a.rounds + 1):
                for form in order(forms, round_):
                    why = None
                    while time.monotonic() < end and (trouble := unit.trouble(why)):
                        if trouble != why:
                            note(log, waiting=trouble, battery=unit.battery(), heat=unit.heat())
                            Path(unit.path(CLOCK)).write_text(before)       # rest while it waits
                        why = trouble
                        time.sleep(pause)
                    if time.monotonic() >= end:
                        note(log, ended='time')
                        return
                    if why:
                        Path(unit.path(CLOCK)).write_text('performance')
                        note(log, waiting=None)
                    one(here, form, unit, log, round_)
                note(log, round_done=round_)
        finally:
            Path(unit.path(CLOCK)).write_text(before)


if __name__ == '__main__':
    main()
