"""Run a complete SYSTEM with its own PID 1 on a handheld, beside the paused
installed services. Started by trial.sh. Everything it writes is in RAM. The
card, CPU mask, charger, USB link, watchdog and reset stay out of reach.
usage: trial.py ARM SECONDS [--idle] [COMMAND run inside once ready]...
With a queued action in extra.sh, also reports page flips and the codec."""
import ctypes, json, os, shutil, signal, stat, subprocess, sys, time
from pathlib import Path as P
T = P('/tmp/bird-pid1'); CG = P('/sys/fs/cgroup/unified')
if not CG.is_dir(): CG = P('/sys/fs/cgroup')  # pure cgroup2 on the integrated build
ME = CG/'bird-trial'
libc = ctypes.CDLL(None, use_errno=True)
NS = 0x02000000 | 0x00020000 | 0x20000000 | 0x04000000 | 0x08000000 | 0x40000000  # cgroup mnt pid uts ipc net
# Radio checks share the host network, so the trial's services reach the
# Wi-Fi and Bluetooth adapters. Only for a fixture that leaves the USB link alone.
HOST_NET = os.path.exists('/tmp/bird-pid1/host-net')
if HOST_NET: NS &= ~0x40000000
# The integrated build has no separate charge limiter: its powerstate is it.
INTEGRATED = P('/run/bird-powerstate/charge-ready').is_file()
PAUSE = ('essway', 'input', 'pipewire', 'pipewire-pulse', 'wireplumber') + (() if INTEGRATED else ('powerstate',))
UDEV = ('systemd-udevd-control.socket', 'systemd-udevd-kernel.socket', 'systemd-udevd.service')
read = lambda f: P(f).read_text(errors='replace').strip()
def sh(*a, ok=True, **k):
    r = subprocess.run(a, text=True, capture_output=True, **k)
    if ok and r.returncode: raise RuntimeError((a, r.returncode, r.stderr[-800:]))
    return r.stdout
def mount(src, dst, fs=None, flags=0, data=None):
    e = lambda x: None if x is None else str(x).encode()
    if libc.mount(e(src), e(dst), e(fs), flags, e(data)): raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()), str(dst))
BIND, REC, PRIVATE, RO, REMOUNT = 4096, 16384, 1 << 18, 1, 32
def gate():
    b, u = '/sys/class/power_supply/battery/', '/sys/class/power_supply/axp20x-usb/'
    s = dict(cpu=read('/sys/devices/system/cpu/online'), soc=int(read(b+'capacity')), status=read(b+'status'), mv=int(read(b+'voltage_now')),
        ma=int(read(b+'current_now'))//1000, usb=int(read(u+'voltage_now')), lim=int(read(u+'input_current_limit'))//1000, online=read(u+'online'),
        hot=max(int(f.read_text()) for f in P('/sys/class/thermal').glob('thermal_zone*/temp')), boot=read('/proc/sys/kernel/random/boot_id')[:8])
    null = P('/dev/null').lstat()
    if not (stat.S_ISCHR(null.st_mode) and null.st_rdev == os.makedev(1, 3) and stat.S_IMODE(null.st_mode) == 0o666):
        raise RuntimeError('invalid installed null device')
    # The separate reference limiter must stay alive while powerstate is frozen.
    # The trial never changes the CPU mask, charger settings or USB descriptor.
    if not (s['online'] == read(b+'present') == read(u+'present') == '1' and
            read(b+'health') == read(u+'health') == 'Good' and 20 <= s['soc'] <= 100 and
            3400000 <= s['mv'] <= 4250000 and 4750000 <= s['usb'] <= 5250000 and
            0 < s['hot'] < 60000 and s['cpu'] in ('0', '0-3') and
            not P('/run/bird/content-session.pid').exists() and
            (P('/run/bird-battery-policy/ready').is_file() or INTEGRATED) and
            P('/storage/bird-data/Bird/state/battery-policy').read_bytes() == b'B1' + bytes((70, 0))):
        raise RuntimeError('unsafe trial conditions', s)
    # The integrated build's powerstate owns the charge limit and keeps running.
    sh('systemctl', 'is-active', '--quiet', 'powerstate.service' if INTEGRATED else 'bird-charge-limit.service')
    return s
