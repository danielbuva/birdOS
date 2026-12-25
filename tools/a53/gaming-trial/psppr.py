# On the unit, detached, lab.sh on, shadow.sh on. argv: OUT ARM SECONDS COUNT [ROM]   Starts and leaves one PSP game COUNT times, by Select + Start.
# ARM is a PPSSPP build in fix/psp16: old, or new, which also saves a resume point behind the menu and goes on from it. The installed PID 1 knows
# neither, so new gets BIRD_SAVE_WRITER from a wrapper here, and `wrap` hands its copy to PPSSPP's own writer instead of RetroArch's.
# ROM is put over WipeoutPulse.cso. Times in ms: leave = Start down to the menu's process, gone = to PPSSPP's end, start = request to sound.
import glob, json, mmap, os, re, signal, struct, subprocess as sp, sys, time
L = '/run/bird-lab/'; P = '/run/bird/'; REC = P+'content-session.pid'; GAME = '/storage/roms/PSP/WipeoutPulse.cso'; SAVED = '/storage/roms/savestates'
out, arm, secs, count = sys.argv[1], sys.argv[2], float(sys.argv[3]), int(sys.argv[4]); rom = (sys.argv+[''])[5]; mounts = []; signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))
def r(p, d=''):
    try: return open(p, errors='replace').read().strip()
    except OSError: return d
def bind(a, b): sp.run(['mount', '--bind', a, b], check=True); mounts.append(b)
assert 'bird-shadow' in ''.join(l for l in open('/proc/self/mountinfo') if f' {SAVED} ' in l), 'the card is not covered'
pad = next(e for e in glob.glob('/sys/class/input/event*') if r(e+'/device/name') == 'H700 Gamepad'); fd = os.open('/dev/input/'+os.path.basename(pad), os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC); MINE = open(L+'mine.log', 'a', buffering=1)
def key(c, v): MINE.write(f'{time.monotonic():.4f} {c} {v}\n'); os.write(fd, struct.pack('=qqHHi', 0, 0, 1, c, v)+struct.pack('=qqHHi', 0, 0, 0, 0, 0))
now = time.monotonic; claims = lambda: glob.glob(P+'unsaved-*')+glob.glob(P+'done-*')+glob.glob(P+'saving-*')
comm = lambda n: [p for p in glob.glob('/proc/[0-9]*') if r(p+'/comm') == n]
def gate(): t = max(int(r(f'/sys/class/thermal/thermal_zone{i}/temp', '99999')) for i in range(4)); assert t < 85000 and int(r('/sys/class/power_supply/battery/capacity', '0')) >= 20, 'gate'; return t
def wait(f, s, why):
    t = now()
    while not f(): assert now()-t < s, why; time.sleep(.005)
    return now()
def once(i):
    o = dict(arm=arm, n=i, rom=rom, heat=gate()); assert not os.path.exists(REC) and not claims(), 'something is open'; o['points0'] = points(); t0 = now()
    for n, b in (('bird-launch-request', f'1\nx\nG\n{GAME}\n'), ('bird-launch-action', '10\n')): open(P+n+'.lab', 'w').write(b); os.rename(P+n+'.lab', P+n)
    e = r(P+'initramfs-launcher.pid')   # only the first start after a boot has one
    if e: os.kill(int(e), signal.SIGTERM)
    else: sp.run(['systemctl', 'restart', 'essway'], timeout=20)
    try:
        wait(lambda: re.search('^control_group=/', r(REC), re.M), 20, 'no session'); o['start'] = round((wait(lambda: 'RUNNING' in r('/proc/asound/card0/pcm0p/sub0/status'), 40, 'no sound')-t0)*1000)
        pid = wait(lambda: comm('ppsspp-'+arm), 5, 'no emulator') and comm('ppsspp-'+arm)[0]; time.sleep(secs); sp.run([sys.executable, '-B', L+'grab.py', L+f'pr-{arm}-{os.path.basename(rom)[:6] or "large"}-{i}'], capture_output=True)
        o['rss'] = sum(int(l.split()[1]) for l in r(pid+'/status').splitlines() if l.startswith('VmRSS'))//1024; key(314, 1); time.sleep(.1); t = now(); key(315, 1); time.sleep(.05); key(315, 0); key(314, 0)
        o['gone'] = round((wait(lambda: not os.path.exists(pid+'/exe') or r(pid+'/comm') == '', 25, 'still open')-t)*1000); o['leave'] = round((wait(lambda: comm('bird-launcher'), 25, 'no menu')-t)*1000)
        o['copy'] = [(os.path.basename(f), os.path.getsize(f)) for c in claims() for f in glob.glob(c+'/*')]; wait(lambda: not claims(), 60, 'the copy was not written'); o['written'] = round((now()-t)*1000)
        wait(lambda: not os.path.exists(REC) and not glob.glob(P+'content-runner-*.state'), 25, 'the session stayed'); o['points'] = points()
        o['log'] = [l[-160:] for l in r('/var/log/exec.log').splitlines() if 'Bird:' in l or 'esume' in l][-4:]
    except BaseException as x:
        o['error'] = repr(x); key(315, 0); key(314, 0); rec = r(REC)
        if rec: u, v = (re.search('^%s=(.*)' % k, rec, re.M)[1] for k in ('unit', 'invocation_id')); sp.run(['bird-scope', 'stop', u, v], capture_output=True, timeout=30)
        open(out, 'a').write(json.dumps(o)+'\n'); raise
    open(out, 'a').write(json.dumps(o)+'\n'); time.sleep(2)
def points(): return [(f[len(SAVED):], os.path.getsize(f)) for f in glob.glob(SAVED+'/psp/ppsspp-sa/bird/*')]
try:
    open(L+'psp-wrap', 'w').write('#!/bin/sh\n'+('export BIRD_SAVE_WRITER=1\n' if arm == 'new' else '')+f'exec {L}fix/psp16/ppsspp-{arm} "$@"\n'); os.chmod(L+'psp-wrap', 0o755)
    bind(L+'psp-wrap', '/usr/bin/ppsspp'); rom and bind(rom, GAME)
    for i in range(count): once(i)
finally:
    for m in mounts[::-1]: sp.run(['umount', m])
