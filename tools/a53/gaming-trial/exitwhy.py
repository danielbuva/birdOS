# On the unit, under quiet.sh, shadow.sh on, nothing over the programs. argv: OUT ARCADE_GAME GAMEBOY_GAME WAY...   docs/RETURN_PATH.md "Needs C", 10: where an arcade game's 160 ms at the end go.
# WAY = A arcade as installed, C arcade without the video thread and with 2 pictures, D Game Boy with the thread and 3, E Game Boy as installed (the 121 ms were measured on another unit): five ways out each, by
# bird-return-latency.py's DEVICE_PROBE, saved here as probe-return.py. sample = one more way out of each game with every thread recorded (sched.c, STAY=1: ex-1, ex-2).
import sys; A = sys.argv; H = A[0].rsplit('/', 1)[0]+'/' if '/' in A[0] else ''; sys.argv = [A[0], A[1], '0']; exec(open(H+'starts.py').read().split('KINDS =')[0]); T = open(H+'exits.py').read(); full = lambda g: '/storage/roms/'+g; exec(T[T.index('def go('):T.index('def by_hand')])
GROUP = '/sys/fs/cgroup/system.slice/bird-save.scope/cgroup.procs'; MARK = P+'bird-first-frame-ready'
class Fb(threading.Thread):   # which buffer the panel scans out, once a refresh
    def __init__(s): super().__init__(daemon=True); s.rows = []; s.go = True; s.start()
    def run(s):
        f = os.open('/dev/dri/card1', os.O_RDWR | os.O_CLOEXEC); a = (ctypes.c_uint32*8)(); b = bytearray(64); struct.pack_into('4Q', b, 0, 0, ctypes.addressof(a), 0, 0); struct.pack_into('4I', b, 32, 0, 8, 0, 0)
        try: fcntl.ioctl(f, 0x641f)
        except OSError: pass
        fcntl.ioctl(f, 0xc04064a0, b)
        while s.go:
            v = bytearray(24); struct.pack_into('IIQ', v, 0, 1, 1, 0)
            try: fcntl.ioctl(f, 0xc018643a, v)
            except OSError: time.sleep(.004)
            c = bytearray(104); struct.pack_into('I', c, 12, a[0]); fcntl.ioctl(f, 0xc06864a1, c); x = struct.unpack_from('I', c, 16)[0]
            if not s.rows or s.rows[-1][1] != x: s.rows.append((now(), x))
        os.close(f)
