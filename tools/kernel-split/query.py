#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read a study.py report. Addresses are hex offsets from _text."""
import argparse
import csv
from pathlib import Path
import re


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-d', type=Path, default=Path('kernel/work/kernel-split'), help='report directory')
    parser.add_argument('mode', choices=['list', 'hit', 'in', 'out', 'init', 'why', 'cross'])
    parser.add_argument('match', nargs='?', default='.*', help='name regex, @hex offset or (cross) mask regex')
    parser.add_argument('-e', default='.', help='edge type regex, e.g. ^T or ^P[.]BL')
    args = parser.parse_args()
    if not (args.d/'inventory.tsv').is_file():
        parser.error('point -d at a study.py report (see docs/KERNEL_SPLIT.md)')
    with (args.d/'inventory.tsv').open() as f:
        rows = {r['start']: r for r in csv.DictReader(f, delimiter='\t')}

    def matches(r):
        if args.mode == 'cross':
            return r['mask'] != '-' and re.fullmatch(args.match, r['mask'])
        if args.match.startswith('@'):
            return int(r['start'], 16) <= int(args.match[1:], 16) < int(r['end'], 16)
        return any(re.search(args.match, n) for n in r['names'].split('|'))

    def name(a):
        return f"{a} {rows[a]['names']}" if a in rows else a

    selected = {a for a, r in rows.items() if matches(r)}
    if args.mode in ('list', 'hit'):
        for a, r in rows.items():
            if a in selected and (args.mode == 'list' or r['hit'] != '-'):
                print(*r.values(), sep='\t')
        return
    parent = {}
    with (args.d/'edges.tsv').open() as f:
        reader = csv.reader(f, delimiter='\t')
        next(reader)
        for a, b, why, site, target in reader:
            if args.mode == 'why':
                if b in rows and rows[b]['root_or_parent'] == a:
                    parent.setdefault(b, (a, why))
                continue
            if not re.search(args.e, why):
                continue
            if ((args.mode == 'init' and why == 'P.init.slot' and b in selected)
                    or (args.mode == 'in' and b in selected)
                    or (args.mode == 'out' and a in selected)
                    or (args.mode == 'cross' and b in selected and a in rows and a not in selected)):
                print(name(a), why, f'{site}->{target}', name(b), sep='\t')
    if args.mode == 'why':
        for a in sorted(selected):
            path = [name(a)]
            while a in parent:
                a, why = parent[a]
                path.extend((why, name(a)))
            path.append(rows[a]['root_or_parent'])
            print(' -> '.join(reversed(path)))


if __name__ == '__main__':
    main()
