#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""How much of the kernel could arrive after the jump, function by function.

Usage: fine.py KERNEL_FOLDER INVENTORY.tsv LINUX_FUNCTIONS.csv
The first two are study.py's input and result, the last is the boot audit's list
of every kernel function that ran in a whole start. Late ranges are zeroed and
the rest is packed again, as pack.py does. No kernel comes out of it.
"""
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
import csv
import runpy
import struct
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from study import CUTS, inputs

CARD = 23800  # bytes a millisecond, measured on A
change = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'kernel/bird-boot/branch.py'))['change']


def packed(blob):
    with NamedTemporaryFile() as f:
        f.write(blob)
        f.flush()
        return 16 + len(subprocess.check_output(['zstd', '-q', '-19', '-T1', '--check', '-c', f.name]))


def without_names(image, sym):
    """Simpler than pack.py's model: every name, export record and BUG record goes."""
    out = bytearray(image)
    first = sym['kallsyms_num_syms']
    count, = struct.unpack_from('<I', image, first)
    for a, b in ((first, sym['kallsyms_seqs_of_names'] + 3 * count),
                 (sym['__start___bug_table'], sym['__stop___bug_table']),
                 (sym['__start___ksymtab'], sym['__start___param'])):
        out[a:b] = bytes(b - a)
    return out


def main(folder, inventory, functions):
    image, sym, _ = inputs(folder)
    with inventory.open() as f:
        rows = [(int(r['start'], 16), min(len(image), int(r['end'], 16)), r['hit'], r['names'].split('|'))
                for r in csv.DictReader(f, delimiter='\t')]
    rows = [r for r in rows if r[0] < r[1]]
    with functions.open() as f:
        ran = {r['function_or_file'] for r in csv.DictReader(f) if r['where'] == 'kernel'}
    entry, end = sym['_stext'] + 0x800, sym['_etext']
    init, init_end = sym['_sinittext'], sym['_einittext']
    ro, ro_end = sym['__start_rodata'], sym['__end_rodata']

    def idle(row):          # code that did not run before the menu
        a, _, hit, _ = row
        return (entry < a < end or init <= a < init_end) and 'I' not in hit

    def never(row):         # and in no part of a whole start, by name
        return idle(row) and not ran.intersection(row[3])

    def untouched(row):     # constants nobody read before the menu
        return ro <= row[0] < ro_end and row[2] == '-'

    def dot(row):
        return any(a <= row[0] < b for a, b in CUTS['dot'])

    full, small = change(image, 1), change(without_names(image, sym), 1)

    def trial(blob, late, gone=lambda row: False):
        early, tail = bytearray(blob), bytearray()
        for row in rows:
            a, b = row[:2]
            if gone(row):
                early[a:b] = bytes(b - a)
            elif late(row):
                tail += blob[a:b]
                early[a:b] = bytes(b - a)
        return packed(early), packed(tail) if tail else 0, len(tail)

    trials = {
        'names kept, nothing late': (full, lambda row: False),
        'names kept, never-run code late': (full, never),
        'names kept, never-run code and untouched constants late': (full, lambda row: never(row) or untouched(row)),
        'names gone, nothing late': (small, lambda row: False),
        "names gone, Dot's set gone, nothing late": (small, lambda row: False, dot),
        'names gone, never-run code late': (small, never),
        "names gone, Dot's set gone, never-run code late": (small, never, dot),
        'names gone, all code idle before the menu late': (small, idle),
    }
    print('early B   ms     late B    ms     late raw B')
    with ThreadPoolExecutor(4) as pool:
        for name, job in [(n, pool.submit(trial, *t)) for n, t in trials.items()]:
            early, late, raw = job.result()
            print(f'{early:8} {early/CARD:6.1f} {late:8} {late/CARD:6.1f} {raw:8}  {name}', flush=True)

    late = [r[:2] for r in rows if never(r)]
    starts = [a for a, _ in late]
    for name, lo, hi, step in (('alternatives', '__alt_instructions', '__alt_instructions_end', 12),
                               ('jump labels', '__start___jump_table', '__stop___jump_table', 16)):
        sites = [p + struct.unpack_from('<i', image, p)[0] for p in range(sym[lo], sym[hi], step)]
        inside = sum(i >= 0 and s < late[i][1] for s in sites for i in [bisect_right(starts, s) - 1])
        print(f'{inside} of {len(sites)} {name} patch never-run code')


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