KNOBS = ['/sys/devices/system/cpu/cpufreq/policy0/scaling_governor', '/sys/devices/system/cpu/cpufreq/policy0/scaling_max_freq',
    '/sys/devices/system/cpu/cpufreq/policy0/scaling_min_freq',
    '/sys/devices/platform/soc/1800000.gpu/devfreq/1800000.gpu/governor', '/sys/devices/platform/soc/1800000.gpu/devfreq/1800000.gpu/max_freq',
    '/sys/class/leds/green:power/brightness', '/sys/class/leds/red:status/brightness',
    '/sys/class/graphics/fb0/blank', '/sys/class/backlight/backlight/brightness', '/sys/class/backlight/backlight/bl_power',
    '/sys/kernel/rcu_expedited']
def knobs(): return {k: read(k) for k in KNOBS if P(k).exists()}
def sysctls():
    out = {}
    for l in sh('sysctl', '-a', ok=False).splitlines():
        k, _, v = l.partition(' = ')
        if k.split('.')[0] in ('kernel', 'vm', 'fs') and not any(x in k for x in ('random', 'nr', 'state', 'pid', 'ns_last', 'lost', 'usermode')): out[k] = v
    return out
def binfmt():
    d = P('/proc/sys/fs/binfmt_misc'); return {f.name for f in d.iterdir()} if d.is_dir() else set()
def launcher():
    for p in P('/proc').iterdir():
        if p.name.isdigit():
            try: e = os.readlink(p/'exe')
            except OSError: continue
            if 'bird-launcher' in e: return int(p.name)
def tree_kill():
    if not ME.exists(): return
    (ME/'cgroup.kill').write_text('1')
    for _ in range(200):
        if 'populated 0' in read(ME/'cgroup.events'): break
        time.sleep(.02)
    for d in sorted(ME.rglob('*'), reverse=True):
        if d.is_dir(): d.rmdir()
    ME.rmdir()
def pause(state):
    state['launcher'] = launcher()
    if state['launcher']:
        if read('/proc/%d/status' % state['launcher']).split('State:', 1)[1].strip()[0] in ('T', 't'):
            state.pop('launcher')
            raise RuntimeError('installed launcher already stopped')
        os.kill(state['launcher'], signal.SIGSTOP)
    for s in PAUSE:
        f = CG/'system.slice'/(s + '.service')/'cgroup.freeze'
        if f.exists() and read(f) == '0':
            state.setdefault('frozen', []).append(str(f))
            f.write_text('1')
    sh('systemctl', 'stop', *UDEV)
def resume(state):
    for k, v in state.get('knobs', {}).items():
        # This file can say blanked while the panel is on. Writing it also
        # switches the backlight, which is restored after it.
        if k.endswith('blank') and state['knobs'].get('/sys/class/backlight/backlight/bl_power') == '0': v = '0'
        try:
            if read(k) != v or k.endswith('blank'): P(k).write_text(v)
        except OSError as e: print('restore', k, e, flush=True)
    for k in binfmt() - set(state.get('binfmt', binfmt())): P('/proc/sys/fs/binfmt_misc', k).write_text('-1')
    now = sysctls(); diff = {k: (v, now.get(k)) for k, v in state.get('sysctl', {}).items() if now.get(k) != v}
    for k, (v, _) in diff.items(): sh('sysctl', '-w', '%s=%s' % (k, v), ok=False)
    if diff: print(json.dumps(dict(sysctl_restored=diff)), flush=True)
    sh('alsactl', '-f', T/'alsa.state', 'restore', ok=False)
    sh('systemctl', 'start', *UDEV, ok=False)
    for f in state.get('frozen', []): P(f).write_text('0')
    if state.get('launcher'): os.kill(state['launcher'], signal.SIGCONT)
def trial_devices(root):
    # Mount namespaces do not isolate devtmpfs. A second mount gives udev
    # the installed inodes, including its /dev/null and device permissions.
    dev = root/'dev'
    mount('tmpfs', dev, 'tmpfs', 2, 'mode=755,size=4m')
    if dev.stat().st_dev == P('/dev').stat().st_dev:
        raise RuntimeError('device filesystem shared with installed system')
    for pattern in ('null', 'zero', 'full', 'random', 'urandom', 'tty', 'tty0', 'tty1',
                    'ptmx', 'kmsg', 'fb0', 'dri/*', 'input/*', 'snd/*', 'dma_heap/*',
                    'uinput', 'udmabuf', 'ntsync', 'loop-control') + (('rfkill',) if HOST_NET else ()):
        for node in P('/dev').glob(pattern):
            s = node.lstat()
            if not stat.S_ISCHR(s.st_mode):
                continue
            dst = dev/node.relative_to('/dev')
            dst.parent.mkdir(exist_ok=True)
            os.mknod(dst, s.st_mode, s.st_rdev)
            os.chown(dst, s.st_uid, s.st_gid)
            os.chmod(dst, stat.S_IMODE(s.st_mode))
    # BusyBox needs free loop nodes for STORAGE and packs. Do not expose
    # any attached loop, including the installed SYSTEM and STORAGE.
    for i in range(16):
        if not P('/sys/block/loop%d/loop' % i).exists():
            os.mknod(dev/('loop%d' % i), stat.S_IFBLK | 0o600, os.makedev(7, i))
    for name in ('mmcblk0', 'mmcblk0p1', 'mmcblk0p2', 'watchdog', 'watchdog0', 'mem', 'port', 'console'):
        os.mknod(dev/name, stat.S_IFCHR | 0o600, os.makedev(1, 3))

