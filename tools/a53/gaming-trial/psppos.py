# On the unit, detached, lab.sh on, shadow.sh on. argv: OUT LABEL BUILD|shipped ROM|- STEP...   One PSP game through the kiosk, driven by the clock, with saved positions (R2).
# ROM is put over WipeoutPulse.cso. STATE=FILE starts from that position. Steps: @S wait until second S after sound starts   +S wait S more   CODE press   dCODE uCODE hold, release
# s:NAME picture   c:S every S seconds a picture until the next @   save:NAME position to pos-NAME   b:N N looks at the panel in a row (alternating pictures)   p:N N presses for the time to the next picture   m:S measure S seconds (pictures from probe3.so, sound)
# x:NAME,S only the sound for S seconds   rt:P sound threads to real-time priority P (0: only list all)   prof:S what every thread runs, by the ms   t:S share of a core of each thread over S seconds
# w:N,CODE,CODE   N presses by turns in a scene that stands still: ms until the panel shows a changed picture
# pad: holds each button and moves each axis in turn and reads from the PSP's memory what the game got: buttons, stick X and Y (`o['pad']`). Best in a menu where nothing can go wrong; a still picture of the memory means the emulator's own menu opened
# A screen that shows two pictures by turns ends the run (flashing in the result). Not watched during and after m:
# Results: psppos.jsonl, q-LABEL-NAME.gz, pos-NAME, snd-LABEL.f32.gz
import collections, ctypes, fcntl, glob, gzip, hashlib, json, mmap, os, re, shutil, signal, struct, subprocess as sp, sys, threading, time, zlib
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
class Look:   # what the panel scans out: buffer and share of light pixels, from every 20th row
    def __init__(self):
        self.fd = os.open('/dev/dri/card1', os.O_RDWR | os.O_CLOEXEC); self.maps = {}; self.a = a = (ctypes.c_uint32*8)(); b = bytearray(64); struct.pack_into('4Q', b, 0, 0, ctypes.addressof(a), 0, 0); struct.pack_into('4I', b, 32, 0, 8, 0, 0)
        try: fcntl.ioctl(self.fd, 0x641f)
        except OSError: pass
        fcntl.ioctl(self.fd, 0xc04064a0, b)
    def __call__(self):
        fd = self.fd; c = bytearray(104); struct.pack_into('I', c, 12, self.a[0]); fcntl.ioctl(fd, 0xc06864a1, c); fb = struct.unpack_from('I', c, 16)[0]
        if not fb: return 0, 0
        if fb not in self.maps:
            g = bytearray(104); struct.pack_into('I', g, 0, fb); fcntl.ioctl(fd, 0xc06864ce, g); h, = struct.unpack_from('I', g, 8); hd, pitch, off = (struct.unpack_from('I', g, x)[0] for x in (20, 36, 52)); q = bytearray(12); struct.pack_into('IIi', q, 0, hd, 0x80000, -1); fcntl.ioctl(fd, 0xc00c642d, q); d = struct.unpack_from('i', q, 8)[0]
            self.maps[fb] = (mmap.mmap(d, os.lseek(d, 0, 2), mmap.MAP_SHARED, mmap.PROT_READ), pitch, off, h); os.close(d); fcntl.ioctl(fd, 0x40086409, struct.pack('II', hd, 0))
        m, pitch, off, h = self.maps[fb]; z = b''.join(m[off+y*pitch:off+y*pitch+pitch] for y in range(10, h, 20))[1::4]; return fb, round(100*sum(x > 200 for x in z)/len(z))
    def close(self): [m[0].close() for m in self.maps.values()]; os.close(self.fd)
def burst(n):
    look = Look(); L0 = []
    for i in range(n): t = now(); L0.append((round((t-t0)*1000),)+look()); time.sleep(max(0, .017-(now()-t)))
    look.close(); o.setdefault('bursts', []).append(L0)
