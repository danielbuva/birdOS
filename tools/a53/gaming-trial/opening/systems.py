# On the unit, from /run/bird-lab, started by "run.sh systems": the lab is on, saves and settings are covered.
#   systems.py OUT [SYSTEM...]     the added systems with their own test programs (their ROMS folder is on the card and indexed)
# Each is started from the menu, seen and heard before and after A, saved and left. One JSON line each, and the
# pictures OUT.d/SYSTEM-before.ppm and SYSTEM-after.ppm. Whether a picture is right, a person or a Claude has to see.
import cmath, json, math, os, socket, struct, subprocess as sp, sys, time
OUT, WANT = sys.argv[1], sys.argv[2:]; L = os.path.dirname(os.path.abspath(__file__))+'/'
sys.argv = [L+'drive.py', 'none']; exec(open(L+'drive.py').read()); import grab
# folder, core, file below ROMS as Recent has it, seconds until the program is up, keeps positions, options before the start
E = {'vice_mapper_a': 'RETROK_SPACE'}
SYSTEMS = (('APPLE2', 'applewin', 'APPLE2/bird.dsk', 12, 1, {}), ('PC88', 'quasi88', 'PC88/bird-pc88.d88', 15, 1, {}), ('PC98', 'np2kai', 'PC98/pc98.d88', 20, 1, {}),
    ('X1', 'x1', 'X1/bird-x1.d88', 15, 1, {}), ('VIC20', 'vice_xvic', 'VIC20/vic20.prg', 15, 1, E), ('PLUS4', 'vice_xplus4', 'PLUS4/plus4.prg', 15, 1, E),
    ('C128', 'vice_x128', 'C128/c128.prg', 20, 1, E), ('PET', 'vice_xpet', 'PET/pet.prg', 15, 1, E), ('DAPHNE', 'hypseushw', 'DAPHNE/scripts/bird.bat', 10, 0, {}),
    ('J2ME', 'nano_j2me', 'J2ME/birddiag.jar', 10, 1, {}), ('ONSCRIPTER', 'onscripter', 'ONSCRIPTER/bird test/bird test.ons', 8, 0, {}), ('WOLF', 'ecwolf', None, 12, 1, {}))
def process(core):
    for p in glob.glob('/proc/[0-9]*'):
        if any(w.endswith(f'/{core}_libretro.so') for w in r(p+'/cmdline').split('\0')): return p
def options(core, values):   # the settings folder is a copy in memory
    if not values: return
    for d in glob.glob('/storage/.config/retroarch'): where = [p for p in glob.glob(d+'/**/*.opt', recursive=True) if core.split('_')[-1] in p.lower()] or [d+'/retroarch-core-options.cfg']
    for p in where:
        kept = [l for l in r(p).split('\n') if l and l.split(' =')[0] not in values]
        open(p, 'w').write('\n'.join(kept+[f'{k} = "{v}"' for k, v in values.items()])+'\n')
    return where
def picture(name):
    raw = OUT+'.d/'+name; got = grab.grab(raw); assert isinstance(got, int), got
    with open(raw, 'rb') as f: head = json.loads(f.readline()); d = f.read()
    os.unlink(raw); w, h, pitch = head['w'], head['h'], head['pitch']; o = bytearray(w*h*3)
    assert head['fourcc'][:2] in ('XR', 'AR'), ('another pixel format', head)
    rows = b''.join(d[y*pitch:y*pitch+w*4] for y in range(h)); o[0::3], o[1::3], o[2::3] = rows[2::4], rows[1::4], rows[0::4]
    open(raw+'.ppm', 'wb').write(b'P6 %d %d 255\n' % (w, h)+o); return bytes(o), w, h
def hear(seconds=2):   # loudest tone in Hz and the loudness in dB of what goes to the output; mute and volume don't matter there
    env = dict(os.environ, XDG_RUNTIME_DIR='/var/run/0-runtime-dir', PIPEWIRE_RUNTIME_DIR='/var/run/0-runtime-dir')
    q = sp.Popen(['parec', '--raw', '-d', '@DEFAULT_MONITOR@', '--format=s16le', '--rate=16000', '--channels=1'], env=env, stdout=sp.PIPE, stderr=sp.DEVNULL); time.sleep(seconds); q.terminate(); d = q.communicate(timeout=10)[0]
    v = struct.unpack(f'<{len(d)//2}h', d[:len(d)//2*2])[-16384:]
    if len(v) < 16384: return None, None
    power = 10*math.log10(max(sum(x*x for x in v)/len(v), 1e-9)/32768**2)
    def fft(x):
        n = len(x)
        if n == 1: return x
        a, b = fft(x[::2]), fft(x[1::2]); w = [cmath.exp(-2j*math.pi*k/n)*b[k] for k in range(n//2)]; return [p+q for p, q in zip(a, w)]+[p-q for p, q in zip(a, w)]
    f = [abs(c) for c in fft([complex(x*(.5-.5*math.cos(2*math.pi*i/16384))) for i, x in enumerate(v)])[:8192]]; return round(max(range(4, 8192), key=f.__getitem__)*16000/16384), round(power, 1)
def positions(core): return {p: os.stat(p).st_mtime_ns for p in glob.glob(f'{S}{core}*/**/*.state*', recursive=True)}
def one(folder, core, rel, settle, keeps, opts):
    if rel is None: rel = next((p[len('/storage/roms/'):] for p in glob.glob(f'/storage/roms/{folder}/**/*.ecwolf', recursive=True)+glob.glob(f'/storage/roms/{folder}/**/*.WL1', recursive=True)), folder)
    o = dict(system=folder, file=rel, options=options(core, opts)); recent(rel); buffer = menu_buffer(); gate(); t = now(); tap(305)
    try:
        wait(lambda: process(core), 60, 'the core did not start'); f = display()
        try: wait(lambda: scanned(f) not in (0, buffer), 60, 'no picture')
        finally: os.close(f)
        o['first_ms'] = round((now()-t)*1000); time.sleep(settle); assert process(core), 'it ended by itself'
        a, w, h = picture(folder+'-before'); o['sound_before'] = hear(); key(305, 1); time.sleep(.2); key(305, 0); time.sleep(1.5)
        b, _, _ = picture(folder+'-after'); o['sound_after'] = hear(); o['colors'] = [len({p[i:i+3] for i in range(0, len(p), 3*97)}) for p in (a, b)]
        o['changed_percent'] = round(100*sum(a[i:i+3] != b[i:i+3] for i in range(0, len(a), 3*7))/(len(a)/21), 1)
        if keeps:
            had = positions(core); s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.sendto(b'SAVE_STATE', ('127.0.0.1', 55355)); s.close()
            try: wait(lambda: positions(core) != had, 15, ''); o['position'] = True
            except AssertionError: o['position'] = False
            time.sleep(1)
        assert process(core), 'it ended by itself'
    except AssertionError as x: o['failed'] = str(x)
    if busy():
        t = now(); leave(); o['left_ms'] = round((now()-t)*1000)
    o['still_there'] = bool(process(core)); return o
os.makedirs(OUT+'.d', exist_ok=True)
for s in SYSTEMS:
    if WANT and s[0] not in WANT: continue
    try: o = one(*s)
    except Exception as x: o = dict(system=s[0], failed=repr(x))
    print(json.dumps(o), file=open(OUT, 'a'), flush=True); print(json.dumps(o), flush=True); time.sleep(2)
