# On the unit, under quiet.sh, shadow.sh on. argv: OUT INSTALLED SCAN PSP_GAME DS_GAME [PORT.sh]   Does the trial kiosk (tools/cloud/frame-path/kiosk-scanout.patch) put a program's own picture on the panel, and does it stay right? Check B14 in docs/HANDHELD_CHECKS.md, short.
# Both kiosks run with BIRD_KIOSK_DEBUG=1, SCAN also with BIRD_KIOSK_TEST_SCANOUT=0 (off). Folders named by argv hold a file bird-kiosk. For each run: log = how often each scan-out line came, with its first and last time, errors, CmaFree before, lowest during and after,
# pictures scan-LABEL-0..2 (start, after the volume bar, end; grab.py), plain = that picture is one color, plane = the panel's buffer: size and format. The first PSP and DS run with SCAN move the volume ten times. Then ten PSP starts and exits. Ends at the first plain picture that the installed kiosk did not have too.
import sys; A = sys.argv; H = A[0].rsplit('/', 1)[0]+'/' if '/' in A[0] else ''; ARGS = A[:]; sys.argv = A[:2]+['0', '-', '-', '-', ARGS[4], ARGS[5]]; s = open(H+'kiosks.py').read(); exec(s[:s.index('base = 0\n')].replace("exec(s.replace(q, 'hook(); w.go = False'))", "exec(s.replace(q, 'hook(); w.go = False').replace(\"f'1\\\\nx\", \"f'{KIND}\\\\nx\"))"))
KIND = 1; LOG = '/storage/bird-data/Bird/log/stock-root-content-latest.log'; cma = lambda: int(re.search(r'CmaFree:\s+(\d+)', r('/proc/meminfo'))[1]); base = 0; SOCK = '/run/0-runtime-dir/wayland-1'
def flat(f):
    d = open(f, 'rb').read(); h, d = d.split(b'\n', 1); z = [d[i::4099*4][:4000] for i in range(3)]; seen.setdefault('plane', json.loads(h)); return all(max(x)-min(x) < 24 for x in z)
def low():
    while watching: seen['cma_low'] = min(seen.get('cma_low', 1 << 30), cma()); time.sleep(.1)
def look(label, times):
    time.sleep(6); seen['plain'] = []
    def shot(i): grab.grab(f'{L}scan-{label}-{i}'); seen['plain'].append(flat(f'{L}scan-{label}-{i}'))
    shot(0); e = next(e for e in glob.glob('/sys/class/input/event*') if r(e+'/device/name') == 'gpio-keys-volume'); f = os.open('/dev/input/'+os.path.basename(e), os.O_RDWR)
    for i in range(times):
        for c in (115, 114):
            for v in (1, 0): MINE.write(f'{now():.4f} {c} {v}\n'); os.write(f, struct.pack('=qqHHi', 0, 0, 1, c, v)+struct.pack('=qqHHi', 0, 0, 0, 0, 0)); time.sleep(.08)
            if i == 0 and c == 115: time.sleep(.4); shot(1)
        time.sleep(2.5)
    os.close(f); time.sleep(2); shot(2)
def run(label, folder, kind, game, more='', times=0, full=True):
    global extra, watching, KIND
    d = L+'dbg'; os.makedirs(d, exist_ok=True); open(d+'/k', 'w').write(f'#!/bin/sh\nexport BIRD_KIOSK_DEBUG=1 {more}\nexec {folder}/bird-kiosk\n'); os.chmod(d+'/k', 0o755); seen.clear(); KIND = 3 if kind == 'port' else 1
    wait(lambda: not busy() and not claims() and not sounds(), 60, 'something is open'); [os.unlink(f) for f in glob.glob('/storage/roms/savestates/**/*.ppst', recursive=True)]; time.sleep(1); before = cma(); bind(d+'/k', K); watching = True; t = threading.Thread(target=low, daemon=True); t.start(); extra = (lambda: look(label, times)) if full else None
    try: ok = once(label, game, '', 'make')
    finally: watching = False; undo(base)
    time.sleep(1.5); g = r(LOG); q = {}
    for l in g.splitlines():
        for w in ('Direct scan-out enabled', 'Direct scan-out disabled', 'cannot be scanned out', 'can not be scanned out'):
            if w in l: q.setdefault(w, [0, l[:12], ''])[0] += 1; q[w][2] = l[:12]
    open(f'{L}scan-{label}.log', 'w').write(g[-400000:]); l = open(out).read().splitlines(); o = json.loads(l[-1]); o.update(system=kind, log=q, errors=[x[:200] for x in g.splitlines() if '[ERROR]' in x][:12], cma=(before, seen.pop('cma_low', None), cma()), **seen); open(out, 'w').write('\n'.join(l[:-1]+[json.dumps(o)])+'\n'); return ok, o
old, scan = ARGS[2], ARGS[3]; games = [('psp', ARGS[4]), ('ds', ARGS[5])]+[('port', x) for x in ARGS[6:7]]
try:
    for d in ('/storage/.config/system/configs', *{'/storage/roms/'+g.split('/')[0] for k, g in games if k == 'ds'}): c = L+'copy-'+os.path.basename(d); shutil.rmtree(c, ignore_errors=True); shutil.copytree(d, c); bind(c, d); base = len(mounts)
    for d in [x[:-3] for k, g in games if k == 'port' for x in [os.environ['PORT_FOLDER']+'.sh']]: c = L+'copy-port'; shutil.rmtree(c, ignore_errors=True); shutil.copytree(d, c); bind(c, d); base = len(mounts)
    for kind, game in games:
        _, a = run(kind+'-installed', old, kind, game); ok, b = run(kind+'-scan', scan, kind, game, times=10 if kind != 'port' else 1); assert ok, 'stopped'
        assert not any(y and not x for x, y in zip(a.get('plain', [0]*3), b['plain'])), 'a dark picture'
        run(kind+'-off', scan, kind, game, 'BIRD_KIOSK_TEST_SCANOUT=0')
    for i in range(10): ok, o = run(f'psp-exit{i}', scan, 'psp', games[0][1], full=False); assert ok, 'stopped'
finally: undo()
