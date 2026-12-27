# On the unit, detached, under quiet.sh, with lab.sh on and shadow.sh on. argv: OUT GAMES ARM...   Many games, each with the installed and with the new emulator.
# After the arms, a game starts once more with `new` from what `old` saved (new-cross): the position and the battery save. For the N64 only the battery save, since its cores can't read each other's positions, and also `old` from what `new` saved (old-cross).
# GAMES: one SYSTEM/FILE a line (N64, DREAMCAST or PSP). Lines that OUT already has are left out, so a stopped check goes on where it was.
# ARM names a folder arms/ARM: `binds`, or `binds@GAME` for one game, holds "SYSTEM SOURCE TARGET" lines, laid over the program for one launch and taken off again. An empty file is the installed build, no file ends the run.
# One launch, seconds from the first sound: nothing pressed until 25 (openings and demos), START and A until 55, then A held with the stick forward until 85.
# The PSP gets a press a second until 75 with B among them, for the "no data" windows only B closes, and plays until 105.
# Then it leaves the way a person does, starts again and must go on from its position. Below 60% speed at 25 s a run ends there.
# SCENES=FOLDER (PSP): only games with FOLDER/NAME.ppst, NAME as in shots/. Every arm starts from that same position, saved by the installed version, and plays 60 s, A held and the stick forward from second 4; no way back in. A game without one is named and left out.
# OUT gets: speed every 2 s and pictures a second (RetroArch, from run.so), breaks = holes in the recorded sound with the second and ms, dry = the sound card's own count (its gaps also count silence, card_xrun_ms is real), crash lines, the leave and the way back in.
# shots/GAME-ARM-SECOND: a quarter-size picture of the panel. For the PSP also shots/…-speed, the corner with PPSSPP's own speed (iShowStatusFlags = 6). manysum.py reads all of it.
import array, hashlib
import ctypes, fcntl, glob, gzip, json, mmap, os, re, shutil, signal, struct, subprocess as sp, sys, time, zlib
sys.path.insert(0, '/run/bird-lab'); import axis
L = '/run/bird-lab/'; P = '/run/bird/'; REC = P+'content-session.pid'; ROMS = '/storage/roms/'; STATES = '/storage/bird-data/States/'; PSPS = ROMS+'savestates/'
out, games, arms = sys.argv[1], sys.argv[2], sys.argv[3:]; now = time.monotonic; held = {}; mounts = []; signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))
START, A, BACK, SELECT = 315, 304, 305, 314; STICK = 1; SHOTS = 12, 24, 40, 54, 70, 84; PSP = 12, 24, 50, 74, 90, 104; SCENE = 2, 6, 12, 20, 30, 44, 62; SCENES = os.environ.get('SCENES', '')


def r(p, d=''):
    try: return open(p, errors='replace').read().strip()
    except OSError: return d


assert all(f' {x} ' in ''.join(l for l in open('/proc/self/mountinfo') if 'bird-shadow' in l) for x in (STATES[:-1], PSPS[:-1])), 'the card is not covered'   # positions are removed in both
pad = next(e for e in glob.glob('/sys/class/input/event*') if r(e+'/device/name') == 'H700 Gamepad')
fd = os.open('/dev/input/'+os.path.basename(pad), os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC); MINE = open(L+'mine.log', 'a', buffering=1)
axis.free(fd, STICK); LOW = axis.get(fd, STICK)[1]


def event(kind, code, value): os.write(fd, struct.pack('=qqHHi', 0, 0, kind, code, value)+struct.pack('=qqHHi', 0, 0, 0, 0, 0))
def key(c, v): MINE.write(f'{now():.4f} {c} {v}\n'); event(1, c, v); held.__setitem__(c, v)
def tap(c): key(c, 1); time.sleep(.1); key(c, 0)
def stick(on): held['stick'] = on; ok = axis.hold(fd, STICK, LOW) if on else axis.free(fd, STICK); assert not on or ok, 'the stick does not hold'
def walk(x, y):   # the left stick, each way -1, 0 or 1
    held['walk'] = x or y
    for c, v in ((0, x), (1, y)): axis.free(fd, c) if not v else axis.hold(fd, c, axis.get(fd, c)[1 if v < 0 else 2])
