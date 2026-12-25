#!/usr/bin/env python3
"""read.py out.txt : the table of the kept-code timing on a handheld (run.sh).

For every kind of work: the middle run's cycles with the optimizer's translator (order), with
the kept-code patch and no kept code (plain), and with kept code (kept), and whether the three
gave the same result. The patch may cost nothing (plain against order), and kept code must save.
It ends with 1 when a run gave no result, a kind lacks one of the three, results differ, no
cycles were counted (an emulator has no counter) or the file holds no run at all."""
import collections
import statistics
import sys

WHICH = ('order', 'plain', 'kept')
runs = collections.defaultdict(list)
results = collections.defaultdict(set)
pieces = collections.defaultdict(set)
missing = 0
for line in open(sys.argv[1]):
    f = line.split()
    if len(f) < 3 or f[2] not in WHICH or not f[0].isdigit() or not f[1].isdigit():
        continue
    if len(f) < 8 or f[3] != 'cycles' or f[5] != 'instructions':
        missing += 1
        print('no result:', line.strip()[:160])
        continue
    kind, which = int(f[1]), f[2]
    runs[kind, which].append((int(f[4]), int(f[6])))
    bar = f.index('|') if '|' in f else len(f)
    results[kind].add(' '.join(f[7:bar]))
    if which == 'kept':
        pieces[kind].add(' '.join(f[bar + 1:bar + 5]))
total = collections.Counter()
differ = incomplete = uncounted = 0
kinds = sorted({k for k, _ in runs})
for kind in kinds:
    if any(not runs[kind, w] for w in WHICH):
        incomplete += 1
        print(f'kind {kind}: no run of {", ".join(w for w in WHICH if not runs[kind, w])}')
        continue
    mid = {w: statistics.median(c for c, _ in runs[kind, w]) for w in WHICH}
    same = len(results[kind]) == 1
    differ += not same
    if not all(mid.values()):
        uncounted += 1
        print(f'kind {kind}: no cycles were counted, {"same result" if same else "RESULTS DIFFER: " + " / ".join(sorted(results[kind]))}')
        continue
    spread = max((max(c for c, _ in runs[kind, w]) - min(c for c, _ in runs[kind, w])) / mid[w] * 100 for w in WHICH)
    less = 100 * (statistics.median(i for _, i in runs[kind, 'kept']) / statistics.median(i for _, i in runs[kind, 'order']) - 1)
    for w in WHICH:
        total[w] += mid[w]
    print(f'kind {kind}: order {mid["order"] / 1e6:8.1f} M cycles, plain {100 * (mid["plain"] / mid["order"] - 1):+5.1f}%, '
          f'kept {100 * (mid["kept"] / mid["order"] - 1):+5.1f}% (instructions {less:+5.1f}%, runs differ by {spread:.1f}%), '
          f'pieces {"; ".join(sorted(pieces[kind]))}, {"same result" if same else "RESULTS DIFFER: " + " / ".join(sorted(results[kind]))}')
if total['order']:
    print(f'all: plain {100 * (total["plain"] / total["order"] - 1):+.1f}%, kept {100 * (total["kept"] / total["order"] - 1):+.1f}% of the cycles')
if not kinds:
    print('NO RUN GAVE A RESULT: look at run/out, the run did not start')
elif missing or incomplete or differ or uncounted:
    print(f'NOT A WHOLE TABLE: {missing} runs without a result, {incomplete} kinds lack a variant, {differ} kinds gave '
          f'different results, {uncounted} kinds without counted cycles')
else:
    print('every kind gave the same result with all three')
raise SystemExit(not kinds or bool(missing or incomplete or differ or uncounted))