def child(arm):
    root = T/'root'
    mount('none', '/', None, REC | PRIVATE)
    mount('tmpfs', root, 'tmpfs', 0, 'size=900m,mode=755')
    with open(T/'early.cpio', 'rb') as f: subprocess.run(['busybox', 'cpio', '-idm'], cwd=root, stdin=f, check=True, capture_output=True)
    for d in ('birddata', 'sysroot', 'flash', 'storage', 'trial', 'trial/unified', 'trial/modules', 'old'): (root/d).mkdir(exist_ok=True)
    shutil.copy(T/'trial-early.sh', root/'trial/early.sh')
    if (T/'extra.sh').exists(): shutil.copy(T/'extra.sh', root/'trial/extra.sh')
    mount(ME, root/'trial/unified', None, BIND)  # never the host's root cgroup
    mount(T/arm/'data', root/'birddata', None, BIND)
    mount('/usr/lib/kernel-overlays/base/lib/modules/7.0.11', root/'trial/modules', None, BIND)
    if arm == 'installed':
        mount('/flash', root/'flash', None, BIND)
        for s, d in (('/flash/bird', 'flash/bird'), ('/flash/mount-storage.sh', 'flash/mount-storage.sh')): mount(s, root/d, None, BIND)
        release = next(w[13:] for w in read('/proc/cmdline').split() if w.startswith('bird_release='))
        (root/'trial/release').write_text(release)
    else:
        mount(T/arm/'flash', root/'flash', None, BIND); (root/'trial/release').write_text('source-test')
    sh('mount', '-t', 'squashfs', '-o', 'loop,ro', T/arm/'SYSTEM', root/'sysroot')
    trial_devices(root)
    (root/'trial/out').mkdir(exist_ok=True); mount(T/'out', root/'trial/out', None, BIND)
    libc.sethostname(b'trial', 5)
    sh('ip', 'link', 'set', 'lo', 'up', ok=False)
    os.chdir(root)
    if libc.syscall(41, b'.', b'old'): raise OSError(ctypes.get_errno(), 'pivot_root')
    os.chroot('.'); os.chdir('/')
    if libc.umount2(b'/old', 2): raise OSError(ctypes.get_errno(), 'umount')
    signal.pthread_sigmask(signal.SIG_SETMASK, [])
    for s in range(1, 32):
        if s not in (9, 19): signal.signal(s, signal.SIG_DFL)
    os.closerange(3, 256); os.setsid()
    os.execve('/usr/bin/busybox', ['sh', '/trial/early.sh'], dict(PATH='/usr/bin:/usr/sbin', HOME='/', TERM='linux'))
def inside(pid, cmd, timeout=60, log=None):
    fd = os.pidfd_open(pid)
    # A second fork is needed to land in the pid namespace.
    code = 'import os,sys\nfd=int(sys.argv[1]);os.setns(fd,%d)\np=os.fork()\nif p: sys.exit(os.waitstatus_to_exitcode(os.waitpid(p,0)[1]))\nos.execve("/bin/bash",["bash","-c",sys.argv[2]],dict(PATH="/usr/bin:/usr/sbin:/bin",HOME="/storage",XDG_RUNTIME_DIR="/var/run/0-runtime-dir"))' % NS
    (ME/'probe').mkdir(exist_ok=True)
    def cg(): (ME/'probe/cgroup.procs').write_text(str(os.getpid()))
    try: r = subprocess.run([sys.executable, '-I', '-c', code, str(fd), cmd], pass_fds=[fd], preexec_fn=cg, text=True, errors='replace', capture_output=True, timeout=timeout)
    finally: os.close(fd)
    return r.returncode, r.stdout + r.stderr
