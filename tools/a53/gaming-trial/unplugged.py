#!/usr/bin/env python3
# Runs by itself on B. Waits for the cable to be pulled, compares battery draw, logs to the card, restores everything.
# argv: OUT.json GAME|- [--usb] [--rounds N] [--settle S] [--window S] [--soc MIN] [--hot C] [--wait S]
import argparse, ctypes, fcntl, glob, json, os, re, signal, statistics as st, struct, subprocess as sp, sys, time
a = argparse.ArgumentParser(); a.add_argument('out'); a.add_argument('game'); a.add_argument('--usb', action='store_true')
for n, d in (('rounds', 6), ('settle', 15), ('window', 60), ('soc', 25), ('hot', 80), ('wait', 43200)): a.add_argument('--'+n, type=int, default=d)
a.add_argument('--no-menu', action='store_true'); a.add_argument('--tops', default='1416000,1008000')
a.add_argument('--guard', default=''); a = a.parse_args()
C = '/sys/devices/system/cpu/cpufreq/policy0/'; B = '/sys/class/power_supply/battery/'; U = '/sys/class/power_supply/axp20x-usb/online'; P = '/run/bird/'; REC = P+'content-session.pid'; L = '/sys/class/backlight/backlight/'
def r(p, d=''):
    try:
        with open(p, errors='replace') as f: return f.read().strip()
    except OSError: return d
pad = next(e for e in glob.glob('/sys/class/input/event*') if r(e+'/device/name') == 'H700 Gamepad')
K = dict(poll=pad+'/device/poll', floor=C+'scaling_min_freq', top=C+'scaling_max_freq'); ORIG = {k: r(p) for k, p in K.items()}
M = P+'lab-unplugged'
if a.guard: ORIG = json.loads(r(M))['original']; DIM = json.loads(r(M))['dim']
else: DIM = sp.run(['bird-dim', 'status'], capture_output=True, text=True).stdout.startswith('on ')
def born(pid): return r(f'/proc/{pid}/stat').rpartition(')')[2].split()[19:20]
def mark(**k):
    with open(M+'.new', 'w') as f: json.dump(dict(original=ORIG, dim=DIM, **k), f)
    os.rename(M+'.new', M)
class Stop(Exception): pass
def bye(*_): raise Stop('told to stop')
def put(k, v):
    # Clock limits take effect a moment after the write, so always write and then wait for the value.
    with open(K[k], 'w') as f: f.write(v)
    e = time.monotonic()+3
    while r(K[k]) != v and time.monotonic() < e: time.sleep(.02)
    return r(K[k]) == v
SET = '/storage/bird-data/Bird/state/menu-dim'
def lit():  # cover the setting from RAM, so a power cut never leaves dimming off on the card
    if not os.path.exists(SET): sp.run(['bird-dim', 'on'], check=True, capture_output=True)
    with open(P+'lab-dim', 'w') as f: f.write('D10')
    sp.run(['mount', '--bind', P+'lab-dim', SET], check=True); sp.run(['bird-dim', 'wake'], capture_output=True)
def unlit():
    if ' '+SET+' ' in r('/proc/mounts'): sp.run(['umount', SET])
    if os.path.exists(P+'lab-dim'): os.unlink(P+'lab-dim')
    return ' '+SET+' ' not in r('/proc/mounts')
def restore():
    for k in K:
        try: put(k, ORIG[k])
        except OSError: pass
    return unlit() and {k: r(K[k]) for k in K} == ORIG
if a.guard:  # a unit of its own: puts everything back even if the run is killed outright
    signal.signal(signal.SIGTERM, signal.SIG_IGN); pid, start = a.guard.split(':')
    while born(pid) == [start]: time.sleep(2)
    if os.path.exists(M):
        ids = json.loads(r(M)).get('game')
        if ids and 'invocation_id='+ids[1] in r(REC): sp.run(['bird-scope', 'stop', *ids], timeout=60)
        e = time.monotonic()+30
        while os.path.exists(REC) and time.monotonic() < e: time.sleep(.2)
        if restore(): os.unlink(M)
    sys.exit()
