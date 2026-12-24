# On the unit, under quiet.sh, shadow.sh on, nothing over the programs. argv: OUT RETROARCH SCOPE PLAN...   docs/POWER_OFF.md P5: two TERMs while RetroArch saves.
# PLAN = ARM:SYSTEM/FILE:STATES_FOLDER:GAP,GAP,...   ARM new = RETROARCH and SCOPE laid over the installed two, old = the installed ones. GAP = ms between the TERMs, 0 = only one.
# Every game goes on from fixture-SYSTEMFILE, plays 20 s (START, A now and then, the stick for 2 s, START again: the game pauses), TERM, GAP, TERM. The next launch is the Resume of this one, and one more launch closes each plan.
# A line a launch: exit = first TERM to the end of the process, menu, claims (no save waits any more), new = the state's time and sum changed, whole = every part of it and of the thumbnail unpacks,
# resume = mean difference (0 to 255) of the first picture after Resume and of the one 1.5 s later to the picture before the last exit, and to the one before that (what a lost save would show). Pictures: t-I-before, t-I-first, t-I-later.
import sys; A = sys.argv; H = A[0].rsplit('/', 1)[0]+'/' if '/' in A[0] else ''; sys.argv = [A[0], A[1], '0']; exec(open(H+'starts.py').read().split('KINDS =')[0]); import grab, gzip, hashlib, zlib; sys.path.insert(0, L); import axis
RA, SCOPE = A[2:4]; LOGS = '/storage/bird-data/Bird/log/'; BINDS = ((RA, '/usr/bin/retroarch'), (SCOPE, '/usr/bin/bird-scope')); on = []; GROUP = '/sys/fs/cgroup/system.slice/bird-save.scope/cgroup.procs'
def off():
    while on: wait(lambda: sp.run(['umount', on[-1]], capture_output=True).returncode == 0, 30, 'still in use'); on.pop()
def lay(arm):
    off()
    if arm == 'new':
        for a, b in BINDS: sp.run(['mount', '--bind', a, b], check=True); on.append(b)
def whole(f):
    d = open(f, 'rb').read()
    if d[:8] == b'\x89PNG\r\n\x1a\n':
        i, z = 8, b''
        while i < len(d):
            n, = struct.unpack_from('>I', d, i); k = d[i+4:i+8]; assert zlib.crc32(d[i+4:i+8+n]) == struct.unpack_from('>I', d, i+8+n)[0], 'png sum'; z += d[i+8:i+8+n] if k == b'IDAT' else b''; i += 12+n
        assert k == b'IEND', 'png has no end'; return len(zlib.decompress(z))
    if d[:6] != b'#RZIPv': return f'plain {len(d)}, {sum(not any(d[i:i+4096]) for i in range(0, len(d), 4096))} empty pages'
    total, = struct.unpack_from('<Q', d, 12); i, n = 20, 0
    while i < len(d): k, = struct.unpack_from('<I', d, i); n += len(zlib.decompress(d[i+4:i+4+k])); i += 4+k
    assert n == total and i == len(d), ('state is cut', n, total); return n
