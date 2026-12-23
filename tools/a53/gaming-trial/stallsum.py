# Host. DIR LABEL [MIN_MS]   Every stretch in which the core handed over no sound for MIN_MS or more (snd-LABEL.aud), and what each thread did then (stall-LABEL.gz from sched.c):
# run = on a core, ready = pushed off a core and waiting for one, off = asleep or waiting. Then the calls of 5 ms or more from slow-LABEL.txt in that stretch.
import bisect, collections, gzip, sys
D, lab = sys.argv[1:3]; lim = float((sys.argv+['30'])[3]) if len(sys.argv) > 3 else 30
name = {}; ev = collections.defaultdict(list); ips = collections.defaultdict(list); sysc = collections.defaultdict(list); disk = []
for l in gzip.open(f'{D}/stall-{lab}.gz', 'rt'):
    a = l.split()
    if a[0] == 'N': name[int(a[1])] = a[2] if len(a) > 2 else '?'
    elif a[0] == 'S': ev[int(a[3])].append((int(a[1])/1e6, a[4], int(a[2])))
    elif a[0] == 'P': ips[int(a[3])].append((int(a[1])/1e6, a[4]))
    elif a[0] == 'W': sysc[int(a[2])].append((int(a[1])/1e3, a[3]))
    elif a[0] == 'D': disk.append((int(a[1])/1e3, int(a[2]), int(a[3])))
for v in ev.values(): v.sort()
end = max(v[-1][0] for v in ev.values())
for v in ev.values():   # a thread that ended has no last 'out': without one it would count as running from then on
    if v[-1][1] == 'in' and end-v[-1][0] > 100: v.append((v[-1][0], 'out', v[-1][2]))
def split(t, a, b):
    v = ev[t]; i = bisect.bisect(v, (a,))-1; st = v[i][1] if i >= 0 else 'out'; r = dict(run=0., ready=0., off=0.); p = a; k = dict(preempt='ready', out='off'); k['in'] = 'run'
    for x in v[max(i, -1)+1:]:
        if x[0] >= b: break
        r[k[st]] += x[0]-p; p = x[0]; st = x[1]
    r[k[st]] += b-p; return r
aud = [l.split() for l in open(f'{D}/snd-{lab}.aud')]; B = [int(x[1])/1e3 for x in aud if x[0] == 'B'] or [int(x[1])/1e3 for x in aud if x[0] == 'R' and int(x[2]) > 0]
lo = min(v[0][0] for v in ev.values()); hi = max(v[-1][0] for v in ev.values()); slow = [l.split() for l in open(f'{D}/slow-{lab}.txt')]
th = [t for t in name if ev[t]]; print('recorded %.1f s; threads: share of the time running / ready' % ((hi-lo)/1e3)); tot = {t: split(t, lo, hi) for t in th}
for t in sorted(th, key=lambda t: -tot[t]['run']): print('  %d %-14s %5.1f%% %5.2f%%' % (t, name[t], tot[t]['run']/(hi-lo)*100, tot[t]['ready']/(hi-lo)*100))
g = [(p, q) for p, q in zip(B, B[1:]) if q-p >= lim and p > lo and q < hi]; print(len(g), 'stretches of', lim, 'ms or more')
for p, q in g:
    print('at %.2f s: %.0f ms without sound' % ((p-lo)/1e3, q-p)); o = []
    for t in sorted(th, key=lambda t: -split(t, p, q)['run']):
        s = split(t, p, q)
        if s['run']+s['ready'] > 2: w = collections.Counter(x[1] for x in sysc[t] if p <= x[0] < q).most_common(2); o.append('   %d %-13s run %4.0f ready %3.0f off %4.0f  waits in %s' % (t, name[t], s['run'], s['ready'], s['off'], w))
    other = collections.Counter()
    for t in ev:
        if t not in name: other[t] += split(t, p, q)['run']
    print('\n'.join(o)); x = [y for y in other.most_common(2) if y[1] > 3]
    if x: print('   others', x)
    c = collections.Counter(); 
    for y in slow:
        w = int(y[0])/1e3; d = float(y[3 if y[2] else 3])
        if w < q and w+d > p: c[y[2]] += 1; c[y[2]+' ms'] += round(d)
    if c: print('   calls', dict(c))
    d = [x for x in disk if p <= x[0] < q]
    if d: print('   card: %d reads seen, %d KB' % (len(d), (d[-1][1]-d[0][1])//2))
