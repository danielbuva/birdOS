# On B. argv: GAME LABEL   Game speed in the saved scene: sound samples and core runs made per second, 20 s. CFGADD: extra RetroArch lines. Nobody presses anything.
import hashlib, json, os, re, statistics as st, subprocess as sp, sys, time
game, label = sys.argv[1:3]; sys.argv = ['pace2.py', game, '1', 'f1416']; sys.path.insert(0, '/run/bird-lab')
import pace2 as p
p.OV['f1416'] = os.environ.get('CFGADD', '').replace(';', '\n')+('\n' if os.environ.get('CFGADD') else '')
def body(out):
    out['presses'] = []; pid = sp.run(['pidof', 'retroarch'], capture_output=True, text=True).stdout.split()[0]; time.sleep(28)
    k = {l.split()[5] for l in p.r(f'/proc/{pid}/maps').splitlines() if len(l.split()) > 5 and ('_libretro.so' in l or '_dri.so' in l)}; out['loaded'] = [hashlib.sha256(open(f'/proc/{pid}/root'+q, 'rb').read()).hexdigest()[:6] for q in k]
    out['loaded'].append('ra-'+hashlib.sha256(open(f'/proc/{pid}/exe', 'rb').read()).hexdigest()[:6])
    out['speed'] = p.r('/run/bird-lab/speed.txt').splitlines()[-10:]
o = p.session('f1416', body); K = 'runs/s pictures/s repeats/s samples/s swaps/s flips/s run_ms/s run_cpu swap audio'.split()
v = {k: [float(re.search(re.escape(k)+r' ([\d.]+)', l)[1]) for l in o['speed']] for k in K}
stay = [sum(x) for x in zip(*[[int(y) for y in l.split(' stay ')[1].split()] for l in o['speed']])]
log = p.r('/storage/bird-data/Bird/log/stock-root-content-latest.log'); g = re.findall(r'FPS: ([\d.]+), Sample rate: ([\d.]+)', log)
print(json.dumps(dict(game=game, label=label, cfg=os.environ.get('CFGADD'), loaded=o['loaded'], mean={k: round(st.mean(x), 2) for k, x in v.items()}, range={k: [min(v[k]), max(v[k])] for k in K[:4]}, core=g, stay=stay, percent=round(st.mean(v['samples/s'])/float(g[-1][1])*100, 1) if g else None, resumed='Resume applied' in log, mC=o['mC'])), flush=True)
