# On the unit, under quiet.sh, with shadow.sh and aside.sh on, nothing over the programs.   python3 -B film.py OUT STEP GAME...   docs/LAST_TIME.md LT3 and LT4, docs/KEEP_SONG.md KS4 and KS5, by themselves.
# GAME is SYSTEM/FILE of a console whose picture the processor draws: real ones in GBA and SNES, since a game that does little hides what a copy costs.
#   late GAME...    LT3. Off, on, on, off, each five minutes from second 26 (MINUTES): pictures that stayed longer than one refresh, by the panel's own count, and where in the 150 pictures between
#                   two copies they came. The start's position is the same each time. On, the ring must be there, off it must not
#   times N GAME... LT4 without the power off. By turns off, on, and film = on with the position made eight days old: ms from the request to the first picture and to the sound, from Start to the menu
#                   and to the last save on the card. film: did the log say so, and how long after A did the game run. shots/ has the film twice
#   song N GAME...  KS4 and KS5. N times the state is kept, four seconds apart: pictures late within half a second of it, against the same half seconds in between. Then the song is played from Listen for
#                   ten seconds and left: the game's own files must have the same checksums and dates as before
# No power cut, no power off. Sound: only whether the card ran dry, by its own counter; a hitch in the tune itself needs an ear.
import sys; A = sys.argv; L = '/run/bird-lab/'; sys.argv = [A[0], A[1], '0']
s = open(L+'starts.py').read().split('KINDS =')[0]; assert s.count('menu = menu or fb') == 1; exec(s)
import gzip, hashlib, traceback
STATE = '/storage/bird-data/Bird/state/'; FILM, SONG = STATE+'last-time', STATE+'keep-song'; LOGFILE = '/storage/bird-data/Bird/log/stock-root-content-latest.log'; ROMS = '/storage/roms/'; SONGS = '/storage/media/LISTEN/Game songs/'; KEEP = L+'film-fix/'
step, rest = A[2], A[3:]; os.makedirs(L+'shots', exist_ok=True); note = lambda **o: print(json.dumps(o), file=open(out, 'a'), flush=True); SELECT, START, BTN_A = 314, 315, 305; ms = lambda a, b: round((b-a)*1000)
def word(f, on): open(f, 'w').write('on\n') if on else os.path.exists(f) and os.unlink(f)
def files(g): return [f for top in ('States', 'Saves') for d in glob.glob(f'/storage/bird-data/{top}/*/'+glob.escape(g)) for f in glob.glob(glob.escape(d)+'/**', recursive=True) if os.path.isfile(f)]
def sums(g): return {f: [hashlib.sha256(open(f, 'rb').read()).hexdigest(), os.stat(f).st_mtime_ns] for f in files(g)}
def position(g): f = [x for x in files(g) if x.endswith('.state.auto')]; assert len(f) == 1, f; return f[0]
def save(g):   # every file of the game as it is now, to start each run from the same place
    shutil.rmtree(KEEP+g, ignore_errors=True)
    for f in files(g): t = KEEP+g+f; os.makedirs(os.path.dirname(t), exist_ok=True); shutil.copy2(f, t)
def lay(g):
    for f in files(g): os.unlink(f)
    for d, _, n in os.walk(KEEP+g):
        for x in n: f = os.path.join(d, x); shutil.copy2(f, f[len(KEEP+g):])
def shot(name):
    f = L+'shots/'+name; sp.run([sys.executable, '-B', L+'grab.py', f], capture_output=True)
    if os.path.exists(f): gzip.open(f+'.gz', 'wb', 1).write(open(f, 'rb').read()); os.unlink(f)
def request(path, kind=1):
    for n, b in (('bird-launch-request', f'{kind}\nx\nG\n{path}\n'), ('bird-launch-action', '10\n')): open(P+n+'.lab', 'w').write(b); os.rename(P+n+'.lab', P+n)
    e = r(P+'initramfs-launcher.pid')
    if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e), signal.SIGTERM)
    else: sp.run(['systemctl', '--no-block', 'restart', 'essway'], timeout=20)
