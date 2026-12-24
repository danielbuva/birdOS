# On the unit, detached, under quiet.sh, with lab.sh on and shadow.sh on. argv: OUT GAMES ARM...   Many games, each with the installed and with the new emulator.
# GAMES: one SYSTEM/FILE a line (N64, DREAMCAST or PSP). Lines that OUT already has are left out, so a stopped check goes on where it was.
# ARM names a folder arms/ARM: `binds` holds "SYSTEM SOURCE TARGET" lines, laid over the program for one launch and taken off again. An empty file is the installed build, no file ends the run.
# One launch, seconds from the first sound: nothing pressed until 25 (openings and demos), START and A until 55, then A held with the stick forward until 85.
# Then it leaves the way a person does, starts again and must go on from its position. Below 60% speed at 25 s a run ends there.
# OUT gets: speed every 2 s and pictures a second (RetroArch, from run.so), dry = the sound card's own count, crash lines, the leave and the way back in.
# shots/GAME-ARM-SECOND: a quarter-size picture of the panel. For the PSP also shots/…-speed, the corner with PPSSPP's own speed (iShowStatusFlags = 6). manysum.py reads all of it.
import ctypes, fcntl, glob, gzip, json, mmap, os, re, signal, struct, subprocess as sp, sys, time
L = '/run/bird-lab/'; P = '/run/bird/'; REC = P+'content-session.pid'; ROMS = '/storage/roms/'; STATES = '/storage/bird-data/States/'; PSPS = ROMS+'savestates/'
out, games, arms = sys.argv[1], sys.argv[2], sys.argv[3:]; now = time.monotonic; held = {}; mounts = []; signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))
START, A, SELECT = 315, 304, 314; STICK = 1; SHOTS = 12, 24, 40, 54, 70, 84


def r(p, d=''):
    try: return open(p, errors='replace').read().strip()
    except OSError: return d


assert f' {STATES[:-1]} ' in ''.join(l for l in open('/proc/self/mountinfo') if 'bird-shadow' in l), 'the card is not covered'
pad = next(e for e in glob.glob('/sys/class/input/event*') if r(e+'/device/name') == 'H700 Gamepad')
fd = os.open('/dev/input/'+os.path.basename(pad), os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC); MINE = open(L+'mine.log', 'a', buffering=1)
axis = bytearray(24); fcntl.ioctl(fd, 0x80184540+STICK, axis); REST, LOW = struct.unpack('6i', axis)[:2]


def event(kind, code, value): os.write(fd, struct.pack('=qqHHi', 0, 0, kind, code, value)+struct.pack('=qqHHi', 0, 0, 0, 0, 0))
def key(c, v): MINE.write(f'{now():.4f} {c} {v}\n'); event(1, c, v); held.__setitem__(c, v)
def tap(c): key(c, 1); time.sleep(.1); key(c, 0)
def stick(on): event(3, STICK, LOW if on else REST); held['stick'] = on
def release(): [key(c, 0) for c, v in list(held.items()) if v and c != 'stick']; held.get('stick') and stick(False)


def gate():
    t = max(int(r(f'/sys/class/thermal/thermal_zone{i}/temp', '99999')) for i in range(4)); b = int(r('/sys/class/power_supply/battery/capacity', '0'))
    assert t < 85000 and 20 <= b <= 70, ('gate', t, b); return t


def wait(f, s, why):
    t = now()
    while not f(): assert now()-t < s, why; time.sleep(.01)
    return now()


busy = lambda: os.path.exists(REC) or glob.glob(P+'content-runner-*.state')
claims = lambda: glob.glob(P+'unsaved-*')+glob.glob(P+'done-*')+glob.glob(P+'saving-*')
sounds = lambda: 'RUNNING' in r('/proc/asound/card0/pcm0p/sub0/status')
positions = lambda rel: glob.glob(STATES+'*/'+glob.escape(rel)+'/*.state.auto*')
emulator = lambda: [p for p in glob.glob('/proc/[0-9]*') if r(p+'/comm') in ('retroarch', 'ppsspp', 'PPSSPPSDL')]


