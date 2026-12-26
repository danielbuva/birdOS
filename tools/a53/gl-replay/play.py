# SPDX-License-Identifier: GPL-2.0-or-later
# On the unit. python3 -B play.py TRACE OUT WAY=FOLDER WAY=FOLDER [SOFT=FOLDER]   The same recording of a game's graphics calls (record.py) through two OpenGL ES drivers.
# The game is out of it, so every picture has to be the same with both. Order: first, second, first again; a picture that the first driver doesn't draw the same twice is "unsteady".
# Where the two part, the draws of that picture are looked at one by one, and Mesa's software renderer (SOFT) says which of the two is nearer to right.
# The last line is RESULT ... PASSED or DIFFERENT or INCOMPLETE. Ends at once if the chip's driver reports a timeout or a fault.
import gzip, hashlib, json, os, re, struct, subprocess as sp, sys, time
L = os.path.dirname(os.path.abspath(__file__)) + '/'; trace, out = sys.argv[1], sys.argv[2].rstrip('/') + '/'; os.makedirs(out, exist_ok=True)
ways = dict(x.split('=') for x in sys.argv[3:]); one, two = [w for w in ways if w != 'SOFT'][:2]; name = os.path.basename(trace).split('.')[0]
W, H = int(os.environ.get('WIDE', 720)), int(os.environ.get('HIGH', 480)); said = open(out + name + '-play.txt', 'a')
def say(*x): x = ' '.join(map(str, x)); print(x, flush=True); print(x, file=said, flush=True)
def faults(): return sum(bool(re.search('sched timeout|Unhandled Page fault|panfrost.*(fault|error)', x, re.I)) for x in sp.run(['dmesg'], capture_output=True, text=True, errors='replace').stdout.splitlines())
FIRST = faults()
def end(word): say('RESULT', name, word); sys.exit(0 if word.startswith('PASSED') else 1)
def heat(): return max([int(open(f'/sys/class/thermal/thermal_zone{i}/temp').read()) for i in range(9) if os.path.exists(f'/sys/class/thermal/thermal_zone{i}/temp')], default=0)
def player(way, *more):
    e = dict(os.environ, LIBGL_DRIVERS_PATH=ways[way], MESA_SHADER_CACHE_DISABLE='true')
    if way == 'SOFT': e['LIBGL_ALWAYS_SOFTWARE'] = '1'
    return sp.Popen([L + 'eglretrace', '--headless', *more, '-s', '-', trace], env=e, stdout=sp.PIPE, stderr=open(out + f'{name}-{way}.err', 'a'))
def sums(way, calls=None, limit=3000):   # the sum of every picture, or after every call of a set
    while heat() > 72000: time.sleep(5)
    t = time.monotonic(); p = player(way, '--snapshot-format=MD5', *(['-S', calls] if calls else [])); s = []
    for x in p.stdout:
        if re.fullmatch(rb'[0-9A-F]{32}\n', x): s.append(x.decode().strip())
        if len(s) % 100 == 0 and faults() > FIRST: p.kill(); say('the graphics chip reports a fault, played by', way, 'after', len(s)); end('INCOMPLETE')
        if time.monotonic() - t > limit: p.kill(); say(way, 'took too long after', len(s)); break
    r = p.wait(); say(f'{way}: {len(s)} pictures' + (f' of {calls}' if calls else '') + f' in {time.monotonic() - t:.0f} s, ended {r}'); return s, r
def picture(way, call, limit=3600):   # RGBA rows from above, as it stands at that call
    p = player(way, '--snapshot-format=RGB', '-S', str(call)); t = time.monotonic(); d = b''
    while len(d) < W * H * 4 and time.monotonic() - t < limit:
        x = os.read(p.stdout.fileno(), 1 << 20)
        if not x: break
        d += x
    p.kill(); p.wait(); return d if len(d) == W * H * 4 else None
