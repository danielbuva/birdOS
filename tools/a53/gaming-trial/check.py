# On B. argv: GAME LABEL SECONDS   Byte check of the pixel buffer against the CPU path (glwait.so with GLCHECK). Untimed. FRESH=1 starts without a state and nobody presses anything.
import hashlib, json, os, subprocess as sp, sys, time
game, label, secs = sys.argv[1], sys.argv[2], int(sys.argv[3]); sys.argv = ['pace2.py', game, '1', 'f1416']; sys.path.insert(0, '/run/bird-lab')
import pace2 as p
fresh = bool(os.environ.get('FRESH')); C = p.L+'glcmp.txt'
if fresh:
    for f in p.find(): os.unlink(f)  # only for a game this lab added itself
    p.STATES[:] = p.find()
if os.path.exists(C): os.unlink(C)
def body(out):
    pid = sp.run(['pidof', 'retroarch'], capture_output=True, text=True).stdout.split()[0]; t = time.monotonic(); k = 0; seen = []
    while time.monotonic()-t < secs:
        time.sleep(1)
        if (time.monotonic()-t)//30 > k: k += 1; sp.run([sys.executable, '-B', p.L+'grab.py', p.L+f'c-{game}-{label}-{k}'], capture_output=True); seen.append(p.r(C))
    m = {l.split()[5] for l in p.r(f'/proc/{pid}/maps').splitlines() if len(l.split()) > 5 and ('_libretro.so' in l or '_dri.so' in l)}
    out['loaded'] = {q: hashlib.sha256(open(f'/proc/{pid}/root'+q, 'rb').read()).hexdigest()[:12] for q in m}; out['check'] = p.r(C); out['during'] = seen; out['presses'] = []
if fresh: p.prep = body
o = p.session('prep' if fresh else 'f1416', body)
print(json.dumps(dict(game=game, label=label, secs=secs, **{k: o[k] for k in ('check', 'during', 'loaded', 'mC')})), flush=True)
sp.run(f'gzip -f {p.L}c-{game}-{label}-[0-9]', shell=True)
