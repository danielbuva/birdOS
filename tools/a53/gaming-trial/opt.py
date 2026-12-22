# On B. argv: GAME LABEL [option=value ...]  One launch: 20 presses, a quiet 20 s, the game's own clock, two pictures.
import gzip, json, os, subprocess as sp, sys, time
game, label = sys.argv[1:3]; opts = dict(x.split('=', 1) for x in sys.argv[3:]); sys.argv = ['pace2.py', game, os.environ.get('PAIRS', '10'), os.environ.get('CLK', 'f1416')]; sys.path.insert(0, '/run/bird-lab')
import pace2 as p
r = p.r; L = p.L; D = f'/storage/.config/retroarch/config/{p.GAME[0]}/'; base = D+p.GAME[0]+'.opt'; own = D+p.GAME[3]+'.opt'
def ram(pid):
    # the emulated machine's own RAM: every shared or anonymous rw area of 4 to 64 MB
    o = {}; m = open(f'/proc/{pid}/mem', 'rb', 0)
    seen = set()
    for l in r(f'/proc/{pid}/maps').splitlines():
        a, b = (int(x, 16) for x in l.split()[0].split('-'))
        if 'rw' in l.split()[1] and 4<<20 <= b-a <= 64<<20 and '/dev/dri' not in l and 'anon_inode' not in l and (len(l.split()) < 6 or (l.split()[2], l.split()[4]) not in seen):
            if len(l.split()) > 5: seen.add((l.split()[2], l.split()[4]))
            if 'dcnzorz' in l and b-a != 16<<20: continue
            try: m.seek(a); o[l.split()[0]+' '+' '.join(l.split()[5:])] = (p.now(), m.read(b-a))
            except (OSError, ValueError): pass
    return o
def clocks(A, B, C):
    from array import array; from collections import Counter; out = {}
    for k in A:
        if k not in B or k not in C or len(A[k][1])%4: continue
        x, y, z = (array('I', q[k][1]) for q in (A, B, C)); t, u = (B[k][0]-A[k][0])/1e9, (C[k][0]-B[k][0])/1e9; n = Counter()
        for a, b, c in zip(x, y, z):
            if a != b and 10*t < b-a < 70*t and abs((c-b)/u-(b-a)/t) < 1.5: n[round((c-a)/(t+u), 1)] += 1
        if n: out[k] = n.most_common(6)
    return out

def shot(n): sp.run([sys.executable, '-B', L+'grab.py', L+f'o-{game}-{label}-{n}'], capture_output=True)
def body(out):
    for _ in range(4):  # the first questions are lost if RetroArch is not listening yet
        try: out['first_answer'] = p.udp(b'GET_STATUS\n', True); break
        except TimeoutError: pass
    # a disc game checksums 64 MB here: keep it out of the timed part
    time.sleep(2); shot('a'); p.body(out); shot('b'); pid = sp.run(['pidof', 'retroarch'], capture_output=True, text=True).stdout.split()[0]; R = []
    import hashlib; m = {l.split()[5] for l in r(f'/proc/{pid}/maps').splitlines() if len(l.split()) > 5 and ('_libretro.so' in l or '_dri.so' in l)}
    out['loaded'] = {q: hashlib.sha256(open(f'/proc/{pid}/root'+q, 'rb').read()).hexdigest()[:12] for q in m}
    for i in range(3): R.append(ram(pid)); time.sleep(4 if i < 2 else 0)
    out['ram'] = R
    for n in 'ab':
        f = L+f'o-{game}-{label}-{n}'
        if os.path.exists(f): open(f+'.gz', 'wb').write(gzip.compress(open(f, 'rb').read(), 1)); os.unlink(f)
assert not os.path.exists(own), own
try:
    if opts:
        T = [l.split(' = ') for l in open(base).read().splitlines()]; assert set(opts) <= {t[0] for t in T}, 'unknown option'
        open(own, 'w').write('\n'.join(f'{t[0]} = "{opts[t[0]]}"' if t[0] in opts else ' = '.join(t) for t in T)+'\n')
    o = p.session(os.environ.get('CLK', 'f1416'), body); o['clocks'] = clocks(*o.pop('ram')); o['mode'] = label; o['opts'] = opts; print(json.dumps(o), flush=True)
finally:
    if opts and os.path.exists(own): os.unlink(own)
