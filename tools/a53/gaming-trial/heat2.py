# Runs on B: argv ROM SECONDS. One long session, zones every 5 s, stop at once at 85 C or a failed battery check.
sys_path='/run/bird-lab'
import glob, json, os, re, signal, struct, subprocess as sp, sys, time
sys.path.insert(0, sys_path); from grab import grab; os.makedirs('/run/bird-lab/heat', exist_ok=True)
rom, secs = sys.argv[1], int(sys.argv[2]); P = '/run/bird/'; REC = P+'content-session.pid'; POL = '/sys/devices/system/cpu/cpufreq/policy0/'; B = '/sys/class/power_supply/battery/'; U = '/sys/class/power_supply/axp20x-usb/'
def r(p, d=''):
    try:
        with open(p, errors='replace') as f: return f.read().strip()
    except OSError: return d
def stop(*a): raise SystemExit('signal')
for s in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT): signal.signal(s, stop)
now = lambda: time.clock_gettime(time.CLOCK_BOOTTIME)
def temps(): return [int(r(f'/sys/class/thermal/thermal_zone{i}/temp', '999999'))/1000 for i in range(4)]
def check():
    t = temps(); soc = int(r(B+'capacity', '0')); mv = int(r(B+'voltage_now', '0'))/1000; ub = int(r(U+'voltage_now', '0'))/1000
    if max(t) >= 85 or soc < 20 or r(B+'health') != 'Good' or r(U+'health') != 'Good' or r(U+'online') != '1' or not 3400 < mv < 4250 or not 4700 < ub < 5300: raise RuntimeError(f'limit reached {t} {soc} {mv} {ub} {r(B+"health")}')
    return t, soc, mv
pad = next(e for e in glob.glob('/sys/class/input/event*') if r(e+'/device/name') == 'H700 Gamepad'); fd = os.open('/dev/input/'+os.path.basename(pad), os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
def key(c, v): os.write(fd, struct.pack('=qqHHi', 0, 0, 1, c, v) + struct.pack('=qqHHi', 0, 0, 0, 0, 0))
assert not os.path.exists(REC) and not glob.glob(P+'content-runner-*.state')
LOAD = int(sys.argv[3]) if len(sys.argv) > 3 else 0; L0, L1 = (int(x) for x in sys.argv[4].split('-')) if LOAD else (0, 0); busy_p = []
unit = inv = None; out = lambda **k: print(json.dumps(k), flush=True)
try:
    out(zones=[r(f'/sys/class/thermal/thermal_zone{i}/type') for i in range(4)], coolers=[r(f'/sys/class/thermal/cooling_device{i}/type') for i in (0,1)], start=check(), gov=r(POL+'scaling_governor'), boot=r('/proc/sys/kernel/random/boot_id'))
    for n, b in (('bird-launch-request', f'1\nx\nHeat\n/storage/roms/{rom}\n'), ('bird-launch-action', '10\n')):
        open(P+n+'.lab', 'w').write(b); os.rename(P+n+'.lab', P+n)
    e = r(P+'initramfs-launcher.pid')
    if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e), signal.SIGTERM)
    else: sp.run(['systemctl', 'restart', 'essway'], timeout=20)
    t = now()
    while not re.search(r'^control_group=/', r(REC), re.M):
        if now()-t > 30: raise RuntimeError('no session')
        time.sleep(.02)
    unit, inv = (re.search('^%s=(.*)' % k, r(REC), re.M)[1] for k in ('unit', 'invocation_id')); t0 = now(); nxt = t0; i = 0; pc = None; shot = -1
    while now()-t0 < secs:
        if now() >= nxt:
            z, soc, mv = check(); c = [int(x) for x in r('/proc/stat').splitlines()[0].split()[1:9]]
            busy = round(400*(1-(c[3]+c[4]-pc[3]-pc[4])/max(1, sum(c)-sum(pc))), 1) if pc else None; pc = c
            out(t=round(now()-t0, 1), z=z, khz=int(r(POL+'scaling_cur_freq')), gpu=int(r('/sys/class/devfreq/1800000.gpu/cur_freq')), busy=busy, soc=soc, mv=mv, cool=[int(r(f'/sys/class/thermal/cooling_device{i}/cur_state','-1')) for i in (0,1)], maxkhz=int(r(POL+'scaling_max_freq')), st=r(B+'status')); nxt += 5
            if int(now()-t0)//60 != shot:
                shot = int(now()-t0)//60
                try: grab('/run/bird-lab/heat/%02d' % shot)
                except Exception as x: out(shot=repr(x))
        if LOAD and not busy_p and L0 <= now()-t0 < L1: busy_p = [sp.Popen(['sh', '-c', 'while :; do :; done']) for _ in range(LOAD)]; out(load=LOAD)
        if busy_p and now()-t0 >= L1: [q.kill() for q in busy_p]; [q.wait() for q in busy_p]; busy_p = []; LOAD = 0; out(load=0)
        if not os.path.exists(REC): raise RuntimeError('session ended early')
        # Warm-up menus use START; afterwards accelerate, steer and confirm so a finished run starts again.
        q = [315, 304, 305] if now()-t0 < 40 or i % 60 > 54 else [311, 547, 305, 311, 546, 304]
        c = q[i % len(q)]; key(c, 1); time.sleep(.35 if c != 315 else .1); key(c, 0); time.sleep(.15); i += 1
except BaseException as x: out(error=repr(x), z=temps())
finally:
    [q.kill() for q in busy_p]
    for c in (304, 305, 311, 315, 546, 547): key(c, 0)
    if unit and os.path.exists(REC): sp.run(['bird-scope', 'stop', unit, inv], capture_output=True, timeout=30)
    t = now()
    while (os.path.exists(REC) or glob.glob(P+'content-runner-*.state')) and now()-t < 20: time.sleep(.05)
    time.sleep(1); out(end=temps(), gov=r(POL+'scaling_governor'), left=glob.glob(P+'content-runner-*.state'))
