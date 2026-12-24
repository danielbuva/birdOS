# On the unit, before late.py: takes a saved position on into play. argv: GAME STEP...   STEP is CODE[xN][:SECONDS after each] or w:SECONDS; "shot" keeps a picture shot-GAME-N.gz.
# Starts from the fixture, or from the game's beginning when there is none; the position it leaves is copied to lt-new-GAME. All of it in memory (shadow.sh on).
import gzip, json, os, shutil, sys, time
game, *steps = sys.argv[1:]; sys.argv = ['pace2.py', game, '1', 'more']; sys.path.insert(0, '/run/bird-lab')
import pace2 as p, grab
fresh = not os.path.exists(p.FIX)
if fresh:
    for f in p.find(): os.unlink(f)   # a trial's own, in memory
    p.STATES[:] = []
else: open(p.find()[0], 'wb').write(open(p.FIX, 'rb').read())
def body(out):
    time.sleep(3); n = 0
    for s in steps:
        if s == 'shot':
            f = p.L+f'shot-{game}-{n}'; n += 1; grab.grab(f); open(f+'.gz', 'wb').write(gzip.compress(open(f, 'rb').read(), 1)); os.unlink(f); continue
        c, _, t = s.partition(':')
        if c == 'w': time.sleep(float(t)); continue
        c, _, k = c.partition('x')
        for _ in range(int(k or 1)): p.tap(int(c), .1); time.sleep(float(t or .5))
    out['presses'] = []
p.prep = body; o = p.session('prep' if fresh else 'more', body)
s = p.find()[0]; shutil.copyfile(s, p.L+'lt-new-'+game); os.path.exists(p.SAVE) and shutil.copyfile(p.SAVE, p.L+'lt-new-'+game+'.srm'); print(json.dumps(dict(game=game, fresh=fresh, resumed=o['resumed'], bytes=os.path.getsize(s))), flush=True)