quiet = [False]
def sound(v):   # NAME,S[,watch][,shots]: only the sound for S seconds, with this script's own looks at the screen off, or on to see what they cost
    n, t, *on = v.split(','); quiet[0] = 'watch' not in on; q = sp.Popen(['parec', '--raw', '-d', '@DEFAULT_MONITOR@', '--format=s16le', '--rate=48000', '--channels=2'], env=E, stdout=open(L+f'snd16-{label}-{n}', 'wb'), stderr=sp.DEVNULL); u = now()+float(t); i = 0
    while now() < u:
        if 'shots' in on: shot(f'{n}{i}'); i += 1
        time.sleep(max(0, min(3.5, u-now())))
    q.terminate(); q.wait(); quiet[0] = True; sp.run(['gzip', '-1f', L+f'snd16-{label}-{n}'])
def flashing(v):   # two pictures by turns: in 2.5 s at least 8 jumps of 20 points, back and forth between the same two values
    j = [(a, b) for a, b in zip(v, v[1:]) if abs(a-b) >= 20]; return len(j) >= 8 and max(max(x) for x in j)-min(max(x) for x in j) < 6 and max(min(x) for x in j)-min(min(x) for x in j) < 6
def watch():   # someone may be sitting beside the unit: a flashing screen ends the run
    look = Look(); v = []
    while True:
        time.sleep(.045)
        if quiet[0]: v = []; continue
        v = (v+[look()[1]])[-55:]
        if flashing(v): o['flashing'] = round(now()-t0, 1); os.kill(os.getpid(), signal.SIGTERM); return
def dump():
    for f in glob.glob(L+'trace3-*'): os.unlink(f)
    open(L+'dump3', 'w').close(); q = now()
    while not glob.glob(L+'trace3-*') and now()-q < 20: time.sleep(.1)
    time.sleep(1); T = [r(f) for f in glob.glob(L+'trace3-*')]; os.path.exists(L+'dump3') and os.unlink(L+'dump3'); return max(T, key=len).splitlines() if T else []
def threads(s):   # for every thread of the emulator: share of one core over s seconds, times a second it went to sleep and was pushed off
    def c(): return {x: (y[y.index('(')+1:y.rindex(')')], sum(map(int, y[y.rindex(')')+2:].split()[11:13])), *(int(z) for z in re.findall(r'(?m)^(?:non)?voluntary_ctxt_switches:\s+(\d+)', r(x+'/status')))) for x in glob.glob(pid+'/task/*') for y in [r(x+'/stat')] if y}
    a, t = c(), now(); time.sleep(s); b, u = c(), now(); o['threads'] = sorted(((n, os.path.basename(x), round((y[1]-a.get(x, (0, 0))[1])/os.sysconf('SC_CLK_TCK')/(u-t)*100, 1), *(round((c1-c0)/(u-t)) for c0, c1 in zip(a.get(x, (0,)*4)[2:], y[2:]))) for x, y in b.items() for n in y[:1]), key=lambda x: -x[2])
def realtime(p):   # the emulator's sound threads to SCHED_FIFO p (0: only list): name, policy, priority, nice before and after
    def c(): return {t: (r(f'{pid}/task/{t}/comm'), os.sched_getscheduler(int(t)), os.sched_getparam(int(t)).sched_priority, os.getpriority(os.PRIO_PROCESS, int(t))) for t in os.listdir(pid+'/task')}
    a = c(); bad = []
    for t, x in a.items():
        if p and re.search('SDLAudio|pulse|threaded-ml', x[0], re.I):
            try: os.sched_setscheduler(int(t), os.SCHED_FIFO, os.sched_param(p))
            except OSError as e: bad.append((x[0], str(e)))
    b = c(); o['policy'] = [(t, *a.get(t, ()), *b.get(t, ())[1:]) for t in sorted(b, key=int)]; o['refused'] = bad
def presses(n):   # n of them on PRESS (R by default), for press.py's kind of reading in pspsum4.py; before m:, which takes the trace
    c = int(os.environ.get('PRESS', '311')); o['presses2'] = []
    for i in range(n): o['presses2'].append(boot()); key(c, 1); time.sleep(.08); key(c, 0); time.sleep(.45+(i*7 % 5)*.01)
