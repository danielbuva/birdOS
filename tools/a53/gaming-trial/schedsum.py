# On the Mac. SCHED.txt [NAME...]   From sched.c: how busy each thread was, how long and in which system call the busiest ones (or NAMEs) waited.
import collections, sys
N = {}; S = collections.defaultdict(list); W = collections.defaultdict(list); lost = 0
for l in open(sys.argv[1], errors='replace'):
    x = l.split()
    if x[0] == 'N': N[int(x[1])] = ' '.join(x[2:])
    elif x[0] == 'S': S[int(x[3])].append((int(x[1]), x[4]))
    elif x[0] == 'W': W[int(x[2])].append((int(x[1])*1000, x[3:]))
    elif x[0] == 'L': lost += 1
T0 = min(s[0][0] for s in S.values()); T1 = max(s[-1][0] for s in S.values()); D = T1-T0
CALL = {29: 'ioctl', 98: 'futex', 73: 'ppoll', 115: 'sleep', 101: 'nanosleep', 22: 'epoll', 63: 'read', 64: 'write', 212: 'recvmsg'}; IO = {0x41: 'panfrost WAIT_BO', 0x40: 'panfrost SUBMIT', 0xc3: 'syncobj wait', 0xca: 'syncobj wait'}
def call(x):
    if x[0] == '-1': return 'in the kernel'
    n = int(x[0]); s = CALL.get(n, 'call %d' % n)
    if n == 29: s += ' '+IO.get(int(x[2], 16) & 255, x[2]) if int(x[2], 16) >> 8 & 255 == 0x64 else ' '+x[2]
    if n == 98: s += ' '+x[1][-6:]
    return s
R = []
for t, s in S.items():
    busy = 0; waits = []; ready = 0; a = b = None; kind = None
    for at, k in s:
        if k == 'in':
            if b is not None: (waits.append((b, at)) if kind == 'out' else None); ready += at-b if kind != 'out' else 0
            a = at; b = None
        else:
            if a is not None: busy += at-a
            a = None; b = at; kind = k
    R.append((busy/D*100, t, waits, ready/D*100))
R.sort(reverse=True); print('%.1f s, lost %d' % (D/1e9, lost))
for b, t, w, y in R[:14]: print('%5.1f%% busy %5.1f%% pushed aside %5.1f%% waiting  %s %d' % (b, y, sum(q-p for p, q in w)/D*100, N.get(t, '(other)'), t))
for b, t, w, y in [r for r in R if (N.get(r[1]) in sys.argv[2:] if sys.argv[2:] else r[1] in N)][:4]:
    C = collections.defaultdict(lambda: [0, 0, 0]); i = 0; q = W[t]
    for p, e in w:
        while i < len(q) and q[i][0] < p: i += 1
        k = call(q[i][1]) if i < len(q) and q[i][0] < e else 'shorter than 5 ms, not seen'; C[k][0] += e-p; C[k][1] += 1; C[k][2] = max(C[k][2], e-p)
    print('\n%s %d waits in:' % (N.get(t), t))
    for k, (s, n, m) in sorted(C.items(), key=lambda x: -x[1][0])[:8]: print('  %5.1f%%  %6d times, longest %.1f ms  %s' % (s/D*100, n, m/1e6, k))
