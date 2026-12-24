# On the unit, under quiet.sh, shadow.sh on. argv: OUT N PROGRAM ASSETS GAME...   What a warm PSP start computes: N starts of each game with sched.c's samples (samples-I.txt: 1 ms, all cores, begun just before PPSSPP), by turns with N without.
# loader = when the thread ExecLoader was first and last seen (looked for every 4 ms), ms from the request; the rest as in starts.py. samplesum.py on the host adds them up.
import sys; A = sys.argv; sys.argv = [A[0], A[1], '0']; H = A[0].rsplit('/', 1)[0]+'/' if '/' in A[0] else ''; exec(open(H+'starts.py').read().split('KINDS =')[0]); EXE = '/usr/bin/ppsspp'; mounts = []; t = open(H+'pspmarks.py').read(); exec(t[t.index('def bind('):t.index('class Marks')])
class Loader(threading.Thread):
    def __init__(s): super().__init__(daemon=True); s.go = True; s.seen = []; s.names = {}; s.start()
    def run(s):
        q = now(); pid = None
        while s.go and now()-q < 180:   # the start first reads the whole game, tens of seconds
            if not os.path.exists(REC): time.sleep(.004); continue
            pid = pid or next((p for p in glob.glob('/proc/[0-9]*') if r(p+'/comm').startswith('ppsspp') and glob.glob(p+'/task/*')), None)
            if pid:
                n = {x.split('/')[-2]: r(x) for x in glob.glob(pid+'/task/*/comm')}; s.names.update({k: v for k, v in n.items() if v}); 'ExecLoader' in n.values() and s.seen.append(now())
            time.sleep(.004)
try:
    k = 0
    for i in range(-1, 2*int(A[2])):
        for g in A[5:]:
            way = 'make' if i < 0 else ('samples', 'plain')[i % 2]; k += 1; open(L+'pspwrap', 'w').write('#!/bin/sh\n'+(f'{L}sched $$ 2 > {L}samples-{k}.txt &\n' if way == 'samples' else '')+f'exec {A[3]} "$@"\n'); os.chmod(L+'pspwrap', 0o755)
            wait(lambda: not busy() and not claims() and not sounds(), 60, 'something is open'); [os.unlink(f) for f in glob.glob('/storage/roms/savestates/**/*.ppst', recursive=True)]; bind(A[4], '/storage/.config/ppsspp/assets'); bind(L+'pspwrap', EXE); cache(A[3], True); w0 = Loader(); ok = once(way, 'PSP/'+g, '', 'make' if i < 0 else 'again'); w0.go = False; w0.join(2); undo()
            l = open(out).read().splitlines(); o = json.loads(l[-1]); o.update(k=k, game=A[5:].index(g), names=w0.names, loader=[round(x*1000-o['mono']) for x in (w0.seen[:1]+w0.seen[-1:])]); open(out, 'w').write('\n'.join(l[:-1]+[json.dumps(o)])+'\n'); assert ok, 'stopped'
finally: undo()
