# On the unit, before late.py, same setting. argv: GAME   Goes on from the saved position and keeps four pictures: p-GAME-play, -pause, -still (0.6 s later, must be the same as -pause) and -on. One JSON line.
import gzip, hashlib, json, os, sys, time
game = sys.argv[1]; sys.argv = ['pace2.py', game, '1', 'default']; sys.path.insert(0, '/run/bird-lab')
import pace2 as p, grab
def body(out):
    time.sleep(5); h = {}; p.key(547, 1)
    for n, press in (('play', 0), ('pause', 1), ('still', 0), ('on', 1)):
        if press: p.tap(p.START)
        time.sleep(.6); f = p.L+f'p-{game}-{n}'; grab.grab(f); b = open(f, 'rb').read(); h[n] = hashlib.sha256(b.partition(b'\n')[2]).hexdigest()[:8]; open(f+'.gz', 'wb').write(gzip.compress(b, 1)); os.unlink(f)
    p.key(547, 0); out['pictures'] = h; out['still'] = h['pause'] == h['still']; out['presses'] = []
o = p.session('default', body); print(json.dumps({k: o[k] for k in ('game', 'resumed', 'pictures', 'still', 'mC', 'khz')} | dict(trace=len(o['trace']), log=o['log'][:6])), flush=True)
