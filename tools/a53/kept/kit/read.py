#!/usr/bin/env python3
"""read.py out.txt : the table of the kept-code timing on a handheld (run.sh).

For every kind of work: the middle run's cycles with the optimizer's translator (order), with
the kept-code patch and no kept code (plain), and with kept code (kept), and whether the three
gave the same result. The patch may cost nothing (plain against order), and kept code must save."""
import collections
import statistics
import sys

runs = collections.defaultdict(list)
results = collections.defaultdict(set)
pieces = collections.defaultdict(set)
for line in open(sys.argv[1]):
    f = line.split()
    if len(f) < 8 or f[3] != 'cycles' or f[5] != 'instructions':
        if len(f) >= 3 and f[2] in ('order', 'plain', 'kept'):
            print('no result:', line.strip()[:160])
        continue
    kind, which = int(f[1]), f[2]
    runs[kind, which].append((int(f[4]), int(f[6])))
    bar = f.index('|') if '|' in f else len(f)
    results[kind].add(' '.join(f[7:bar]))
    if which == 'kept':
        pieces[kind].add(' '.join(f[bar + 1:bar + 5]))
total = collections.Counter()
bad = 0
for kind in sorted({k for k, _ in runs}):
    mid = {w: statistics.median(c for c, _ in runs[kind, w]) for w in ('order', 'plain', 'kept') if runs[kind, w]}
    spread = {w: (max(c for c, _ in runs[kind, w]) - min(c for c, _ in runs[kind, w])) / mid[w] * 100 if mid[w] else 0 for w in mid}
    same = len(results[kind]) == 1
    bad += not same
    if len(mid) < 3 or not mid['order']:
        print(f'kind {kind}: incomplete {mid}')
        continue
    for w in mid:
        total[w] += mid[w]
    print(f'kind {kind}: order {mid["order"] / 1e6:8.1f} M cycles, plain {100 * (mid["plain"] / mid["order"] - 1):+5.1f}%, kept {100 * (mid["kept"] / mid["order"] - 1):+5.1f}%'
          f' (runs differ by {max(spread.values()):.1f}%), pieces {"; ".join(sorted(pieces[kind]))}, {"same result" if same else "RESULTS DIFFER: " + " / ".join(sorted(results[kind]))}')
if total['order']:
    print(f'all: plain {100 * (total["plain"] / total["order"] - 1):+.1f}%, kept {100 * (total["kept"] / total["order"] - 1):+.1f}% of the whole run\'s cycles')
print('every kind gave the same result with all three' if not bad else f'{bad} kinds gave different results')
