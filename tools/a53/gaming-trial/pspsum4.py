# Host. DIR...   One row per launch of kgame.py (kg.jsonl, STEADY=1) or psppos.py (psppos.jsonl with p:, x: and m:): speed is not in it, read the game's clock in the pictures it names.
# pictures = shown a second in the steady part, press = button to the next picture on the panel (median, slowest tenth), breaks = sound breaks a minute with no picture taken meanwhile (all, cut off, longest ms).
import array, glob, gzip, json, os, statistics as S, sys
def breaks(f):
    b = gzip.open(f).read(); w = 'snd16' in os.path.basename(f); a = array.array('h' if w else 'f'); a.frombytes(b[:len(b)//8*8]); l, q = a[0::2], a[1::2]; n = len(l); peak = max(map(abs, l), default=0); out = []; s = 0
    for i in range(1, n+1):
        if i == n or l[i] != l[i-1] or q[i] != q[i-1]:
            if i-s >= 96 and s > 0 and i < n: out.append((s, i-s))
            s = i
    cut = [k for s, k in out if max([abs(x) for x in l[max(0, s-24):s]]+[abs(x) for x in l[s+k:s+k+24]]+[0]) > peak*.01]; m = n/48000/60
    return f'{len(out)/m:.0f} cut {len(cut)/m:.0f} longest {max(cut, default=0)/48:.0f}' if m and peak else 'NO SOUND'
def look(T, press, a, b):
    x = [y.split() for y in T]; Q = [(int(y[1]), int(y[2])) for y in x if y[0] == 'Q']; J = [int(y[1]) for y in x if y[0] == 'J']; V = {int(y[2]): int(y[1]) for y in x if y[0] == 'V' and y[1] != '0'}; out = []; none = 0
    for t in press:
        e = next((j for j in J if t <= j < t+2e8), None); n = e and next((n for q, n in Q if q > e and n in V), None)
        if n: out.append((V[n]-t)/1e6)
        else: none += 1
    v = [t for t in V.values() if a < t < b]; out.sort(); return dict(pictures=round(len(v)/(b-a)*1e9, 1) if b > a else None, press=f'{S.median(out):.0f}/{out[int(len(out)*.9)]:.0f} n{len(out)} none {none}' if out else f'none {none}')
for D in sys.argv[1:]:
    for f in glob.glob(D+'/kg.jsonl')+glob.glob(D+'/psppos.jsonl'):
        for l in open(f):
            if l[0] != '{': continue
            d = json.loads(l); n = os.path.basename(D.rstrip('/'))
            if 'error' in d: print(n, 'ERROR', d['error'], d.get('flashing', '')); continue
            if f.endswith('kg.jsonl'): r = look(d['trace'], d['presses'], *d['quiet']); r.update(mem=d.get('mem'), idle=round(d['idle']*100), used=d['used'][''], clock=[round((t-d['at'][0])/1e9, 2) for t in d['at'][-3:]])
            else: m = (d['m'] or [{}])[0]; r = look(d.get('trace', []), d.get('presses2', []), 0, 0); r.update(pictures=m.get('pictures'), stay=m.get('stay'), mem=m.get('mem'), idle=m.get('idle'), skip=d.get('skip'), clock=[s for s in d['shots'] if s[0] in 'ab'], flashing=d.get('flashing'))
            print(n, r, 'breaks', [breaks(x) for x in sorted(glob.glob(D+'/snd16-*')+(glob.glob(D+'/snd-*.f32.gz') if f.endswith('kg.jsonl') else []))])
