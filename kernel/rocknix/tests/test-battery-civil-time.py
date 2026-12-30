#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Battery reports use normal elapsed time across civil-date and boot boundaries."""
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
if not sys.platform.startswith('linux'):
    print('SKIP: needs Linux headers')
    sys.exit(77)
BOOT_A, BOOT_B = '0a1b2c3d', 'fedcba98'
A = '/storage/roms/GB/Original-A.gb'
B = '/storage/roms/GB/Original-B.gb'


def fixture(start, gap):
    def marks(boot, base, steps):
        return ''.join(f'{kind} {boot} {up} {base + up} {pc} {state}\n'
                       for kind, up, pc, state in steps)

    second = start + 5400 + gap
    log = marks(BOOT_A, start, [('a', 0, 80, 'd'), ('a', 300, 79, 'd'),
                               ('a', 600, 78, 'd'), ('a', 900, 77, 'd'),
                               ('a', 1200, 76, 'd'), ('s', 1500, 75, 'd'),
                               ('w', 5100, 74, 'd'), ('a', 5400, 73, 'd')])
    log += marks(BOOT_B, second, [('a', 0, 90, 'c'), ('a', 300, 95, 'c'),
                                  ('a', 600, 95, 'd'), ('a', 900, 94, 'd'),
                                  ('a', 1200, 93, 'd'), ('a', 1500, 92, 'd')])
    plays = (f'g {BOOT_A} 300 {start + 300} {A}\n'
             f'e {BOOT_A} 900 {start + 900} 0\n'
             f'g {BOOT_B} 600 {second + 600} {B}\n'
             f'e {BOOT_B} 1200 {second + 1200} 0\n')
    return log, plays, second + 1500


expected = ('percent\t92\tbattery\n'
            'games\t1200\t4\n'
            'menu\t1500\t5\n'
            'asleep\t3600\t1\n'
            f'title\t600\t2\t{B}\n'
            f'title\t600\t2\t{A}\n')
with tempfile.TemporaryDirectory(prefix='bird-battery-civil.') as scratch:
    top = Path(scratch)
    app = top / 'battery'
    subprocess.run([os.environ.get('CC', 'cc'), '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-O1',
                    '-o', app, ROOT / 'apps/battery/battery.c', ROOT / 'apps/kit/bird-kit.c',
                    ROOT / 'apps/kit/qrcodegen.c', '-lm'], check=True)
    data = top / 'state'
    data.mkdir()
    (data / 'capacity').write_text('92\n')
    (data / 'status').write_text('Discharging\n')
    # Cross ordinary midnight/year end, and the spring/fall local clock transitions.
    # Epochs always increase; there is no live clock adjustment.
    cases = (('2027-01-01T10:00:00', 'UTC'), ('2026-12-31T23:50:00', 'UTC'),
             ('2027-03-28T00:45:00', 'Europe/Berlin'), ('2027-10-31T00:45:00', 'Europe/Berlin'))
    for when, zone in cases:
        for gap in (600, 43200):
            start = int(datetime.fromisoformat(when).replace(tzinfo=timezone.utc).timestamp())
            log, plays, epoch = fixture(start, gap)
            (data / 'battery-log').write_text(log)
            (data / 'play-log').write_text(plays)
            before = {p.name: p.read_bytes() for p in data.iterdir()}
            env = dict(os.environ, TZ=zone, BIRD_BATTERY_STATE=str(data), BIRD_BATTERY_SYS=str(data),
                       BIRD_BATTERY_EPOCH=str(epoch), HOME=str(data))
            out = subprocess.check_output([app, 'report'], env=env, text=True, timeout=10)
            assert out == expected, (when, zone, gap, out)
            assert {p.name: p.read_bytes() for p in data.iterdir()} == before
            print(when, zone, gap, 'PASS')
