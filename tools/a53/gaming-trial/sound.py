# On B. argv: GAME LABEL [PAIRS]   Sound in the saved scene with run.so: how full the card's buffer stayed over 40 s (dry-sound), and samples made against the core's rate.
# With PAIRS also press to picture in the same launch: PAIRS times START in play and START in the pause it made. mode is then run.so:/run/bird-lab/probe2.so.
import hashlib, json, os, re, statistics as st, subprocess as sp, sys, time
game, label = sys.argv[1:3]; N = int((sys.argv+['0'])[3]) if len(sys.argv) > 3 else 0; sys.argv = ['pace2.py', game, str(N or 1), 'f1416']; sys.path.insert(0, '/run/bird-lab')
import pace2 as p
def body(out):
    out['presses'] = []; pid = sp.run(['pidof', 'retroarch'], capture_output=True, text=True).stdout.split()[0]; time.sleep(12)
    k = {l.split()[5] for l in p.r(f'/proc/{pid}/maps').splitlines() if len(l.split()) > 5 and ('_libretro.so' in l or '_dri.so' in l)}
    out['loaded'] = sorted(os.path.basename(q)[:9]+':'+hashlib.sha256(open(f'/proc/{pid}/root'+q, 'rb').read()).hexdigest()[:6] for q in k)+['ra:'+hashlib.sha256(open(f'/proc/{pid}/exe', 'rb').read()).hexdigest()[:6]]
    d = sp.run([p.L+'dry-sound', '--presses', '0', '--settle', '0', '--listen', '40'], env=dict(os.environ, ANY='1', XDG_RUNTIME_DIR='/var/run/0-runtime-dir'), capture_output=True, text=True, timeout=80)
    out['dry'] = (d.stdout+d.stderr).strip()[-900:]; out['speed'] = p.r(p.L+'speed.txt').splitlines()[-20:]
    if N: p.body(out)
o = p.session('f1416', body); v = [float(re.search(r'samples/s ([\d.]+)', l)[1]) for l in o['speed'] if 'samples/s' in l]
g = re.findall(r'FPS: ([\d.]+), Sample rate: ([\d.]+)', p.r('/storage/bird-data/Bird/log/stock-root-content-latest.log')); f = float(g[-1][1]) if g else 0
print(json.dumps(dict(game=game, label=label, loaded=o['loaded'], percent=round(st.mean(v)/f*100, 1) if f and v else None, low=round(min(v)/f*100, 1) if f and v else None, n=len(v), dry=o['dry'], resumed=o['resumed'], pcm=o['pcm'][-300:], mC=o['mC'], **({k: o[k] for k in ('presses', 'trace', 'watch', 'exit', 'idle')} if N else {}))), flush=True)