QUEUED = (T/'extra.sh').exists() and 'bird-launch-action' in (T/'extra.sh').read_text()
import fcntl, struct
class Crtc:
    # Read-only DRM queries. A new framebuffer id on the active CRTC is a page flip.
    def __init__(self):
        self.fd = os.open('/dev/dri/card1', os.O_RDWR | os.O_CLOEXEC)
        try: fcntl.ioctl(self.fd, 0x641F)  # the first opener becomes master; hand it back
        except OSError: pass
        n = bytearray(64); fcntl.ioctl(self.fd, 0xC04064A0, n)
        c = struct.unpack_from('4I', n, 32)[1]; ids = (ctypes.c_uint32*c)()
        q = bytearray(64); struct.pack_into('Q', q, 8, ctypes.addressof(ids)); struct.pack_into('I', q, 36, c)
        fcntl.ioctl(self.fd, 0xC04064A0, q); self.ids = list(ids); self.last = self.fb()
    def fb(self):
        out = []
        for i in self.ids:
            b = bytearray(104); struct.pack_into('I', b, 12, i); fcntl.ioctl(self.fd, 0xC06864A1, b); out.append(struct.unpack_from('I', b, 16)[0])
        return out
def unit_cpu():
    # Milliseconds by service cgroup. Cheap enough to read at each mark.
    out = {}
    # systemd units, or bird-init's one cgroup per service.
    for f in [ME/'init.scope/cpu.stat', *ME.glob('system.slice/*/cpu.stat'), *ME.glob('bird/*/cpu.stat')]:
        try: out[f.parent.name] = int(f.read_text().split(None, 2)[1])//1000
        except OSError: pass
    return out
PCM = P('/proc/asound/card0/pcm0p/sub0/status')
def foreground(proc):
    # cgroup.procs is read from outside the namespace, so these are host
    # PIDs. Never credit an installed or unrelated process to the trial.
    for group in ME.glob('system.slice/bird-content-*.scope/cgroup.procs'):
        try:
            pids = read(group).split()
        except OSError:
            continue
        for pid in pids:
            try:
                name = read(proc/pid/'comm')
            except OSError:
                continue
            if name in ('retroarch', 'retroarch32', 'mpv', 'luajit', 'ppsspp'):
                return name

def game_marks(seen, root, crtc, flips):
    now = lambda: round(time.monotonic(), 3)
    f = crtc.fb()
    if f != crtc.last: crtc.last = f; flips.append((now(), f))
    s = PCM.read_text()
    if 'state: RUNNING' in s and 'running' not in seen: seen['pcm_running'] = seen.setdefault('running', now())
    if 'state: RUNNING' in s and 'sound' not in seen:
        hw = [l for l in s.splitlines() if l.startswith('hw_ptr')][0].split(':')[1]
        if int(hw) > 0: seen['sound'] = now()
    if 'provider' not in seen and (root/'run/bird/content-session.pid').is_file():
        name = foreground(P('/proc'))
        if name:
            seen['provider'] = seen[name] = now()

def idle_sample(root):
    # Read the nested procfs from outside. An in-guest ps pipeline counts
    # itself and can overlap the one-shot library indexer.
    def processes():
        return sorted(p for p in (root/'proc').iterdir() if p.name.isdigit())
    before = processes()
    rows = []
    for p in before:
        fields = dict(line.split(':', 1) for line in read(p/'smaps_rollup').splitlines()[1:] if ':' in line)
        rows.append((int(p.name), read(p/'comm'), int(fields['Pss'].split()[0])))
    if not rows or rows[0][0] != 1 or before != processes():
        raise RuntimeError('process list changed during idle sample')
    cpu = int(dict(line.split() for line in read(ME/'cpu.stat').splitlines())['usage_usec'])
    return dict(at=time.monotonic(), cpu_us=cpu, pss_kib=sum(row[2] for row in rows), processes=rows)

