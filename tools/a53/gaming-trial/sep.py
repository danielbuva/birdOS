# On the unit, at the menu.   python3 -B /run/bird-lab/sep.py OUT.jsonl N AGAIN GAME   (GAME: a file in /storage/roms/PSP; run it under quiet.sh)
# Measures a PSP game from the press to its first picture, with PPSSPP inside SYSTEM (t), in an image of its own that is mounted within the press (s), and in that
# image, mounted and read before the press (r). One start to warm up and to learn which files a start uses, N cold ones of each by turns, then AGAIN warm ones of t and s.
# Cold: before each start posix_fadvise drops PPSSPP, its assets, all libraries that a start had mapped, SYSTEM and the image. The game itself is read into memory first,
# if it is under 300 MB, so that its size on the card is not part of the result. Nothing else is dropped, and drop_caches is not used.
# A line for each start, in ms from the press: session, wrapper (sepwrap entered), mount and assets (how long each took), sound, buffer (first drawing, may be black),
# picture (first one that is not black). "card" is the MB read from the card up to that picture, "mb before" what lay in memory of PPSSPP, SYSTEM, the image and the game.
# Beside it: shadow.sh on (saves and settings in memory), starts.py and grab.py in /run/bird-lab, sepwrap (from sepwrap.c) and sepload.py in /run/bird-lab/sep,
# and the image /storage/roms/bird-sep/ppsspp.sq: usr/bin/ppsspp and usr/config/ppsspp of the unit's own SYSTEM, made with
#   mksquashfs DIR ppsspp.sq -comp zstd -Xcompression-level 19 -b 128K -no-xattrs -noappend -all-root
# It stops above 70 degrees and outside 20 to 70 % battery. It lays sepwrap over /usr/bin/ppsspp and takes it off again at the end, also after a fault.
import sys; A = sys.argv; sys.argv = [A[0], A[1], '0']; exec(open('/run/bird-lab/starts.py').read().split('KINDS =')[0])
import shutil; N, AGAIN, G = int(A[2]), int(A[3]), '/storage/roms/PSP/'+A[4]; D = L+'sep/'; EXE = '/usr/bin/ppsspp'; CONF = '/storage/.config/ppsspp/assets'; IMAGE = '/storage/roms/bird-sep/ppsspp.sq'
os.chdir('/'); keep = [S[:-1], '/storage/roms/PSP/PSP', '/storage/roms/savestates', '/storage/.config/ppsspp/PSP']
mounted = lambda p: p in [l.split()[1] for l in open('/proc/mounts')]
def off(p):
    while mounted(p): wait(lambda: sp.run(['umount', p], capture_output=True).returncode == 0, 30, 'still in use '+p)
