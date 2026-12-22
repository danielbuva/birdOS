# On B. argv: GAME LABEL [option=value ...]  Same saved state, stepped frame by frame while paused, screens kept as x-GAME-LABEL-N.
import glob, gzip, json, os, sys, time
game, label = sys.argv[1:3]; opts = dict(x.split('=', 1) for x in sys.argv[3:]); sys.argv = ['pace2.py', game, '1', 'f1416']; sys.path.insert(0, '/run/bird-lab')
import pace2 as p, grab
r, L = p.r, p.L; D = f'/storage/.config/retroarch/config/{p.GAME[0]}/'; base = D+p.GAME[0]+'.opt'; own = D+p.GAME[3]+'.opt'
STOPS = [2, 3, 4, 10, 30, 60, 90, 120, 180, 240, 300, 360]
def body(out):
    for _ in range(6):
        try: out['first'] = p.udp(b'GET_STATUS\n', True); break
        except TimeoutError: pass
    time.sleep(1); p.udp(b'PAUSE_TOGGLE\n'); time.sleep(.5); out['paused'] = p.udp(b'GET_STATUS\n', True); assert 'PAUSED' in out['paused'], out['paused']
    p.udp(b'LOAD_STATE\n'); time.sleep(1.5); n = 0; rows = []
    for s in STOPS:
        while n < s: p.udp(b'FRAMEADVANCE\n'); n += 1; time.sleep(.06)
        time.sleep(.25); f = L+f'x-{game}-{label}-{s:03d}'; rows.append(grab.grab(f)); open(f+'.gz', 'wb').write(gzip.compress(open(f, 'rb').read(), 1)); os.unlink(f)
    out['fbs'] = rows; out['still_paused'] = p.udp(b'GET_STATUS\n', True); import hashlib, subprocess as sp
    pid = sp.run(['pidof', 'retroarch'], capture_output=True, text=True).stdout.split()[0]; m = {l.split()[5] for l in r(f'/proc/{pid}/maps').splitlines() if len(l.split()) > 5 and ('_libretro.so' in l or '_dri.so' in l)}
    out['loaded'] = {q: hashlib.sha256(open(f'/proc/{pid}/root'+q, 'rb').read()).hexdigest()[:12] for q in m}
auto = p.find(); assert len(auto) == 1; slot = auto[0][:-5]; assert not os.path.exists(slot) and not os.path.exists(own)
try:
    open(slot, 'wb').write(open(p.FIX, 'rb').read())
    if opts:
        T = [l.split(' = ') for l in open(base).read().splitlines()]; assert set(opts) <= {t[0] for t in T}, 'unknown option'
        open(own, 'w').write('\n'.join(f'{t[0]} = "{opts[t[0]]}"' if t[0] in opts else ' = '.join(t) for t in T)+'\n')
    o = p.session('f1416', body); o.pop('trace', 0); o['label'] = label; o['opts'] = opts; print(json.dumps(o), flush=True)
finally:
    for f in (slot, own):
        if os.path.exists(f): os.unlink(f)
