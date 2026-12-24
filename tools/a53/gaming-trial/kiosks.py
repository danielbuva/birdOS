# On the unit, under quiet.sh, shadow.sh on. argv: OUT N OLD NEW KEYMAP_PY PSP_GAME [DS_GAME]   Two bird-kiosk programs by turns, laid over /flash/bird/bird-kiosk (OLD - = the installed one); nothing is written to the card.
# Each arm twice uncounted, then N warm starts, each round in the other order: ms from the request as in starts.py and pspmarks.py, window = the first buffer after the kiosk's own. ran = whether the kiosk that ran was the arm's.
# At the end one start an arm with the kiosk's own debug log and one with `steps` on it (kiosk-log-*, kiosk-steps-*), from fix/kiosk-old and fix/kiosk-new. Then once an arm, the PSP game open: tools/a53/kiosk-keymap.py, and volume up and down with a picture before and after each (vol-ARM-0..2, grab.py). birdOS's settings and the DS folder are memory copies meanwhile.
import sys; A = sys.argv; sys.argv = [A[0], A[1], '0']; H = A[0].rsplit('/', 1)[0]+'/' if '/' in A[0] else ''; s = open(H+'starts.py').read().split('KINDS =')[0]; q = 'time.sleep(3); w.go = False'; assert s.count(q) == 1; exec(s.replace(q, 'hook(); w.go = False'))
EXE = '/usr/bin/ppsspp'; K = '/flash/bird/bird-kiosk'; mounts = []; t = open(H+'pspmarks.py').read(); exec(t[t.index('def bind('):t.index('def start(')]); sys.path.insert(0, L); import grab
N = int(A[2]); PROG = {'old': A[3], 'new': A[4]}; seen = {}; extra = None; assert not sp.run(['grep', '-q', ' '+K+' ', '/proc/self/mountinfo']).returncode == 0, 'a kiosk is laid over already'
def hook():
    want = os.stat(K); seen['ran'] = any((x.st_ino, x.st_size) == (want.st_ino, want.st_size) for p in glob.glob('/proc/[0-9]*') if r(p+'/comm') == 'bird-kiosk' for x in [os.stat(p+'/exe')]); seen['env'] = {r(p+'/comm'): sorted(x for x in r(p+'/environ').split('\0') if x.startswith(('BIRD_SAVE', 'SDL_'))) for p in glob.glob('/proc/[0-9]*') if r(p+'/comm') in ('ppsspp', 'drastic')}; time.sleep(3)
    if extra: extra()
vol = lambda: re.findall(r'(\d+)%', sp.check_output(['pactl', 'get-sink-volume', '@DEFAULT_SINK@'], text=True))[:1]
def live(arm):
    seen['keymap'] = (lambda p: (p.stdout+p.stderr).strip().splitlines())(sp.run(['python3', '-B', A[5], '/run/0-runtime-dir/wayland-1'], capture_output=True, text=True, timeout=30))
    e = next(e for e in glob.glob('/sys/class/input/event*') if r(e+'/device/name') == 'gpio-keys-volume'); f = os.open('/dev/input/'+os.path.basename(e), os.O_RDWR); seen['volume'] = vol(); grab.grab(f'{L}vol-{arm}-0')
    for i, c in enumerate((115, 114)):
        for v in (1, 0): MINE.write(f'{now():.4f} {c} {v}\n'); os.write(f, struct.pack('=qqHHi', 0, 0, 1, c, v)+struct.pack('=qqHHi', 0, 0, 0, 0, 0)); time.sleep(.08)
        time.sleep(.5); grab.grab(f'{L}vol-{arm}-{i+1}'); seen['volume'] += vol(); time.sleep(3)
    os.close(f)
def start(kind, game, arm, way):
    seen.clear(); wait(lambda: not busy() and not claims() and not sounds(), 60, 'something is open'); [os.unlink(f) for f in glob.glob('/storage/roms/savestates/**/*.ppst', recursive=True)]
    PROG[arm] == '-' or bind(PROG[arm], K); cache(K, True); m = Marks() if kind == 'psp' else None; ok = once(arm, game, EXE if kind == 'psp' else '/usr/bin/drastic' if os.path.isfile('/usr/bin/drastic') else '', way); undo(base); l = open(out).read().splitlines(); o = json.loads(l[-1])
    if m: m.go = False; m.join(2); o.update({k: round(v*1000-o['mono']) for k, v in m.at.items()})
    f = o.get('first') or []; o['window'] = next((x[0] for x in f if x[1] != f[0][1]), None); o.update(system=kind, way=way, **seen); open(out, 'w').write('\n'.join(l[:-1]+[json.dumps(o)])+'\n'); assert ok, 'stopped'
base = 0
try:
    for d in ('/storage/.config/system/configs',)+(('/storage/roms/'+A[7].split('/')[0],) if len(A) > 7 else ()):
        c = L+'copy-'+os.path.basename(d); shutil.rmtree(c, ignore_errors=True); shutil.copytree(d, c); bind(c, d); base = len(mounts)
    for kind, game in (('psp', A[6]), *((('ds', A[7]),) if len(A) > 7 else ())):
        for i in range(-2, N):
            for a in ('old', 'new') if i % 2 == 0 else ('new', 'old'): start(kind, game, a, 'make' if i < 0 else 'again')
    for a in ('new', 'old'): extra = lambda: live(a); start('psp', A[6], a, 'live')
    extra = None; os.makedirs(L+'dbg', exist_ok=True)
    for a in ('old', 'new'):
        for way, line in (('debug', 'export BIRD_KIOSK_DEBUG=1'), ('steps', f'{L}steps $$ 6 > {L}kiosk-steps-{a}.txt 2> {L}kiosk-steps-{a}.zero & sleep .3')):
            open(L+'dbg/k', 'w').write(f'#!/bin/sh\n{line}\nexec {L}fix/kiosk-{a}/bird-kiosk\n'); os.chmod(L+'dbg/k', 0o755); PROG['x'] = L+'dbg/k'; start('psp', A[6], 'x', a+'-'+way); time.sleep(1.5); open(f'{L}kiosk-log-{a}-{way}', 'w').write(r('/storage/bird-data/Bird/log/stock-root-content-latest.log')[-600000:])
finally: undo()
