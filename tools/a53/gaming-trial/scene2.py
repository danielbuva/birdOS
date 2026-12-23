# Runs on B from stdin with argv: LABEL KIND FOLDER/FILE WARM SECONDS. Keeps results in memory, prints one JSON line.
import glob, json, os, re, signal, socket, struct, subprocess as sp, sys, time
signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))
label, kind, rel, warm, secs = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), int(sys.argv[5])
P = '/run/bird/'; REC = P + 'content-session.pid'; POL = '/sys/devices/system/cpu/cpufreq/policy0/'; GPU = '/sys/class/devfreq/1800000.gpu/'
PROF = '/sys/bus/platform/devices/1800000.gpu/profiling'; BAT = '/sys/class/power_supply/battery/'; USB = '/sys/class/power_supply/axp20x-usb/'
def r(p, d=''):
    try:
        with open(p, errors='replace') as f: return f.read().strip()
    except OSError: return d
def note(*a): print(*a, file=sys.stderr, flush=True)
boot = lambda: time.clock_gettime(time.CLOCK_BOOTTIME)
def power(): return dict(status=r(BAT+'status'), soc=int(r(BAT+'capacity','-1')), mv=int(r(BAT+'voltage_now','0'))/1000, ma_raw=int(r(BAT+'current_now','0'))/1000, bh=r(BAT+'health'), usb=r(USB+'online'), uh=r(USB+'health'), usb_mv=int(r(USB+'voltage_now','0'))/1000)
def temps(): return [int(r(f'/sys/class/thermal/thermal_zone{i}/temp','0'))/1000 for i in range(4)]
HOT = 85.0
def gate():
    p, t = power(), temps()
    if not (p['soc'] >= 20 and p['bh'] == p['uh'] == 'Good' and p['usb'] == '1' and 3400 < p['mv'] < 4250 and 4700 < p['usb_mv'] < 5300 and max(t) < HOT): raise RuntimeError('safety gate %s %s' % (p, t))
    return p, t
pad = next(e for e in glob.glob('/sys/class/input/event*') if r(e+'/device/name') == 'H700 Gamepad')
padfd = os.open('/dev/input/' + os.path.basename(pad), os.O_RDWR | os.O_CLOEXEC | os.O_NONBLOCK)
def key(code, down): os.write(padfd, struct.pack('=qqHHi', 0, 0, 1, code, down) + struct.pack('=qqHHi', 0, 0, 0, 0, 0))
START, SOUTH, EAST, UP, DOWN, LEFT, RIGHT = 315, 304, 305, 544, 545, 546, 547
held = {}
def press(code, t, dur=0.1): key(code, 1); held[code] = t + dur
def release(t, force=False):
    for c in [c for c, e in held.items() if force or t >= e]: key(c, 0); del held[c]
HZ = os.sysconf('SC_CLK_TCK')
def threads(pids):
    out = {}
    for pid in pids:
        try: names = os.listdir(f'/proc/{pid}/task')
        except OSError: continue
        for t in names:
            s = r(f'/proc/{pid}/task/{t}/stat')
            if not s: continue
            b = s.rsplit(')', 1); f = b[1].split(); st = r(f'/proc/{pid}/task/{t}/status')
            v = re.search(r'^voluntary_ctxt_switches:\s+(\d+)', st, re.M); n = re.search(r'^nonvoluntary_ctxt_switches:\s+(\d+)', st, re.M)
            out[pid, int(t)] = (b[0].split('(', 1)[1], int(f[11]), int(f[12]), int(f[36]), int(f[37]), int(v[1]) if v else 0, int(n[1]) if n else 0, int(f[38]))
    return out
def cpus(): return [[int(x) for x in l.split()[1:9]] for l in r('/proc/stat').splitlines() if re.match(r'cpu\d', l)]
def scalar(k): return int(re.search(r'^%s (\d+)' % k, r('/proc/stat'), re.M)[1])
def irqs():
    out = {}
    for l in r('/proc/interrupts').splitlines()[1:]:
        f = l.split(); n = [int(x) for x in f[1:5] if x.isdigit()]
        if n: out[f[0].rstrip(':') + ' ' + ' '.join(f[5:] if f[0].startswith('IPI') else f[-1:])] = n
    return out