def pic(f): e = grab.grab(f); d = open(f, 'rb').read(); os.unlink(f); gzip.open(f+'.gz', 'wb', 1).write(d); i = d.index(b'\n'); h = json.loads(d[:i]); return raw(d[i+1:], h['pitch'], h['h'])
def raw(d, p, h): return b''.join(bytes(d[y*p:y*p+2880]) for y in range(4, h, 8))
def far(a, b): a, b = ([x for i in range(3) for x in v[i::16]] for v in (a, b)); return round(sum(abs(x-y) for x, y in zip(a, b))/min(len(a), len(b)), 1) if a and b else None
def files(d): return {os.path.basename(f): (os.stat(f).st_mtime_ns, hashlib.sha256(open(f, 'rb').read()).hexdigest()[:12], os.path.getsize(f)) for f in glob.glob(glob.escape(d)+'/*.state.auto*')}
def tap(c): key(c, 1); time.sleep(.1); key(c, 0)
k = 0
def one(arm, rel, d, gap, last):   # last = the picture before the last exit and the one before that
    global k; k += 1; o = dict(k=k, arm=arm, game=rel.split('/')[0], gap=gap, heat=gate()); wait(lambda: not busy() and not claims() and not r(GROUP) and not sounds(), 60, 'something is open'); a = files(d); w = Panel({}); w.start(); time.sleep(.3)
    for n, b in (('bird-launch-request', f'1\nx\nG\n/storage/roms/{rel}\n'), ('bird-launch-action', '10\n')): open(P+n+'.lab', 'w').write(b); os.rename(P+n+'.lab', P+n)
    e = r(P+'initramfs-launcher.pid')
    if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e), signal.SIGTERM)
    else: sp.run(['systemctl', '--no-block', 'restart', 'essway'], timeout=20)
    wait(lambda: re.search('^control_group=/', r(REC), re.M), 20, 'no session'); wait(sounds, 60, 'no sound'); q = now()
    while now()-q < 20 and not w.keep.get('p'): time.sleep(.01)
    time.sleep(1.5); later = pic(L+f't-{k}-later'); w.go = False; w.join(2); first = b''
    if w.keep.get('p'): x, p, h = w.keep['p']; first = raw(x, p, h); gzip.open(L+f't-{k}-first.gz', 'wb', 1).write((json.dumps(dict(w=720, h=h, pitch=p))+'\n').encode()+x)
    if last[0]: o['resume'] = dict(first=(far(first, last[0]), far(first, last[1])), later=(far(later, last[0]), far(later, last[1])))
    pid = int(sp.run(['pidof', 'retroarch'], capture_output=True, text=True).stdout.split()[0]); o['program'] = hashlib.sha256(open(f'/proc/{pid}/exe', 'rb').read()).hexdigest()[:12]
    if gap is not None:
        t = now(); tap(315); time.sleep(1); axis.hold(fd, 1, axis.get(fd, 1)[1]); time.sleep(2); axis.free(fd, 1)
        while now()-t < 18: tap(304); time.sleep(1.4)
        tap(315); time.sleep(1.5)
    here = pic(L+f't-{k}-before'); a = files(d); o['before'] = a; pf = os.pidfd_open(pid); t = now(); os.kill(pid, signal.SIGTERM); second = None
    if gap:
        time.sleep(max(0, t+gap/1000-now()))
        try: signal.pidfd_send_signal(pf, signal.SIGTERM); second = round((now()-t)*1000, 1)
        except ProcessLookupError: second = 'already gone'
    import select; select.select([pf], [], [], 30); o['exit'] = round((now()-t)*1000); o['second'] = second; os.close(pf)
    try:
        o['menu'] = round((wait(menu, 40, 'no menu')-t)*1000); o['claims'] = round((wait(lambda: not claims(), 40, 'a save waits')-t)*1000)
    except AssertionError as x: o['error'] = str(x)
    time.sleep(2.5); b = files(d); o['after'] = b; s = next((x for x in b if x.endswith('.auto')), None); o['new'] = bool(s) and a.get(s, (0, 0))[:2] != b[s][:2] and a.get(s, (0, 0))[1] != b[s][1]; o['whole'] = {}
    for x in b:
        try: o['whole'][x[-9:]] = whole(d+'/'+x)
        except Exception as e_: o['whole'][x[-9:]] = 'NOT WHOLE '+repr(e_)
    o['left'] = {c: sorted(os.listdir(c)) if os.path.isdir(c) else os.path.getsize(c) for c in claims()}; o['log'] = r(LOGS+'stock-root-content-latest.log').splitlines()[-12:]; o['result'] = next((x.split('result=')[1].split()[0] for x in o['log'] if 'session result=' in x), None); o['exitlog'] = r(LOGS+'content-exit-latest.log').splitlines()[-3:]
    for c in o['left']: os.rename(c, L+f'left-{k}-'+os.path.basename(c))   # ours, from memory: out of the way of the next game
    print(json.dumps(o), file=open(out, 'a')); time.sleep(2); return here
try:
    for plan in A[4:]:
        arm, rel, folder, gaps = plan.split(':'); d = S+folder+'/'+rel; f = L+'fixture-'+rel.split('/')[0]+os.path.basename(rel).rsplit('.', 1)[0]; lay(arm); shutil.rmtree(d, ignore_errors=True); os.makedirs(d); shutil.copyfile(f, d+'/'+os.path.basename(rel).rsplit('.', 1)[0]+'.state.auto'); last = (b'', b'')
        for g in [int(x) for x in gaps.split(',')]+[None]:
            if os.path.exists(L+'stop'): raise SystemExit('stopped')
            last = (one(arm, rel, d, g, last), last[0])
        off()
finally:
    for c in list(held): key(c, 0)
    axis.free(fd, 1); rec = r(REC)
    if rec: u, v = (re.search('^%s=(.*)' % x, rec, re.M)[1] for x in ('unit', 'invocation_id')); sp.run(['bird-scope', 'stop', u, v], capture_output=True, timeout=30)
    wait(lambda: not busy() and not claims() and not r(GROUP), 60, 'the last game stayed'); off()
