# On the Mac. DIR NM.txt [0xGAP] [NM_FOR=FILE.nm...]   From pspsample.py: the functions each thread of a PSP start ran until the first real picture, ms = 1 ms samples, median of the starts of a game. NM.txt: nm -nC of the program before strip; libc.so.6=libc.nm names another file's functions.
import bisect, collections, gzip, json, re, statistics as S, sys
D, nm = sys.argv[1], dict(x.split('=') for x in sys.argv[3:] if '=' in x); nm['ppsspp'] = sys.argv[2]
def names(f):
    v = []
    for l in (gzip.open(f, 'rt', errors='replace') if f.endswith('.gz') else open(f, errors='replace')):
        x = l.rstrip('\n').split(' ', 2)
        if len(x) == 3 and x[0] and x[1] in 'tTwWiu': v.append((int(x[0], 16), x[2]))
    v.sort(); return [a for a, _ in v], [b for _, b in v]
GAP = {'ppsspp': int(sys.argv[3], 0)} if len(sys.argv) > 3 and sys.argv[3][:2] == '0x' else {}   # address minus file offset of the code
T = {k: names(f) for k, f in nm.items()}; R = collections.defaultdict(list)
for o in map(json.loads, open(D+'/samples.jsonl')):
    if o['label'] != 'samples': continue
    end = (o['mono']+o['picture'])*1e6; P = []; M = []; N = dict(o['names']); LINES = gzip.open(f"{D}/samples-{o['k']}.txt.gz", 'rt', errors='replace').read().splitlines()
    if not N: N = {x[1]: x[2] for x in (l.split(' ', 2) for l in LINES) if x[0] == 'N'}   # sched.c looks for new threads every 200 ms
    for l in LINES:
        x = l.split()
        if x[0] == 'P' and float(x[1]) < end and x[3] in N: P.append((x[3], int(x[4], 16)))
        elif x[0] == 'M': a, b = (int(y, 16) for y in x[1].split('-')); M.append((a, b, int(x[3], 16), x[-1] if len(x) > 6 else 'no file'))
    main = min(N, key=int); c = collections.defaultdict(collections.Counter)
    for t, ip in P:
        who = 'main thread' if t == main else re.sub(r' \d+$', '', N[t])
        m = next((m for m in M if m[0] <= ip < m[1]), None); f = m[3].split('/')[-1] if m else 'kernel' if ip >> 63 else 'no file'; n = f
        k = next((k for k in T if f.startswith(k)), None)
        if k: v = ip-m[0]+m[2]; i = bisect.bisect(T[k][0], v+GAP.get(k, 0))-1; n = T[k][1][i] if i >= 0 else f
        c[who][n if k == 'ppsspp' else f'{n} ({f})' if k else f'({f})'] += 1
    R[o['game']].append((c, o['picture'], o.get('loader')))
for g, v in sorted(R.items()):
    print(f"\nGame {g+1}, {len(v)} starts, first picture at {', '.join(str(p) for _, p, _ in v)} ms")
    for who, most in (('ExecLoader', 40), ('EmuThread', 25), ('main thread', 25)):
        total = [sum(c[who].values()) for c, _, _ in v]; print(f'\n{who}: {S.median(total):.0f} ms on a core ({min(total)} to {max(total)})'); a = {n: S.median(c[who][n] for c, _, _ in v) for n in set().union(*(c[who] for c, _, _ in v))}
        for n, x in sorted(a.items(), key=lambda y: -y[1])[:most]:
            if x: print(f'{x:6.0f}  {n[:150]}')