def drm(pids):
    best = {}
    for pid in pids:
        for f in glob.glob(f'/proc/{pid}/fdinfo/*'):
            t = r(f)
            if 'drm-driver:\tpanfrost' in t:
                d = dict(l.split(':', 1) for l in t.splitlines() if ':' in l); best[pid, d.get('drm-client-id', '').strip()] = {k: d[k].strip() for k in d if k.startswith('drm-')}
    return {f'{a}/{b}': v for (a, b), v in best.items()}
def pss(pids):
    o = {}
    for p in pids:
        m = re.search(r'^Pss:\s+(\d+)', r(f'/proc/{p}/smaps_rollup'), re.M)
        if m: o[r(f'/proc/{p}/comm') + ':' + str(p)] = int(m[1])
    return o
def tis(p): return {l.split()[0]: int(l.split()[1]) for l in r(p).splitlines()}
def gtis():
    return {re.match(r'\*?\s*(\d+):', l)[1]: int(l.split()[-1]) for l in r(GPU+'trans_stat').splitlines() if re.match(r'\*?\s*\d+:', l)}
def runner(): return glob.glob(P + 'content-runner-*.state')
res = dict(label=label, rel=rel, boot_id=r('/proc/sys/kernel/random/boot_id'), gov_before=r(POL+'scaling_governor'), gpu_gov=r(GPU+'governor'), gate_before=gate(), prof_before=r(PROF))
assert not runner() and not os.path.exists(REC), 'content already running'
MATCH = os.environ.get('MATCH'); slot = None
path = '/storage/roms/' + rel; assert os.path.isfile(path)
def sh(c, t=20): return sp.run(c, shell=True, text=True, capture_output=True, errors='replace', timeout=t).stdout
unit = inv = None
try:
    if MATCH:
        name = os.path.basename(rel).rsplit('.', 1)[0]; auto = glob.glob(f'/storage/bird-data/States/*_p2_s1/{rel}/{name}.state.auto'); assert len(auto) == 1, auto
        assert not os.path.exists(auto[0][:-5]), 'a slot state exists'; fix = '/run/bird-lab/fixture-'+rel.split('/')[0]+name
        data = open(fix if os.path.exists(fix) else auto[0], 'rb').read(); slot = auto[0][:-5]; open(slot, 'wb').write(data)
    if res['prof_before'] == '0': open(PROF, 'w').write('1')
    res['prof_during'] = r(PROF)
    for n, body in (('bird-launch-request', f'{kind}\nx\n{label}\n{path}\n'), ('bird-launch-action', '10\n')):
        open(P+n+'.lab', 'w').write(body); os.rename(P+n+'.lab', P+n)
    e = r(P+'initramfs-launcher.pid')
    t0 = boot()
    if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e), signal.SIGTERM); res['handoff'] = 'early'
    else: sp.run(['systemctl', 'restart', 'essway'], timeout=20); res['handoff'] = 'essway'
    while not re.search(r'^control_group=/', r(REC), re.M):
        if boot() - t0 > 40: raise RuntimeError('no session record: ' + sh('tail -5 /storage/bird-data/Bird/log/stock-root-supervisor.log'))
        time.sleep(0.01)
    rec = r(REC); res['record_s'] = round(boot() - t0, 3)
    unit, inv, cg = (re.search('^%s=(.*)' % k, rec, re.M)[1] for k in ('unit', 'invocation_id', 'control_group'))
    PCM = '/proc/asound/card0/pcm0p/sub0/'
    while 'RUNNING' not in r(PCM+'status') and boot() - t0 < 40: time.sleep(0.01)
    res['pcm_running_s'] = round(boot() - t0, 3) if 'RUNNING' in r(PCM+'status') else None
    def members():
        g = [int(x) for x in r('/sys/fs/cgroup' + cg + '/cgroup.procs').split()]
        for d in glob.glob('/sys/fs/cgroup' + cg + '/*/cgroup.procs'): g += [int(x) for x in r(d).split()]
        return g
    support = [int(d.split('/')[2]) for d in glob.glob('/proc/[0-9]*/comm') if r(d) in ('bird-kiosk', 'pipewire', 'wireplumber', 'pipewire-pulse', 'bird-powerstate', 'bird-fixed-cont')]
    start = boot(); i = 0; nxt = start
    seq = [START, SOUTH, EAST, START, RIGHT, SOUTH]
    play = [RIGHT, SOUTH, RIGHT, EAST, LEFT, SOUTH, UP, EAST, DOWN, RIGHT]
    def step(until):
        global i, nxt
        while boot() < until:
            t = boot(); release(t)
            if t >= nxt:
                q = seq if t - start < warm else play
                c = q[i % len(q)]; press(c, t, 0.5 if c >= UP else 0.1); i += 1; nxt = t + (1.5 if q is seq else 0.7)
            time.sleep(0.05)
    step(start + warm)
    g = members(); res['procs'] = {p: r(f'/proc/{p}/cmdline').replace('\0', ' ')[:300] for p in g + support}
    me = os.getpid(); allp = g + support + [me]
    a = dict(t=boot(), thr=threads(allp), cpu=cpus(), ctxt=scalar('ctxt'), intr=scalar('intr'), irq=irqs(), drm=drm(allp), tis=tis(POL+'stats/time_in_state'), gtis=gtis(), trans=int(r(POL+'stats/total_trans')))
    rows = []; mem = []; res['trace'] = []; MAX = POL+'scaling_max_freq'
    clocks = os.environ.get('CLOCKS', '1416 1200 1008 936 1416').split()
    for n, c in enumerate(clocks):
        open(MAX, 'w').write(c+'000'); time.sleep(.3); res.setdefault('clamp', []).append(r(MAX))
        if MATCH:
            release(boot(), True); socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b'LOAD_STATE\n', ('127.0.0.1', 55355)); time.sleep(1.5); i = 0; nxt = boot(); start = nxt-warm-1
        step(boot()+(.5 if MATCH else 2))
        dry = sp.Popen(['/run/bird-lab/dry-sound', '--presses', '0', '--settle', '0', '--listen', str(secs)], env=dict(os.environ, ANY='1', XDG_RUNTIME_DIR='/var/run/0-runtime-dir'), stdout=sp.PIPE, stderr=sp.STDOUT, text=True) if n == len(clocks)-1 else None
        q = sp.Popen(['/run/bird-lab/play-trace', '--lead', '2500', '--seconds', str(secs), '--label', label, '--arm', 'mhz'+c], stdout=sp.PIPE, stderr=sp.PIPE, text=True); e = boot()+secs+20
        while q.poll() is None and boot() < e:
            step(boot()+1); p, t = gate(); rows.append(dict(mhz=c, cur=int(r(POL+'scaling_cur_freq')), temp=t, gpu=int(r(GPU+'cur_freq'))))
            if not os.path.exists(REC): raise RuntimeError('session ended early')
        if q.poll() is None: q.kill()
        o, x = q.communicate(); res['trace'].append(o.strip() or x[-400:]); mem.append(dict(mhz=c, pss=pss(g + support), avail=int(re.search(r'MemAvailable:\s+(\d+)', r('/proc/meminfo'))[1])))
        if dry: res['dry'] = dry.communicate(timeout=20)[0].strip()
        if n == 0 or MATCH: sp.run([sys.executable, '-B', '/run/bird-lab/grab.py', '/run/bird-lab/g-'+label+('-'+str(n) if MATCH else '')], capture_output=True)
    open(MAX, 'w').write('1416000')
    g2 = members(); b = dict(t=boot(), thr=threads(set(allp + g2)), cpu=cpus(), ctxt=scalar('ctxt'), intr=scalar('intr'), irq=irqs(), drm=drm(allp), tis=tis(POL+'stats/time_in_state'), gtis=gtis(), trans=int(r(POL+'stats/total_trans')))
    w = b['t'] - a['t']; res['window_s'] = round(w, 3)
    res['threads'] = sorted((dict(pid=k[0], tid=k[1], name=v[0], pct=round((v[1]+v[2]-o[1]-o[2])/HZ/w*100, 2), sys_pct=round((v[2]-o[2])/HZ/w*100, 2), rt=v[4], vol_s=round((v[5]-o[5])/w, 1), invol_s=round((v[6]-o[6])/w, 1), sampler=k[0] == me) for k, v in b['thr'].items() for o in [a['thr'].get(k, (v[0], 0, 0, 0, 0, 0, 0, 0))]), key=lambda x: -x['pct'])
    res['cpu_busy_pct'] = [round(100 * (1 - (y[3]+y[4]-x[3]-x[4]) / max(1, sum(y)-sum(x))), 1) for x, y in zip(a['cpu'], b['cpu'])]
    res['cpu_irq_softirq_pct'] = [round(100 * (y[5]+y[6]-x[5]-x[6]) / max(1, sum(y)-sum(x)), 2) for x, y in zip(a['cpu'], b['cpu'])]
    res['ctxt_s'] = round((b['ctxt']-a['ctxt'])/w, 1); res['intr_s'] = round((b['intr']-a['intr'])/w, 1)
    res['irq_s'] = {k: [round((y-x)/w, 1) for x, y in zip(a['irq'].get(k, [0]*4), v)] for k, v in b['irq'].items() if sum(v) - sum(a['irq'].get(k, [0]*4)) > w}
    res['cpu_time_in_state_ms'] = {k: (v - a['tis'].get(k, 0)) * 10 for k, v in b['tis'].items()}; res['cpu_trans_s'] = round((b['trans']-a['trans'])/w, 1)
    res['gpu_time_in_state_ms'] = {k: v - a['gtis'].get(k, 0) for k, v in b['gtis'].items()}
    res['drm'] = dict(before=a['drm'], after=b['drm']); res['rows'] = rows; res['mem'] = mem; res['gov_during'] = r(POL+'scaling_governor')
    res['pcm'] = {k: r(PCM+k) for k in ('hw_params', 'sw_params', 'status')}
    release(boot(), True)
    if 'retroarch' in ' '.join(res['procs'].values()):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(5)
        shots = '/storage/roms/screenshots'; before = set(os.listdir(shots))
        try: s.sendto(b'GET_STATUS\n', ('127.0.0.1', 55355)); res['ra_status'] = s.recv(4096).decode(errors='replace')
        except OSError as x: res['ra_status'] = str(x)
        
        res['shots'] = sorted(set(os.listdir(shots)) - before)
    d = sh('XDG_RUNTIME_DIR=/var/run/0-runtime-dir pw-dump'); 
    try:
        res['pw'] = [dict(name=(o['info'].get('props') or {}).get('node.name'), cls=(o['info'].get('props') or {}).get('media.class'), state=o['info'].get('state'), props={k: v for k, v in (o['info'].get('props') or {}).items() if re.search('latency|quantum|rate|period|headroom', k)}, fmt=(o['info'].get('params') or {}).get('Format')) for o in json.loads(d) if o['type'].endswith('Node') and 'audio' in str((o['info'].get('props') or {}).get('media.class', '')).lower()]
    except Exception as x: res['pw'] = repr(x)
