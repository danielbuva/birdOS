# On the unit, lab.sh on, mode run.so:/run/bird-lab/probe2.so. argv: GAME LABEL STEP...   One N64 game from power-on, driven by the game's own clock (sound samples made), so
# two cores of different speed get the same presses at the same game moments. SRM=none starts without a battery save, SRM=FILE with that one, else with srm0/ (taken by n64cmp.sh).
# RESUME=1 (n64cmp.sh: KEEP=1 leaves the position) starts from the position the last launch left.
# A game that makes fewer than 36 pictures' worth of time a second for 16 s is stopped (`slow`).
# Steps: @S wait until game second S   +S wait S more   CODE press   dCODE uCODE hold, release   s:NAME picture (kept with game second and clock)   m:S measure S game seconds with sound   p:N N times START in play and
# START in the pause, for press.py   c:S every S game seconds a picture until the next @, also during m   Results: n64cmp.jsonl, n-LABEL-NAME.gz, snd-LABEL.f32.gz, srm-LABEL (the battery save it left)
import glob, gzip, hashlib, json, mmap, os, random, shutil, struct, subprocess as sp, sys, time
game, label = sys.argv[1:3]; steps = sys.argv[3:]; sys.path.insert(0, '/run/bird-lab'); sys.argv = ['pace2.py', game, '1', 'f1416']
import pace2 as p, grab
L = p.L; r = p.r; srm = f'/storage/bird-data/Saves/{p.GAME[1]}_p2/{p.GAME[2]}/{p.GAME[3]}.{p.GAME[4]}/{p.GAME[3]}.srm'; E = dict(os.environ, XDG_RUNTIME_DIR='/var/run/0-runtime-dir', PIPEWIRE_RUNTIME_DIR='/var/run/0-runtime-dir')
RESUME = os.environ.get('RESUME'); want = os.environ.get('SRM') or L+f'srm0/{p.GAME[3]}.srm'   # RESUME=1 starts as the menu would, with the position and the battery save that are there
if not RESUME: [os.unlink(f) for f in p.find()]; p.STATES[:] = []
if RESUME: pass
elif want == 'none':
    if os.path.exists(srm): os.unlink(srm)
elif os.path.exists(want): os.makedirs(os.path.dirname(srm), exist_ok=True); shutil.copyfile(want, srm)
for f in ('clock', 'speed.txt', 'aud.txt'):
    if os.path.exists(L+f): os.unlink(L+f)
