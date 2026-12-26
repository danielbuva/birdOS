# Host. FILE... from late.py. One line a launch, then the pass marks of B6 and B19 for each game (docs/FRAME_LATENCY.md).
import bisect, collections, json, math, re, statistics as S, sys
def tail(v): v = sorted(v); return f'{S.median(v):5.1f} {v[int(len(v)*.9)]:5.1f} {v[-1]:5.1f} n{len(v)}' if v else '    -     -     - n0'
R = collections.OrderedDict(); bad = 0
def read(d):
    t = [x.split() for x in d['trace'][:-1]]; end = d['trace'] and d['trace'][-1] == f'end {len(t)}'; ns = lambda k: [int(x[1])/1e6 for x in t if x[0] == k]
    q, f, i = ns('Q'), ns('V') or ns('D'), [int(x[1])/1e6 for x in t if x[0] == 'I' and x[2] == '315']; o = dict(ok=bool(end) and len(f)-len(q) in (0, -1), press=[], change=[], unread=0, unstill=0)
    W = [(a/1e6, h if type(h) is list else [h]) for a, _, h, _ in d['watch']]; wt = [a for a, _ in W]; N = range(len(W[0][1]) if W else 0)
    # The paused game stands still but for what blinks in it: only rows that stood still before most presses count.
    B = [bisect.bisect_left(wt, p/1e6) for p, w in d['presses'] if w == 'resume']; quiet = lambda n, s: s > 16 and len({W[x][1][n] for x in range(s-16, s)}) == 1
    rows = [n for n in N if sum(quiet(n, s) for s in B) >= .75*len(B)]; o['rows'] = f'{len(rows)}/{len(N)}'
    for p, w in d['presses']:
        p /= 1e6; j = bisect.bisect_left(i, p)
        if j == len(i) or i[j]-p > 100: o['unread'] += 1; continue
        k = bisect.bisect_left(q, i[j])
        if k < len(f): o['press'].append(f[k]-p)
        if w == 'resume' and W:   # so the first other picture is the answer
            s = bisect.bisect_left(wt, p); mine = [n for n in rows if quiet(n, s)]; c = next((W[x][0] for x in range(s, min(s+30, len(W))) if any(W[x][1][n] != W[s-1][1][n] for n in mine)), None)
            if c is None: o['unstill'] += 1
            else: o['change'].append(c-p)
    gap = lambda a, b: [y-x for x, y in zip(f, f[1:]) if a/1e6 <= y < b/1e6]   # by its end: a picture held up by the burst belongs to the burst
    g, s = gap(*d['run']), gap(d['run'][1], d['spike'][1]); o['flips'] = len(g); R1 = 1000/60; o['hold'] = collections.Counter(max(1, round(x/R1)) for x in g)
    # A game of 50 pictures a second has to show every fifth for two refreshes on this panel: late is one refresh more than its pace needs.
    pace = math.ceil(sum(g)/len(g)/R1 - .02) if g else 1; slow = (pace+.5)*R1; o['pace_refreshes'] = pace
    o['late'] = sum(x > slow for x in g); o['p99'] = sorted(g)[int(len(g)*.99)] if g else 0; o['burst'] = sum(x > slow for x in s)
    # From a flip to handing over the next picture: the wait plus the work. A late one says whether the game was slow (over 15) or the kernel and GPU were.
    ready = lambda a, b: [(q[k]-f[k-1], k) for k in range(1, min(len(q), len(f))) if a <= f[k] < b]; r = [x/1e6 for x in d['run']]
    now = ready(d['presses'][0][0]/1e6, d['presses'][-1][0]/1e6), ready(*r); o['ready'] = [(S.median(v), sorted(v)[int(len(v)*.99)]) if v else (0, 0) for v in ([x for x, _ in w] for w in now)]
    o['why'] = [f'{(f[k-1]-r[0])/1e3:+.1f} s: handed over after {x:.1f}, before that {q[k-1]-f[k-2]:.1f}, shown after {f[k]-f[k-1]:.1f}' for x, k in now[1] if k > 1 and f[k]-f[k-1] > slow]
    o['sound'] = d['sound'] if isinstance(d['sound'], dict) else {}; m = re.search(r'delay (-?\d+) us, slowest frame (\d+) us, lead (\d+) us, late flips (\d+)(.*)', ' '.join(d['exec'])); o['pace'] = m and [int(x) for x in m.groups()[:4]]+[m[5].strip(', ')]
    return o