except Exception as x: res['error'] = repr(x); note('ERROR', repr(x))
finally:
    release(boot(), True)
    if slot and os.path.exists(slot): os.unlink(slot)
    open(POL+'scaling_max_freq', 'w').write('1416000')
    t1 = boot()
    if unit and os.path.exists(REC):
        q = sp.run(['bird-scope', 'stop', unit, inv], capture_output=True, text=True, timeout=30); res['stop'] = [q.returncode, q.stdout[-300:], q.stderr[-300:]]
    while (runner() or os.path.exists(REC)) and boot() - t1 < 25: time.sleep(0.05)
    res['exit_s'] = round(boot() - t1, 3); res['left_running'] = runner()
    while not os.path.exists(P+'bird-first-frame-ready') and boot() - t1 < 30: time.sleep(0.05)
    if r(PROF) != res['prof_before']: open(PROF, 'w').write(res['prof_before'])
    time.sleep(0.5); res['gov_after'] = r(POL+'scaling_governor'); res['prof_after'] = r(PROF); res['gate_after'] = [power(), temps()]
    log = r('/storage/bird-data/Bird/log/stock-root-content-latest.log')
    res['log_frames'] = re.findall(r'.*(?:Frames pushed|Average monitor|underrun|Set audio input rate|\[Video\].*(?:fps|refresh)|SET_SYSTEM_AV_INFO|Geometry:|Timing:).*', log)[:40]
    res['log_tail'] = log[-6000:]
    print(json.dumps(res), flush=True)