def release(): [key(c, 0) for c, v in list(held.items()) if v and c not in ('stick', 'walk')]; held.get('stick') and stick(False); held.get('walk') and walk(0, 0)


def gate():
    t = max(int(r(f'/sys/class/thermal/thermal_zone{i}/temp', '99999')) for i in range(4)); b = int(r('/sys/class/power_supply/battery/capacity', '0'))
    assert t < 85000 and 20 <= b <= 70, ('gate', t, b); return t


def wait(f, s, why):
    t = now()
    while not f(): assert now()-t < s, why; time.sleep(.01)
    return now()


busy = lambda: os.path.exists(REC) or glob.glob(P+'content-runner-*.state')
claims = lambda: glob.glob(P+'unsaved-*')+glob.glob(P+'done-*')+glob.glob(P+'saving-*')
def sounds():   # a stream that isn't the menu's own (bird-chime keeps the output open from build 22 on)
    o = sp.run(['pactl', 'list', 'sink-inputs'], env=dict(os.environ, XDG_RUNTIME_DIR='/var/run/0-runtime-dir'), capture_output=True, text=True).stdout
    return any('Corked: no' in b and 'bird-chime' not in b for b in o.split('Sink Input #')[1:])
positions = lambda rel: glob.glob(STATES+'*/'+glob.escape(rel)+'/*.state.auto*')
emulator = lambda: [p for p in glob.glob('/proc/[0-9]*') if r(p+'/comm').startswith(('retroarch', 'ppsspp', 'PPSSPP', 'psp-orig'))]   # psp-orig and ppsspp-202 are what the arms' wrapper starts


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


def corner(shot):   # the upper right corner, every pixel. Cut at once: 50 whole pictures would hold 70 MB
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


