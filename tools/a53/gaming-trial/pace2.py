# Runs on B. argv: GAME PAIRS MODE... GAME is GB|SNES|N64. Each MODE is default|nothread|swap2|delay. Lab files live in /run/bird-lab only.
import ctypes, fcntl, glob, json, mmap, os, random, re, signal, socket, struct, subprocess as sp, sys, threading, time, zlib
signal.signal(signal.SIGTERM, lambda *a: sys.exit(1)); L = '/run/bird-lab/'; P = '/run/bird/'; REC = P+'content-session.pid'
GAME = dict(N643=('Mupen64Plus-Next','mupen64plus_next','N64','MarioKart64','z64'), GB=('Gambatte','gambatte','GB','KirbysDreamLand','gb'), SNES=('Snes9x','snes9x','SNES','YoshisIsland','sfc'), N64=('Mupen64Plus-Next','mupen64plus_next','N64','SuperMario64','z64'),
 GBA=('mGBA','mgba','GBA','VRally3','gba'), MD=('Genesis Plus GX','genesis_plus_gx','MD','BatmanRobin','md'), PS=('PCSX-ReARMed','pcsx_rearmed','PS','VagrantStory','chd'), GT2=('PCSX-ReARMed','pcsx_rearmed','PS','GranTurismo2','chd'), TOBAL=('PCSX-ReARMed','pcsx_rearmed','PS','Tobal2','chd'), SOUL=('PCSX-ReARMed','pcsx_rearmed','PS','SoulBlade','chd'), CASTLE=('mGBA','mgba','GBA','ClassicCastlevania','zip'), FC=('Nestopia','nestopia','FC','Recca','nes'), PCE=('Beetle PCE Fast','beetle_pce_fast','PCE','SoldierBlade','pce'), GG=('Gearsystem','gearsystem','GG','GunstarHeroes','gg'), NEOCD=('NeoCD','neocd','NEOCD','SamuraiRPG','chd'), S32X=('PicoDrive','picodrive','32X','VirtuaRacing','32x'), DC=('Flycast','flycast2021','DREAMCAST','CrazyTaxi','chd'), DC2=('Flycast','flycast2021','DREAMCAST','Soulcalibur','chd'), N642=('Mupen64Plus-Next','mupen64plus_next','N64','FZeroX','z64'), PS2=('PCSX-ReARMed','pcsx_rearmed','PS','SilentHill','chd'), SCD=('Genesis Plus GX','genesis_plus_gx','SEGACD','BatmanReturns','chd'), FC2=('Nestopia','nestopia','FC','CastlevaniaIII','nes'), PCE2=('Beetle PCE Fast','beetle_pce_fast','PCE','Parodius','pce'), GG2=('Gearsystem','gearsystem','GG','SonicTripleTrouble','gg'), S32X2=('PicoDrive','picodrive','32X','VirtuaFighter','32x'))[sys.argv[1]]
if sys.argv[1] == 'GBA' and os.environ.get('GBA_ROM'): GAME = GAME[:3] + tuple(os.environ['GBA_ROM'].rsplit('.', 1))   # another GBA game, NAME.ext
PAIRS = int(sys.argv[2])
CFG = f'/storage/.config/retroarch/config/{GAME[0]}/{GAME[3]}.cfg'; ROM = f'/storage/roms/{GAME[2]}/{GAME[3]}.{GAME[4]}'
find = lambda: glob.glob(f'/storage/bird-data/States/{GAME[1]}_p2_s*/{GAME[2]}/{GAME[3]}.{GAME[4]}/{GAME[3]}.state.auto'); FIX = L+'fixture-'+GAME[2]+GAME[3]
STATES = find()
SAVE = f'/storage/bird-data/Saves/{GAME[1]}_p2/{GAME[2]}/{GAME[3]}.{GAME[4]}/{GAME[3]}.srm'
def srm():   # a position counts only beside the in-game save it was made with (memory only: shadow.sh)
    if not re.search(r'bird-shadow\S* /storage/bird-data/Saves ', open('/proc/self/mountinfo').read()): return
    if os.path.exists(SAVE): os.unlink(SAVE)
    if os.path.exists(FIX+'.srm'): os.makedirs(os.path.dirname(SAVE), exist_ok=True); open(SAVE, 'wb').write(open(FIX+'.srm', 'rb').read())
