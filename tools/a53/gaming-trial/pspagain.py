# On the unit, under quiet.sh. argv: OUT N GAME...   Whether later starts of a PSP game are as direct as the first: N starts in a row of each /storage/roms/PSP/GAME, with whatever program, settings and saves are in place (nothing is laid over, so it also runs on a card as it is).
# Before the first start and after each: the lines of ppsspp.ini that bird-scope's direct start looks at (psp_ready in bird-run.h) and system.cfg's PSP lines. direct = the game's log says display_path=kiosk, which only that way writes; sound and picture in ms from the request (starts.py).
import sys; A = sys.argv; sys.argv = [A[0], A[1], '0']; q = open(A[0].rsplit('/', 1)[0]+'/starts.py' if '/' in A[0] else 'starts.py').read().split('KINDS =')[0].splitlines(); exec('\n'.join(l for l in q if 'the card is not covered' not in l))
INI = '/storage/.config/ppsspp/PSP/SYSTEM/ppsspp.ini'; LOG = '/storage/bird-data/Bird/log/stock-root-content-latest.log'; CFG = '/storage/.config/system/configs/system.cfg'
KEYS = 'AutoFrameSkip', 'FrameSkip', 'AudioSyncMode', 'GraphicsBackend', 'InternalResolution', 'iShowStatusFlags', 'SkipBufferEffects', 'VSyncInterval', 'CPUSpeed', 'AchievementsEnable'
lines = lambda: [l for l in r(INI).lstrip('\ufeff').splitlines() if l.split(' ')[0] in KEYS]
put = lambda o: print(json.dumps(o), file=open(out, 'a'))
put(dict(before=lines(), cfg=[l for l in r(CFG).splitlines() if re.match(r'(psp|global|system)\.', l)], program=os.path.getsize('/usr/bin/ppsspp')))
for game in A[3:]:
    for i in range(int(A[2])):
        wait(lambda: not busy() and not claims() and not sounds(), 60, 'something is open'); time.sleep(3); ok = once(game, 'PSP/'+game, '', 'again'); l = open(out).read().splitlines(); o = json.loads(l[-1]); g = r(LOG); o.pop('first', 0)
        o.update(run=i+1, direct='display_path=kiosk' in g, shell='start_ppsspp' in g, log=[x[:160] for x in g.splitlines() if 'stage' in x or 'display_path' in x or 'path=' in x][:20], after=lines()); open(out, 'w').write('\n'.join(l[:-1]+[json.dumps(o)])+'\n'); open(L+f'log-{len(l)}', 'w').write(g); assert ok, 'stopped'
