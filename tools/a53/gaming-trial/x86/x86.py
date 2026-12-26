# On the unit, under quiet.sh and ps.sh. x86.py OUT SECONDS ARM...   The port ZZBOX (LOVE 11.5 for x86-64) with box64-ARM laid over the installed one.
import os, sys, time, json, glob, subprocess as sp, hashlib, re, shutil
OUT, T, ARMS = sys.argv[1], float(sys.argv[2]), sys.argv[3:]; __file__ = '/run/bird-lab/closing.py'; exec(open(__file__).read().split('if sys.argv[1] ==')[0]); d = drive_py(); wait, tap, key, menu, busy, claims, r = (d[k] for k in ('wait', 'tap', 'key', 'menu', 'busy', 'claims', 'r'))
HOME = PORTS+'zzbox/'; W = os.environ.get('W', '64'); BOX = os.path.realpath('/usr/bin/box'+W); now = time.monotonic; sha = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest()[:8]
def laid(arm):
    while f' {BOX} ' in open('/proc/self/mountinfo').read(): sp.run(['umount', BOX], check=True)
    if arm: sp.run(['mount', '--bind', f'/run/bird-lab/box{W}-'+arm, BOX], check=True)
avail = lambda: int(re.search(r'MemAvailable: *(\d+)', r('/proc/meminfo'))[1])
def cpu(p): v = r(f'/proc/{p}/stat').rsplit(')', 1)[1].split(); return (int(v[11])+int(v[12]))/100
def threads(p): return {t.split('/')[-1]: (r(t+'/comm'), sum(int(x) for x in r(t+'/stat').rsplit(')', 1)[1].split()[11:13])/100) for t in glob.glob(f'/proc/{p}/task/*')}
try:
    d['recent']('ports/ZZBOX.sh' if W == '64' else 'ports/ZZBOX6.sh')
    for i, arm in enumerate(ARMS):
        wait(lambda: not busy() and not claims() and menu(), 60, 'open'); d['gate'](); laid(arm); time.sleep(2); number = f'{arm}-{i}-{int(time.time())}'; open(HOME+'number', 'w').write(number+'\n')
        for f in ('run.txt', 'save.bin', 'save.new', 'pic300.png', 'pic1200.png', 'pic100.raw', 'pic600.raw', 'log.txt'): os.path.exists(HOME+f) and os.unlink(HOME+f)
        o = dict(arm=arm, n=i); a0 = avail(); p = d['Panel'](None); p.fd = f = d['display'](); own = d['scanned'](f); t = now(); tap(305); first = None
        while now()-t < 60 and first is None:
            fb = d['scanned'](f)
            if fb and fb != own:
                try: m = p.maps.get(fb) or p.map(fb); z = b''.join(bytes(m[0][y*m[1]:y*m[1]+2880]) for y in range(6, 470, 40)); first = round((now()-t)*1000) if max(z[0::4]) > 40 or max(z[1::4]) > 40 or max(z[2::4]) > 40 else None
                except Exception as x: o['panel'] = repr(x)
            time.sleep(.002)
        [m[3].close() for m in p.maps.values() if not m[0].release()]; os.close(f); o['first_ms'] = first
        pid = [x.split('/')[2] for x in glob.glob('/proc/[0-9]*/exe') if os.path.exists(x) and os.path.basename(os.readlink(x)).startswith('box'+W)]; o['pids'] = len(pid)
        if not pid: o['log'] = open(HOME+'log.txt', errors='replace').read()[-1500:]; print(json.dumps(o), file=open(OUT, 'a'), flush=True); print(o, flush=True); busy() and d['leave'](); continue
        q = pid[0]; o['exe'] = sha(f'/proc/{q}/exe'); time.sleep(6); c0, h0, t0 = cpu(q), threads(q), now(); time.sleep(T); c1, h1, t1 = cpu(q), threads(q), now()
        o['cpu_percent'] = round((c1-c0)/(t1-t0)*100, 1); o['threads'] = sorted(([v[0], round((v[1]-h0.get(k, ('', 0))[1])/(t1-t0)*100, 1)] for k, v in h1.items() if v[1]-h0.get(k, ('', 0))[1] > .3), key=lambda x: -x[1])
        g = r(f'/proc/{q}/smaps_rollup'); o['mem'] = {k: int(re.search(k+r': *(\d+)', g)[1]) for k in ('Rss', 'Pss', 'Pss_Anon')}; o['avail_drop'] = a0-avail(); o['sound'] = 'RUNNING' in r('/proc/asound/card0/pcm0p/sub0/status'); o['heat'] = d['gate']()
        key(314, 1); time.sleep(.1); key(315, 1); t = now(); time.sleep(.1); key(315, 0); key(314, 0); wait(menu, 40, 'no menu'); o['menu_ms'] = round((now()-t)*1000); wait(lambda: not busy() and not claims(), 60, 'stayed'); o['gone_ms'] = round((now()-t)*1000)
        o['save_whole'] = os.path.exists(HOME+'save.bin') and open(HOME+'save.bin', 'rb').read() == b''.join(f'{number} piece {k}\n'.encode()*2000 for k in range(10)); o['left'] = [x for x in glob.glob('/proc/[0-9]*/exe') if os.path.exists(x) and os.path.basename(os.readlink(x)).startswith('box'+W)]
        k = f'/run/bird-lab/box/{W}-{i}-{arm}'; shutil.rmtree(k, ignore_errors=True); os.makedirs(k); [shutil.copy(HOME+x, k) for x in ('run.txt', 'pic300.png', 'pic1200.png', 'pic100.raw', 'pic600.raw', 'log.txt') if os.path.exists(HOME+x)]; o['pics'] = {x: sha(k+'/'+x) for x in sorted(os.listdir(k)) if x.startswith('pic')}
        o['run'] = open(HOME+'run.txt').read().split('\n')[:-1] if os.path.exists(HOME+'run.txt') else None; print(json.dumps(o), file=open(OUT, 'a'), flush=True); print(json.dumps(o)[:1500], flush=True)
finally: laid(None)