def body(out):
    pid = sp.run(['pidof', 'retroarch'], capture_output=True, text=True).stdout.split()[0]; t = time.monotonic()
    while not os.path.exists(L+'clock') or os.path.getsize(L+'clock') < 64: assert time.monotonic()-t < 10, 'no clock'; time.sleep(.01)
    m = mmap.mmap(os.open(L+'clock', os.O_RDONLY), 64, mmap.MAP_SHARED, mmap.PROT_READ); now = lambda: struct.unpack('5Q', m[:40])
    while not now()[4] or not now()[0]: assert time.monotonic()-t < 20, 'no sound rate'; time.sleep(.01)
    rate = now()[4]; out['rate'] = rate; g = lambda: now()[0]/rate; at = 0.; out['shots'] = []; out['m'] = []; out['presses'] = []
    def shot(n):
        f = L+f'n-{label}-{n}'; t = g(); e = grab.grab(f)
        if os.path.exists(f): open(f+'.gz', 'wb').write(gzip.compress(open(f, 'rb').read(), 1)); os.unlink(f); out['shots'].append((n, round(t, 2), round(time.monotonic(), 2)))
        else: out['shots'].append((n, str(e)))
    out['slow'] = None; pace = [time.monotonic(), now()[1], 0]   # below 60 % speed for two spells of 8 s: stop
    def until(x, every=0):
        k = g()+every; z = now()[0]; q = time.monotonic()
        while g() < x and not out['slow']:
            if time.monotonic()-pace[0] > 8:
                v = (now()[1]-pace[1])/(time.monotonic()-pace[0]); pace[:] = [time.monotonic(), now()[1], pace[2]+1 if v < float(os.environ.get('LEAST', '36')) else 0]
                if pace[2] > 1: out['slow'] = [round(v, 1), round(g(), 1)]; shot('slow')
            if every and g() >= k: shot('%05.1f' % g()); k += every
            if now()[0] != z: z = now()[0]; q = time.monotonic()
            assert time.monotonic()-q < 15, f'the game stopped at {g():.1f} s'
            time.sleep(.003)
    cpu = lambda: {f.split('/')[4]: (r(f+'/comm'), sum(map(int, r(f+'/stat').rsplit(')', 1)[1].split()[11:13]))) for f in glob.glob(f'/proc/{pid}/task/*') if r(f+'/stat')}
    every = 0.
    for s in steps:
        if out['slow']: break
        k, _, v = s.partition(':')
        if k[0] in '@+': at = float(k[1:]) if k[0] == '@' else g()+float(k[1:]); until(at, every); every = 0.
        elif k == 'c': every = float(v)
        elif k == 's': shot(v)
        elif k[0] == 'd': p.key(int(k[1:]), 1)
        elif k[0] == 'u': p.key(int(k[1:]), 0)
        elif k.isdigit(): p.key(int(k), 1); until(g()+.1); p.key(int(k), 0)
        elif k == 'm':
            raw = open(L+f'snd-{label}.f32', 'wb'); q = sp.Popen(['parec', '--raw', '-d', '@DEFAULT_MONITOR@', '--format=float32le', '--rate=48000', '--channels=2'], env=E, stdout=raw, stderr=sp.DEVNULL)
            a, c, t, st = now(), cpu(), time.monotonic(), r('/proc/stat').splitlines()[0].split()[1:9]; until(g()+float(v), every); b, d, u, su = now(), cpu(), time.monotonic(), r('/proc/stat').splitlines()[0].split()[1:9]
            q.terminate(); q.wait(); raw.close(); dt = u-t; w = [int(y)-int(x) for x, y in zip(st, su)]
            mem = {l.split(':')[0]: int(l.split()[1])//1024 for l in r(f'/proc/{pid}/smaps_rollup').splitlines()[1:] if l.split(':')[0] in ('Rss', 'Pss')}; mem['free'] = int([l for l in r('/proc/meminfo').splitlines() if 'MemAvailable' in l][0].split()[1])//1024
            out['m'].append(dict(real=round(dt, 2), mono=[t, u], speed=round((b[0]-a[0])/rate/dt*100, 1), runs=round((b[1]-a[1])/dt, 1), pictures=round((b[2]-a[2])/dt, 1), repeats=round((b[3]-a[3])/dt, 1), idle=round((w[3]+w[4])/sum(w)*100), mem=mem,
                cpu=sorted(((round((d[x][1]-c.get(x, (0, 0))[1])/dt, 1), d[x][0]) for x in d), reverse=True)[:8]))
        elif k == 'p':
            for i in range(int(v)):
                for w in ('pause', 'resume'): out['presses'].append((p.tap(p.START), w)); time.sleep(.45+random.random()*.05)
        else: raise SystemExit('step '+s)
    for s in steps: s[0] == 'd' and p.key(int(s[1:]), 0)
    k = {l.split()[5] for l in r(f'/proc/{pid}/maps').splitlines() if len(l.split()) > 5 and ('_libretro.so' in l or '_dri.so' in l)}
    out['loaded'] = sorted(os.path.basename(q)[:12]+':'+hashlib.sha256(open(f'/proc/{pid}/root'+q, 'rb').read()).hexdigest()[:8] for q in k)
    sm = [l.split() for l in r(L+'speed.txt').splitlines()]; out['stay'] = [sum(int(l[j]) for l in sm for a in out['m'] if a['mono'][0]*1000+2000 <= int(l[0]) <= a['mono'][1]*1000 and 'stay' in l) for j in range(-7, 0)]
    if os.path.exists(L+'aud.txt'): os.rename(L+'aud.txt', L+f'snd-{label}.aud')
random.seed(1); real = p.r; p.r = lambda f, d='': '' if f.endswith('pcm0p/sub0/status') and not sp.run(['pidof', 'retroarch'], capture_output=True).stdout else real(f, d); p.prep = body; t0 = time.monotonic(); o = p.session('more' if RESUME else 'prep', body)
if os.path.exists(srm): shutil.copyfile(srm, L+f'srm-{label}')
log = real('/storage/bird-data/Bird/log/stock-root-content-latest.log')
print(json.dumps(dict(game=game, label=label, mono=[t0, time.monotonic()], rate=o['rate'], loaded=o['loaded'], slow=o['slow'], m=o['m'], stay=o['stay'], shots=o['shots'], presses=o['presses'], trace=o['trace'], mC=o['mC'], resumed=o['resumed'], left=sorted((os.path.basename(f), os.path.getsize(f)) for f in glob.glob(f'/storage/bird-data/States/{p.GAME[1]}_p2_s1/{p.GAME[2]}/{p.GAME[3]}.{p.GAME[4]}/*')), srm=hashlib.sha256(open(srm, 'rb').read()).hexdigest()[:12] if os.path.exists(srm) else None, core=[l[-160:] for l in log.splitlines() if 'Core]' in l and ('ersion' in l or 'Geometry' in l or 'ERROR' in l)][:4], state=[l[-200:] for l in log.splitlines() if 'tate]' in l or 'esume' in l or 'efus' in l][:12])), flush=True)
if os.path.exists(L+f'snd-{label}.f32'): sp.run(['gzip', '-1f', L+f'snd-{label}.f32'])
