# On the unit, lab.sh and shadow.sh on. argv: OUT N ROM|- BUILD ASSETS SYSTEM   Starts one PSP game N times with the installed PPSSPP and N times with BUILD, by turns, all in memory before.
# ROM is put over WipeoutPulse.cso. ASSETS is the folder that belongs to BUILD, SYSTEM a folder of settings (each start gets a fresh copy, since 2.0.2 rewrites old ones).
# The fields are those of starts.py, kind `again`, label shipped or trial; rss = MB in memory when it was left.
import shutil, sys; A = sys.argv; sys.argv = [A[0], A[1], '0']; exec(open(__file__.rsplit('/', 1)[0]+'/starts.py').read().split('KINDS =')[0])
rom, build, assets, system = A[3:7]; EXE = '/usr/bin/ppsspp'; C = '/storage/.config/ppsspp'; mounts = []
def bind(a, b): sp.run(['mount', '--bind', a, b], check=True); mounts.append(b)
def undo(n):
    while len(mounts) > n: sp.run(['umount', mounts[-1]], check=True); mounts.pop()
def libs(p): return [x.split()[2] for x in sp.run(['/lib/ld-linux-aarch64.so.1', '--list', p], capture_output=True, text=True).stdout.splitlines() if '=> /' in x]
try:
    rom != '-' and bind(rom, '/storage/roms/PSP/WipeoutPulse.cso'); base = len(mounts)
    for i in range(int(A[2])):
        for k in (('shipped', 'trial'), ('trial', 'shipped'))[i % 2]:
            shutil.rmtree(L+'sys-start', ignore_errors=True); shutil.copytree(system, L+'sys-start'); bind(L+'sys-start', C+'/PSP/SYSTEM')
            if k == 'trial': bind(assets, C+'/assets'); bind(build, EXE)
            for f in [EXE]+libs(EXE)+glob.glob(C+'/assets/*'): os.path.isfile(f) and cache(f, True)
            ok = once(k, 'PSP/WipeoutPulse.cso', EXE, 'again'); undo(base); assert ok, 'stopped'
finally: undo(0)
