# On the unit, shadow.sh on, the menu standing on the game. argv: OUT CORE SYSTEM/FILE WAY...   Where the time of a game's start goes, from the A button in the menu.
# WAY: warm (2 s after the last game closed), idle (240 s at the menu, the speaker asleep), cold (RetroArch, all it had mapped, the core, the game and the packed SYSTEM out of memory),
# packed (as cold, but SYSTEM's packed pages stay: right after a cold one this leaves only the unpacking), asis (nothing touched, for the first start after a restart),
# pre-LIST-N (as cold, then `preload` with N readers at the lowest priorities, then the start), race-LIST-N (as cold, `preload` starts with the press). LIST: all = every file whole, used = the blocks a cold start left in memory.
# ready, readylast, readyrace, inst (as cold, then what a start of birdOS would have read by now: `bird-ready unpack`, the same and `bird-ready last`, unpack started with the press, or build 17's first 20 MB of SYSTEM). FIRST names the list those ways' files are in, BIRD_READY the program.
# service = both of bird-init's reads begin with the press, while Recent's newest is another game, RECENT (its files in ALSO, a|b, are dropped too): when each began and ended, left = how many still run.
# read-common, if there, names files a start reads but does not map. WAY:5 = five times, WAY+ = with `steps` on the supervisor, its list in steps-LABEL.txt (0 there is the `zero` field here).
# ms from the press: request = the menu's request file, retroarch, core, card = the program, the core and the sound card opened, buffer and picture as in starts.py, frame = the game's own first frame, plain or not (the first buffer after that one), sound = the card runs.
import sys; A = sys.argv; sys.argv = [A[0], A[1], '0']; L0 = __file__.rsplit('/', 1)[0]+'/'; exec(open(L0+'starts.py').read().split('KINDS =')[0])
import select; core, rel, ways = A[2], A[3], A[4:]; game = '/storage/roms/'+rel; tag = os.path.basename(core).split('_')[0]; maps = L+'maps-'+tag; CORE = '/usr/lib/libretro/'+core+'_libretro.so'
class Seen(threading.Thread):   # opens and new files as the kernel reports them, nothing polled
    W = (('run', P, 0x80 | 0x100 | 0x8), ('retroarch', '/usr/bin/retroarch', 0x20), ('core', CORE, 0x20), ('core', '/tmp/cores/'+os.path.basename(CORE), 0x20), ('card', '/dev/snd/pcmC0D0p', 0x20))
    def __init__(s): super().__init__(daemon=True); s.fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC); s.w = {libc.inotify_add_watch(s.fd, p.encode(), m): n for n, p, m in s.W if os.path.exists(p)}; s.rows = []; s.go = True
    def run(s):
        while s.go:
            if not select.select([s.fd], [], [], .2)[0]: continue
            t = now(); b = os.read(s.fd, 65536)
            while b: w, m, _, n = struct.unpack_from('iIII', b); s.rows.append((t, s.w.get(w), b[16:16+n].rstrip(b'\0').decode())); b = b[16+n:]
        os.close(s.fd)
