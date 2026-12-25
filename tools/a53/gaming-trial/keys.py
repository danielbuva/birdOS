# On the unit, during a trial. Writes every button of every input device to keys.log, reads only. keys.py check LO HI: which were not ours (mine.log, written by key() in
# pace2.py, kgame.py), for a person who presses something during a run. LO and HI are monotonic seconds. OWN=CODE,...: buttons the test presses by itself, not counted.
import glob, os, select, struct, sys, time
L = '/run/bird-lab/'
if sys.argv[1:2] == ['check']:
    lo, hi = map(float, sys.argv[2:4]); rd = lambda f: [l.split(None, 3) for l in open(L+f) if lo <= float(l.split()[0]) <= hi]; mine = [(float(a[0]), a[1], a[2]) for a in rd('mine.log')]; got = [x for x in rd('keys.log') if x[1] not in os.environ.get('OWN', '').split(',')]; bad = []; used = set()
    for a in got:
        i = next((i for i, m in enumerate(mine) if i not in used and m[1:] == (a[1], a[2]) and -.02 < float(a[0])-m[0] < .3), None)
        if i is None: bad.append(a)
        else: used.add(i)
    print('presses seen', len(got), 'ours', len(used), 'NOT OURS', len(bad), bad[:8]); sys.exit(1 if bad else 0)
F = {}
for e in glob.glob('/dev/input/event*'):
    try: F[os.open(e, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)] = open(f'/sys/class/input/{os.path.basename(e)}/device/name').read().strip()
    except OSError: pass
o = open(L+'keys.log', 'a', buffering=1); p = select.poll(); [p.register(f, select.POLLIN) for f in F]
while not os.path.exists(L+'nokeys'):
    for f, _ in p.poll(5000):
        try: d = os.read(f, 24*64)
        except OSError: p.unregister(f); continue
        for i in range(0, len(d), 24):
            _, _, t, c, v = struct.unpack_from('=qqHHi', d, i)
            if t in (1, 5) and v != 2: o.write(f'{time.monotonic():.4f} {c if t == 1 else "sw%d" % c} {v} {F[f]}\n')