assert not os.path.exists(M), 'an earlier run has not been put back'
assert all(ORIG.values()) and not os.path.exists(REC) and not glob.glob(P+'content-runner-*.state'), 'not at the menu'
signal.signal(signal.SIGHUP, signal.SIG_IGN)
me = os.getpid(); mark()
sp.run(['systemd-run', f'--unit=bird-unplugged-guard-{me}', 'python3', '-B', os.path.abspath(__file__), '-', '-', '--guard', f'{me}:{born(me)[0]}'], check=True, capture_output=True)
for s in (signal.SIGTERM, signal.SIGINT): signal.signal(s, bye)
res = dict(boot=r('/proc/sys/kernel/random/boot_id'), release=re.search(r'bird_release=(\S+)', r('/proc/cmdline'))[1], usb=a.usb, original=ORIG, dim_was_on=DIM, screen=r(L+'brightness'), windows=[], ended='complete')
def save():
    with open(a.out+'.new', 'w') as f: json.dump(res, f); f.flush(); os.fsync(f.fileno())
    os.rename(a.out+'.new', a.out)
def temp(): return max(int(r(f'/sys/class/thermal/thermal_zone{i}/temp', '999999'))/1000 for i in range(4))
playing = None
def check():
    if not a.usb and (r(U) != '0' or r(B+'status') != 'Discharging'): raise Stop('cable is in')
    if int(r(B+'capacity', '0')) < a.soc: raise Stop('battery low')
    if r(B+'health') != 'Good' or not 3400000 < int(r(B+'voltage_now', '0')) < 4250000: raise Stop('battery limits')
    if temp() >= a.hot: raise Stop('too warm')
    if any(os.path.exists(x) for x in ('/run/lid-closed.flag', P+'standby.state')): raise Stop('lid closed or standby')
    if os.path.exists(REC) != bool(playing): raise Stop('a game started or ended')
    if r(L+'brightness') != res['screen']: raise Stop('brightness changed')
def nap(s):
    e = time.monotonic()+s
    while time.monotonic() < e: check(); time.sleep(min(2, max(0, e-time.monotonic())))
def counts():
    o = {}
    for l in r('/proc/interrupts').splitlines()[1:]:
        f = l.split(); n = [int(x) for x in f[1:5] if x.isdigit()]
        if n: k = f[-1] if f[0][:-1].isdigit() else f[0][:-1]; o[k] = o.get(k, 0)+sum(n)
    o['ctxt'] = int(re.search(r'^ctxt (\d+)', r('/proc/stat'), re.M)[1]); return o
def flips(s=4):
    fd = os.open('/dev/dri/card1', os.O_RDWR | os.O_CLOEXEC)
    try: fcntl.ioctl(fd, 0x641f)
    except OSError: pass
    c8 = (ctypes.c_uint32*8)(); b = bytearray(64); struct.pack_into('4Q', b, 0, 0, ctypes.addressof(c8), 0, 0); struct.pack_into('4I', b, 32, 0, 8, 0, 0); fcntl.ioctl(fd, 0xc04064a0, b)
    t = time.monotonic(); n = 0; last = None
    while time.monotonic()-t < s:
        v = bytearray(24); struct.pack_into('IIQ', v, 0, 1, 1, 0); fcntl.ioctl(fd, 0xc018643a, v); c = bytearray(104); struct.pack_into('I', c, 12, c8[0]); fcntl.ioctl(fd, 0xc06864a1, c); fb = struct.unpack_from('I', c, 16)[0]; n += fb != last; last = fb
    os.close(fd); return round(n/s, 1)
