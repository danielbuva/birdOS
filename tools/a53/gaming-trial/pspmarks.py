# On the unit, under quiet.sh, lab.sh and shadow.sh on. argv: OUT N OLD OLD_ASSETS NEW NEW_ASSETS SYSTEM GAME...   Where the time of a PSP start goes, two PPSSPP programs by turns.
# Both programs and their assets have to lie in the same kind of place (OLD: a copy of the installed one in memory), and all of it is read before each start. GAME is a file in /storage/roms/PSP.
# way fresh = each start gets a new copy of the settings folder SYSTEM, used = the program goes on with the folder that its last start left (first only made, not counted). The folders used-old and used-new stay for a look.
# ms from the launch request: starts.py's session, buffer, picture, sound, and proc = the program's own process begins (10 ms steps), exec = it runs the program, egl = libEGL is mapped, gpu = the GPU is open, sound card as `sound`.
import shutil, sys; A = sys.argv; sys.argv = [A[0], A[1], '0']; exec(open(A[0].rsplit('/', 1)[0]+'/starts.py' if '/' in A[0] else 'starts.py').read().split('KINDS =')[0])
N = int(A[2]); PROG = {'old': (A[3], A[4]), 'new': (A[5], A[6])}; system = A[7]; EXE = '/usr/bin/ppsspp'; C = '/storage/.config/ppsspp'; mounts = []
def bind(a, b): sp.run(['mount', '--bind', a, b], check=True); mounts.append(b)
def undo(n=0):
    while len(mounts) > n: wait(lambda: sp.run(['umount', mounts[-1]], capture_output=True).returncode == 0, 30, 'still in use'); mounts.pop()
class Marks(threading.Thread):
    def __init__(s): super().__init__(daemon=True); s.at = {}; s.go = True; s.start()
    def run(s):
        want = os.stat(EXE).st_ino, os.stat(EXE).st_size; pid = None; q = now()
        while s.go and now()-q < 20 and len(s.at) < 4:
            t = now()
            if not pid:
                for p in glob.glob('/proc/[0-9]*'):
                    try:
                        x = os.stat(p+'/exe')
                        if (x.st_ino, x.st_size) == want: pid = p; s.at['exec'] = now(); s.at['proc'] = int(r(p+'/stat').rsplit(')', 1)[1].split()[19])/100+time.clock_gettime(time.CLOCK_MONOTONIC)-time.clock_gettime(time.CLOCK_BOOTTIME); break
                    except OSError: pass
            else:
                if 'egl' not in s.at and 'libEGL' in r(pid+'/maps'): s.at['egl'] = now()
                if 'gpu' not in s.at:
                    try: 'gpu' not in s.at and any('/dev/dri/' in os.readlink(f) for f in glob.glob(pid+'/fd/*')) and s.at.update(gpu=now())
                    except OSError: pass
            time.sleep(max(0, .004-(now()-t)))
def start(game, arm, way):
    d = L+('sys-start' if way == 'fresh' else 'used-'+arm)
    if way != 'used': shutil.rmtree(d, ignore_errors=True); shutil.copytree(system, d)
    wait(lambda: not busy() and not claims() and not sounds(), 60, 'something is open'); [os.unlink(f) for f in glob.glob('/storage/roms/savestates/**/*.ppst', recursive=True)]
    bind(d, C+'/PSP/SYSTEM'); bind(PROG[arm][1], C+'/assets'); bind(PROG[arm][0], EXE); [cache(f, True) for f in glob.glob(C+'/assets/*')+[EXE] if os.path.isfile(f)]
    m = Marks(); ok = once(arm, 'PSP/'+game, EXE, 'make' if way == 'make' else 'again'); m.go = False; m.join(2); undo(); l = open(out).read().splitlines(); o = json.loads(l[-1]); o.update(way=way, **{k: round(v*1000-o['mono']) for k, v in m.at.items()})
    open(out, 'w').write('\n'.join(l[:-1]+[json.dumps(o)])+'\n'); assert ok, 'stopped'
try:
    for game in A[8:]:
        for a in PROG: start(game, a, 'make')
        for i in range(N):
            for way in ('fresh', 'used')[::1 if i % 2 == 0 else -1]:
                for a in ('old', 'new') if i % 2 == 0 else ('new', 'old'): start(game, a, way)
finally: undo()
