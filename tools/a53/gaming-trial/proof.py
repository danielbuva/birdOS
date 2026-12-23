# On B. argv: GAME LABEL   60 s of play with random buttons, pause included, from the saved scene, with proof.so. Prints what it counted.
import json, os, random, subprocess as sp, sys, time
game, label = sys.argv[1:3]; sys.argv = ['pace2.py', game, '1', 'f1416']; sys.path.insert(0, '/run/bird-lab')
import pace2 as p
for f in ('proof.txt', 'proof-bad.txt'):
    if os.path.exists(p.L+f): os.unlink(p.L+f)
def body(out):
    out['presses'] = []; random.seed(7); time.sleep(20); out['still'] = p.r(p.L+'proof.txt'); t = time.monotonic(); n = 0
    while time.monotonic()-t < 60:
        k = random.choice([304, 305, 304, 305, 307, 308, p.START]); p.tap(k, random.random()*.6+.05); time.sleep(random.random()*.5); n += 1
    out['n'] = n; time.sleep(1.5)
o = p.session('f1416', body); print(json.dumps(dict(game=game, label=label, presses=o['n'], still=o['still'], all=p.r(p.L+'proof.txt'), bad=p.r(p.L+'proof-bad.txt').splitlines()[:12], resumed=o['resumed'])), flush=True)