def window(phase, arm):
    for k in K:
        v = arm.get(k, ORIG[k])
        if not put(k, v): raise Stop(f'{k} did not take {v}')
    t = time.monotonic(); fps = flips() if playing else None; nap(max(0, a.settle-(time.monotonic()-t)))
    c0, t0, mw, uv = counts(), time.monotonic(), [], []; tis0 = r(C+'stats/time_in_state')
    while time.monotonic()-t0 < a.window:
        time.sleep(2); check(); v, i = int(r(B+'voltage_now')), int(r(B+'current_now')); uv.append(v); mw.append(v/1e6*i/1e3)
    d = time.monotonic()-t0; c1 = counts(); tis = {x.split()[0]: int(y.split()[1])-int(x.split()[1]) for x, y in zip(tis0.splitlines(), r(C+'stats/time_in_state').splitlines())}
    res['windows'].append(dict(phase=phase, arm=arm or 'base', mean_mw=round(st.fmean(mw), 1), min_mw=round(min(mw), 1), max_mw=round(max(mw), 1), n=len(mw), mv=round(st.fmean(uv)/1e3, 1), soc=r(B+'capacity'), c=temp(), fps=fps, khz={k: round(v/sum(tis.values()), 3) for k, v in tis.items() if v}, per_s={k: round((c1[k]-c0.get(k, 0))/d, 1) for k in c1 if c1[k]-c0.get(k, 0) > d})); save()
def phase(name, arms):
    for i in range(a.rounds):
        for arm in arms if i % 2 == 0 else arms[::-1]: window(name, arm)
unit = inv = None
try:
    save()
    t = time.monotonic()
    while not a.usb and r(U) != '0':
        if time.monotonic()-t > a.wait: raise Stop('the cable stayed in')
        time.sleep(1)
    t = time.monotonic()  # let a lab test or an open game finish, then start from the menu
    while os.path.exists('/run/bird-lab/busy') or os.path.exists(REC) or glob.glob(P+'content-runner-*.state') or glob.glob(P+'unsaved-*'):
        if time.monotonic()-t > 300: raise Stop('B was not idle at the menu')
        time.sleep(1)
    if DIM: lit()
    res['screen'] = r(L+'brightness')
    time.sleep(20); res['start'] = dict(soc=r(B+'capacity'), mv=r(B+'voltage_now'), c=temp()); save(); check()
    if not a.no_menu: phase('menu', [{}, dict(poll='10'), dict(poll='0'), dict(floor='1008000')])
    if a.game != '-':
        for k in K: put(k, ORIG[k])
        for n, b in (('bird-launch-request', f'1\nx\nUnplugged\n/storage/roms/{a.game}\n'), ('bird-launch-action', '10\n')):
            open(P+n+'.lab', 'w').write(b); os.rename(P+n+'.lab', P+n)
        e = r(P+'initramfs-launcher.pid'); t = time.monotonic()
        if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e), signal.SIGTERM)
        else: sp.run(['systemctl', 'restart', 'essway'], timeout=20)
        while not re.search(r'^control_group=/', r(REC), re.M):
            if time.monotonic()-t > 30: raise Stop('the game did not start')
            time.sleep(.05)
        unit, inv = (re.search('^%s=(.*)' % k, r(REC), re.M)[1] for k in ('unit', 'invocation_id')); playing = True
        mark(game=[unit, inv])
        nap(20); res['play_governor'] = r(C+'scaling_governor')
        phase('game', [dict(top=t) for t in a.tops.split(',')])
except Stop as x: res['ended'] = str(x)
except BaseException as x: res['ended'] = 'error '+repr(x)
finally:
    signal.signal(signal.SIGTERM, signal.SIG_IGN); playing = None
    if unit and os.path.exists(REC): sp.run(['bird-scope', 'stop', unit, inv], capture_output=True, timeout=30)
    res['restored'] = restore(); res['at_end'] = dict(soc=r(B+'capacity'), mv=r(B+'voltage_now'), c=temp())
    g = {}
    for w in res['windows']: g.setdefault(w['phase']+' '+(w['arm'] if w['arm'] == 'base' else '='.join(*w['arm'].items())), []).append(w['mean_mw'])
    res['summary'] = {k: [round(st.median(v), 1), min(v), max(v), len(v)] for k, v in g.items()}; save(); os.sync()
    if res['restored'] and os.path.exists(M): os.unlink(M)