def settled(films=True): wait(lambda: not busy() and not claims() and menu() and not (films and glob.glob(P+'film-*')), 90, 'a save or a film stays'); time.sleep(1)
def start(path, kind=1, film=False):   # while a film shows, the game is silent, so its sound is not waited for
    gate(); w = Panel(None); w.start(); time.sleep(.3); t = now(); request(path, kind); o = {} if film else dict(sound=ms(t, wait(sounds, 60, 'no sound'))); q = now()
    while now()-q < 20 and not any(not p for _, _, p in w.rows): time.sleep(.004)
    w.go = False; w.join(2); o['picture'] = next((ms(t, x) for x, _, p in w.rows if not p), None); return o
def leave():
    key(SELECT, 1); time.sleep(.1); t = now(); key(START, 1); time.sleep(.1); key(START, 0); key(SELECT, 0); o = dict(menu=ms(t, wait(lambda: not os.path.exists(REC) and menu(), 40, 'no menu'))); o['saved'] = ms(t, wait(lambda: not claims(), 90, 'a save stays')); return o
class Late(threading.Thread):   # which buffer the panel shows at each of its own refreshes. A refresh this thread missed counts for nobody
    def __init__(s): super().__init__(daemon=True); s.go, s.held, s.new, s.n, s.missed, s.err = True, [], [], 0, 0, None; s.start()
    def run(s):
        try:
            f = os.open('/dev/dri/card1', os.O_RDWR | os.O_CLOEXEC); os.sched_setscheduler(0, os.SCHED_FIFO, os.sched_param(1))
            try: fcntl.ioctl(f, 0x641f)
            except OSError: pass
            a = (ctypes.c_uint32*8)(); b = bytearray(64); struct.pack_into('4Q', b, 0, 0, ctypes.addressof(a), 0, 0); struct.pack_into('4I', b, 32, 0, 8, 0, 0); fcntl.ioctl(f, 0xc04064a0, b); last = seq = None
            while s.go:
                v = bytearray(24); struct.pack_into('IIQ', v, 0, 1, 1, 0); fcntl.ioctl(f, 0xc018643a, v); q = struct.unpack_from('I', v, 4)[0]; t = now(); c = bytearray(104); struct.pack_into('I', c, 12, a[0]); fcntl.ioctl(f, 0xc06864a1, c); fb = struct.unpack_from('I', c, 16)[0]
                if seq is not None and q == seq+1:
                    if fb == last: s.held.append((t, s.n))
                    else: s.n += 1; s.new.append(t)
                elif seq is not None: s.missed += q-seq-1; s.n += q-seq-1
                last, seq = fb, q
            os.close(f)
        except Exception as x: s.err = repr(x)
def dry(): return r('/proc/asound/card0/pcm0p/sub0/status').split('\n')[0], re.findall(r'(?:xrun|avail_max)\S*\s*:\s*(\S+)', r('/proc/asound/card0/pcm0p/sub0/status'))
def first(g):   # a position and the game's own save, once
    for f in files(g): os.unlink(f)
    word(FILM, False); word(SONG, False); request(ROMS+g); wait(sounds, 60, 'no sound'); t = now()
    while now()-t < 30: key(START if int(now()-t) % 2 else BTN_A, 1); time.sleep(.1); [key(k, 0) for k in list(held)]; time.sleep(.9)
    shot('first-'+g.split('/')[0]); leave(); settled(); save(g)
def late(g):
    first(g); secs = float(os.environ.get('MINUTES', 5))*60
    for i, on in enumerate((0, 1, 1, 0)):
        settled(); lay(g); word(FILM, on); o = dict(step='late', game=g, on=on, run=i+1, heat=gate(), **start(ROMS+g)); time.sleep(26); assert os.path.exists(P+'recap') == bool(on), 'the ring'
        w = Late(); t = now(); time.sleep(secs); w.go = False; w.join(2); gaps = [b[0]-a[0] for a, b in zip(w.held, w.held[1:])]
        o.update(seconds=round(now()-t), pictures=w.n, late=len(w.held), at=[[round(x-t, 2), n % 150] for x, n in w.held][:400], missed=w.missed, err=w.err, sound=dry(), resumed='Resume applied' in r(LOGFILE)); o.update(leave()); note(**o)
