# On the Mac. SCHED.txt NM.txt THREAD   What a thread of PPSSPP ran, from the 1 ms samples of sched.c. NM.txt: nm -nC of the build's program before strip.
import bisect, collections, re, sys
N = {}; M = []; P = collections.defaultdict(collections.Counter)
for l in open(sys.argv[1], errors='replace'):
    x = l.split()
    if x[0] == 'N': N[int(x[1])] = ' '.join(x[2:])
    elif x[0] == 'P': P[int(x[3])][int(x[4], 16)] += 1
    elif x[0] == 'M': a, b = (int(y, 16) for y in x[1].split('-')); M.append((a, b, int(x[3], 16), x[-1]))
S = []
for l in open(sys.argv[2]):
    x = l.rstrip('\n').split(' ', 2)
    if len(x) == 3 and x[0] and x[1] in 'tTwW': S.append((int(x[0], 16), x[2]))
K = [s[0] for s in S]; main = next(m for m in M if m[3].endswith('game-real')); base = main[0]-main[2]
t = max((sum(c.values()), t) for t, c in P.items() if N.get(t) == sys.argv[3])[1]; F = collections.Counter(); G = collections.Counter(); n = sum(P[t].values())
for ip, c in P[t].items():
    m = next((m for m in M if m[0] <= ip < m[1]), None)
    if m is main: f = S[bisect.bisect(K, ip-base)-1][1]; g = 'PPSSPP'
    elif m: f = g = m[3].split('/')[-1]
    elif ip >> 63: f = g = 'kernel'
    else: f = g = 'translated code (no file)'
    F[re.sub(r'\(.*', '', f)] += c; G[g] += c
print(sys.argv[3], t, n, 'samples'); print({k: round(100*c/n, 1) for k, c in G.most_common(9)})
for k, c in F.most_common(28): print('%5.1f%%  %s' % (100*c/n, k[:110]))
