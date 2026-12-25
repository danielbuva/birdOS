# On the unit, at the menu.   python3 -B /run/bird-lab/sep/sepload.py OUT.jsonl N
# Measures only the loading of three emulators, without a game: the files a start reads, read whole, and the core opened, in a fresh process each time.
# By turns, N times: system = from the unit's own SYSTEM (left out for what it lacks), all = from one common image that is mounted already,
# own = from an image of its own, mounted within the time, ready = the same image, mounted and read before the time starts.
# Before each try posix_fadvise drops those files, SYSTEM and the images. A line gives ms, the part of it that mounting took, MB of the files and MB read from the card.
# Beside it: /storage/roms/bird-sep with all.sq, ds.sq, scummvm.sq (paths as in SYSTEM) and fbneo.sq (only the core, at its top); a missing one is left out. Made as sep.py says.
# "sepload.py mount IMAGE DIR" only mounts one, with the loop device's read_ahead_kb 0, as sep.py needs it. It stops above 70 degrees.
import ctypes, fcntl, glob, json, os, struct, subprocess as sp, sys, time
D = '/run/bird-lab/sep/'; I = '/storage/roms/bird-sep/'; C = 'usr/lib/libretro/'; V = 'usr/share/scummvm-core/'; X = 'usr/config/drastic/'
JOBS = dict(fbneo=[C+'fbneo_libretro.so'], ds=[X+n for n in ('drastic', 'drastic_logo_0.raw', 'drastic_logo_1.raw', 'system/drastic_bios_arm7.bin', 'system/drastic_bios_arm9.bin', 'game_database.xml', 'usrcheat.dat')], scummvm=[C+'scummvm_libretro.so'])
libc = ctypes.CDLL(None, use_errno=True)
def attach(image, where):
    c = os.open('/dev/loop-control', os.O_RDWR); n = fcntl.ioctl(c, 0x4C82); os.close(c); loop, data = os.open(f'/dev/loop{n}', os.O_RDONLY), os.open(image, os.O_RDONLY)
    fcntl.ioctl(loop, 0x4C0A, struct.pack('II', data, 0)+struct.pack('QQQQQIIII64s64s32sQQ', 0, 0, 0, 0, 0, n, 0, 0, 5, b'', b'', b'', 0, 0)+bytes(64))
    if libc.mount(f'/dev/loop{n}'.encode(), where.encode(), b'squashfs', 7, None): raise OSError(ctypes.get_errno(), 'mount')
    open(f'/sys/block/loop{n}/queue/read_ahead_kb', 'w').write('0'); os.close(loop); os.close(data)
if sys.argv[1] == 'mount': attach(*sys.argv[2:4]); sys.exit()
if sys.argv[1] == 'child':
    image, root = sys.argv[2:4]; t = time.perf_counter(); m = 0
    if image != '-': attach(image, root); m = time.perf_counter()-t
    for f in sys.argv[4:]:
        h = os.open(root+'/'+f, os.O_RDONLY)
        while os.read(h, 1 << 20): pass
        os.close(h)
        if f.endswith('.so'): ctypes.CDLL(root+'/'+f)
    print(json.dumps([round((time.perf_counter()-t)*1000, 1), round(m*1000, 1)]), flush=True); os._exit(0)
card = lambda: int(open('/sys/block/mmcblk0/stat').read().split()[2])/2048   # MB read from the card so far
def drop(f): h = os.open(f, os.O_RDONLY); os.posix_fadvise(h, 0, 0, os.POSIX_FADV_DONTNEED); os.close(h)
def off(p):
    for _ in range(100):
        if not any(l.split()[1] == p for l in open('/proc/mounts')): return
        libc.umount(p.encode()); time.sleep(.05)
    raise SystemExit('still in use '+p)
out, N = sys.argv[1], int(sys.argv[2]); JOBS = {k: v for k, v in JOBS.items() if os.path.exists(I+k+'.sq')}; JOBS['scummvm'] += [V+'theme/scummmodern.zip']
[os.makedirs(D+x, exist_ok=True) for x in ('all', 'own')]
try:
    attach(I+'all.sq', D+'all')
    for i in range(N):
        for job, names in JOBS.items():
            ways = (['all'] if job != 'fbneo' else [])+['own', 'ready']+(['system'] if all(os.path.exists('/'+f) for f in names) else []); ways = ways[i % len(ways):]+ways[:i % len(ways)]
            for way in ways:
                files = names if job != 'fbneo' or way == 'system' else ['fbneo_libretro.so']   # that image was made for an earlier test, with the file at its top
                t = max(int(open(f).read()) for f in glob.glob('/sys/class/thermal/thermal_zone*/temp')); assert t < 70000, t
                for f in names: job == 'fbneo' or drop(D+'all/'+f); way == 'system' and drop('/'+f)
                for f in ('/flash/SYSTEM', I+'all.sq', I+job+'.sq'): drop(f)
                root = dict(all=D+'all', own=D+'own', ready=D+'own', system='')[way]
                if way == 'ready': attach(I+job+'.sq', root); [open(root+'/'+f, 'rb').read() for f in files]
                time.sleep(.3)
                r0 = card()
                v = json.loads(sp.run([sys.executable, '-B', __file__, 'child', I+job+'.sq' if way == 'own' else '-', root, *files], check=True, capture_output=True, text=True).stdout); r1 = card(); off(D+'own')
                print(json.dumps(dict(job=job, way=way, ms=v[0], mount=v[1], card=round(r1-r0, 2), mb=round(sum(os.path.getsize((D+'all/' if job != 'fbneo' else '/')+f) for f in names)/1e6, 1), heat=t)), file=open(out, 'a'))
finally: off(D+'own'); off(D+'all')