def times(n, g):
    first(g); word(FILM, True); lay(g); request(ROMS+g); wait(sounds, 60, 'no sound'); time.sleep(45); leave(); settled(); f = glob.glob(glob.escape(position(g))+'.film'); assert f, 'no film was written'; save(g)   # with a film of some 18 pictures beside it
    for i in range(n):
        for way in (('off', 'on', 'film') if i % 2 == 0 else ('film', 'on', 'off')):
            settled(); lay(g); word(FILM, way != 'off'); p = position(g); way == 'film' and os.utime(p, (time.time()-8*86400,)*2); o = dict(step='times', game=g, way=way, round=i+1, **start(ROMS+g, film=way == 'film')); time.sleep(.3); o['said'] = 'Last time:' in r(LOGFILE)
            if way == 'film':
                if i == 0: shot(f'film-{g.split("/")[0]}-a'); time.sleep(1.5); shot(f'film-{g.split("/")[0]}-b')
                a = Late(); time.sleep(.5); t = now(); key(BTN_A, 1); time.sleep(.08); key(BTN_A, 0); time.sleep(1.5); a.go = False; a.join(2); o['game after A'] = next((ms(t, x) for x, y in zip(a.new, a.new[4:]) if x > t and y-x < .1), None); o['late_err'] = a.err   # five new pictures in a row: a film changes eight times a second
                if i == 0: time.sleep(1); shot(f'film-{g.split("/")[0]}-after')
            else: time.sleep(2)
            time.sleep(8); o['resumed'] = 'Resume applied' in r(LOGFILE); o.update(leave()); note(**o); assert o['said'] == (way == 'film'), (way, 'the film')
def song(n, g):
    first(g); lay(g); word(SONG, True); shutil.rmtree(SONGS, ignore_errors=True); o = dict(step='song', game=g, **start(ROMS+g)); time.sleep(26); w = Late(); kept = []; import socket; u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); before = dry()
    for i in range(n): time.sleep(2); kept.append(now()); u.sendto(b'STREAMING_TOGGLE', ('127.0.0.1', 55355)); time.sleep(2)
    w.go = False; w.join(2); near = lambda q: sum(q <= x < q+.5 for x, _ in w.held); o.update(kept=[near(q) for q in kept], between=[near(q-1) for q in kept], missed=w.missed, err=w.err, sound=[before, dry()]); shot('song-kept-'+g.split('/')[0])
    o.update(leave()); settled(); songs = sorted(glob.glob(SONGS+'*.song')); o['songs'] = [[os.path.basename(x), os.path.getsize(x)] for x in songs]; note(**o); assert len(songs) == n, songs
    word(SONG, True); had = sums(g); o = dict(step='song played', game=g, **start(songs[0], 6)); time.sleep(10); shot('song-plays-'+g.split('/')[0]); q = leave(); settled(); now_ = sums(g); o.update(q); o['changed'] = sorted(k for k in had.keys() | now_.keys() if had.get(k) != now_.get(k)); note(**o); assert not o['changed'], 'a song changed the game\'s files'
try:
    assert 'bird-shadow/Bird ' in open('/proc/self/mountinfo').read() and not os.path.exists(P+'player'), 'aside.sh first'; settled()
    n = 0 if step == 'late' else int(rest.pop(0)); assert rest and all(os.path.isfile(ROMS+g) for g in rest)
    for g in rest: assert 'bird-shadow' in next(l for l in open('/proc/self/mountinfo') if l.split()[4] == '/storage/bird-data/Saves'); late(g) if step == 'late' else times(n, g) if step == 'times' else song(n, g)
    note(end=step)
except BaseException: note(stopped=traceback.format_exc()[-1500:]); raise
finally:
    for k in list(held): key(k, 0)
    try: word(FILM, False); word(SONG, False)
    except OSError: pass
