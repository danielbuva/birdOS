# On the unit. argv: GAME LABEL fix|power [seconds]   Records the speaker's monitor from before the launch until SECONDS after the first sound,
# to snd-LABEL.f32 (48 kHz stereo float), with the card's own counter for the first 20 s and for the rest. choppy-sum.py reads it on the host.
# With PAIRS=n and probe2.so also n times START in play and START in the pause, after the recorded minute, for press.py.
import glob, hashlib, json, os, subprocess as sp, sys, time
game, label, how = sys.argv[1:4]; T = int((sys.argv+['60'])[4]) if len(sys.argv) > 4 else 60; sys.path.insert(0, '/run/bird-lab'); N = int(os.environ.get('PAIRS', '0')); sys.argv = ['pace2.py', game, str(N or 1), 'f1416']
import pace2 as p
E = dict(os.environ, ANY='1', TICK='1', XDG_RUNTIME_DIR='/var/run/0-runtime-dir', PIPEWIRE_RUNTIME_DIR='/var/run/0-runtime-dir'); L = p.L
if how == 'power':
    for f in p.find(): os.unlink(f)
    p.STATES[:] = []
real = p.r
def r(f, d=''): return '' if f.endswith('pcm0p/sub0/status') and not sp.run(['pidof', 'retroarch'], capture_output=True).stdout else real(f, d)
p.r = r
ticks = []
def dry(n): d = sp.run([L+'dry-sound', '--presses', '0', '--settle', '0', '--listen', str(n)], env=E, capture_output=True, text=True, timeout=n+40); ticks.extend(x for x in d.stderr.splitlines() if x[:4] == 'tick'); t = [x for x in d.stdout.splitlines() if x[:1] == '{']; return json.loads(t[-1]) if t else (d.stdout+d.stderr)[-300:]
def body(out):
    out['body'] = time.monotonic(); out['presses'] = []; one = os.environ.get('ONE'); out['dry20'] = dry(1 if one else 20); out['dryrest'] = dry(T-(1 if one else 20)); pid = sp.run(['pidof', 'retroarch'], capture_output=True, text=True).stdout.split()[0]
    k = {l.split()[5] for l in real(f'/proc/{pid}/maps').splitlines() if len(l.split()) > 5 and ('_libretro.so' in l or '_dri.so' in l or 'libasound_module' in l or '/run/bird-lab' in l)}
    out['loaded'] = sorted(os.path.basename(q)[:24]+':'+hashlib.sha256(open(f'/proc/{pid}/root'+q, 'rb').read()).hexdigest()[:6] for q in k)+['ra:'+hashlib.sha256(open(f'/proc/{pid}/exe', 'rb').read()).hexdigest()[:6]]
    if os.path.exists(L+'grab.py'): sp.run([sys.executable, '-B', L+'grab.py', L+'snd-'+label+'.pic'], capture_output=True)
    out['speed'] = real(L+'speed.txt').splitlines()  # read now: a second retroarch starts these files again when the game is left
    if os.path.exists(L+'aud.txt'): os.rename(L+'aud.txt', L+f'snd-{label}.aud')
    if N: play(out)
play = p.body; p.prep = body; raw = open(L+f'snd-{label}.f32', 'wb')
for f in ('speed.txt', 'aud.txt'):
    if os.path.exists(L+f): os.unlink(L+f)
q = sp.Popen(['parec', '--raw', '-d', '@DEFAULT_MONITOR@', '--format=float32le', '--rate=48000', '--channels=2'], env=E, stdout=raw, stderr=sp.DEVNULL); t0 = time.monotonic(); time.sleep(1.5)
try: o = p.session('prep' if how == 'power' else 'f1416', body)
finally: q.terminate(); q.wait()
print(json.dumps(dict(game=game, label=label, how=how, pipewire=sp.run('pipewire --version | tail -n1', shell=True, capture_output=True, text=True).stdout.split()[-1], recorded_from=t0, body=o['body'], ticks=ticks, loaded=o['loaded'], dry20=o['dry20'], dryrest=o['dryrest'], resumed=o['resumed'], mC=o['mC'], gov=o['gov'], khz=o['khz'], speed=o['speed'], **({k: o[k] for k in ('presses', 'trace', 'watch', 'idle')} if N else {}))), flush=True)
sp.run(['gzip', '-1f', L+f'snd-{label}.f32'])