MAX = '/sys/devices/system/cpu/cpufreq/policy0/scaling_max_freq'
def top(v):
    with open(MAX, 'w') as f: f.write(v)
    e = time.monotonic()+3
    while r(MAX) != v and time.monotonic() < e: time.sleep(.02)
    assert r(MAX) == v, 'clock limit'
OV = dict(f1416='', f1008='', more='', prep='', default='', nothread='video_threaded = "false"\n', swap2='video_threaded = "false"\nvideo_max_swapchain_images = "2"\n', delay='video_threaded = "false"\nvideo_max_swapchain_images = "2"\nvideo_frame_delay = "1"\nvideo_frame_delay_auto = "true"\n')
def r(p, d=''):
    try:
        with open(p, errors='replace') as f: return f.read().strip()
    except OSError: return d
now = lambda: time.clock_gettime_ns(time.CLOCK_BOOTTIME)
def gate():
    b = '/sys/class/power_supply/battery/'; u = '/sys/class/power_supply/axp20x-usb/'
    t = max(int(r(f'/sys/class/thermal/thermal_zone{i}/temp','999999')) for i in range(4)); soc = int(r(b+'capacity','0'))
    assert soc >= 20 and r(b+'health') == r(u+'health') == 'Good' and r(u+'online') == '1' and t < 85000, (soc, t)
    return dict(soc=soc, mC=t)
pad = next(e for e in glob.glob('/sys/class/input/event*') if r(e+'/device/name') == 'H700 Gamepad')
padfd = os.open('/dev/input/'+os.path.basename(pad), os.O_RDWR | os.O_CLOEXEC | os.O_NONBLOCK)
MINE = open(L+'mine.log', 'a', buffering=1)
def key(c, v): MINE.write(f'{time.monotonic():.4f} {c} {v}\n'); os.write(padfd, struct.pack('=qqHHi', 0, 0, 1, c, v) + struct.pack('=qqHHi', 0, 0, 0, 0, 0))
def tap(c, d=0.08):
    t = now(); key(c, 1); time.sleep(d); key(c, 0); return t
START = 315
class Watch(threading.Thread):
    '''Each vblank: which buffer the CRTC scans out and a checksum of sampled rows.'''
    def __init__(s): super().__init__(daemon=True); s.rows = []; s.go = True; s.err = None; s.maps = {}
    step = 6
    def checksum(s, rows): return zlib.crc32(b''.join(rows))
    def sample(s, m):
        data, pitch, end, height = m
        return s.checksum(data[y*pitch:y*pitch+end] for y in range(6, height, s.step))
    def run(s):
        try:
            s.fd = os.open('/dev/dri/card1', os.O_RDWR | os.O_CLOEXEC)
            try: fcntl.ioctl(s.fd, 0x641f)  # DROP_MASTER, if this opened as master
            except OSError: pass
            while s.go:
                v = bytearray(24); struct.pack_into('IIQ', v, 0, 1, 1, 0); fcntl.ioctl(s.fd, 0xc018643a, v)
                t = now(); c = bytearray(104); struct.pack_into('I', c, 12, s.crtc); fcntl.ioctl(s.fd, 0xc06864a1, c); fb = struct.unpack_from('I', c, 16)[0]
                if not fb: continue
                m = s.maps.get(fb) or s.map(fb)
                s.rows.append((t, fb, s.sample(m), now()))
        except Exception as x: s.err = repr(x)
    def map(s, fb):
        g = bytearray(104); struct.pack_into('I', g, 0, fb); fcntl.ioctl(s.fd, 0xc06864ce, g)
        w, h, fmt, fl, h0, *_ = struct.unpack_from('5I', g, 4); pitch, = struct.unpack_from('I', g, 36); off, = struct.unpack_from('I', g, 52); mod, = struct.unpack_from('Q', g, 72)
        if not h0: raise RuntimeError('no handle')
        p = bytearray(12); struct.pack_into('IIi', p, 0, h0, 0x80000, -1); fcntl.ioctl(s.fd, 0xc00c642d, p); d = struct.unpack_from('i', p, 8)[0]
        s.info = dict(w=w, h=h, pitch=pitch, mod=mod, off=off); mm = mmap.mmap(d, os.lseek(d, 0, 2), mmap.MAP_SHARED, mmap.PROT_READ); os.close(d)
        fcntl.ioctl(s.fd, 0x40086409, struct.pack('II', h0, 0))
        end = w*(2 if g[12:16] == b'RG16' else 4)
        if end > pitch: raise RuntimeError('unsupported scanout format')
        s.maps[fb] = (memoryview(mm)[off:], pitch, end, h); return s.maps[fb]
