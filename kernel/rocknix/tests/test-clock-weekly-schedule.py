#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The next alarm for ordinary recurring weekday masks in civil time.
Only the native scheduling function runs, never an actual alarm or clock setter.
"""
from datetime import datetime, timedelta
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

cc = shutil.which(os.environ.get('CC', 'cc'))
if sys.platform != 'linux' or not cc:
    print('SKIP: Clock scheduling needs Linux and a C compiler')
    sys.exit(77)

from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[3]
CLOCK = ROOT / 'apps/clock'
ZONES = ('UTC', 'Europe/Berlin', 'America/New_York', 'Asia/Kathmandu',
         'Australia/Adelaide', 'Pacific/Auckland')
DATES = ((2026, 12, 31), (2027, 1, 31), (2027, 3, 27), (2027, 10, 30),
         (2028, 2, 28), (2028, 2, 29))
MASKS = (0, 1, 2, 4, 8, 16, 32, 64, 62, 65, 127)


def expected(now, mask):
    for step in range(8):
        day = now.date() + timedelta(days=step)
        candidate = datetime(day.year, day.month, day.day, 7, 15, tzinfo=now.tzinfo)
        sunday_first = (day.weekday() + 1) % 7
        if candidate > now and (not mask or mask & (1 << sunday_first)):
            return int(candidate.timestamp())
    raise AssertionError('no weekly date')


with tempfile.TemporaryDirectory(prefix='bird-clock-weekly-') as scratch:
    work = Path(scratch)
    source = work / 'weekly.c'
    source.write_text(r'''
#include "clock-data.h"
#include <inttypes.h>
#include <stdio.h>
int main(int argc, char **argv) {
    if (argc != 2) return 2;
    clock_zone(argv[1]);
    int days;
    int64_t now;
    while (scanf("%" SCNd64 " %d", &now, &days) == 2) {
        struct alarm alarm = {true, 7, 15, days, 0};
        printf("%" PRId64 "\n", clock_alarm_next(&alarm, now));
    }
    return 0;
}
''')
    exe = work / 'weekly'
    subprocess.run([cc, '-std=gnu11', '-O1', '-Wall', '-Wextra', '-Werror',
                    '-I', CLOCK, source, CLOCK / 'clock-data.c', '-o', exe], check=True)
    total = 0
    for name in ZONES:
        tz = ZoneInfo(name)
        cases = []
        for year, month, day in DATES:
            target = datetime(year, month, day, 7, 15, tzinfo=tz)
            for offset in (-1, 0, 1):
                now = target + timedelta(seconds=offset)
                for mask in MASKS:
                    cases.append((int(now.timestamp()), mask, expected(now, mask)))
        data = ''.join(f'{now} {mask}\n' for now, mask, _ in cases)
        actual = subprocess.check_output([exe, name], input=data, text=True, timeout=10).splitlines()
        assert len(actual) == len(cases)
        for value, case in zip(actual, cases):
            assert int(value) == case[-1], (name, case, value)
        total += len(cases)
        print(name, len(cases), 'PASS')
    print(total, 'ordinary weekly schedule comparisons passed')