def main():
    arm, seconds = sys.argv[1], float(sys.argv[2]); cmds = sys.argv[3:]
    idle = cmds[:1] == ['--idle']
    if idle:
        if QUEUED:
            raise ValueError('cannot measure menu idle with queued content')
        cmds = cmds[1:]
    state = dict(knobs=knobs(), sysctl=sysctls(), binfmt=list(binfmt())); out = T/'out'; out.mkdir(exist_ok=True)
    (T/'root').mkdir(exist_ok=True); sh('alsactl', '-f', T/'alsa.state', 'store', ok=False)
    mask = gate(); print(json.dumps(dict(before=mask)), flush=True)
    def terminate(signum, frame):
        raise SystemExit(128 + signum)
    signal.signal(signal.SIGTERM, terminate)
    rd, wr = os.pipe(); pid = 0
    ME.mkdir()  # Never adopt or kill another trial's cgroup.
    try:
        pause(state); P(KNOBS[0]).write_text('performance')
        mid = os.fork()
        if not mid:
            signal.signal(signal.SIGTERM, signal.SIG_DFL)
            (ME/'cgroup.procs').write_text(str(os.getpid()))
            if libc.unshare(NS): os._exit(9)
            k = os.fork()
            if not k:
                try: child(arm)
                except BaseException as e: os.write(2, repr(e).encode() + b'\n')
                os._exit(8)
            os.write(wr, b'%d\n' % k); os.close(wr); _, st = os.waitpid(k, 0); os._exit(os.waitstatus_to_exitcode(st) & 255)
        os.close(wr); pid = int(os.fdopen(rd).readline()); root = P('/proc/%d/root' % pid)
        t0 = time.monotonic(); seen = {}
        marks = dict(first='run/bird/bird-first-frame-ready', profiles='run/bird/profile-contract-ready',
                     apps='run/bird/application-contract-ready', pipe='run/pipewire/pipewire-0',
                     pulse='var/run/0-runtime-dir/pulse/native')
        crtc = Crtc() if QUEUED else None; flips = []; cpu = []
        observer = time.process_time()
        while time.monotonic() - t0 < seconds and not ((len(flips) > 12 and 'sound' in seen) if QUEUED else {'first', 'apps'} <= set(seen)):
            if not P('/proc/%d' % pid).exists(): print('pid 1 exited', flush=True); break
            # bird-init trials bind it over the systemd binary, so both say systemd.
            if read('/proc/%d/comm' % pid) not in ('systemd', 'bird-init'): time.sleep(.005); continue
            seen.setdefault('pid1', round(time.monotonic(), 3))
            count = len(seen) + min(len(flips), 2)
            for k, f in marks.items():
                if k not in seen:
                    try:
                        if (root/f).exists(): seen[k] = round(time.monotonic(), 3)
                    except OSError: pass
            if QUEUED: game_marks(seen, root, crtc, flips)
            if count != len(seen) + min(len(flips), 2) or not cpu: cpu.append((round((time.monotonic() - seen['pid1'])*1000), unit_cpu()))
            time.sleep(.008 if QUEUED else .01)
        if QUEUED: print(json.dumps(dict(poll_cpu_ms=round((time.process_time()-observer)*1000), flips=[(round((t - seen['pid1'])*1000), f) for t, f in flips])), flush=True); os.close(crtc.fd)
        assert 'pid1' in seen, 'never reached systemd'
        cpu.append((round((time.monotonic() - seen['pid1'])*1000), unit_cpu()))
        for (a, x), (b, y) in zip(cpu, cpu[1:]):
            d = sorted(((y[k] - x.get(k, 0), k) for k in y), reverse=True)
            print('cpu %d-%d' % (a, b), ' '.join('%s=%d' % (k.replace('.service', ''), v) for v, k in d if v > 9), flush=True)
        if idle:
            if not {'first', 'apps'} <= set(seen):
                raise RuntimeError('menu or application contract did not arrive')
            time.sleep(12)
            a = idle_sample(root)
            time.sleep(5)
            b = idle_sample(root)
            print(json.dumps(dict(idle=[a, b])), flush=True)
        rc, txt = inside(pid, 'systemctl show -p UserspaceTimestampMonotonic -p FinishTimestampMonotonic -p GraphicalTimestampMonotonic --value; systemctl --failed --no-legend --plain; cat /run/bird/application-contract-ready')
        print(json.dumps(dict(arm=arm, zero=seen['pid1'], from_pid1={k: round((v - seen['pid1'])*1000) for k, v in seen.items()}, info=txt)), flush=True)
        for c in cmds:
            rc, txt = inside(pid, c, timeout=max(90, seconds)); print('== %s\nrc=%s\n%s' % (c, rc, txt), flush=True)
            if rc:
                raise RuntimeError('probe failed', rc)
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        try:
            tree_kill()
        finally:
            resume(state)
        time.sleep(.5)
        print((out/'pre.log').read_text()[-1500:] if not pid or 'entering' not in (out/'pre.log').read_text() else 'entered', flush=True)
        after = gate()
        if after['cpu'] != mask['cpu']:
            raise RuntimeError('CPU mask changed', mask, after)
        print(json.dumps(dict(after=after, knobs_changed={k: (v, knobs().get(k)) for k, v in state['knobs'].items() if knobs().get(k) != v})), flush=True)

if __name__ == '__main__':
    main()