def apart(a, b):   # pixels that differ, largest step, box, sum of steps
    if a is None or b is None: return None
    n = big = total = 0; box = [W, H, -1, -1]
    if a != b:
        for y in range(H):
            q, r = a[y * W * 4:(y + 1) * W * 4], b[y * W * 4:(y + 1) * W * 4]
            if q == r: continue
            for x in range(W):
                s = max(abs(q[x * 4 + c] - r[x * 4 + c]) for c in range(3))
                if s: n += 1; big = max(big, s); total += s; box = [min(box[0], x), min(box[1], y), max(box[2], x), max(box[3], y)]
    return dict(pixels=n, step=big, box=box if n else None, total=total)
a, ra = sums(one); b, rb = sums(two); c, rc = sums(one)
if ra or rb or rc or not a or len(a) != len(b) or len(a) != len(c): end(f'INCOMPLETE, {len(a)} {len(b)} {len(c)} pictures, ended {ra} {rb} {rc}')
shaky = [i for i in range(len(a)) if a[i] != c[i]]; diff = [i for i in range(len(a)) if a[i] != b[i] and a[i] == c[i]]; live = {}
json.dump(dict(first=a, second=b, again=c), open(out + name + '-sums.json', 'w'))
if os.path.exists(trace + '.live'):   # the pictures the game itself showed while it was recorded
    live = {int(k): v for k, v in json.load(open(trace + '.live')).items()}; ok = [k for k in live if k < len(a) and a[k] == live[k]]; say(f'played pictures that are the ones the game showed: {len(ok)} of {len(live)}', [k for k in live if k not in ok])
say(f'{len(a)} pictures, {len(set(a))} of them different ones. {one} not the same twice: {len(shaky)} {shaky[:20]}. {one} and {two} part in {len(diff)} {diff[:20]}')
if not diff and not shaky: end(f'PASSED, {len(a)} pictures the same with {one} and {two}' + ('' if len(ok) == len(live) else ', but not all are the ones the game showed') if live else f'PASSED, {len(a)} pictures the same with {one} and {two}')
if not diff: end(f'INCOMPLETE, {one} does not draw {len(shaky)} pictures the same twice')
swaps = [int(m[1]) for x in sp.Popen([L + 'apitrace', 'dump', '--color=never', '--grep=eglSwapBuffers', trace], stdout=sp.PIPE, stderr=sp.DEVNULL, text=True, errors='replace').stdout for m in [re.match(r'(\d+) eglSwapBuffers', x)] if m]
starts = [i for i in diff if i - 1 not in diff][:3]
for i in starts:
    lo, hi = (swaps[i - 1] + 1 if i else 1), swaps[i]; q, r = picture(one, hi), picture(two, hi); say(f'picture {i}, calls {lo} to {hi}: {one} against {two}', apart(q, r))
    for w, d in ((one, q), (two, r)): d and gzip.open(out + f'{name}-{i}-{w}.gz', 'wb', 6).write(struct.pack('2i', W, H) + d)
    draws = [x for x in sp.run([L + 'apitrace', 'dump', '--color=never', f'--calls={lo}-{hi}/draw', trace], capture_output=True, text=True, errors='replace').stdout.splitlines() if re.match(r'\d+ ', x)]
    x, _ = sums(one, f'{lo}-{hi}/draw'); y, _ = sums(two, f'{lo}-{hi}/draw'); k = next((k for k in range(min(len(x), len(y))) if x[k] != y[k]), None)
    if k is None: say('   no draw parts them when every one is looked at: reading the picture between draws hides it')
    else:
        call = draws[k].split()[0] if len(draws) == len(x) else '?'; say(f'   first draw that parts them: number {k} of {len(x)}, {draws[k][:300] if k < len(draws) else ""}')
        if call != '?':
            e = dict(os.environ, LIBGL_DRIVERS_PATH=ways[one], MESA_SHADER_CACHE_DISABLE='true')
            with gzip.open(out + f'{name}-{i}-state-{call}.json.gz', 'wb') as f: f.write(sp.run([L + 'eglretrace', '--headless', '-D', call, trace], env=e, capture_output=True).stdout)
    if 'SOFT' in ways:
        z = picture('SOFT', hi); u, v = apart(q, z), apart(r, z); say(f'   against the software renderer: {one}', u, two, v)
        if z: gzip.open(out + f'{name}-{i}-SOFT.gz', 'wb', 6).write(struct.pack('2i', W, H) + z)
end(f'DIFFERENT in {len(diff)} of {len(a)} pictures')
