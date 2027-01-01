# On the unit, shadow.sh on (saves, positions and logs in memory), nothing over the programs. argv: OUT N LABEL=SYSTEM/FILE[=PROGRAM,...]...   How long a game takes to start.
# Every game N times each way, by turns. system: the first start of its system, the game and the PROGRAMs (its core, or the emulator and its libraries) out of memory. new: only the
# game. again: all of it read before. Out means those files' own pages (posix_fadvise); for system also the pages of the packed SYSTEM file under them, or the core would only be unpacked
# again and not read. A start is fresh: the position of the last one is deleted, or put back with RESUME=1 (the first launch then only makes one). LOOK=1: one more start each, not for timing, that keeps the pictures at `buffer` and `picture`.
# From the launch request, ms: session = the game's own scope is up, buffer = the panel scans out a buffer that is not the menu's, picture = the first of those that is not
# one plain color, sound = the sound card runs. leave = Select + Start down to the menu's process. cached, core = share of the game and of the PROGRAMs in memory just before the request.
import ctypes, fcntl, glob, json, mmap, os, re, shutil, signal, struct, subprocess as sp, sys, threading, time, zlib
P = '/run/bird/'; REC = P+'content-session.pid'; L = os.path.dirname(os.path.abspath(__file__))+'/'; S = '/storage/bird-data/States/'; signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))
out, N = sys.argv[1], int(sys.argv[2]); jobs = [(x.split('=')+[''])[:3] for x in sys.argv[3:]]; RESUME, LOOK = os.environ.get('RESUME'), os.environ.get('LOOK'); now = time.monotonic; held = set()
def r(p, d=''):
    try: return open(p, errors='replace').read().strip()
    except OSError: return d
assert f' {S[:-1]} ' in ''.join(l for l in open('/proc/self/mountinfo') if 'bird-shadow' in l), 'the card is not covered'
pad = next(e for e in glob.glob('/sys/class/input/event*') if r(e+'/device/name') == 'H700 Gamepad'); fd = os.open('/dev/input/'+os.path.basename(pad), os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC); MINE = open(L+'mine.log', 'a', buffering=1)
def key(c, v): MINE.write(f'{now():.4f} {c} {v}\n'); os.write(fd, struct.pack('=qqHHi', 0, 0, 1, c, v)+struct.pack('=qqHHi', 0, 0, 0, 0, 0)); held.add(c) if v else held.discard(c)
def gate():
    t = max(int(r(f'/sys/class/thermal/thermal_zone{i}/temp', '99999')) for i in range(4)); assert t < 70000 and 20 <= int(r('/sys/class/power_supply/battery/capacity', '0')) <= int(os.environ.get('FULL', 70)), ('gate', t); return t   # FULL: for a run that charges nothing and only counts closing
def wait(f, s, why):
    t = now()
    while not f(): assert now()-t < s, why; time.sleep(.004)
    return now()