for name in sys.argv[1:]:
    for l in open(name):
        if l[0] != '{': continue
        d = json.loads(l)
        if d.get('kind') != 'late': continue
        if 'refused' in d: print('REFUSED', d['game'], d['mode'], d['refused']); bad += 1; continue
        o = read(d); R.setdefault(d['game'], collections.OrderedDict()).setdefault(d['mode'], []).append(o); s = o['sound']
        print(f"{d['game'][:22]:22} {d['mode']:9} press {tail(o['press'])} | change {tail(o['change'])} | late {o['late']} of {o['flips']} shown for {' '.join(f'{k}x{v}' for k, v in sorted(o['hold'].items()))} refreshes p99 {o['p99']:.1f} burst {o['burst']} | gaps {s.get('gaps')} dry {s.get('card_xrun_ms')} | {o['pace'] or '-'} idle {d['idle']:.0%} {d['mC']/1000:.0f}C"
              + ('' if o['ok'] else ' TRACE CUT') + (f" unread {o['unread']}" if o['unread'] else '') + (f" not still {o['unstill']}, rows {o['rows']}" if o['unstill'] else '')); bad += not o['ok']
        if any(m in ('closed', 'small', 'medium', 'large') for m in R[d['game']]): print(f"{'':32} ms a second: " + ', '.join(f'{n} {v}' for n, v in sorted(d.get('ran', {}).items(), key=lambda x: -x[1]) if v >= 5 or n == 'bird-stats'))
        print(f"{'':32} ready after, median and p99: at the presses {o['ready'][0][0]:.1f} {o['ready'][0][1]:.1f}, in play {o['ready'][1][0]:.1f} {o['ready'][1][1]:.1f}" + ''.join('\n'+' '*34+x for x in o['why'][:6]))
print()
all_ = lambda a, k: [x for o in a for x in o[k]]; most = lambda a, k: max(o[k] for o in a); dry = lambda a: sum(o['sound'].get('card_xrun_ms') or 0 for o in a); gaps = lambda a: sum(o['sound'].get('gaps') or 0 for o in a)
for game, arms in R.items():
    base = arms.get('off')
    if not base: continue
    for arm, a in arms.items():
        if arm == 'off': continue
        # A comparison of two emulators stands on the picture that answers. Without it (START does nothing on that screen) there is no result.
        if arm == 'arqgba' and min(len(all_(base, 'change')), len(all_(a, 'change'))) < 10: print(f'{game} {arm}: NO ANSWER, START changed no picture'); bad += 1; continue
        why = []; k = 'change' if arm in ('hidden', 'both') or min(len(all_(base, 'change')), len(all_(a, 'change'))) >= 10 else 'press'; x, y = all_(base, k), all_(a, k); gain = S.median(x)-S.median(y) if x and y else None
        beside = arm in ('closed', 'small', 'medium', 'large', 'arqgba')   # these may cost nothing. Two medians of 40 answers differ by a millisecond or two by themselves
        if arm == 'sound': pass   # heard sooner, not seen sooner
        elif beside:
            work = [S.mean(o['ready'][1][0] for o in v) for v in (base, a)]; print(f"{game} {arm}: {work[1]-work[0]:+.2f} ms from a flip to the next picture")
            if gain is None or gain < -2.5: why.append('answers later')
            if work[1]-work[0] > .2: why.append('more work for each picture')
        elif gain is None: why.append('no answer seen')
        elif gain < (8 if k == 'change' else 3): why.append('gains too little')
        if arm != 'sound' and x and y and sorted(y)[int(len(y)*.9)] > sorted(x)[int(len(x)*.9)] + 2.5*beside: why.append('slowest tenth is slower')
        if most(a, 'p99') > max(17.0, most(base, 'p99')): why.append('p99 over a refresh')
        if sum(o['late'] for o in a) > sum(o['late'] for o in base)+1: why.append('more late pictures')
        if most(a, 'burst') > most(base, 'burst')+1: why.append('worse in the burst')
        if dry(a) > dry(base) or gaps(a) > gaps(base)*1.02+2:   # music that pauses counts as thousands of silent moments, a little different each time
            why.append('sound')
        for o in a:
            if 'late' in arm or arm == 'both':
                if not o['pace']: why.append('no late reading line in the log')
                elif 'no GPU time' in o['pace'][4]: why.append('NO GPU TIME: a bug')
                elif o['pace'][2] >= 4000: why.append('commit slower than assumed')
        print(f"{game} {arm}: {'-' if gain is None else f'{gain:.1f} ms sooner'}, {'PASS' if not why else 'FAIL: '+', '.join(dict.fromkeys(why))}")
sys.exit(bool(bad))