def answers(v):   # N,CODE,CODE   N presses by turns where the picture stands still: ms until the panel scans out a changed one (every 24th row). None: nothing changed; 'moves': it never stood still
    n, *c = map(int, v.split(',')); look = Look(); L1 = o.setdefault('answers', []); quiet[0] = True
    def pic(): fb = look()[0]; m, pitch, off, h = look.maps[fb]; return zlib.crc32(b''.join(m[off+y*pitch:off+y*pitch+pitch] for y in range(12, h, 24)))
    for i in range(n):
        a, k, q = pic(), 0, now()
        while k < 12 and now()-q < 4: time.sleep(.017); b = pic(); k = k+1 if a == b else 0; a = b
        if k < 12: L1.append('moves'); continue
        time.sleep((i*7 % 20)/20*.05); t = now(); key(c[i % len(c)], 1); x = None
        while now()-t < 1:
            if pic() != a: x = round((now()-t)*1000, 1); break
            time.sleep(.001)
        time.sleep(max(0, .08-now()+t)); key(c[i % len(c)], 0); L1.append(x); time.sleep(.5)
    look.close()
def measure(s):
    quiet[0] = True
    raw = open(L+f'snd-{label}.f32', 'wb'); q = sp.Popen(['parec', '--raw', '-d', '@DEFAULT_MONITOR@', '--format=float32le', '--rate=48000', '--channels=2'], env=E, stdout=raw, stderr=sp.DEVNULL); c = lambda: [int(x) for x in r('/proc/stat').splitlines()[0].split()[1:9]]
    shot('m0'); a, t = c(), boot(); time.sleep(s); b, u = c(), boot(); mem = {k: int(v)//1024 for k, v in re.findall(r'(?m)^(Rss|Pss):\s+(\d+)', r(pid+'/smaps_rollup'))}; shot('m1'); q.terminate(); q.wait(); raw.close(); sp.run(['gzip', '-1f', raw.name]); T = dump(); v = [x.split() for x in T]; o['trace'] = T if 'presses2' in o else []
    shown = sorted({int(x[2]): (int(x[1]), int(x[3])) for x in v if x[0] == 'V' and x[1] != '0' and t < int(x[1]) < u}.values()); stay = {}
    for x, y in zip(shown, shown[1:]): stay[y[1]-x[1]] = stay.get(y[1]-x[1], 0)+1
    o['m'].append(dict(seconds=round((u-t)/1e9, 2), pictures=round(len(shown)/(u-t)*1e9, 1), stay=dict(sorted(stay.items())), mem=mem, idle=round((b[3]+b[4]-a[3]-a[4])/(sum(b)-sum(a))*100)))
BITS = {1: 'SELECT', 8: 'START', 0x10: 'UP', 0x20: 'RIGHT', 0x40: 'DOWN', 0x80: 'LEFT', 0x100: 'L', 0x200: 'R', 0x1000: 'TRIANGLE', 0x2000: 'CIRCLE', 0x4000: 'CROSS', 0x8000: 'SQUARE'}
def sticks(mem, axes):   # the emulator's own record of the pad: no buttons, left X Y, right X Y. A game that ignores the stick still leaves it there
    big = [tuple(int(x, 16) for x in l.split()[0].split('-')) for l in r(pid+'/maps').splitlines() if l.split()[1][:2] == 'rw']; big = [(a, b-a) for a, b in big if 0x1000 <= b-a < 0x2000000 or b-a > 0x2000000 and b-a < 0x3000000]
    import axis
    def lay(c, t): axis.hold(fd, c, t); time.sleep(.3)
    c = axes[0]; i = bytearray(24); fcntl.ioctl(fd, 0x80184540+c, i); v, lo, hi, *_ = struct.unpack('6i', i); v = 0; lay(c, hi); C = set()
    for a, n in big:   # one search with the stick all the way over, then only those places again
        try: d = os.pread(mem, n, a)
        except OSError: continue
        C |= {a+m.start()-4 for m in re.finditer(b'[\xe0-\xff][\x7e-\x81]{3}\x00{4}', d) if (a+m.start()) % 4 == 0 and d[m.start()-4:m.start()] == bytes(4)}
    def still(l, h): return {x for x in C if l <= os.pread(mem, 1, x+4)[0] <= h}
    lay(c, lo); C = still(0, 0x20); lay(c, v); C = still(0x7e, 0x81); o['pad']['stick places'] = len(C); T = o['pad']['sticks'] = []; C = sorted(C)[:12]
    def now4(): return collections.Counter(os.pread(mem, 4, x+4) for x in C).most_common(1)[0][0]
    for c in axes if C else ():
        fcntl.ioctl(fd, 0x80184540+c, i); v, lo, hi, *_ = struct.unpack('6i', i); v = 0
        for t in (lo, lo+(v-lo)//2, hi, v): lay(c, t); T.append((c, t, *now4()))
        axis.free(fd, c)
def pads():
    mem = os.open(pid+'/mem', os.O_RDONLY); maps = []   # the console's 32 MB (or 64) of main memory; the same pages can be mapped at several places
    for l in r(pid+'/maps').splitlines():
        a, b = (int(x, 16) for x in l.split()[0].split('-')); 0x2000000 <= b-a <= 0x4000000 and l.split()[1][:2] == 'rw' and maps.append((a, b-a, l.split()[-1]))
    ram = [m for m in maps if m[1] == 0x2000000]; maps = ram[:1] or maps   # the first of its four mirrors
    def hunt(bit): return {(a, m.start()) for a, n, _ in maps for m in re.finditer(re.escape(struct.pack('<I', bit))+b'[\x60-\xa0]{2}(?:\x00{6}|[\x60-\xa0]{2}\x00{4})', os.pread(mem, n, a), re.S) if m.start() % 4 == 0}
    def hold(c, f): key(c, 1); time.sleep(.35); x = f(); key(c, 0); time.sleep(.35); return x
    C = hold(304, lambda: hunt(0x4000)); C &= hold(305, lambda: hunt(0x2000)); C &= hunt(0); C = sorted(C)[:12]; o['pad'] = dict(maps=[(hex(a), n) for a, n, _ in maps], places=len(C))   # south and east are cross and circle, in both versions
    if not C: return
    def got():
        q = collections.Counter(struct.unpack('<IBB', os.pread(mem, 6, a+x)) for a, x in C).most_common(1)[0][0]; return ['+'.join(BITS.get(1 << i, hex(1 << i)) for i in range(32) if q[0] >> i & 1), q[1], q[2]]
    bits = int(''.join(x.rjust(16, '0') for x in r(pad+'/device/capabilities/key').split()), 16); axes = int(r(pad+'/device/capabilities/abs').split()[-1], 16); o['pad']['rest'] = got(); T = o['pad']['read'] = []
    def alive(): return hold(304, got)[0] == 'CROSS'
    for c in [x for x in range(304, 319) if bits >> x & 1 and x not in (316, 317)]+[x for x in range(544, 548) if bits >> x & 1]:
        x = hold(c, got); ok = alive(); T.append((c, *x, ok))
        if not ok: shot(f'pad{c}'); hold(c, got); T.append((c, 'pressed again', 0, 0, alive()))
        if not T[-1][-1]: return
    sticks(mem, [x for x in range(0, 8) if axes >> x & 1])
    if bits >> 317 & 1: x = hold(317, got); shot('pad317'); T.append((317, *x, alive()))   # last: it opens the emulator's own menu
    os.close(mem)
try:
    exe = '/usr/bin/ppsspp' if build == 'shipped' else build
    if os.environ.get('ASSETS') and build != 'shipped': bind(os.environ['ASSETS'], '/storage/.config/ppsspp/assets')
    if build == 'shipped': open(L+'psp-orig', 'a').close(); bind(exe, L+'psp-orig'); exe = L+'psp-orig'
    open(L+'pos-wrap', 'w').write(f'#!/bin/sh\nexport LD_PRELOAD={L}probe3.so\nexec {exe} "$@"'+(f' --state={o["state"]}' if o['state'] else '')+'\n'); os.chmod(L+'pos-wrap', 0o755); bind(L+'pos-wrap', '/usr/bin/ppsspp')
    if rom != '-': bind(rom, GAME)
    if os.environ.get('SKIP'):   # another FrameSkip (auto = 1 with AutoFrameSkip), and SET=[SECTION/]KEY=VALUE,..., on a copy of the SYSTEM folder
        S = '/storage/.config/ppsspp/PSP/SYSTEM'; sp.run(f'rm -rf {L}sys; cp -a {S} {L}sys', shell=True, check=True); f = L+'sys/ppsspp.ini'; q = open(f, encoding='utf-8-sig').read(); k = os.environ['SKIP']
        for a, b in [('FrameSkip', '1' if k == 'auto' else k), ('AutoFrameSkip', str(k == 'auto'))]+[x.split('=') for x in os.environ.get('SET', '').split(',') if x]:
            z, _, a = a.rpartition('/'); q, n = re.subn(rf'(?m)^{a} = .*$', f'{a} = {b}', q)   # SECTION/KEY adds a line the file doesn't have
            if z and not n: q, n = re.subn(rf'(?m)^\[{z}\]$', f'[{z}]\n{a} = {b}', q)
            assert n == 1, (a, n)
        open(f, 'w').write(q)
        for g in os.environ.get('IDS', '').split(): open(L+f'sys/{g}_ppsspp.ini', 'w').write(q+'\n'+open(L+'sys/controls.ini', encoding='utf-8-sig').read())   # the start script rewrites AutoFrameSkip in the main file
        bind(L+'sys', S); o['skip'] = os.environ['SKIP']
    assert not os.path.exists(REC), 'a game is open'; t0 = now(); o['mono'] = [t0]
    for n, b in (('bird-launch-request', f'1\nx\nG\n{GAME}\n'), ('bird-launch-action', '10\n')): open(P+n+'.lab', 'w').write(b); os.rename(P+n+'.lab', P+n)
    e = r(P+'initramfs-launcher.pid')   # only the first start after a boot has one
    if e: os.kill(int(e), signal.SIGTERM)
    else: sp.run(['systemctl', 'restart', 'essway'], timeout=20)
    wait(lambda: re.search('^control_group=/', r(REC), re.M), 20, 'no session'); t0 = wait(lambda: 'RUNNING' in r('/proc/asound/card0/pcm0p/sub0/status'), 40, 'no sound'); every = 0.
    pid = wait(lambda: [p for p in glob.glob('/proc/[0-9]*') if r(p+'/comm') == os.path.basename(exe)[:15]], 5, 'no emulator') and [p for p in glob.glob('/proc/[0-9]*') if r(p+'/comm') == os.path.basename(exe)[:15]][0]; o['loaded'] = hashlib.sha256(open(pid+'/exe', 'rb').read()).hexdigest()[:12]
    threading.Thread(target=watch, daemon=True).start()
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
        elif k == 'x': sound(v)
        elif k == 'prof': quiet[0] = True; sp.run(f'{L}sched {pid[6:]} {int(v)} | gzip -1 > {L}q-sched.gz', shell=True)   # for pspprof.py
        elif k == 'rt': realtime(int(v))
        elif k == 't': quiet[0] = True; threads(float(v))
        elif k == 'b': burst(int(v))
        elif k == 'pad': pads()
        elif k == 'm': measure(float(v))
        elif k == 'p': presses(int(v))
        elif k == 'w': answers(v)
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
    if any(s == 'pad' for s in steps): import axis; [axis.free(fd, c) for c in (0, 1, 3, 4)]
    rec = r(REC)
    if rec: u, v = (re.search('^%s=(.*)' % k, rec, re.M)[1] for k in ('unit', 'invocation_id')); sp.run(['bird-scope', 'stop', u, v], capture_output=True, timeout=30)
    q = now()
    while (os.path.exists(REC) or glob.glob(P+'content-runner-*.state')) and now()-q < 25: time.sleep(.03)
    time.sleep(1)
    for m in mounts[::-1]: sp.run(['umount', m])
    o['mono'] = o.get('mono', [now()])+[now()]; open(out, 'a').write(json.dumps(o)+'\n')