def breaks(f):
    '''Holes in the recorded sound: 2 ms or more of one unchanging value with sound right before and after, as [second, ms]. Real silence is none.'''
    b = open(f, 'rb').read(); os.unlink(f); b = b[:len(b)//4*4]; v = memoryview(b).cast('h'); peak = max(max(v), -min(v)) if len(v) else 0; q = []
    for m in re.finditer(rb'(....)\1{94,}', b, re.S) if peak else ():
        s, e = (m.start()+3)//4*2, m.end()//4*2; near = [abs(x) for x in v[max(0, s-50):max(0, s-2)]], [abs(x) for x in v[e+2:e+50]]
        if s and e < len(v) and max(near[0]+near[1]+[0]) > peak*.01: q.append([round(s/96000, 2), round((e-s)/96, 1)])
    return dict(seconds=round(len(v)/96000, 1), n=len(q), ms=round(sum(k for _, k in q)), at=q[:4000])


LOG = os.environ.get('LOG')   # one game looked at closely: the core's own log, no early end, five seconds of sched, and whether the game's file is whole in memory
GPU = '/sys/bus/platform/devices/1800000.gpu/profiling' if os.environ.get('GPU') else ''   # GPU=1: how long the graphics chip worked for each program, and the programs' processor time, from s 8 to 6 s before the end
def threads():   # of the player: name, processor time so far in 10 ms, and the core it ran on last
    t = {}
    for f in glob.glob((emulator() or ['/proc/none'])[0]+'/task/*/stat'):
        s = r(f); n = s[s.find('(')+1:s.rfind(')')]; v = s[s.rfind(')')+2:].split()
        if v: t[f.split('/')[4]] = [n, int(v[11])+int(v[12]), int(v[36])]
    return t
def work():
    o = {'t': now()}
    for p in glob.glob('/proc/[0-9]*'):
        n = r(p+'/comm')
        if n not in ('ppsspp', 'ppsspp-202', 'psp-orig', 'bird-kiosk'): continue
        c = {}; v = r(p+'/stat').rsplit(')', 1)[-1].split()
        for f in glob.glob(p+'/fdinfo/*'):
            t = r(f)
            if 'panfrost' in t: d = dict(l.split(':', 1) for l in t.splitlines() if ':' in l); c[d.get('drm-client-id')] = sum(int(x.split()[0]) for k, x in d.items() if k.startswith('drm-engine-'))
        if len(v) > 12: o[n] = sum(c.values())/1e9, (int(v[11])+int(v[12]))/100
    return o


AGAIN = [(int(t.split(':')[0]), t.split(':')[1] if ':' in t else '') for t in os.environ.get('AGAIN', '').split(',') if t]   # more pictures after coming back, at these seconds. 44:d presses first, the picture follows two seconds later
PICS = [int(t) for t in os.environ.get('PICS', '').split(',') if t]   # more pictures during play, at these seconds
KEYS = {int(k.split(':')[0]): k.split(':')[1] for k in os.environ.get('KEYS', '').split(',') if k}   # second:press, S Start, A, B, u d l r the cross, U D L R the stick one step, - nothing; from the first on nothing else is pressed
WALK = int(os.environ.get('WALK', 0))   # second from which to walk about instead of forward
PAUSE = int(os.environ.get('PAUSE', 0))   # second at which to press Start and leave the buttons alone
PLAY = os.environ.get('PLAY', '')   # what is pressed after MENU instead of A and forward
LONG = int(os.environ.get('LONG', 0))   # seconds of a run instead of the usual 85
RECORD = {int(k.split(':')[0]): k.split(':')[1] for k in os.environ.get('RECORD', '').split(',') if k}   # second:name, eight seconds of ./whole from there into rec/, with the emulator's maps


def crashed(o):   # at once: what the kernel wrote (needs debug.exception-trace), which core it was, and for ten seconds what stays marked as open
    o['crash lines'] = sp.run(['dmesg'], capture_output=True, text=True).stdout.splitlines()[-45:]
    o['cores'] = [[m, hashlib.sha256(open(m, 'rb').read()).hexdigest()] for m in mounts if m.endswith('.so')] or 'the installed ones'
    o['open'] = []
    for i in range(10):
        x = sp.run('date -u +%T.%N; ls -laR /run/bird/unsaved-* /run/bird/content-runner-* /run/bird/done-* /run/bird/saving-* 2>/dev/null; cat '+REC, shell=True, capture_output=True, text=True).stdout
        o['open'].append(x if i in (0, 9) else x.splitlines()[:1]+[len(x)]); time.sleep(1)
    for d in glob.glob(P+'unsaved-*'):   # an empty one is a known fault of builds before 20. rmdir never takes a save
        try: os.rmdir(d); o['empty claim removed'] = d
        except OSError as x: o['claim stays'] = repr(x)


def play(o, name, psp):
    scene = 'scene' in o; menu, end = (3, 64) if scene else (75, 105) if psp else (55, 57) if o['arm'] == 'seed' else (int(os.environ.get('MENU', 55)), LONG or 85); t0 = now(); shots, corners, speed, i = [], [], [], 0; last = clock(); at = t0
    wav = open(L+'many.pcm', 'wb'); env = dict(os.environ, ANY='1', XDG_RUNTIME_DIR='/var/run/0-runtime-dir', PIPEWIRE_RUNTIME_DIR='/var/run/0-runtime-dir'); rec = sp.Popen(['parec', '--raw', '-d', '@DEFAULT_MONITOR@', '--format=s16le', '--rate=48000', '--channels=2'], env=env, stdout=wav, stderr=sp.DEVNULL)
    dry = sp.Popen([L+'dry-sound', '--presses', '0', '--settle', '0', '--listen', str(end-5)], env=env, stdout=sp.PIPE, stderr=sp.STDOUT, text=True)
    try:
        for tick in range(1, end//2+1):
            if tick*2-1 in PICS:
                while now() < t0+tick*2-1: time.sleep(.01)
                shots.append((tick*2-1, panel()))
            until = t0+tick*2
            while now() < until: time.sleep(.01)
            if not emulator(): o['crash'] = tick*2; crashed(o); break
            c = clock(); t = now()
            if tick*2 == 22 and r(L+'env') and emulator(): o['env'] = [x for x in r(emulator()[0]+'/environ').split('\0') if x.split('=')[0] in r(L+'env')]
            if not psp and (tick*2 in (22, (end-7)//2*2) or o['game'][:5] == 'DREAM' and tick*2 % 10 == 2 and tick*2 > 22): o['pid'] = (emulator() or [''])[0]; o.setdefault('threads', []).append([now(), threads()])
            if not psp and emulator(): v = r(emulator()[0]+'/stat').rsplit(')', 1)[-1].split(); o.setdefault('busy', []).append([round(t-t0, 2), int(v[11]), int(v[12])])   # processor time so far in 10 ms, own and the kernel's
            if GPU and tick*2 in (8, end-6): o.setdefault('work', []).append(work())
            if c and last and c[4]: speed.append(round((c[0]-last[0])/c[4]/(t-at)*100, 1)); o['pictures'] = o.get('pictures', [])+[round((c[2]-last[2])/(t-at), 1)]
            last, at, s = c, t, tick*2
            if s in (SCENE if scene else PSP if psp else SHOTS) or LONG and s > 90 and s % 10 == 0 or s in PICS: shots.append((s, panel()))
            if psp: corners.append(corner(panel()))
            if s in RECORD and emulator(): os.makedirs(L+'rec', exist_ok=True); n = L+'rec/'+RECORD[s]; open(n+'.maps', 'w').write(r(emulator()[0]+'/maps')); sp.Popen(['sh', '-c', f'{L}whole 8 2> {n}.err | gzip -1 > {n}.txt.gz'])
            if s == 24 and not LOG and speed and sorted(speed)[len(speed)//2] < 60: o['stopped'] = 'below 60%'; break
            for k in range(2 if psp else 1) if 25 < s < menu else ():
                if k: time.sleep(.9)
                tap((START, A, A, BACK, A, A, A, BACK)[i % 8] if psp else START if i % 4 == 0 else A); i += 1
            if KEYS and s >= min(KEYS):
                k = KEYS.get(s)
                if k and k in 'SAB': tap(dict(S=START, A=A, B=BACK)[k])
                elif k and k in 'udlr': tap(dict(u=544, d=545, l=546, r=547)[k])
                elif k and k != '-': walk(*dict(U=(0, -1), D=(0, 1), L=(-1, 0), R=(1, 0))[k]); time.sleep(.2); walk(0, 0)
                if s % 4 == 2 and s not in SHOTS: shots.append((s, panel()))
                continue
            if WALK and s >= WALK and not (PAUSE and s >= PAUSE):   # about in all four ways, mostly down, with one press of A at each turn
                if (s-WALK) % 4 == 0: walk(0, 0); time.sleep(.1); tap(A); walk(*((0, 1), (-1, 0), (0, 1), (1, 0), (0, 1), (-1, 0), (0, -1), (1, 0))[(s-WALK)//4 % 8])
                shots.append((s, panel())) if s % 10 else None
            if PLAY and s > menu:   # G: the right trigger held, about as in a race, steering now and then. Y: that button and A by turns, going forward
                if PLAY == 'G': held.get(313) or key(313, 1); s % 4 == 2 and walk((1, 0, -1, 0)[s//4 % 4], 0)
                else: s < menu+3 and walk(0, -1); tap(307); time.sleep(.3); tap(A)
                continue
            if s == menu+1 and not WALK:
                stick(True)
                if scene: key(A, 1)
            if s == end-3: o['stick'] = axis.get(fd, STICK)[0]   # still all the way forward?
            if s == PAUSE: stick(False); walk(0, 0); key(A, 0); tap(START)   # the pictures after this show the pause
            if s > menu and not scene and not WALK and not (PAUSE and s >= PAUSE): key(A, 0); time.sleep(.15); key(A, 1)
    finally: release(); time.sleep(.1); o['stick back'] = axis.get(fd, STICK)[0]; rec.terminate(); rec.wait(); wav.close()
    o['speed'] = speed
    if 'crash' in o or 'stopped' in o or os.environ.get('KEEP') == 'now': dry.terminate()   # KEEP=now: the run is for its position, so leave at that very moment
    o['dry'] = dry.communicate(timeout=30)[0].strip()[-400:]; return shots, corners


short = lambda rel: re.sub(r'\W+', '', os.path.basename(rel).rsplit('.', 1)[0])[:24]


def fresh():   # each arm finds the card's own PSP saves, not what the arm before it saved. saves0 is made in the first run, from what is older than this boot's cover
    d = '/storage/roms/PSP/PSP/SAVEDATA'; first = L+'saves0'
    assert any('bird-shadow' in l and ' /storage/roms/PSP/PSP ' in l for l in open('/proc/self/mountinfo')), 'the PSP saves are not covered'
    if not os.path.isdir(first):
        os.path.isdir(first+'.new') and shutil.rmtree(first+'.new'); os.mkdir(first+'.new'); up = time.time()-float(r('/proc/uptime').split()[0])
        for n in os.listdir(d):
            if os.stat(d+'/'+n).st_mtime < up: shutil.copytree(d+'/'+n, first+'.new/'+n)
        os.rename(first+'.new', first)
    for n in os.listdir(d): shutil.rmtree(d+'/'+n)
    shutil.copytree(first, d, dirs_exist_ok=True)


def kept(rel):   # the position and the in-game saves of a RetroArch game
    q = '/storage/bird-data/Saves/*/'+glob.escape(rel); return [f for d in glob.glob(q) for f in glob.glob(glob.escape(d)+'/**', recursive=True) if os.path.isfile(f)]


def cards(src):   # Dreamcast: all four memory cards as in this folder, so that every run finds the same ones
    d = ROMS+'bios/dc/'; assert any('bird-shadow' in l and l.split()[4] == d[:-1] for l in open('/proc/self/mountinfo')), 'the memory cards are not covered'
    for f in glob.glob(src+'/vmu_save_*.bin'): shutil.copyfile(f, d+os.path.basename(f))


def card():   # Dreamcast: what lies on the first memory card, file: [blocks, checksum of its blocks]
    f = ROMS+'bios/dc/vmu_save_A1.bin'; b = open(f, 'rb').read() if os.path.exists(f) else b''; q = {}
    if len(b) != 131072: return None
    fat = struct.unpack_from('<256H', b, 254*512)
    for i in range(253*512+480, 241*512-1, -32):
        for e in (b[i:i+32],):
            if e[0] not in (0x33, 0xcc): continue
            k, d = struct.unpack_from('<H', e, 2)[0], b''
            while k < 256 and len(d) < 131072: d += b[k*512:k*512+512]; k = fat[k]
            q[e[4:16].decode('latin1').strip('\0 ')] = [struct.unpack_from('<H', e, 24)[0], '%08x' % zlib.crc32(d)]
    return q


def inside(o, name, rel):
    pid = emulator()[0][6:]
    with open(f'{L}shots/{name}.sched', 'w') as f: sp.run([L+'sched', pid, '5'], stdout=f, timeout=30)
    open(f'{L}shots/{name}.maps', 'w').write(r(f'/proc/{pid}/maps'))
    if not rel.startswith('N64/'): return
    if rel.endswith('.zip'): import zipfile; z = zipfile.ZipFile(ROMS+rel); d = z.read(z.namelist()[0])
    else: d = open(ROMS+rel, 'rb').read()
    a = array.array('I', d[:len(d)//4*4]); a.byteswap(); forms = {'as in the file': d, 'words turned': a.tobytes()}; N = 1 << 20
    with open(f'/proc/{pid}/mem', 'rb', 0) as m:
        for l in open(f'/proc/{pid}/maps'):
            v = l.split(); b, e = (int(x, 16) for x in v[0].split('-'))
            if v[1][0] != 'r' or e-b < len(d)//2: continue
            for k, x in forms.items():
                c = x[N:N+64]; p, tail = b, b''   # the game's second MiB is looked for: the first 64 bytes are changed by some cores
                while p < e:
                    try: m.seek(p); q = m.read(min(4*N, e-p))
                    except OSError: break
                    i = (tail+q).find(c)
                    if i >= 0:
                        at = p-len(tail)+i-N; bad = []
                        for y in range(0, len(x), 4096):
                            try: m.seek(at+y); ok = m.read(min(4096, len(x)-y)) == x[y:y+4096]
                            except OSError: ok = False
                            ok or bad.append(y)
                        o.setdefault('file in memory', []).append([k, 'pages', -(-len(x)//4096), 'different', len(bad), 'first', bad[:4]]); break
                    tail = (tail+q)[-63:]; p += len(q)
                    if not q: break


def saves(rel): return {f[27:]: [os.path.getsize(f), hashlib.sha256(open(f, 'rb').read()).hexdigest()[:8]]+pak(f) for f in sorted(kept(rel))}


def pak(f):   # an N64 save file holds all kinds at once: EEPROM, four Controller Paks, SRAM, flash. Checksum of each; the same number means the same bytes
    b = open(f, 'rb').read(); at = 0, 0x800, 0x8800, 0x10800, 0x18800, 0x20800, 0x28800, 0x48800
    return [dict(zip(('eeprom', 'pak1', 'pak2', 'pak3', 'pak4', 'sram', 'flash'), (hashlib.sha256(b[x:y]).hexdigest()[:6] for x, y in zip(at, at[1:]))))] if len(b) == at[-1] else []


def once(rel, arm, cross=False, seed=False, given=False):   # seed: the installed core plays once, briefly, so that the next arm begins with a save of its. cross: this arm opens what the arm CROSS saved, and nothing else
    psp = rel.startswith('PSP/'); name = short(rel)+'-'+arm; o = dict(game=rel, arm=arm, heat=gate()); assert not busy() and not claims() and not sounds(), 'something is open'; assert not [l for l in open('/proc/self/mountinfo') if '/bird-lab/' in l and ('/usr/lib/libretro/' in l or '/usr/bin/ppsspp' in l)], 'a trial file is still mounted'
    if SCENES: o['scene'] = f'{SCENES}/{short(rel)}.ppst'
    open(L+'scene', 'w').write(o.get('scene', ''))   # the arms' wrapper reads it
    if cross: name += '-cross'; o['arm'] = arm+'-cross'
    if seed: name = short(rel)+'-seed'; o['arm'] = 'seed'
    if given: name += '-card'; o['arm'] = arm+'-card'   # Dreamcast: this core from power-on with the memory cards the arm GIVEN left behind. Its pictures show whether the game finds its file
    dream = rel.startswith('DREAMCAST/'); src = L+(f'{cross or given}-cards' if cross or given else 'blank')
    if dream and os.path.isdir(src): cards(src)   # a position opens only with the cards it was made with
    for f in positions(rel)+(kept(rel) if cross or os.environ.get('SEED') == 'none' else [])+(glob.glob(PSPS+'*') if psp else []): os.path.isfile(f) and os.unlink(f)
    if psp: fresh()
    if os.environ.get('POS') and not cross and rel.startswith('N64/'):   # begin where another run left: a position from the Mac, for this one game
        d = f'{STATES}mupen64plus_next_p2_s1/{rel}/'; os.makedirs(d, exist_ok=True); shutil.copyfile(L+'fix/pos.state', d+os.path.splitext(os.path.basename(rel))[0]+'.state.auto')
    if cross and os.path.isdir(L+cross+'-pos'): shutil.copytree(L+cross+'-pos', '/storage/bird-data', dirs_exist_ok=True)
    o['saves before'] = saves(rel); o['card before'] = card() if rel[:5] == 'DREAM' else None
    mark = r('/proc/uptime').split()[0]; keep = [], []; shot = None
    try:
        lay = (r(f'{L}arms/{arm}/binds@{short(rel)}') or r(f'{L}arms/{arm}/binds')).splitlines()   # a game can have its own
        if arm != 'old' and lay and not any(l.split()[0] == rel.split('/')[0] for l in lay): sys.exit(f'arm {arm} lays nothing over for {rel}: it would be the installed build')
        for l in lay:
            s, a, b = (x.replace('%20', ' ') for x in l.split())
            if rel.startswith(s+'/'): sp.run(['mount', '--bind', a if a[0] == '/' else L+a, b], check=True); mounts.append(b)
        open(L+'env', 'w').write(r(f'{L}arms/{arm}/env')+'\n' if r(f'{L}arms/{arm}/env') else '')   # read by the wrapper around RetroArch
        if os.environ.get('SNDREC'): f = L+'shots/'+name+'.core.pcm'; os.path.exists(f) and os.unlink(f); open(L+'env', 'a').write(f'export SNDREC={f}\n')   # what the core hands over, first start only: core-sound.py
        open(L+'mode', 'w').write('' if psp else 'run.so'); os.path.exists(L+'clock') and os.unlink(L+'clock')
        if GPU: open(GPU, 'w').write('1')
        if not cross: o['start'] = launch(rel); keep = play(o, name, psp); LOG and not os.environ.get('KEEP') == 'now' and emulator() and inside(o, name, rel)
        if 'crash' not in o and not cross:
            o['leave'] = leave(); wait(lambda: not busy() and not claims(), 60, 'the save stayed'); wait(lambda: not sounds(), 20, 'the sound stayed'); o['saves left'] = saves(rel)   # nothing is played after this, so the end has to find the same
            if dream and arm in ('old', 'new') and not given: shutil.rmtree(f'{L}{arm}-cards', ignore_errors=True); os.mkdir(f'{L}{arm}-cards'); [shutil.copy2(f, f'{L}{arm}-cards') for f in glob.glob(ROMS+'bios/dc/vmu_save_*.bin')]
            if arm in ('old', 'new') and 'stopped' not in o and not psp and not seed and not given:   # before going on: these are what this core saved
                shutil.rmtree(L+arm+'-pos', ignore_errors=True)
                for f in ([] if rel.startswith('N64/') else positions(rel))+kept(rel): os.path.isfile(f) and (os.makedirs(os.path.dirname(f'{L}{arm}-pos{f[18:]}'), exist_ok=True), shutil.copy2(f, f'{L}{arm}-pos{f[18:]}'))
        if 'crash' not in o:
            if rel[:3] in ('PS/', 'GBA') or os.environ.get('KEEP'):   # where the script got to: a position for late.py, when the last picture shows play
                for f in positions(rel)+kept(rel): os.path.isfile(f) and shutil.copyfile(f, L+'shots/'+name+(os.path.splitext(f)[1] if f.endswith(('.srm', '.png')) else '.state'))
            if 'stopped' not in o and not SCENES and not seed:
                o['again'] = launch(rel); back = now(); time.sleep(8); emulator() and open(f'{L}shots/{name}-back.maps', 'w').write(r(emulator()[0]+'/maps')); shot = panel(); [(time.sleep(max(0, back+t-now())), k and (tap(dict(S=START, A=A, B=BACK, u=544, d=545, l=546, r=547)[k]), time.sleep(2)), write(f'{name}-back{t}', panel())) for t, k in AGAIN if not cross]; o['alive'] = bool(emulator()); o['leave2'] = leave(); wait(lambda: not busy(), 60, 'the game stayed'); o['resumed'] = 'Resume applied' in r('/storage/bird-data/Bird/log/stock-root-content-latest.log') if not psp else None   # the log is written at the end
    except Exception as x:
        o['error'] = repr(x)
        if 'did not leave' in repr(x) and emulator():   # it hangs: where each thread stands, twice, before it is ended by force
            for i in 1, 2: o[f'hangs{i}'] = {t.split('/')[-1]: [r(t+'/'+n).strip()[:900] for n in ('comm', 'wchan', 'syscall', 'stack')]+r(t+'/stat').split()[13:15] for t in glob.glob(emulator()[0]+'/task/*')}; time.sleep(2)
            open(f'{L}shots/{name}-hang.maps', 'w').write(r(emulator()[0]+'/maps'))
        if 'crash' not in o and not emulator(): o['crash'] = 'before or after play'; crashed(o)   # it can end before its first picture
    finally:
        if GPU: open(GPU, 'w').write('0')
        release(); rec = r(REC)
        if rec: u, v = (re.search('^%s=(.*)' % k, rec, re.M)[1] for k in ('unit', 'invocation_id')); o['by force'] = True; sp.run(['bird-scope', 'stop', u, v], capture_output=True, timeout=30)
        try: wait(lambda: not busy() and not claims(), 60, 'the last game stayed'); wait(lambda: not sounds(), 20, 'the sound stayed'); time.sleep(1)
        finally:   # also then: a core that stays mounted would be measured as the installed one
            while mounts: sp.run(['umount', '-l', mounts[-1]], check=True); mounts.pop()
        open(L+'mode', 'w').write(''); open(L+'scene', 'w').close(); open(L+'env', 'w').close()
    if os.path.exists(L+'many.pcm') and not cross: o['breaks'] = breaks(L+'many.pcm')
    o['saves'] = saves(rel); o['card'] = card() if rel[:5] == 'DREAM' else None
    if arm == 'old' and not cross and 'crash' not in o and o['saves']: s = json.loads(r(L+'seeds') or '{}'); s[rel] = o['saves']; open(L+'seeds', 'w').write(json.dumps(s))   # the installed core's own, for SEED=keep
    o['kernel'] = [l[:200] for l in sp.run(['dmesg'], capture_output=True, text=True).stdout.splitlines() if re.match(r'\[ *([\d.]+)\]', l) and float(re.match(r'\[ *([\d.]+)\]', l)[1]) > float(mark) and re.search('segfault|unhandled|panfrost|gpu|oom|killed', l, re.I)][:6]
    for s, d in keep[0]: write(f'{name}-{s}', d)
    for d in keep[1]: write(f'{name}-speed', d, True)
    if LOG: open(f'{L}shots/{name}.log', 'w').write(r('/storage/bird-data/Bird/log/stock-root-content-latest.log'))
    write(f'{name}-again', shot); print(json.dumps(o), file=open(out, 'a')); time.sleep(2)


assert not SCENES or os.path.isdir(SCENES), 'no positions'; os.makedirs(L+'shots', exist_ok=True); done = {(d['game'], d['arm']) for d in map(json.loads, open(out))} if os.path.exists(out) else set()
for n, rel in enumerate(x.strip() for x in open(games) if x.strip()):
    if SCENES and not (rel.startswith('PSP/') and os.path.isfile(f'{SCENES}/{short(rel)}.ppst')): print('no position for', rel, short(rel), file=sys.stderr); continue
    # SEED=1: the installed core plays first. SEED=none: every arm begins with nothing saved. SEED=left: with what the run before left, for a look at a save after a fresh start. SEED=keep: only when the save here is no longer the one it left
    if os.environ.get('SEED', 'none') not in ('none', 'left') and (rel, 'seed') not in done and not (os.environ['SEED'] == 'keep' and saves(rel) and json.loads(r(L+'seeds') or '{}').get(rel) == json.loads(json.dumps(saves(rel)))): once(rel, 'old', seed=True)
    for arm in arms if n % 2 == 0 or os.environ.get('SEED') else arms[::-1]:
        if not os.path.exists(f'{L}arms/{arm}/binds'): sys.exit('nothing to lay over for '+arm)
        if os.path.exists(L+'stop'): sys.exit('stopped')
        if (rel, arm) not in done: once(rel, arm)
    if not SCENES and not rel.startswith('PSP/'):
        for arm, other in ('new', 'old'), ('old', 'new'):
            if arm in arms and os.path.isdir(L+other+'-pos') and (arm == 'new' or rel.startswith(('N64/', 'DREAMCAST/'))) and (rel, arm+'-cross') not in done: once(rel, arm, other)
        for arm, other in (('new', 'old'), ('old', 'new')) if os.environ.get('CARDS') and rel.startswith('DREAMCAST/') else ():
            if arm in arms and os.path.isdir(L+other+'-cards') and (rel, arm+'-card') not in done: once(rel, arm, given=other)
        for x in 'old', 'new': shutil.rmtree(L+x+'-pos', ignore_errors=True); shutil.rmtree(L+x+'-cards', ignore_errors=True)
open(out+'.done', 'w').close()
