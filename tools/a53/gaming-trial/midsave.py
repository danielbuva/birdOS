# On the unit, lab.sh on. Soulcalibur, a position saved in the middle of a disc load, for flycast-ahead.patch.
# midsave.py save        needs the logging build of the core (ahead.txt): from power-on, saves whenever a read of 40 sectors or more has just begun, keeps mid-N and the memory cards of that moment
# midsave.py load N LABEL   starts from mid-N with whichever core is mounted: picture at once, after 3 and 10 seconds
import glob, gzip, hashlib, json, os, shutil, subprocess as sp, sys, time
what = sys.argv[1]; a = sys.argv[2:]; sys.argv = ['pace2.py', 'DC2', '1', 'f1416']; sys.path.insert(0, '/run/bird-lab')
import pace2 as p, grab
L = p.L; DC = '/storage/roms/bios/dc/'; D = f'/storage/bird-data/States/{p.GAME[1]}_p2_s1/{p.GAME[2]}/{p.GAME[3]}.{p.GAME[4]}/'; S = D+p.GAME[3]+'.state'; os.makedirs(D, exist_ok=True)
def shot(n): f = L+'n-'+n; grab.grab(f); open(f+'.gz', 'wb').write(gzip.compress(open(f, 'rb').read(), 1)); os.unlink(f)
def save(out):
    out['presses'] = []; f = L+'ahead.txt'; t = time.monotonic(); pos = os.path.getsize(f) if os.path.exists(f) else 0; n = 0; out['tries'] = []
    while time.monotonic()-t < 75 and n < 5:
        time.sleep(.001)
        if not os.path.exists(f) or os.path.getsize(f) <= pos: continue
        with open(f) as h: h.seek(pos); d = h.read(); pos = h.tell()
        b = [l.split() for l in d.splitlines() if l[:1] == 'B']
        if not b or int(b[-1][3]) < 40 or time.monotonic()-t < 6 or 'R ' in d[d.rindex('B '):]: continue
        q = time.monotonic(); old = os.path.getmtime(S+'970') if os.path.exists(S+'970') else 0; p.udp(b'SAVE_STATE_SLOT 970\n'); e = time.monotonic()+4
        while time.monotonic() < e and (not os.path.exists(S+'970') or os.path.getmtime(S+'970') == old): time.sleep(.01)
        if not os.path.exists(S+'970'): out['tries'].append('no state'); continue
        time.sleep(1); shutil.copyfile(S+'970', L+f'mid-{n}'); os.unlink(S+'970'); os.makedirs(L+f'mid-{n}-cards', exist_ok=True); [shutil.copy(c, L+f'mid-{n}-cards') for c in glob.glob(DC+'vmu_save_*.bin')]
        with open(f) as h: h.seek(pos); d = h.read(); pos = h.tell()
        out['tries'].append((n, ' '.join(b[-1]), round(q*1000, 1), [l for l in d.splitlines() if l[0] in 'ER'][:3])); shot(f'mid-{n}-saved'); n += 1
def load(out):
    out['presses'] = []; time.sleep(4); shutil.copyfile(L+'mid-'+a[0], S+'970'); p.udp(b'LOAD_STATE_SLOT 970\n'); time.sleep(.7); shot(a[1]+'-0'); time.sleep(3); shot(a[1]+'-3'); time.sleep(7); shot(a[1]+'-10')
    pid = sp.run(['pidof', 'retroarch'], capture_output=True, text=True).stdout.split()[0]; k = {l.split()[5] for l in p.r(f'/proc/{pid}/maps').splitlines() if len(l.split()) > 5 and '_libretro.so' in l}; out['loaded'] = [hashlib.sha256(open(f'/proc/{pid}/root'+q, 'rb').read()).hexdigest()[:8] for q in k]
    out['speed'] = p.r(L+'speed.txt').splitlines()[-4:]
t0 = time.monotonic()
if what == 'save':
    for f in p.find(): os.unlink(f)
    p.STATES[:] = []; real = p.r; p.r = lambda f, d='': '' if f.endswith('pcm0p/sub0/status') and not sp.run(['pidof', 'retroarch'], capture_output=True).stdout else real(f, d); p.prep = save; o = p.session('prep', save)
else:
    # by slot into a game started from power-on: the resume file is bound to the game's own save and would be refused
    for f in p.find(): os.unlink(f)
    p.STATES[:] = []; [shutil.copyfile(c, DC+os.path.basename(c)) for c in glob.glob(L+f'mid-{a[0]}-cards/*')]; real = p.r; p.r = lambda f, d='': '' if f.endswith('pcm0p/sub0/status') and not sp.run(['pidof', 'retroarch'], capture_output=True).stdout else real(f, d); p.prep = load; o = p.session('prep', load)
print(json.dumps(dict(what=what, args=a, mono=[t0, time.monotonic()], resumed=o['resumed'], tries=o.get('tries'), loaded=o.get('loaded'), speed=o.get('speed'), log=[l for l in o['log'] if 'State' in l][-4:])), flush=True)
