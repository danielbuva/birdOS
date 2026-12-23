# Host. FILE... from pace2.py, sound.py or choppy.py with PAIRS. Button to the first picture queued after RetroArch read it, shown on the panel.
# "in play" are the presses taken while the scene runs, "from pause" the ones that resume it. Whether that picture shows the answer is not checked.
import bisect, collections, json, statistics as S, sys
R = collections.OrderedDict()
def row(v, none): v = sorted(v); return f'p50 {S.median(v):.1f} slowest tenth from {v[int(len(v)*.9)]:.1f} worst {v[-1]:.1f} n={len(v)} none={none}' if v else f'none={none}'
for f in sys.argv[1:]:
    for l in open(f):
        if l[0] != '{': continue
        d = json.loads(l)
        if not d.get('trace') or 'game' not in d or 'presses' not in d or 'arm' in d: continue
        m = d['game']+' '+(d.get('label') or d.get('mode')); a = R.setdefault(m, [[], 0, [], 0]); t = [x.split() for x in d['trace'][:-1]]
        q = [int(x[1])/1e6 for x in t if x[0] == 'Q']; D = [int(x[1])/1e6 for x in t if x[0] == 'D']; I = [int(x[1])/1e6 for x in t if x[0] == 'I' and x[2] == '315']
        for p, w in d['presses']:
            p /= 1e6; j = bisect.bisect_left(I, p); i = 0 if w == 'pause' else 2; k = bisect.bisect_left(q, I[j]) if j < len(I) and I[j]-p < 1000 else len(D)
            if k < len(D) and D[k]-p < 1000: a[i].append(D[k]-p)
            else: a[i+1] += 1
for m, a in R.items(): print(m, '| in play', row(a[0], a[1]), '| from pause', row(a[2], a[3]))