def panel():
    '''What the panel shows now, as (bytes, width, height, pitch). Read only.'''
    f = os.open('/dev/dri/card1', os.O_RDWR | os.O_CLOEXEC)
    try:
        try: fcntl.ioctl(f, 0x641f)
        except OSError: pass
        a = (ctypes.c_uint32*8)(); b = bytearray(64); struct.pack_into('4Q', b, 0, 0, ctypes.addressof(a), 0, 0); struct.pack_into('4I', b, 32, 0, 8, 0, 0); fcntl.ioctl(f, 0xc04064a0, b)
        c = bytearray(104); struct.pack_into('I', c, 12, a[0]); fcntl.ioctl(f, 0xc06864a1, c); fb, = struct.unpack_from('I', c, 16)
        if not fb: return None
        g = bytearray(104); struct.pack_into('I', g, 0, fb); fcntl.ioctl(f, 0xc06864ce, g); w, h = struct.unpack_from('II', g, 4); hd, pitch, off = (struct.unpack_from('I', g, o)[0] for o in (20, 36, 52))
        p = bytearray(12); struct.pack_into('IIi', p, 0, hd, 0x80000, -1); fcntl.ioctl(f, 0xc00c642d, p); d, = struct.unpack_from('i', p, 8)
        with mmap.mmap(d, os.lseek(d, 0, 2), mmap.MAP_SHARED, mmap.PROT_READ) as m: data = m[off:off+pitch*h]
        os.close(d); fcntl.ioctl(f, 0x40086409, struct.pack('II', hd, 0)); return data, w, h, pitch
    finally: os.close(f)


def corner(shot):   # the upper right corner, every pixel. Cut at once: 42 whole pictures would hold 58 MB
    if shot: d, w, h, p = shot; return b''.join(d[y*p+w*2:y*p+w*4] for y in range(48)), w//2, 48, (w-w//2)*4


def write(name, shot, whole=False):   # packed: /run has to hold some hundred of them
    if not shot: return
    d, w, h, p = shot
    if whole: rows = [d]
    else: rows = [b''.join(d[y*p+x:y*p+x+4] for x in range(0, w*4, 8)) for y in range(0, h, 2)]; w, h = w//2, h//2
    with gzip.open(L+'shots/'+name+'.gz', 'ab', 1) as f: f.write((json.dumps(dict(w=w, h=h))+'\n').encode()+b''.join(rows))


def launch(rel):
    t = now()
    for n, b in (('bird-launch-request', f'1\nx\nG\n{ROMS+rel}\n'), ('bird-launch-action', '10\n')): open(P+n+'.lab', 'w').write(b); os.rename(P+n+'.lab', P+n)
    e = r(P+'initramfs-launcher.pid')
    if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e), signal.SIGTERM)
    else: sp.run(['systemctl', '--no-block', 'restart', 'essway'], timeout=20)
    wait(lambda: re.search('^control_group=/', r(REC), re.M), 20, 'no session'); return round((wait(sounds, 60, 'no sound')-t)*1000)


def leave():
    key(SELECT, 1); time.sleep(.1); t = now(); key(START, 1); time.sleep(.1); release()
    wait(lambda: not os.path.exists(REC), 20, 'it did not leave'); return round((wait(lambda: any(r(p+'/comm') == 'bird-launcher' for p in glob.glob('/proc/[0-9]*')), 25, 'no menu')-t)*1000)


def clock():   # run.so's counters: samples, runs, pictures, repeats, rate at the start, rate now
    b = open(L+'clock', 'rb').read(48) if os.path.exists(L+'clock') else b''; return struct.unpack('6Q', b) if len(b) == 48 else None


