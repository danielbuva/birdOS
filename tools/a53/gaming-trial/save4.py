# On B. argv: GAME LABEL save|load   save: from the fixture, play 10 s, leave as the menu does. load: start again from that state. Pictures and the state file are recorded.
import glob, gzip, hashlib, json, os, sys, time
game, label, what = sys.argv[1:4]; opts = dict(x.split('=', 1) for x in sys.argv[4:]); assert not opts; sys.argv = ['pace2.py', game, '1', 'f1416']; sys.path.insert(0, '/run/bird-lab')
import pace2 as p, grab, subprocess as sp
sha = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest()[:16]
def shot(n): f = p.L+f's-{game}-{label}-{what}-{n}'; grab.grab(f); open(f+'.gz', 'wb').write(gzip.compress(open(f, 'rb').read(), 1)); os.unlink(f)
def body(out):
    for _ in range(6):
        try: p.udp(b'GET_STATUS\n', True); break
        except TimeoutError: pass
    if what == 'save': time.sleep(10)
    p.udp(b'PAUSE_TOGGLE\n'); time.sleep(.6); shot('end' if what == 'save' else 'start'); p.udp(b'PAUSE_TOGGLE\n'); time.sleep(.2 if what == 'save' else 6)
    if what == 'load': shot('later')
    pid = sp.run(['pidof', 'retroarch'], capture_output=True, text=True).stdout.split()[0]; m = {l.split()[5] for l in p.r(f'/proc/{pid}/maps').splitlines() if len(l.split()) > 5 and ('_libretro.so' in l or '_dri.so' in l)}
    out['loaded'] = {q: hashlib.sha256(open(f'/proc/{pid}/root'+q, 'rb').read()).hexdigest()[:12] for q in m}; out['presses'] = []
p.prep = body; f = p.find(); assert len(f) == 1; f = f[0]; before = (sha(f), os.path.getsize(f))
o = p.session('f1416' if what == 'save' else 'more', body); log = p.r('/storage/bird-data/Bird/log/stock-root-content-latest.log')
srm = {os.path.relpath(x, '/storage'): (os.path.getsize(x), sha(x)) for x in glob.glob('/storage/bird-data/Saves/**/'+p.GAME[3]+'*', recursive=True) if os.path.isfile(x)}
print(json.dumps(dict(game=game, label=label, what=what, before=before, after=(sha(f), os.path.getsize(f)), resumed='Resume applied' in log, log=o['log'][-6:], loaded=o['loaded'], saves=srm)), flush=True)