def pages(f):
    n = os.path.getsize(f); h = os.open(f, os.O_RDONLY); a = libc.mmap(None, n, 1, 1, h, 0); v = ctypes.create_string_buffer((n+4095)//4096); libc.mincore(a, n, v); libc.munmap(a, n); os.close(h); return sum(x & 1 for x in v.raw)*4//1024
def back(): [(shutil.rmtree(p, ignore_errors=True) if not os.path.ismount(p) else [shutil.rmtree(q) if os.path.isdir(q) and not os.path.islink(q) else os.unlink(q) for q in glob.glob(glob.escape(p)+'/*')], shutil.copytree(D+f'keep/{i}', p, symlinks=True, dirs_exist_ok=True)) for i, p in enumerate(keep)]   # as before the first start: all of it lies in memory
def covered(p):   # the deepest mount over p is a memory copy of the shadow
    m = max((l.split() for l in open('/proc/self/mountinfo') if p == l.split()[4] or p.startswith(l.split()[4].rstrip('/')+'/')), key=lambda x: len(x[4])); return 'bird-shadow' in m[3] or 'bird-shadow' in m[4]
for p in keep: assert covered(p), ('not in memory', p)
FILES = [EXE]
def start(way, cold, tag):
    global FILES
    wait(lambda: not busy() and not claims() and not sounds(), 60, 'something is open'); off(CONF); back(); label = way; way = 's' if way == 'r' else way
    if cold: off(D+'part')
    open(D+'way', 'w').write(way); os.path.exists(D+'took') and os.unlink(D+'took'); o = dict(way=label, tag=tag, heat=gate())
    if cold:
        for f in FILES+['/flash/SYSTEM', IMAGE]: cache(f, False)
    if label == 'r':   # the image mounted and its own start files read before the press; the libraries from SYSTEM stay out of memory
        sp.run([sys.executable, '-B', D+'sepload.py', 'mount', IMAGE, D+'part'], check=True)
        for f in [D+'part/usr/bin/ppsspp']+[f.replace(D+'sys', D+'part') for f in FILES if '/usr/config/ppsspp/' in f]: open(f, 'rb').read()
    cache(G, True) if o['heat'] and os.path.getsize(G) < 3e8 else None
    time.sleep(1.5); o['mb before'] = [pages(D+'sys/usr/bin/ppsspp'), pages('/flash/SYSTEM'), pages(IMAGE), pages(G)]; c0 = int(r('/sys/block/mmcblk0/stat').split()[2]); w = Panel(None); w.start(); time.sleep(.4); t0 = now(); ms = lambda t: round((t-t0)*1000, 1)
    for n, b in (('bird-launch-request', f'1\nx\nG\n{G}\n'), ('bird-launch-action', '10\n')): open(P+n+'.lab', 'w').write(b); os.rename(P+n+'.lab', P+n)
    e = r(P+'initramfs-launcher.pid')
    if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e), signal.SIGTERM)
    else: sp.run(['systemctl', '--no-block', 'restart', 'essway'], timeout=20)
    try:
        o['session'] = ms(wait(lambda: re.search('^control_group=/', r(REC), re.M), 20, 'no session')); o['sound'] = ms(wait(sounds, 60, 'no sound')); q = now()
        while now()-q < 45 and not any(not p for _, _, p in w.rows): time.sleep(.02)
        k = r(D+'took').split(); assert len(k) == 5 and k[0] == way, ('wrapper', k); o['fresh'] = int(k[1]); o['wrapper'] = ms(int(k[2])/1e9); o['mount'] = round((int(k[3])-int(k[2]))/1e6, 2); o['assets'] = round((int(k[4])-int(k[3]))/1e6, 2)
        if tag == 'first':
            for p in glob.glob('/proc/[0-9]*'):
                if r(p+'/comm') in ('ppsspp', 'bird-kiosk'): FILES += [x.split(None, 5)[5] for x in r(p+'/maps').splitlines() if len(x.split(None, 5)) == 6 and x.split(None, 5)[5].startswith('/usr/')]
        o['card'] = round((int(r('/sys/block/mmcblk0/stat').split()[2])-c0)/2048, 2)
        time.sleep(3); w.go = False; w.join(2); o['panel'] = w.err; o['buffer'] = ms(w.rows[0][0]) if w.rows else None; o['picture'] = next((ms(t) for t, _, p in w.rows if not p), None); o['seen'] = [mounted(D+'part'), mounted(CONF)]; o['rows'] = [(ms(t), p) for t, _, p in w.rows[:8]]
    except BaseException as x: import traceback; o['error'] = traceback.format_exc()[-600:]
    finally:
        w.go = False
        if os.path.exists(REC): key(314, 1); time.sleep(.1); key(315, 1); time.sleep(.1); key(315, 0); key(314, 0)
        for c in list(held): key(c, 0)
        wait(lambda: not busy() and not claims() and menu(), 60, 'the game stayed'); wait(lambda: not sounds(), 20, 'the sound stayed'); print(json.dumps(o), file=open(out, 'a')); assert 'error' not in o, o['error']
os.makedirs(D+'part', exist_ok=True); os.makedirs(D+'sys', exist_ok=True); assert not mounted(EXE)
for i, p in enumerate(keep): shutil.copytree(p, D+f'keep/{i}', symlinks=True, dirs_exist_ok=True)
try:
    sp.run(['mount', '--bind', '/', D+'sys'], check=True); a, b = (sp.check_output(['sha256sum', p]).split()[0] for p in (EXE, D+'sys/usr/bin/ppsspp')); assert a == b
    sp.run(['mount', '--bind', D+'sepwrap', EXE], check=True)
    start('t', True, 'first'); FILES = sorted({os.path.realpath(D+'sys'+x) for x in FILES if os.path.isfile(D+'sys'+x)} | {os.path.join(d, f) for d, _, n in os.walk(D+'sys/usr/config/ppsspp/assets') for f in n}); open(D+'files.txt', 'w').write('\n'.join(FILES)+'\n')
    for i in range(N):
        for way in ('tsr', 'rst', 'srt')[i % 3]: start(way, True, 'cold')
    for i in range(AGAIN):
        for way in ('ts', 'st')[i % 2]: start(way, False, 'again')
finally:
    for p in (EXE, CONF, D+'part', D+'sys'): off(p)
    back()