def play(o, name, psp):
    t0 = now(); shots, corners, speed, i = [], [], [], 0; last = clock(); at = t0
    dry = sp.Popen([L+'dry-sound', '--presses', '0', '--settle', '0', '--listen', '80'], env=dict(os.environ, ANY='1', XDG_RUNTIME_DIR='/var/run/0-runtime-dir', PIPEWIRE_RUNTIME_DIR='/var/run/0-runtime-dir'), stdout=sp.PIPE, stderr=sp.STDOUT, text=True)
    try:
        for tick in range(1, 43):
            until = t0+tick*2
            while now() < until: time.sleep(.01)
            if not emulator(): o['crash'] = tick*2; break
            c = clock(); t = now()
            if c and last and c[4]: speed.append(round((c[0]-last[0])/c[4]/(t-at)*100, 1)); o['pictures'] = o.get('pictures', [])+[round((c[2]-last[2])/(t-at), 1)]
            last, at, s = c, t, tick*2
            if s in SHOTS: shots.append((s, panel()))
            if psp: corners.append(corner(panel()))
            if s == 24 and speed and sorted(speed)[len(speed)//2] < 60: o['stopped'] = 'below 60%'; break
            if 25 < s < 55: tap(START if i % 4 == 0 else A); i += 1
            if s == 56: stick(True)
            if s > 55: key(A, 0); time.sleep(.15); key(A, 1)
    finally: release()
    o['speed'] = speed
    if 'crash' in o or 'stopped' in o: dry.terminate()
    o['dry'] = dry.communicate(timeout=30)[0].strip()[-400:]; return shots, corners


def once(rel, arm):
    psp = rel.startswith('PSP/'); name = re.sub(r'\W+', '', os.path.basename(rel).rsplit('.', 1)[0])[:24]+'-'+arm; o = dict(game=rel, arm=arm, heat=gate()); assert not busy() and not claims() and not sounds(), 'something is open'
    for f in positions(rel)+(glob.glob(PSPS+'*') if psp else []): os.path.isfile(f) and os.unlink(f)
    mark = r('/proc/uptime').split()[0]; keep = [], []; shot = None
    try:
        for l in r(f'{L}arms/{arm}/binds').splitlines():
            s, a, b = l.split()
            if rel.startswith(s+'/'): sp.run(['mount', '--bind', a if a[0] == '/' else L+a, b], check=True); mounts.append(b)
        open(L+'mode', 'w').write('' if psp else 'run.so'); os.path.exists(L+'clock') and os.unlink(L+'clock')
        o['start'] = launch(rel); keep = play(o, name, psp)
        if 'crash' not in o:
            o['leave'] = leave(); wait(lambda: not busy() and not claims(), 60, 'the save stayed'); wait(lambda: not sounds(), 20, 'the sound stayed')
            if 'stopped' not in o:
                o['again'] = launch(rel); time.sleep(8); shot = panel(); o['alive'] = bool(emulator()); o['resumed'] = 'Resume applied' in r('/storage/bird-data/Bird/log/stock-root-content-latest.log') if not psp else None; o['leave2'] = leave()
    except Exception as x: o['error'] = repr(x)
    finally:
        release(); rec = r(REC)
        if rec: u, v = (re.search('^%s=(.*)' % k, rec, re.M)[1] for k in ('unit', 'invocation_id')); o['by force'] = True; sp.run(['bird-scope', 'stop', u, v], capture_output=True, timeout=30)
        wait(lambda: not busy() and not claims(), 60, 'the last game stayed'); wait(lambda: not sounds(), 20, 'the sound stayed'); time.sleep(1)
        while mounts: sp.run(['umount', mounts[-1]], check=True); mounts.pop()
        open(L+'mode', 'w').write('')
    o['kernel'] = [l[:200] for l in sp.run(['dmesg'], capture_output=True, text=True).stdout.splitlines() if re.match(r'\[ *([\d.]+)\]', l) and float(re.match(r'\[ *([\d.]+)\]', l)[1]) > float(mark) and re.search('segfault|unhandled|panfrost|gpu|oom|killed', l, re.I)][:6]
    for s, d in keep[0]: write(f'{name}-{s}', d)
    for d in keep[1]: write(f'{name}-speed', d, True)
    write(f'{name}-again', shot); print(json.dumps(o), file=open(out, 'a')); time.sleep(2)


os.makedirs(L+'shots', exist_ok=True); done = {(d['game'], d['arm']) for d in map(json.loads, open(out))} if os.path.exists(out) else set()
for n, rel in enumerate(x.strip() for x in open(games) if x.strip()):
    for arm in arms if n % 2 == 0 else arms[::-1]:
        if not os.path.exists(f'{L}arms/{arm}/binds'): sys.exit('nothing to lay over for '+arm)
        if os.path.exists(L+'stop'): sys.exit('stopped')
        if (rel, arm) not in done: once(rel, arm)
open(out+'.done', 'w').close()