def crtc():
    fd = os.open('/dev/dri/card1', os.O_RDWR | os.O_CLOEXEC); a = (ctypes.c_uint32*8)(); b = bytearray(64); struct.pack_into('4Q', b, 0, 0, ctypes.addressof(a), 0, 0); struct.pack_into('4I', b, 32, 0, 8, 0, 0)
    fcntl.ioctl(fd, 0xc04064a0, b); os.close(fd); return a[0]
def udp(m, reply=False):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(5); s.sendto(m, ('127.0.0.1', 55355))
    return s.recv(4096).decode(errors='replace').strip() if reply else None
def session(mode, body):
    out = dict(mode=mode, gate=gate(), gov0=r('/sys/devices/system/cpu/cpufreq/policy0/scaling_governor'))
    late = 'video_frame_delay_auto = "true"\nvideo_frame_delay = "0"\n' if os.environ.get('LATE') else ''
    if OV[mode] or late: assert not (late and os.path.exists(CFG)); open(CFG, 'w').write(OV[mode]+late)
    elif os.path.exists(CFG): os.unlink(CFG)
    if mode == 'prep': assert not STATES, 'state already there'
    else: STATES[:] = find(); assert len(STATES) == 1, STATES
    if mode not in ('prep', 'more') and not os.path.exists(FIX): open(FIX,'wb').write(open(STATES[0],'rb').read())
    if mode not in ('prep', 'more'): open(STATES[0],'wb').write(open(FIX,'rb').read())
    srm()
    if mode not in ('prep', 'more') and GAME[2] == 'DREAMCAST':  # the saved positions name these exact memory cards
        for f in os.listdir(L+'vmu0'): open('/storage/roms/bios/dc/'+f, 'wb').write(open(L+'vmu0/'+f, 'rb').read())
    if os.path.exists(L+'trace'): os.unlink(L+'trace')
    assert not os.path.exists(REC) and not glob.glob(P+'content-runner-*.state')
    for n, b in (('bird-launch-request', f'1\nx\nKirby\n{ROM}\n'), ('bird-launch-action', '10\n')):
        open(P+n+'.lab', 'w').write(b); os.rename(P+n+'.lab', P+n)
    e = r(P+'initramfs-launcher.pid')
    if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e), signal.SIGTERM)
    else: sp.run(['systemctl', 'restart', 'essway'], timeout=20)
    t = time.monotonic(); unit = inv = None
    try:
        while not re.search(r'^control_group=/', r(REC), re.M): assert time.monotonic()-t < 20, 'no session'; time.sleep(.01)
        rec = r(REC); unit, inv = (re.search('^%s=(.*)' % k, rec, re.M)[1] for k in ('unit', 'invocation_id'))
        while 'RUNNING' not in r('/proc/asound/card0/pcm0p/sub0/status'): assert time.monotonic()-t < 20, 'no sound'; time.sleep(.01)
        pid = sp.run(['pidof', 'retroarch'], capture_output=True, text=True).stdout.split()[0]
        out['exe'] = os.readlink(f'/proc/{pid}/exe'); out['gov'] = r('/sys/devices/system/cpu/cpufreq/policy0/scaling_governor')
        if mode[0] == 'f': top(mode[1:]+'000')
        prep(out) if mode in ('prep', 'more') else body(out)
        out['khz'] = r('/sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq'); out['mC'] = gate()['mC']
        out['pcm'] = r('/proc/asound/card0/pcm0p/sub0/status'); out['game'] = GAME[2]+'/'+GAME[3]; out['threads'] = sorted(r(f) for f in glob.glob(f'/proc/{pid}/task/*/comm'))
    finally:
        key(547, 0); key(START, 0); out['exit'] = now()
        if mode[0] == 'f': top('1416000')
        if unit and os.path.exists(REC): sp.run(['bird-scope', 'stop', unit, inv], capture_output=True, timeout=30)
        t = time.monotonic()
        while (os.path.exists(REC) or glob.glob(P+'content-runner-*.state')) and time.monotonic()-t < 20: time.sleep(.03)
    t = time.monotonic()  # the state now lands behind the menu
    while (glob.glob(P+'unsaved-*') or glob.glob(P+'done-*')) and time.monotonic()-t < 45: time.sleep(.03)
    assert not glob.glob(P+'unsaved-*'), 'a save is still waiting'
    if os.path.exists(CFG): os.unlink(CFG)
    log = r('/storage/bird-data/Bird/log/stock-root-content-latest.log')
    out['resumed'] = 'Resume applied' in log
    if mode not in ('prep', 'more'): assert out['resumed'], 'the saved position was not used'
    out['log'] = re.findall(r'.*(?:Frames pushed|verride|New FB|Frame delay|frame delay|Average monitor|Buffer size|Period:|threaded|State\]|Geometry).*', log)[:40]
    out['exec'] = [x for x in r('/var/log/exec.log').splitlines() if 'late reading' in x or 'power mode' in x.lower()][-4:]
    out['trace'] = r(L+'trace').splitlines(); return out