def stat(p): v = r(f'/proc/{p}/stat').rsplit(')', 1)[-1].split(); return dict(faults=int(v[7]), card=int(v[9]), cpu=(int(v[11])+int(v[12]))*10) if len(v) > 12 else None
def vector(f):
    n = os.path.getsize(f); h = os.open(f, os.O_RDONLY); a = libc.mmap(None, n, 1, 1, h, 0); v = ctypes.create_string_buffer((n+4095)//4096); libc.mincore(a, n, v); libc.munmap(a, n); os.close(h); return [x & 1 for x in v.raw[:(n+4095)//4096]]
free = lambda: {k: int(re.search(k+r':\s+(\d+)', r('/proc/meminfo'))[1]) for k in ('MemFree', 'MemAvailable', 'Cached')}
def one(way, n):
    trace = way.endswith('+'); way = way.rstrip('+'); lab = f'{tag}-{way}-{n}'; wait(lambda: not busy() and not claims() and menu(), 30, 'something is open'); o = dict(label=lab, way=way, trace=trace, heat=gate(), up=round(now()))
    for x in glob.glob(S+'*/'+glob.escape(rel)+'/*.state.auto*'): os.unlink(x)
    fs = sorted({CORE, game, '/usr/bin/retroarch', *r(maps).split('\n'), *r(L+'read-common').split('\n'), *(l.split()[0] for l in r(os.environ.get('FIRST', '')).split('\n') if l[:1] == '/')}-{''}); fs = [f for f in fs if os.path.isfile(f) and os.path.getsize(f)]; fs = sorted({os.path.realpath(f) for f in fs}); usr = [f for f in fs if f.startswith('/usr/')]; head, _, tail = way.partition('-')
    if head in ('cold', 'packed', 'pre', 'race', 'ready', 'readylast', 'readyrace', 'inst', 'service'):
        assert os.path.exists(maps), 'a warm start first'
        for f in fs+['/flash/SYSTEM']*(way != 'packed')+[f for f in os.environ.get('ALSO', '').split('|') if f]: cache(f, False)
    if os.environ.get('RECENT'): open('/storage/bird-data/Bird/state/recent.txt', 'w').write('\n'+(os.environ['RECENT'] if head == 'service' else game)+'\n')   # a memory copy lies over that folder
    time.sleep(240 if way == 'idle' else 1 if way == 'warm' else .5); o['asleep'] = r('/proc/asound/card0/pcm0p/sub0/status').split('\n')[0]
    o['packed'] = cached('/flash/SYSTEM'); o['in_memory'] = {f: c for f in fs if (c := cached(f))} if head in ('cold', 'packed', 'pre', 'race') else None
    if head in ('pre', 'race'): which, readers = tail.split('-'); open(L+'all-'+tag, 'w').write('\n'.join(usr)); job = [L+'preload', L+which+'-'+tag, readers]
    if head == 'pre': o['free'] = free(); o['preload'] = sp.check_output(job+['idle'], text=True).strip(); time.sleep(.5); o['free_after'] = free(); o['packed'] = cached('/flash/SYSTEM')
    k = ahead = None; idle = lambda c: dict(args=c, preexec_fn=lambda: (os.nice(19), libc.syscall(30, 1, 0, 3 << 13)))   # as bird-init: nice 19 and the card's idle class (ioprio_set)
    if head in ('ready', 'readylast', 'inst'):
        o['free'] = free(); t = now()
        for c in {'inst': (['dd', 'if=/flash/SYSTEM', 'of=/dev/null', 'bs=256k', 'count=80', 'status=none'],)}.get(head) or [[os.environ['BIRD_READY'], w] for w in ('unpack', 'last')[:1+(head == 'readylast')]]: sp.run(**idle(c), check=True); o.setdefault('ahead_ms', []).append(round((now()-t)*1000))
        time.sleep(.5); o['free_after'] = free()
    ends = []
    def service():
        for x in ('unpack', 'last'): c = sp.Popen(**idle([os.environ['BIRD_READY'], x])); ends.append((x, 'begins', now())); c.wait(); ends.append((x, 'ends', now(), c.returncode))
    serve = threading.Thread(target=service, daemon=True)
    if trace: k = sp.Popen([L+'steps', sp.check_output(['pidof', 'supervisor.sh'], text=True).split()[0], '9'], stdout=open(L+f'steps-{lab}.txt', 'w'), stderr=sp.PIPE, text=True)
    w = Panel({} if LOOK else None); w.start(); s = Seen(); s.start(); time.sleep(.4); t0 = now(); o['mono'] = round(t0*1000, 1); ms = lambda t: round((t-t0)*1000); key(305, 1); ahead = sp.Popen(job, stdout=sp.PIPE, text=True) if head == 'race' else sp.Popen(**idle([os.environ['BIRD_READY'], 'unpack']), stdout=sp.PIPE, text=True) if head == 'readyrace' else None; head == 'service' and serve.start(); time.sleep(.05); key(305, 0)
    try:
        wait(lambda: os.path.exists(REC), 20, 'no session'); o['sound'] = ms(wait(sounds, 30, 'no sound')); p = sp.check_output(['pidof', 'retroarch', 'bird-play'], text=True).split()[0]; o['at_sound'] = stat(p); assert game in r(f'/proc/{p}/cmdline'), 'another game'
        q = now()
        while now()-q < 20 and not any(not x for _, _, x in w.rows): time.sleep(.02)
        o['at_picture'] = stat(p); f = {l.split(None, 5)[5] for l in r(f'/proc/{p}/maps').split('\n') if len(l.split(None, 5)) == 6 and '/' in l}; f = {x for x in f if x[0] == '/' and not x.startswith(('/dev', '/memfd', '/proc', '/sys', '/run', '/SYSV'))}
        os.path.exists(maps) or open(maps, 'w').write('\n'.join(sorted(f)))
        if k: o['zero'] = k.communicate(timeout=30)[1].strip()
        else: time.sleep(2)
        if ahead: o['preload'] = ahead.communicate(timeout=20)[0].strip()
        if way == 'cold':
            v = {x: vector(x) for x in usr}; o['table'] = {x: (os.path.getsize(x), sum(y)*4, len({i//32 for i, z in enumerate(y) if z})) for x, y in v.items()}
            open(L+'used-'+tag, 'w').write('\n'.join(x+'\t'+' '.join(map(str, sorted({i//32 for i, z in enumerate(y) if z}))) for x, y in v.items() if any(y)))
        if head == 'service': serve.join(20); o['service'] = [(x[0], x[1], ms(x[2]), *x[3:]) for x in ends]; o['left'] = sum(r(p+'/comm') == 'bird-ready' for p in glob.glob('/proc/[0-9]*'))
        w.go = s.go = False; w.join(2); s.join(2); o['panel'] = w.err; e = s.rows
        first = lambda n, t='': next((ms(x) for x, a, b in e if a == n and t in b and x >= t0), None); o['request'] = first('run', 'bird-launch-request'); o.update({n: first(n) for n in ('retroarch', 'core', 'card')}); o['loaded_kb'] = {x: round(cached(x)*os.path.getsize(x)/102400) for x in f | {game} if os.path.isfile(x)}; o['packed_after'] = cached('/flash/SYSTEM'); o['run'] = [(ms(x), b) for x, a, b in e if a == 'run'][:40]
        o['buffer'] = ms(w.rows[0][0]) if w.rows else None; o['picture'] = next((ms(t) for t, _, x in w.rows if not x), None); o['frame'] = next((ms(t) for t, b, _ in w.rows if b != w.rows[0][1]), None); p = next((i for i, x in enumerate(w.rows) if not x[2]), 0); o['shown'] = [(ms(t), b, x) for t, b, x in w.rows[:12]+(w.rows[p:p+1] if p > 11 else [])]; o['frames'] = len(w.rows)
    except BaseException as x: o['error'] = repr(x)
    finally:
        w.go = s.go = False
        if k and k.poll() is None: k.terminate(); k.wait(20)
        if os.path.exists(REC): key(314, 1); time.sleep(.1); key(315, 1); time.sleep(.1); key(315, 0); key(314, 0)
        for c in list(held): key(c, 0)
        wait(lambda: not busy() and not claims() and menu(), 60, 'the game stayed'); wait(lambda: not sounds(), 20, 'the sound stayed'); print(json.dumps(o), file=open(out, 'a')); assert 'error' not in o, o['error']
    time.sleep(1)
i = 0
for w in ways:
    a, _, n = w.partition(':')
    for _ in range(int(n or 1)): i += 1; one(a, i)
