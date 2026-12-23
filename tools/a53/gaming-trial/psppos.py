# On the unit, detached, lab.sh on, shadow.sh on. argv: OUT LABEL BUILD|shipped ROM|- STEP...   One PSP game through the kiosk, driven by the clock, with saved positions (R2).
# ROM is put over WipeoutPulse.cso. STATE=FILE starts from that position. Steps: @S wait until second S after sound starts   +S wait S more   CODE press   dCODE uCODE hold, release
# s:NAME picture   c:S every S seconds a picture until the next @   save:NAME position to pos-NAME   m:S measure S seconds (pictures from probe3.so, sound)
# Results: psppos.jsonl, q-LABEL-NAME.gz, pos-NAME, snd-LABEL.f32.gz
import glob, gzip, hashlib, json, os, re, shutil, signal, struct, subprocess as sp, sys, time
L = '/run/bird-lab/'; P = '/run/bird/'; REC = P+'content-session.pid'; GAME = '/storage/roms/PSP/WipeoutPulse.cso'; SAVED = '/storage/roms/savestates'
out, label, build, rom = sys.argv[1:5]; steps = sys.argv[5:]; mounts = []; signal.signal(signal.SIGTERM, lambda *a: sys.exit(1)); sys.path.insert(0, L); import grab
def r(p, d=''):
    try: return open(p, errors='replace').read().strip()
    except OSError: return d
def bind(a, b): sp.run(['mount', '--bind', a, b], check=True); mounts.append(b)
assert 'bird-shadow' in ''.join(l for l in open('/proc/self/mountinfo') if f' {SAVED} ' in l), 'the card is not covered'
pad = next(e for e in glob.glob('/sys/class/input/event*') if r(e+'/device/name') == 'H700 Gamepad'); fd = os.open('/dev/input/'+os.path.basename(pad), os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC); MINE = open(L+'mine.log', 'a', buffering=1); held = set()
def key(c, v): MINE.write(f'{time.monotonic():.4f} {c} {v}\n'); os.write(fd, struct.pack('=qqHHi', 0, 0, 1, c, v)+struct.pack('=qqHHi', 0, 0, 0, 0, 0)); held.add(c) if v else held.discard(c)
now = time.monotonic; boot = lambda: time.clock_gettime_ns(time.CLOCK_BOOTTIME)
def gate(): t = max(int(r(f'/sys/class/thermal/thermal_zone{i}/temp', '99999')) for i in range(4)); assert t < 85000 and int(r('/sys/class/power_supply/battery/capacity', '0')) >= 20, 'gate'; return t
def wait(f, s, why):
    t = now()
    while not f(): assert now()-t < s, why; time.sleep(.01)
    return now()
states = lambda: {f: os.stat(f).st_mtime_ns for d in (SAVED, '/storage/.config/ppsspp', '/storage/roms/PSP') for f in glob.glob(d+'/**/*.ppst', recursive=True)}
E = dict(os.environ, XDG_RUNTIME_DIR='/var/run/0-runtime-dir', PIPEWIRE_RUNTIME_DIR='/var/run/0-runtime-dir'); o = dict(label=label, build=build, rom=rom, state=os.environ.get('STATE', ''), heat=gate(), shots=[], saves=[], m=[])
def shot(n):
    f = L+f'q-{label}-{n}'; t = now()-t0; e = grab.grab(f)
    if os.path.exists(f): open(f+'.gz', 'wb').write(gzip.compress(open(f, 'rb').read(), 1)); os.unlink(f); o['shots'].append((n, round(t, 2)))
    else: o['shots'].append((n, str(e)))
def dump():
    for f in glob.glob(L+'trace3-*'): os.unlink(f)
    open(L+'dump3', 'w').close(); q = now()
    while not glob.glob(L+'trace3-*') and now()-q < 20: time.sleep(.1)
    time.sleep(1); T = [r(f) for f in glob.glob(L+'trace3-*')]; os.path.exists(L+'dump3') and os.unlink(L+'dump3'); return max(T, key=len).splitlines() if T else []