def prep(out):
    # PREP="seconds of START and A, seconds of A only"; keeps the last picture to look at
    t = time.monotonic(); i = 0; a, b = map(int, os.environ.get('PREP', '45,0').split(','))
    while time.monotonic()-t < a+b: tap((START, 305, START, 304)[i % 4] if time.monotonic()-t < a else (305, 304)[i % 2], .1); i += 1; time.sleep(.9)
    if os.path.exists(L+'grab.py'):
        time.sleep(1); sp.run([sys.executable, '-B', L+'grab.py', L+'shot-'+sys.argv[1]], capture_output=True)
    out['presses'] = []
def body(out):
    w = Watch(); w.crtc = CRTC; time.sleep(float(os.environ.get('LEAD', 3))); random.seed(PAIRS*1000 + body.n); body.n += 1
    _t = now(); out['ra0'] = udp(b'GET_STATUS\n', True); out['answer_ms'] = (now()-_t)/1e6; pr = []
    key(547, 1)
    for i in range(PAIRS):
        # Pause (game screen settles), then the measured press resumes the picture.
        pr.append((tap(START), 'pause')); time.sleep(.45 + random.random()*.0167*3)
        pr.append((tap(START), 'resume')); time.sleep(.45 + random.random()*.0167*3)
    key(547, 0); time.sleep(.5)
    if sys.argv[3][0] == 'f': c = r('/proc/stat').splitlines()[0].split(); out['run'] = [now()]; time.sleep(20); out['run'].append(now()); d = [int(y)-int(x) for x, y in zip(c[1:9], r('/proc/stat').splitlines()[0].split()[1:9])]; out['idle'] = (d[3]+d[4])/sum(d)
    s0 = now(); q = [sp.Popen([sys.executable, '-c', 'import time\nt=time.monotonic()+.7\nwhile time.monotonic()<t: pass']) for _ in range(8)]
    for x in q: x.wait()
    out['spike'] = [s0, now()]; time.sleep(2)
    w.go = False; out['presses'] = pr; out['watch'] = w.rows; out['watch_err'] = w.err; out['fb'] = getattr(w, 'info', None)
body.n = 0
CRTC = crtc()
if __name__ == '__main__':
    for m in sys.argv[3:]: print(json.dumps(session(m, body)), flush=True)
