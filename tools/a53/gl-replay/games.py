# On the unit, in /run/bird-lab/games23, shadow.sh on, under quiet.sh. argv: OUT PICTURES LABEL=SYSTEM/FILE ...
# Real games with two graphics drivers: `old` (the installed one, or old/panfrost_dri.so if it is here) and `new` (new/panfrost_dri.so), everything else the same.
# Each game four times, old new new old, from its start, nothing pressed. swaps.so sits before EGL: it notes when each picture was handed over and the program's processor time,
# and reads every 300th picture. A game that shows the same pictures twice with one driver must show them with the other. For one that doesn't repeat itself, the bytes that differ
# between two runs of one driver stand beside those between the drivers. Pictures that differ are kept (pair-*.gz: old, then new; two sizes and then RGBA rows from below each).
import gzip, os, sys, zlib
assert '/storage/roms/savestates ' in ''.join(l for l in open('/proc/self/mountinfo') if 'bird-shadow' in l), 'the card is not covered'
L0 = os.path.dirname(os.path.abspath(__file__)) + '/'; A = sys.argv
src = open(L0 + 'starts.py').read().split('KINDS =')[0]; assert src.count('time.sleep(3); w.go = False') == 1
src = src.replace('time.sleep(3); w.go = False', 'w.go = False; probe(o)')
UNTIL = int(A[2]); sys.argv = [A[0], A[1], '1'] + A[3:]; __file__ = L0 + 'starts.py'; exec(src)
LOG, EGL, DRI = L + 'swaps.log', os.path.realpath('/usr/lib/libEGL.so.1'), sorted({os.path.realpath('/usr/lib/dri/' + x) for x in ('sun4i-drm_dri.so', 'panfrost_dri.so')})
if not os.path.exists(L + 'real-egl.so'): shutil.copyfile(EGL, L + 'real-egl.so')
def notes():
    b = open(LOG, 'rb').read(); n, = struct.unpack_from('Q', b); return [struct.unpack_from('QQII', b, 8 + 24 * i) for i in range(n)]
def count():
    with open(LOG, 'rb') as f: return struct.unpack('Q', f.read(8))[0]
def probe(o):
    o['driver'] = [m[73:].strip() + (' lab' if any(os.path.exists(L + w + '/panfrost_dri.so') and os.stat(L + w + '/panfrost_dri.so').st_ino == int(m.split()[4]) for w in ('old', 'new')) else ' installed')
                   for p in glob.glob('/proc/[0-9]*') if re.match('retroarch|ppsspp', r(p + '/comm'), re.I) for m in open(p + '/maps') if '_dri.so' in m and ' r-xp ' in m]
    last, seen, t0 = 0, now(), now()
    while now() - t0 < 600:
        n = count()
        if n != last: last, seen = n, now()
        if now() - seen > 20: o['stands'] = n; break
        if n >= UNTIL: break
        time.sleep(.05)
    o['alive'] = any(re.match('retroarch|ppsspp', r(p + '/comm'), re.I) for p in glob.glob('/proc/[0-9]*'))
def run(label, rel, way):
    if os.path.exists(L + 'stop'): sys.exit()
    q = now()
    while now() - q < 600 and max(int(r(f'/sys/class/thermal/thermal_zone{i}/temp', '99999')) for i in range(4)) > 66000: time.sleep(5)
    for f in glob.glob(L + 'look-*') + glob.glob('/storage/roms/savestates/*'): os.path.isfile(f) and os.unlink(f)   # the PSP's positions, in the copy in memory
    with open(LOG, 'wb') as f: f.truncate(8 + 24 * 40000)
    d = L + way + '/panfrost_dri.so'; over = [(L + 'swaps.so', EGL)] + ([(d, x) for x in DRI] if os.path.exists(d) else []); done = []
    try:
        for a, b in over: sp.run(['mount', '--bind', a, b], check=True); done.append(b)
        once(label, rel, '', 'again')
    finally:
        for b in reversed(done): sp.run(['umount', b], check=True)
    o = json.loads(open(out).read().splitlines()[-1]); s = notes()[:UNTIL]
    looks = {int(f[-5:]): zlib.compress(open(f, 'rb').read(), 1) for f in glob.glob(L + 'look-*')}
    for f in glob.glob(L + 'look-*'): os.unlink(f)
    a, z = min(900, len(s) // 2), len(s); e = [k for k in range(a + 1, z) if k % 300 > 1]; gaps = sorted((s[k][0] - s[k - 1][0]) / 1e6 for k in e)
    x = dict(label=label, way=way, pictures=z, picture_ms=o.get('picture'), stands=o.get('stands'), alive=o.get('alive'), error=o.get('error'), heat=o.get('heat'), leave=o.get('leave'), driver=o.get('driver'))
    if gaps: x.update(cpu_ms=round(sum(s[k][1] - s[k - 1][1] for k in e) / len(e) / 1e6, 3), wall_ms=round(sum(gaps) / len(gaps), 3), late=sum(g > 25 for g in gaps), longest=round(gaps[-1], 1))
    x['sums'] = {k: (f'{s[k][2]:08x}', s[k][3]) for k in range(300, z, 300)}; print(json.dumps(x), flush=True); open(L + 'games.jsonl', 'a').write(json.dumps(x) + '\n')
    return x, looks
def apart(a, b):   # bytes of two pictures that differ; None if one is missing or they have another size
    if a is None or b is None: return None
    a, b = zlib.decompress(a), zlib.decompress(b)
    if len(a) != len(b) or a[:8] != b[:8]: return None
    return len(a) - (int.from_bytes(a, 'little') ^ int.from_bytes(b, 'little')).to_bytes(len(a), 'little').count(0)
for label, rel, _ in jobs:
    try: (o1, p1), (n1, q1), (n2, q2), (o2, p2) = [run(label, rel, w) for w in ('old', 'new', 'new', 'old')]
    except AssertionError as x: print(f'{label}: left out, {x!r}', flush=True); time.sleep(5); continue
    at = sorted(set(p1) & set(q1)); shown = [k for k in at if not o1['sums'].get(k, ('', 1))[1]]; same = [k for k in at if o1['sums'].get(k) == n1['sums'].get(k)]
    again = [k for k in at if o1['sums'].get(k) == o2['sums'].get(k)]; must = [k for k in again if n1['sums'].get(k) == n2['sums'].get(k)]; bad = [k for k in must if k not in same]
    print(f'RESULT {label}: {len(at)} pictures compared, {len(shown)} of them not one plain color. Old twice the same: {len(again)}. Old and new the same: {len(same)}. '
          f'Repeat themselves with each driver and differ between them: {len(bad)} {bad}. cpu ms a picture old {o1.get("cpu_ms")} {o2.get("cpu_ms")} new {n1.get("cpu_ms")} {n2.get("cpu_ms")}, '
          f'late old {o1.get("late")} {o2.get("late")} new {n1.get("late")} {n2.get("late")}', flush=True)
    rest = [k for k in at if k not in same]
    if rest: print('   bytes apart at', {k: dict(old=apart(p1.get(k), p2.get(k)), new=apart(q1.get(k), q2.get(k)), between=min((x for x in (apart(a.get(k), b.get(k)) for a in (p1, p2) for b in (q1, q2)) if x is not None), default=None)) for k in rest}, flush=True)
    for k in (bad or rest)[:3]:
        with gzip.open(L + f'pair-{label}-{k}.gz', 'wb', 1) as f: f.write(zlib.decompress(p1[k]) + zlib.decompress(q1[k]))
