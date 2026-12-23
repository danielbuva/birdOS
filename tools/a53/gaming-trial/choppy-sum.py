# Host. DIR with choppy.jsonl and snd-*. A gap is 2 ms or more of one unchanging value (silence or a repeated sample) between sound.
# cut: the sound was above 1% of the run's loudest right before or after it, so it broke off rather than faded; a game's own silence is mostly not cut.
import array, gzip, json, os, statistics as S, sys
D = sys.argv[1]+'/'
def gaps(a):
    out = []; n = len(a)//2; i = 1; s = 0; l = a[0::2]; r = a[1::2]
    for i in range(1, n+1):
        if i == n or l[i] != l[i-1] or r[i] != r[i-1]:
            if i-s >= 96: out.append((s, i-s))
            s = i
    return out, l, r
for line in open(D+'choppy.jsonl'):
    if line[0] != '{': continue
    d = json.loads(line)
    if not os.path.exists(D+f"snd-{d['label']}.f32.gz"): continue
    a = array.array('f'); b = gzip.open(D+f"snd-{d['label']}.f32.gz").read(); a.frombytes(b[:len(b)//8*8]); g, l, r = gaps(a); peak = max(map(abs, l)); n = len(l)
    first = g[0][0]+g[0][1] if g and g[0][0] == 0 else 0; end = min(n, first+60*48000); t20 = first+20*48000; res = []
    for lo, hi in ((first, min(t20, end)), (t20, end)):
        x = [(s, k) for s, k in g if s >= lo and s+k < hi]; loud = lambda s, k: max([abs(l[j]) for j in range(max(0, s-24), s)]+[abs(l[j]) for j in range(s+k, min(n, s+k+24))]+[0]) > peak*.01
        c = [k for s, k in x if loud(s, k)]; m = (hi-lo)/48000/60; res.append(f'{len(x)/m:.0f}/min cut {len(c)/m:.0f}/min lost {sum(c)/48/m:.0f} ms/min longest {max(c, default=0)/48:.0f}')
    v = [[float(q) for q in y.split()[2:9:2]] for y in d['speed'] if len(y.split()) > 9]; t = [int(y.split()[0])/1000 for y in d['speed'] if len(y.split()) > 9]
    print('==', d['label'], d['game'], d['how'], 'PW', d['pipewire'], 'peak %.4f' % peak, 'secs %.0f' % ((end-first)/48000)); print('  first 20 s:', res[0]); print('  after:     ', res[1])
    for k in ('dry20', 'dryrest'): y = d[k]; print('  ', k, {z: y[z] for z in ('gaps', 'card_xrun_ms', 'least_left_ms', 'cycle_ms_max', 'quantum')} if isinstance(y, dict) else y)
    if v:
        k = [i for i, q in enumerate(t) if q-d['body'] > 20]; e = [i for i, q in enumerate(t) if q-d['body'] <= 20]
        for nm, ix in (('speed first 20', e), ('speed after', k)):
            if ix: print('  ', nm, 'runs/s %.1f low %.1f pictures/s %.1f samples/s %.0f low %.0f' % (S.mean(v[i][0] for i in ix), min(v[i][0] for i in ix), S.mean(v[i][1] for i in ix), S.mean(v[i][3] for i in ix), min(v[i][3] for i in ix)))
    f = D+f"snd-{d['label']}.aud"
    if os.path.exists(f):
        A = [x.split() for x in open(f)]
        for nm, lo, hi in (('first 20', 0, 20), ('after', 20, 99)):
            w = [(int(x[1])/1000, int(x[2]), int(x[3]), int(x[4])) for x in A if x[0] == 'W' and lo <= int(x[1])/1e6-d['body'] < hi]
            B = [int(x[1])/1000 for x in A if x[0] == 'B' and lo <= int(x[1])/1e6-d['body'] < hi] or [int(x[1])/1000 for x in A if x[0] == 'R' and int(x[2]) > 0 and lo <= int(x[1])/1e6-d['body'] < hi]
            u = sorted(q-p for p, q in zip(B, B[1:])); print('  ', nm, 'batches ms p50 %.1f p99 %.1f max %.0f n%d' % (u[len(u)//2], u[int(len(u)*.99)], u[-1], len(u)) if u else 'no batches', '| writes %d padded %d (%.0f ms) card fill min %d p50 %d frames' % (len(w), sum(x[3] > 0 for x in w), sum(x[3] for x in w)/48, min(x[2] for x in w), S.median(x[2] for x in w)) if w else '| no writes')
    print('  ', d['loaded'], 'resumed', d['resumed'], d['mC'])