libc = ctypes.CDLL(None, use_errno=True); libc.mmap.restype = ctypes.c_void_p; libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_long]; libc.mincore.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_char_p]; libc.munmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
def cached(f):
    n = os.path.getsize(f); h = os.open(f, os.O_RDONLY); a = libc.mmap(None, n, 1, 1, h, 0); v = ctypes.create_string_buffer((n+4095)//4096); e = libc.mincore(a, n, v); libc.munmap(a, n); os.close(h); assert e == 0; return round(100*sum(x & 1 for x in v.raw)/len(v.raw))
def cache(f, warm):
    h = os.open(f, os.O_RDONLY)
    if warm:
        while os.read(h, 1 << 20): pass
    else: os.posix_fadvise(h, 0, 0, os.POSIX_FADV_DONTNEED)
    os.close(h)
class Panel(threading.Thread):   # each refresh: which buffer the panel scans out, and whether it holds one plain color
    def __init__(s, keep): super().__init__(daemon=True); s.keep, s.rows, s.maps, s.go, s.err = keep, [], {}, True, None
    def run(s):
        try:
            s.fd = f = os.open('/dev/dri/card1', os.O_RDWR | os.O_CLOEXEC); a = (ctypes.c_uint32*8)(); b = bytearray(64); struct.pack_into('4Q', b, 0, 0, ctypes.addressof(a), 0, 0); struct.pack_into('4I', b, 32, 0, 8, 0, 0)
            try: fcntl.ioctl(f, 0x641f)   # not the master
            except OSError: pass
            fcntl.ioctl(f, 0xc04064a0, b); last = None; menu = None; shown = 0
            while s.go:
                v = bytearray(24); struct.pack_into('IIQ', v, 0, 1, 1, 0)
                try: fcntl.ioctl(f, 0xc018643a, v)
                except OSError: time.sleep(.016)   # no refresh while the panel changes hands
                t = now(); c = bytearray(104); struct.pack_into('I', c, 12, a[0]); fcntl.ioctl(f, 0xc06864a1, c); fb = struct.unpack_from('I', c, 16)[0]
                if not fb: continue
                menu = menu or fb; m = s.maps.get(fb) or s.map(fb)
                if fb == menu or shown > 60 or len(s.rows) > 1200: continue   # 60 pictures; plain frames don't count, a game may start with seconds of black
                # Compare the left half of each sampled row, excluding any pitch padding.
                end = m[4]//2*4
                z = b''.join(m[0][y*m[1]:y*m[1]+end] for y in range(6, m[2]-6, 24)); q = zlib.crc32(z)
                if (fb, q) == last: continue
                last = fb, q; c = [z[i::4] for i in range(3)]; plain = all(max(x)-min(x) < 24 for x in c); s.rows.append((t, fb, plain)); shown += not plain
                for k, want in (('b', len(s.rows) == 1), ('p', not plain)):
                    if s.keep is not None and want and k not in s.keep: s.keep[k] = bytes(m[0][:m[1]*m[2]]), m[1], m[2], m[4]
        except Exception as x: s.err = repr(x)
        finally: [m[3].close() for m in s.maps.values() if not m[0].release()]; os.close(s.fd)
    def center(s, fb):
        data, pitch, h, _, width = s.maps.get(fb) or s.map(fb)
        at = h//2*pitch + width//2*4
        return bytes(data[at:at+3])
    def map(s, fb):
        g = bytearray(104); struct.pack_into('I', g, 0, fb); fcntl.ioctl(s.fd, 0xc06864ce, g); width, h = struct.unpack_from('II', g, 4); hd, pitch, off = (struct.unpack_from('I', g, x)[0] for x in (20, 36, 52)); p = bytearray(12); struct.pack_into('IIi', p, 0, hd, 0x80000, -1); fcntl.ioctl(s.fd, 0xc00c642d, p); d = struct.unpack_from('i', p, 8)[0]
        mm = mmap.mmap(d, os.lseek(d, 0, 2), mmap.MAP_SHARED, mmap.PROT_READ); os.close(d); fcntl.ioctl(s.fd, 0x40086409, struct.pack('II', hd, 0)); s.maps[fb] = (memoryview(mm)[off:], pitch, h, mm, width); return s.maps[fb]
busy = lambda: os.path.exists(REC) or glob.glob(P+'content-runner-*.state')
claims = lambda: glob.glob(P+'unsaved-*')+glob.glob(P+'done-*')+glob.glob(P+'saving-*')
def sounds():   # a stream that isn't the menu's own (bird-chime keeps the output open from build 22 on)
    o = sp.run(['pactl', 'list', 'sink-inputs'], env=dict(os.environ, XDG_RUNTIME_DIR='/var/run/0-runtime-dir'), capture_output=True, text=True).stdout
    return any('Corked: no' in b and 'bird-chime' not in b for b in o.split('Sink Input #')[1:])
menu = lambda: [p for p in glob.glob('/proc/[0-9]*') if r(p+'/comm') == 'bird-launcher']
def once(label, rel, progs, kind):
    f = '/storage/roms/'+rel; find = lambda: glob.glob(S+'*/'+glob.escape(rel)+'/*.state.auto*'); fix = L+'fix-'+label; o = dict(label=label, kind=kind, mb=round(os.path.getsize(f)/1e6, 1), heat=gate()); assert not busy() and not claims() and not sounds(), 'something is open'
    if kind != 'make':
        for x in find(): os.unlink(x)
        if RESUME: shutil.copytree(fix, S, dirs_exist_ok=True)
    progs = [x for x in progs.split(',') if x]; cache(f, kind in ('again', 'make'))
    for x in progs: cache(x, kind != 'system')
    if kind == 'system': cache('/flash/SYSTEM', False)
    time.sleep(1); o['cached'] = cached(f); o['core'] = [cached(x) for x in progs]; o['packed'] = cached('/flash/SYSTEM'); o['zip'] = f.endswith('.zip'); w = Panel({} if LOOK else None); w.start(); time.sleep(.3); t0 = now(); o['mono'] = round(t0*1000, 1)
    for n, b in (('bird-launch-request', f'1\nx\nG\n{f}\n'), ('bird-launch-action', '10\n')): open(P+n+'.lab', 'w').write(b); os.rename(P+n+'.lab', P+n)
    e = r(P+'initramfs-launcher.pid')   # only the first start after a boot has one
    if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e), signal.SIGTERM); o['by'] = 'menu'
    else: sp.run(['systemctl', '--no-block', 'restart', 'essway'], timeout=20); o['by'] = 'service'
    ms = lambda t: round((t-t0)*1000)
    try:
        o['session'] = ms(wait(lambda: re.search('^control_group=/', r(REC), re.M), 20, 'no session')); o['sound'] = ms(wait(sounds, 60, 'no sound')); q = now()
        while now()-q < 45 and not any(not p for _, _, p in w.rows): time.sleep(.02)
        time.sleep(3); w.go = False; w.join(2); o['panel'] = w.err
        if w.rows: o['buffer'] = ms(w.rows[0][0]); o['picture'] = next((ms(t) for t, _, p in w.rows if not p), None); o['first'] = [(ms(t), b, p) for t, b, p in w.rows[:12]]
        for k in 'bp':
            if LOOK and w.keep.get(k): d, p, h, width = w.keep[k]; open(L+f'look-{label}-{k}', 'wb').write((json.dumps(dict(w=width, h=h, pitch=p))+'\n').encode()+d)
        t = now(); key(314, 1); time.sleep(.1); t = now(); key(315, 1); time.sleep(.1); key(315, 0); key(314, 0); wait(lambda: not os.path.exists(REC), 15, 'it did not leave'); o['leave'] = round((wait(menu, 25, 'no menu')-t)*1000)
    except BaseException as x: o['error'] = repr(x)
    finally:
        w.go = False
        for c in list(held): key(c, 0)
        rec = r(REC)
        if rec: u, v = (re.search('^%s=(.*)' % k, rec, re.M)[1] for k in ('unit', 'invocation_id')); o['stopped'] = True; sp.run(['bird-scope', 'stop', u, v], capture_output=True, timeout=30)
        wait(lambda: not busy() and not claims(), 60, 'the last game stayed'); wait(lambda: not sounds(), 20, 'the sound stayed')
    if kind == 'make' and RESUME:
        for x in find(): d = fix+'/'+os.path.relpath(x, S); os.makedirs(os.path.dirname(d), exist_ok=True); shutil.copyfile(x, d)
        assert os.path.isdir(fix), 'no position to go on from'
    print(json.dumps(o), file=open(out, 'a')); time.sleep(2); return 'error' not in o
KINDS = ('system', 'new', 'again')
for label, rel, progs in jobs:
    if RESUME or LOOK:
        if not once(label, rel, progs, 'make'): continue
    for i in range(N):
        for k in KINDS[i % 3:]+KINDS[:i % 3]:
            if progs or k != 'system': once(label, rel, progs, k)
