# On the unit, shadow.sh on, the menu standing on the game. argv: OUT CORE SYSTEM/FILE WAY...   Where the time of a game's start goes, from the A button in the menu.
# WAY: warm (2 s after the last game closed), idle (240 s at the menu, the speaker asleep), cold (RetroArch, all it had mapped, the core, the game and the packed SYSTEM out of memory),
# packed (as cold, but SYSTEM's packed pages stay: right after a cold one this leaves only the unpacking), asis (nothing touched, for the first start after a restart). WAY:5 = five times, WAY+ = with `steps` on the supervisor, its list in steps-LABEL.txt (0 there is the `zero` field here).
# ms from the press: request = the menu's request file, retroarch, core, card = the program, the core and the sound card opened, buffer and picture as in starts.py, sound = the card runs.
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
def one(way, n):
    trace = way.endswith('+'); way = way.rstrip('+'); lab = f'{tag}-{way}-{n}'; wait(lambda: not busy() and not claims() and menu(), 30, 'something is open'); o = dict(label=lab, way=way, trace=trace, heat=gate(), up=round(now()))
    for x in glob.glob(S+'*/'+glob.escape(rel)+'/*.state.auto*'): os.unlink(x)
    fs = sorted({CORE, game, '/usr/bin/retroarch', *r(maps).split('\n')}-{''}); fs = [f for f in fs if os.path.isfile(f) and os.path.getsize(f)]
    if way in ('cold', 'packed'):
        assert os.path.exists(maps), 'a warm start first'
        for f in fs+['/flash/SYSTEM']*(way == 'cold'): cache(f, False)
    time.sleep(240 if way == 'idle' else 1 if way == 'warm' else .5); o['asleep'] = r('/proc/asound/card0/pcm0p/sub0/status').split('\n')[0]
    o['packed'] = cached('/flash/SYSTEM'); o['in_memory'] = {f: c for f in fs if (c := cached(f))} if way in ('cold', 'packed') else None
    k = None
    if trace: k = sp.Popen([L+'steps', sp.check_output(['pidof', 'supervisor.sh'], text=True).split()[0], '9'], stdout=open(L+f'steps-{lab}.txt', 'w'), stderr=sp.PIPE, text=True)
    w = Panel({} if LOOK else None); w.start(); s = Seen(); s.start(); time.sleep(.4); t0 = now(); o['mono'] = round(t0*1000, 1); ms = lambda t: round((t-t0)*1000); key(305, 1); time.sleep(.05); key(305, 0)
    try:
        wait(lambda: os.path.exists(REC), 20, 'no session'); o['sound'] = ms(wait(sounds, 30, 'no sound')); p = sp.check_output(['pidof', 'retroarch'], text=True).split()[0]; o['at_sound'] = stat(p); assert game in r(f'/proc/{p}/cmdline'), 'another game'
        q = now()
        while now()-q < 20 and not any(not x for _, _, x in w.rows): time.sleep(.02)
        o['at_picture'] = stat(p); f = {l.split(None, 5)[5] for l in r(f'/proc/{p}/maps').split('\n') if len(l.split(None, 5)) == 6 and '/' in l}; f = {x for x in f if x[0] == '/' and not x.startswith(('/dev', '/memfd', '/proc', '/sys', '/run', '/SYSV'))}
        os.path.exists(maps) or open(maps, 'w').write('\n'.join(sorted(f)))
        if k: o['zero'] = k.communicate(timeout=30)[1].strip()
        else: time.sleep(2)
        w.go = s.go = False; w.join(2); s.join(2); o['panel'] = w.err; e = s.rows
        first = lambda n, t='': next((ms(x) for x, a, b in e if a == n and t in b and x >= t0), None); o['request'] = first('run', 'bird-launch-request'); o.update({n: first(n) for n in ('retroarch', 'core', 'card')}); o['loaded_kb'] = {x: round(cached(x)*os.path.getsize(x)/102400) for x in f | {game} if os.path.isfile(x)}; o['packed_after'] = cached('/flash/SYSTEM'); o['run'] = [(ms(x), b) for x, a, b in e if a == 'run'][:40]
        o['buffer'] = ms(w.rows[0][0]) if w.rows else None; o['picture'] = next((ms(t) for t, _, x in w.rows if not x), None); o['shown'] = [(ms(t), b, x) for t, b, x in w.rows[:12]]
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