def measure(s):
    raw = open(L+f'snd-{label}.f32', 'wb'); q = sp.Popen(['parec', '--raw', '-d', '@DEFAULT_MONITOR@', '--format=float32le', '--rate=48000', '--channels=2'], env=E, stdout=raw, stderr=sp.DEVNULL); c = lambda: [int(x) for x in r('/proc/stat').splitlines()[0].split()[1:9]]
    shot('m0'); a, t = c(), boot(); time.sleep(s); b, u = c(), boot(); shot('m1'); q.terminate(); q.wait(); raw.close(); sp.run(['gzip', '-1f', raw.name]); v = [x.split() for x in dump()]
    shown = sorted({int(x[2]): (int(x[1]), int(x[3])) for x in v if x[0] == 'V' and x[1] != '0' and t < int(x[1]) < u}.values()); stay = {}
    for x, y in zip(shown, shown[1:]): stay[y[1]-x[1]] = stay.get(y[1]-x[1], 0)+1
    o['m'].append(dict(seconds=round((u-t)/1e9, 2), pictures=round(len(shown)/(u-t)*1e9, 1), stay=dict(sorted(stay.items())), idle=round((b[3]+b[4]-a[3]-a[4])/(sum(b)-sum(a))*100)))
try:
    exe = '/usr/bin/ppsspp' if build == 'shipped' else build
    if build == 'shipped': open(L+'psp-orig', 'a').close(); bind(exe, L+'psp-orig'); exe = L+'psp-orig'
    open(L+'pos-wrap', 'w').write(f'#!/bin/sh\nexport LD_PRELOAD={L}probe3.so\nexec {exe} "$@"'+(f' --state={o["state"]}' if o['state'] else '')+'\n'); os.chmod(L+'pos-wrap', 0o755); bind(L+'pos-wrap', '/usr/bin/ppsspp')
    if rom != '-': bind(rom, GAME)
    assert not os.path.exists(REC), 'a game is open'; t0 = now(); o['mono'] = [t0]
    for n, b in (('bird-launch-request', f'1\nx\nG\n{GAME}\n'), ('bird-launch-action', '10\n')): open(P+n+'.lab', 'w').write(b); os.rename(P+n+'.lab', P+n)
    e = r(P+'initramfs-launcher.pid')   # only the first start after a boot has one
    if e: os.kill(int(e), signal.SIGTERM)
    else: sp.run(['systemctl', 'restart', 'essway'], timeout=20)
    wait(lambda: re.search('^control_group=/', r(REC), re.M), 20, 'no session'); t0 = wait(lambda: 'RUNNING' in r('/proc/asound/card0/pcm0p/sub0/status'), 40, 'no sound'); every = 0.
    pid = wait(lambda: [p for p in glob.glob('/proc/[0-9]*') if r(p+'/comm') == os.path.basename(exe)[:15]], 5, 'no emulator') and [p for p in glob.glob('/proc/[0-9]*') if r(p+'/comm') == os.path.basename(exe)[:15]][0]; o['loaded'] = hashlib.sha256(open(pid+'/exe', 'rb').read()).hexdigest()[:12]
    for s in steps:
        k, _, v = s.partition(':')
        if k[0] == '+': time.sleep(float(k[1:]))
        elif k[0] == '@':
            while now()-t0 < float(k[1:]):
                if every: shot('%05.1f' % (now()-t0)); time.sleep(max(0, min(every, float(k[1:])-now()+t0)))
                else: time.sleep(max(0, float(k[1:])-now()+t0))
                assert os.path.exists(REC), 'the game closed'
            every = 0.
        elif k == 'c': every = float(v)
        elif k == 's': shot(v)
        elif k == 'm': measure(float(v))
        elif k == 'save':
            a = states()
            for tries in range(3):   # the first press in a scene is lost now and then
                key(313, 1); time.sleep(.3); key(313, 0); q = now()
                while now()-q < 6 and states() == a: time.sleep(.05)
                if states() != a: break
            o['presses'] = o.get('presses', [])+[tries+1]
            time.sleep(1.5); f = [x for x, y in states().items() if a.get(x) != y]; f.sort(key=lambda x: ('undo' in x, -states()[x])); o['saves'].append((v, f)); f and shutil.copyfile(f[0], L+'pos-'+v)   # the one before goes to an undo file
        elif k[0] == 'd': key(int(k[1:]), 1)
        elif k[0] == 'u': key(int(k[1:]), 0)
        else: key(int(k), 1); time.sleep(.1); key(int(k), 0)
    o['heat1'] = gate()
except BaseException as x: o['error'] = repr(x)
finally:
    for c in list(held): key(c, 0)
    rec = r(REC)
    if rec: u, v = (re.search('^%s=(.*)' % k, rec, re.M)[1] for k in ('unit', 'invocation_id')); sp.run(['bird-scope', 'stop', u, v], capture_output=True, timeout=30)
    q = now()
    while (os.path.exists(REC) or glob.glob(P+'content-runner-*.state')) and now()-q < 25: time.sleep(.03)
    time.sleep(1)
    for m in mounts[::-1]: sp.run(['umount', m])
    o['mono'] = o.get('mono', [now()])+[now()]; open(out, 'a').write(json.dumps(o)+'\n')
