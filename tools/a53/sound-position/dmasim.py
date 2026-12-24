# On the Mac: many/pop/dmasim.py TRACE.gz   How long the pairs of count and address last, and the rules for reading them, tried from every reading in the traces.
import array, gzip, sys, statistics
F = 8192; raw = array.array('I'); raw.frombytes(gzip.open(sys.argv[1]).read()); us = lambda x: x/24.; W = []; old = []; new = []; first = []; skipped = 0; gaps = []
for n in range(len(raw)//6800):
    d = raw[n*6800:(n+1)*6800]; z = d[0]; t = [(x-z) & 0xffffffff for x in d[0::4]]; l = d[1::4]; u = [(x-z) & 0xffffffff for x in d[2::4]]; c = d[3::4]; j = next(i for i in range(1, 1700) if c[i] > c[i-1]); k = next((i for i in range(1, 1700) if l[i] != l[0]), None)
    if k is None or abs(k-j) > 100 or max(t[i+1]-t[i] for i in range(100, 400)) > 72: skipped += 1; continue
    gaps += [t[i+1]-t[i] for i in range(150, 250)]; W.append((t, l, u, c, j, k)); q = next((i for i in range(j, 1700) if c[i] < c[j]), None); old.append(us(t[k]-u[j-1])); first.append(c[j]); new.append((us(t[k-1]-u[j]) if k > j else 0, us(u[q]-t[k-1]) if q else 999, us(u[q-1]-t[k]) if q and q > k else 0))
print(len(raw)//6800, 'period ends,', skipped, 'left out (the reader was held up or the address was not seen to move); a reading of both every', round(us(statistics.median(gaps)), 3), 'us')
def p(v): v = sorted(v); return 'median %.2f p99 %.2f max %.2f' % (v[len(v)//2], v[int(len(v)*.99)], v[-1])
print('whole traces', len(W), '| first count seen after the end', {x: first.count(x) for x in sorted(set(first), reverse=True)[:5]})
print('new count, old address: at least', p([x[0] for x in new]), '| at most', p(old)); print('full count, NEW address: at least', p([x[2] for x in new]), '| at most', p([x[1] for x in new]), '| seen in', sum(x[2] > 0 for x in new))
s = {}
for t, l, u, c, j, k in W:
    i = k; v = c[j:]; steps = tuple(x for i, x in enumerate(v) if not i or v[i-1] != x)[:5]; s[steps] = s.get(steps, 0)+1
print('count after the end goes', sorted(s.items(), key=lambda x: -x[1])[:4])
def rule(name, wait):
    bad = tot = fwd = 0; long_ = 0; per = set()
    for n, (t, l, u, c, j, k) in enumerate(W):
        for i in range(max(0, j-12), min(j+80, 1400)):
            s0 = i; z = i
            while True:
                L = l[z]; C = c[z]; e = u[z]
                if name != 'none' and l[z+1] != L: z += 1; continue
                e = t[z+1] if name != 'none' else e
                if name == 'R2' and C == F:
                    y = z+1
                    while y < 1600 and l[y] == L and c[y] == F and u[y]-u[z] < wait*24: y += 1
                    e = u[y]
                    if y < 1600 and (l[y] != L or c[y] != F): z = y; continue
                break
            fin = z+1; part = (0 if name == 'R3' and C == F else C) ; pos = (F-part) + (F if L != l[0] else 0)   # bytes from the start of the period that ends here
            lo = F-c[max(s0-1, 0)] if s0-1 < j else F+F-c[s0-1]; hi = F-c[fin] if fin < j else F+F-c[fin]; tot += 1; long_ = max(long_, us(e-t[s0]))
            if pos < lo-256: bad += 1; per.add(n)
            if pos > hi+256: fwd += 1; per.add(n)
    print(f'{name}{" "+str(wait)+" us" if wait else ""}: {tot} readings around the ends, too far back {bad}, too far on {fwd}, period ends with a wrong answer {len(per)} of {len(W)}, longest {long_:.2f} us')
rule('none', 0); rule('R1', 0)
for w in (1, 5, 20, 200): rule('R2', w)
rule('R3', 0)
