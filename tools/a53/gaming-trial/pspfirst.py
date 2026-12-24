# On the unit, under quiet.sh, lab.sh and shadow.sh on, `steps` beside it. argv: OUT PROGRAM ASSETS GAME   What the first PSP start after a restart reads, and what having it in memory is worth.
# The menu has to stand on GAME (firsts.py's rule), for 1.
# 1. One start of PROGRAM with `steps` on the supervisor (three times slower): first-files.txt lists every file that bird-kiosk and what it starts open, in order: ms from the request, who, bytes, path; `buffer` and `picture` are lines in it.
#    first-maps.txt: what both have mapped at the first picture.  2. The installed program, all of those files that lie in SYSTEM, the assets, SYSTEM's own pages and the game dropped (posix_fadvise, file by file): cold = a start then,
#    ahead = the list read again completely, then the start. By turns, 3 each, and 2 warm ones at the end. first-blocks.txt: which 128 KiB blocks of each file were in memory after the first cold start (and how many of its pages).
import sys; A = sys.argv; sys.argv = [A[0], A[1], '0']; exec(open(A[0].rsplit('/', 1)[0]+'/starts.py' if '/' in A[0] else 'starts.py').read().split('KINDS =')[0])
prog, assets, game = A[2:5]; G = '/storage/roms/PSP/'+game; C = '/storage/.config/ppsspp'; mounts = []; EXE = '/usr/bin/ppsspp'
def vector(f):
    n = os.path.getsize(f); h = os.open(f, os.O_RDONLY); a = libc.mmap(None, n, 1, 1, h, 0); v = ctypes.create_string_buffer((n+4095)//4096); libc.mincore(a, n, v); libc.munmap(a, n); os.close(h); return [x & 1 for x in v.raw[:(n+4095)//4096]]
def pid(name): return next((p for p in glob.glob('/proc/[0-9]*') if os.path.exists(p+'/exe') and os.path.basename(os.readlink(p+'/exe')) in name), None)
def start(way, trace=False):
    wait(lambda: not busy() and not claims() and not sounds(), 60, 'something is open'); o = dict(way=way, heat=gate()); time.sleep(1)
    o['before'] = round(sum(sum(vector(f)) for f in FILES)*4/1024, 1); o['packed'] = cached('/flash/SYSTEM'); o['game'] = cached(G); k = None; m = {}
    if trace: k = sp.Popen([L+'steps', sp.check_output(['pidof', 'supervisor.sh'], text=True).split()[0], '14'], stdout=open(L+'steps.txt', 'w'), stderr=sp.PIPE, text=True)
    w = Panel(None); w.start(); time.sleep(.4); t0 = now(); o['mono'] = round(t0*1000, 1); ms = lambda t: round((t-t0)*1000)
    if trace: key(305, 1); time.sleep(.1); key(305, 0)   # the menu stands on GAME: only its own way keeps the supervisor that steps watches
    else:
        for n, b in (('bird-launch-request', f'1\nx\nG\n{G}\n'), ('bird-launch-action', '10\n')): open(P+n+'.lab', 'w').write(b); os.rename(P+n+'.lab', P+n)
        sp.run(['systemctl', '--no-block', 'restart', 'essway'], timeout=20)
    try:
        o['session'] = ms(wait(lambda: re.search('^control_group=/', r(REC), re.M), 20, 'no session')); o['sound'] = ms(wait(sounds, 60, 'no sound')); q = now()
        while now()-q < 45 and not any(not p for _, _, p in w.rows): time.sleep(.02)
        for n in ('bird-kiosk', 'ppsspp'):
            p = pid((n, os.path.basename(prog))); m[n] = sorted({x.split(None, 5)[5] for x in r((p or '/none')+'/maps').splitlines() if len(x.split(None, 5)) == 6 and x.split(None, 5)[5][0] == '/'})
        if k: o['zero'] = k.communicate(timeout=60)[1].strip()
        else: time.sleep(3)
        w.go = False; w.join(2); o['panel'] = w.err; o['buffer'] = ms(w.rows[0][0]) if w.rows else None; o['picture'] = next((ms(t) for t, _, p in w.rows if not p), None)
        if way == 'cold' and not os.path.exists(L+'first-blocks.txt'):
            with open(L+'first-blocks.txt', 'w') as f:
                for x in FILES: v = vector(x); print(x, os.path.getsize(x), f'{sum(v)}/{len(v)} pages', 'blocks', *sorted({i//32 for i, y in enumerate(v) if y}), file=f)
    except BaseException as x: o['error'] = repr(x)
    finally:
        w.go = False
        if k and k.poll() is None: k.terminate(); k.wait(20)
        if os.path.exists(REC): key(314, 1); time.sleep(.1); key(315, 1); time.sleep(.1); key(315, 0); key(314, 0)
        for c in list(held): key(c, 0)
        wait(lambda: not busy() and not claims() and menu(), 60, 'the game stayed'); wait(lambda: not sounds(), 20, 'the sound stayed'); print(json.dumps(o), file=open(out, 'a')); assert 'error' not in o, o['error']
    return o, m
def real(p): return os.path.realpath('/usr'+p if p.startswith('/lib') and not os.path.exists(p) else p)
FILES = []
try:
    for a, b in ((prog, EXE), (assets, C+'/assets')): sp.run(['mount', '--bind', a, b], check=True); mounts.append(b)
    o, m = start('trace', True); seen = {}; rows = []; z = float(o['zero'].split()[2])-o['mono']
    for l in open(L+'steps.txt', errors='replace'):
        x = re.match(r'(\S+) (\d+) (.+?) (?:openat|execve) "([^"]+)".* = (-?\d+)', l)
        if x and int(x[5]) >= 0: rows.append((float(x[1])+z, x[3], x[4]))
    for n in m: rows += [(9e6, 'map:'+n, p) for p in m[n]]
    with open(L+'first-files.txt', 'w') as f:
        marks = sorted((o[k], k) for k in ('session', 'buffer', 'sound', 'picture') if o.get(k) is not None)
        for t, who, p in rows:
            while marks and marks[0][0] <= t: print(f'{marks[0][0]} == {marks.pop(0)[1]}', file=f)
            q = real(p)
            if q in seen or not os.path.isfile(q) or q.startswith(('/proc', '/sys', '/dev', '/run', '/tmp')): continue
            seen[q] = who; print(f'{t:.0f} {who} {os.path.getsize(q)} {"GAME" if q == G else q}', file=f)
    json.dump(m, open(L+'first-maps.txt', 'w'), indent=0)
    while mounts: wait(lambda: sp.run(['umount', mounts[-1]], capture_output=True).returncode == 0, 30, 'still in use'); mounts.pop()
    FILES = [q for q in seen if (q.startswith('/usr/') or q.startswith(C+'/assets/')) and os.path.isfile(q) and os.path.getsize(q)]; FILES += [x for x in (EXE, '/usr/bin/bird-kiosk') if x not in FILES and os.path.isfile(x)]
    for i, way in enumerate(('cold', 'ahead', 'ahead', 'cold', 'cold', 'ahead', 'warm', 'warm')):
        if way != 'warm':
            for f in FILES+['/flash/SYSTEM', G]: cache(f, False)
        if way == 'ahead': t = now(); [cache(f, True) for f in FILES]; print(json.dumps(dict(read_ms=round((now()-t)*1000), mb=round(sum(map(os.path.getsize, FILES))/1e6, 1))), file=open(out, 'a'))
        start(way)
finally:
    while mounts: wait(lambda: sp.run(['umount', mounts[-1]], capture_output=True).returncode == 0, 30, 'still in use'); mounts.pop()