def one(i, g, how):
    wait(lambda: not busy() and not claims() and not r(GROUP), 60, 'something is open'); o = dict(i=i, game=A[2:4].index(g), how=how, heat=gate(), **go(g)); time.sleep(8); pid = sp.run(['pidof', 'retroarch'], capture_output=True, text=True).stdout.split()[0]
    o['maps'] = [l for l in r(f'/proc/{pid}/maps').splitlines() if ' r-x' in l]; o['status'] = [l for l in r(f'/proc/{pid}/status').splitlines() if l[:5] in ('VmRSS', 'VmSiz', 'VmPTE', 'Threa')]; o['pid'] = int(pid); o['names'] = {x.split('/')[-2]: r(x) for x in glob.glob(f'/proc/{pid}/task/*/comm')}; q = None
    if how == 'sampled': f = open(L+f'ex-{i}.txt', 'w'); q = sp.Popen([L+'sched', pid, '3'], stdout=f, env=dict(os.environ, STAY='1')); time.sleep(.5)
    if how == 'calls': q = sp.Popen([L+'sctrace', pid, L+f'sc-{i}.txt'], stderr=sp.PIPE, text=True); o['traced'] = q.stderr.readline(); time.sleep(.5)
    w = Fb(); time.sleep(.1); m0 = os.stat(MARK).st_mtime_ns if os.path.exists(MARK) else 0; key(314, 1); time.sleep(.1); t = now(); o['press'] = t; key(315, 1); held_ = [(.1, 315), (.12, 314)]; done = {}; c = {}
    look = dict(gone=lambda: not os.path.exists(f'/proc/{pid}/exe') or r(f'/proc/{pid}/stat').rpartition(')')[2][1:2] in 'ZX', menu=menu, frame=lambda: os.path.exists(MARK) and os.stat(MARK).st_mtime_ns != m0, session=lambda: not os.path.exists(REC))
    while now()-t < 6 and (len(done) < 4 or held_):
        if held_ and now()-t > held_[0][0]: key(held_.pop(0)[1], 0)
        for k, f_ in look.items():
            if k not in done and f_(): done[k] = round((now()-t)*1000, 1)
        for d in claims():
            for f_ in glob.glob(d+'/*'):
                try: c[os.path.basename(f_)] = os.path.getsize(f_)
                except OSError: pass
        time.sleep(.001)
    o.update(done); o['copies'] = c; time.sleep(1); w.go = False; w.join(2); o['buffers'] = [(round((x-t)*1000, 1), y) for x, y in w.rows]; o['save'] = round((wait(lambda: not claims(), 60, 'the save stayed')-t)*1000); wait(lambda: not r(GROUP), 60, 'the group stayed')
    if q: q.wait(30); how == 'sampled' and f.close()
    o['after'] = {x.split('/')[2]: r(x) for x in glob.glob('/proc/[0-9]*/comm')}; how != 'plain' and sp.run(['gzip', '-f', L+(f'ex-{i}.txt' if how == 'sampled' else f'sc-{i}.txt')]); os.sync(); print(json.dumps(o), file=open(out, 'a')); time.sleep(3)
def arm(name, g, over, n=5):   # n ways out by bird-return-latency.py's own probe (probe-return.py): it ends each game 8 s after its start, this only starts them
    cfg = over and f"/storage/.config/retroarch/config/{over[0]}/{os.path.basename(g).rsplit('.', 1)[0]}.cfg"
    if cfg: assert not os.path.exists(cfg), cfg; os.makedirs(os.path.dirname(cfg), exist_ok=True); open(cfg, 'w').write('video_threaded = "%s"\nvideo_max_swapchain_images = "%s"\n' % over[1:])
    q = None
    try:
        idle(); q = sp.Popen([sys.executable, '-u', '-B', L+'probe-return.py', str(n), '8'], stdout=sp.PIPE, text=True)
        for x in q.stdout:
            o = json.loads(x); o.update(arm=name); print(json.dumps(o), file=open(out, 'a'))
            if o['kind'] == 'done': break
            if o['kind'] == 'ready' or o['kind'] == 'return' and o['index'] < n-1:
                if os.path.exists(L+'stop'): raise SystemExit('stopped')
                idle(); time.sleep(3); go(g)
            elif o['kind'] == 'session' and cfg: time.sleep(4); print(json.dumps(dict(arm=name, kind='queue', images=[l for l in r('/var/log/exec.log').splitlines() if re.search('swapchain|threaded|[Oo]verride', l)][-3:])), file=open(out, 'a'))
    finally: q and q.kill(); cfg and os.unlink(cfg)
idle = lambda: wait(lambda: not busy() and not claims() and not r(GROUP) and not sounds(), 60, 'something is open')
try:
    arcade, gb = A[2:4]; WAYS = dict(A=(arcade, None), C=(arcade, ('FinalBurn Neo', 'false', 2)), D=(gb, ('Gambatte', 'true', 3)), E=(gb, None))
    for w in A[4:]: arm(w, *WAYS[w]) if w in WAYS else [one(1, arcade, 'sampled'), one(2, gb, 'sampled')]
finally:
    for c in list(held): key(c, 0)
    rec = r(REC)
    if rec: u, v = (re.search('^%s=(.*)' % k, rec, re.M)[1] for k in ('unit', 'invocation_id')); sp.run(['bird-scope', 'stop', u, v], capture_output=True, timeout=30)
    wait(lambda: not busy() and not claims() and not r(GROUP), 60, 'the last game stayed')
