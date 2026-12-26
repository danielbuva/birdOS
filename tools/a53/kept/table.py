#!/usr/bin/env python3
"""Cycles in translated code with and without kept code, from runs under the cycle model.

    table.py BEFORE AFTER [BEFORE AFTER ...]

Each name is one run's prefix: NAME.rec (BIRD_KEPT_RECORD), NAME.lines and NAME.json (the cycle
model, tools/a53/cycles.c with out=NAME) and NAME.txt (what the test printed). Counted is the
translator's whole code area: its main loop, the quick translations and the kept code put in
place there. The area is 16 MB and begins with the main loop, at most 16 KB before the first
block. A pair whose last lines differ is marked: its numbers mean nothing.
"""
import json
import sys

AREA = 16 << 20
BEFORE_FIRST_BLOCK = 0x4000


def measure(prefix):
    first, pieces = None, []
    for line in open(prefix + '.rec'):
        f = line.split()
        if f and f[0] == 'B':
            first = int(f[1], 16) if first is None else min(first, int(f[1], 16))
        elif f and f[0] == 'I':
            pieces.append((int(f[2], 16), int(f[3])))
    if first is None:
        raise SystemExit(f'{prefix}.rec: no block')
    cycles = runs = kept = 0
    for line in open(prefix + '.lines'):
        a, r, c = line.split()[:3]
        a = int(a, 16)
        if first - BEFORE_FIRST_BLOCK <= a < first + AREA:
            cycles += int(c)
            runs += int(r)
            if any(s <= a < s + n for s, n in pieces):
                kept += int(c)
    return {'cycles': cycles, 'runs': runs, 'kept': kept, 'whole': json.load(open(prefix + '.json'))['cycles'],
            'result': open(prefix + '.txt').read().strip().splitlines()[-1]}


def change(before, after):
    return f'{100 * (after - before) / before:+6.1f}%'


def main():
    names = sys.argv[1:]
    if not names or len(names) % 2:
        raise SystemExit(__doc__)
    all_before = all_after = 0
    bad = False
    for before, after in zip(names[::2], names[1::2]):
        b, a = measure(before), measure(after)
        same = b['result'] == a['result']
        bad |= not same
        print(f"{after}: translated code {b['cycles'] / 1e6:8.1f} -> {a['cycles'] / 1e6:8.1f} M cycles ({change(b['cycles'], a['cycles'])}), "
              f"instructions {change(b['runs'], a['runs'])}, whole program {change(b['whole'], a['whole'])}, "
              f"in kept code {100 * a['kept'] / a['cycles']:5.1f}% of the cycles, {'same result' if same else 'RESULT DIFFERS'}")
        all_before += b['cycles']
        all_after += a['cycles']
    print(f'all: {all_before / 1e6:.1f} -> {all_after / 1e6:.1f} M cycles ({change(all_before, all_after).strip()})')
    raise SystemExit(bad)


if __name__ == '__main__':
    main()
