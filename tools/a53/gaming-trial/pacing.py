# Host. Join probe trace, scanout checksums and presses. Median [min-max] n.
import bisect, collections, json, statistics as S, sys
mm = lambda v: f'{S.median(v):.1f} [{min(v):.1f}-{max(v):.1f}] n={len(v)}' if v else '- n=0'
res = collections.defaultdict(lambda: collections.defaultdict(list))
for f in sys.argv[1:]:
    for l in open(f):
        if not l.startswith('{'): continue
        d = json.loads(l); m = d['game']+' '+d['mode']; R = res[m]
        tr = [x.split() for x in d['trace'][:-1]]; ok = d['trace'] and d['trace'][-1] == f'end {len(tr)}'
        q = [(int(t)/1e6, int(a)) for k, t, a in tr if k == 'Q']; D = [int(t)/1e6 for k, t, a in tr if k == 'D']; I = [int(t)/1e6 for k, t, a in tr if k == 'I' and a == '315']
        bad = sum(k in 'FEX' for k, *_ in tr); ex = d['exit']/1e6; P = [(t/1e6, w) for t, w in d['presses']]
        W = [(t/1e6, fb, h) for t, fb, h, _ in d['watch']]; wt = [x[0] for x in W]
        a, b = P[0][0], P[-1][0]+400
        gaps = [y-x for x, y in zip(D, D[1:]) if a < y < b]; R['flip interval ms'] += gaps
        R['flips per s'].append(len(gaps)/((b-a)/1e3)); R['over 25 ms'].append(sum(g > 25 for g in gaps))
        qt = [x[0] for x in q]; nresp = 0
        R['queue to scanout ms'] += [y-x for x, y in zip(qt, D) if a < x < b and len(qt) == len(D)]
        s0, s1 = (x/1e6 for x in d['spike']); allg = [(x, y-x) for x, y in zip(D, D[1:]) if y < ex]
        R['spike: flips late'].append(sum(g > 25 for x, g in allg if s0 <= x < s1)); R['spike: longest ms'].append(max(g for x, g in allg if s0 <= x < s1)); R['after spike: flips late'].append(sum(g > 25 for x, g in allg if x >= s1)); R['alsa epipe'].append(sum(k == 'X' for k, *_ in tr))
        fr = [x for x in d['log'] if 'Frames pushed' in x]
        if fr: R['threaded frames dropped'].append(int(fr[0].split('dropped: ')[1].rstrip('.')))
        for i, (t, w) in enumerate(P):
            j = bisect.bisect_left(I, t)
            if j >= len(I) or I[j]-t > 100: R['press not read'].append(1); continue
            R['press to read ms'].append(I[j]-t)
            k = bisect.bisect_left(qt, I[j])
            if k < len(D): R['press to next queued flip shown ms'].append(D[k]-t); R['press to next flip event ms'].append(D[bisect.bisect_left(D, t)]-t)
            if k < len(qt): R['read to next queue ms'].append(qt[k]-I[j])
            if w == 'resume' and W:
                s = bisect.bisect_left(wt, t); pre = {h for _, _, h in W[max(0, s-8):s]}
                if len(pre) != 1: R['not still before press'].append(len(pre)); continue
                c = next((x for x in W[s:s+30] if x[2] not in pre), None)
                if c: R['press to changed picture scanned out ms'].append(c[0]-t); nresp += 1
                else: R['no change seen'].append(1)
        print(m, 'trace ok', bool(ok), 'bad', bad, 'Q', len(q), 'D', len(D), 'I', len(I), 'presses', len(P), 'responses', nresp, 'watch', len(W), d['watch_err'], d['ra0'], 'gov', d['gov'], 'threads', len(d['threads']), d['gate'], [x[-110:] for x in d['log'] if 'verride' in x or 'pushed' in x or 'elay' in x][:5])
for m, R in res.items():
    print('==', m)
    for k, v in R.items(): print('  ', k, mm(v) if k != 'flip interval ms' else mm(v)+' p95 %.1f p99 %.1f' % (S.quantiles(v, n=100)[94], S.quantiles(v, n=100)[98]))
