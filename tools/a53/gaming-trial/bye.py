# On the unit, under quiet.sh, nothing in memory over the saves (a restart must find the card as it is). argv: SCOPE GAME GAP   One clean restart GAP seconds after the way out of GAME, with SCOPE as bird-scope:
# the menu's own request (supervisor.sh --request-reboot). /storage/.bird-lab-bye.txt keeps its lines, Bird/log/shutdown-latest.log the rest. Use a game whose save nobody needs.
import glob, os, re, signal, struct, subprocess as sp, sys, time
P = '/run/bird/'; REC = P+'content-session.pid'; scope, game, gap = sys.argv[1], sys.argv[2], float(sys.argv[3]); up = lambda: open('/proc/uptime').read().split()[0]
def r(p):
    try: return open(p, errors='replace').read().strip()
    except OSError: return ''
def wait(f, s, why):
    t = time.monotonic()
    while not f():
        if time.monotonic()-t > s: sys.exit(why)
        time.sleep(.005)
busy = lambda: os.path.exists(REC) or glob.glob(P+'content-runner-*.state') or glob.glob(P+'unsaved-*'); menu = lambda: [p[6:] for p in glob.glob('/proc/[0-9]*') if r(p+'/comm') == 'bird-launcher']
assert 'bird-shadow' not in r('/proc/self/mountinfo') and not busy() and menu(), 'something is open'
sup = next(w for p in glob.glob('/proc/[0-9]*') for w in r(p+'/cmdline').split('\0') if w.endswith('/supervisor.sh'))
pad = next(e for e in glob.glob('/sys/class/input/event*') if r(e+'/device/name') == 'H700 Gamepad'); fd = os.open('/dev/input/'+os.path.basename(pad), os.O_RDWR | os.O_NONBLOCK)
def key(c, v): os.write(fd, struct.pack('=qqHHi', 0, 0, 1, c, v)+struct.pack('=qqHHi', 0, 0, 0, 0, 0))
sp.run(['mount', '--bind', scope, '/usr/bin/bird-scope'], check=True); out = open('/storage/.bird-lab-bye.txt', 'a', buffering=1)
for n, b in (('bird-launch-request', f'1\nx\nG\n/storage/roms/{game}\n'), ('bird-launch-action', '10\n')): open(P+n+'.lab', 'w').write(b); os.rename(P+n+'.lab', P+n)
e = r(P+'initramfs-launcher.pid')
if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e), signal.SIGTERM)
else: sp.run(['systemctl', '--no-block', 'restart', 'essway'], timeout=20)
wait(lambda: re.search('^control_group=/', r(REC), re.M), 20, 'no session'); wait(lambda: 'RUNNING' in r('/proc/asound/card0/pcm0p/sub0/status'), 60, 'no sound'); time.sleep(8)
key(314, 1); time.sleep(.1); print(f'== {os.path.basename(scope)} {game} boot {r("/proc/sys/kernel/random/boot_id")[:8]} start pressed uptime={up()}', file=out); key(315, 1); time.sleep(.1); key(315, 0); key(314, 0)
wait(lambda: not os.path.exists(REC), 15, 'it did not leave'); wait(menu, 25, 'no menu'); print(f'menu uptime={up()} save group {r("/sys/fs/cgroup/system.slice/bird-save.scope/cgroup.procs").split()}', file=out); time.sleep(gap)
print(f'request uptime={up()}', file=out); out.flush(); os.fsync(out.fileno()); sp.run(['bash', sup, '--request-reboot'], stdout=out, stderr=out)
