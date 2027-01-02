#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# On the unit, shadow.sh on, nothing laid over the programs. Does the kiosk show a program's own picture, and what does that save?
#   python3 -B scanout.py OUT ROUNDS LABEL=KIND:SYSTEM/FILE...      KIND: 1 DS and others, 2 PSP, 3 ports
#   python3 -B scanout.py sum OUT                                   on any computer: each game's two sides and what fails
# Needs kiosks/control/bird-kiosk and kiosks/scanout/bird-kiosk beside it (docs/FRAME_PATH.md#the-kiosk-change), starts.py and grab.py.
# Each game runs ROUNDS times each way in the order control scanout scanout control. Its first WARM seconds (25) aren't counted, then SECONDS (30):
#   enabled, disabled, refused    what wlroots says in its log about showing the program's buffer as it is
#   kiosk_gpu_ms, game_gpu_ms     GPU time a second of the kiosk and of everything else, from the driver's own count for each program
#   shown, longest                new pictures a second on the panel, and the longest one stayed, in refreshes
#   cma_min, cma_after            the smallest free memory in one piece while it ran, and a while after it left (kB)
# PROBE=1, with probe3.so beside it: TAPS presses (40) of button PRESS (305) in an SDL program, and for each the time until the first picture
# handed over after it is on the panel (press), and from hand-over to panel for every picture (handed). Both end at the presentation time.
# ARMS=FIRST,SECOND compares two others: a folder of kiosks/, and +MS behind it for BIRD_KIOSK_COMMIT_LEAD_MS, such as control,control+3.
# Then the volume bar comes up and goes BARS times (5), and the program's own picture has to come back. Pictures: shot-LABEL-ARM-ROUND.
import json, sys
def trace(rows, presses, a, b):   # a probe3.c trace, times in ns
    q, v, lost, seen = {}, {}, 0, []
    for x in (y.split() for y in rows):
        if x[0] == 'Q': q[int(x[2])] = int(x[1])
        elif x[0] == 'V' and x[1] != '0': v[int(x[2])] = int(x[1]), int(x[3])
        elif x[0] == 'V': lost += a < q.get(int(x[2]), 0) < b
        elif x[0] in 'KJC': seen.append(int(x[1]))
    mine = [n for n in sorted(v) if n in q and a < q[n] < b]; order = sorted(q, key=q.get); press = []
    for t in presses:
        e = next((k for k in seen if t <= k < t+2e8), None); n = e and next((n for n in order if q[n] > e and n in v), None)
        if n: press.append((v[n][0]-t)/1e6)
    stays = [v[n][1]-v[m][1] for m, n in zip(mine, mine[1:])]; at = lambda z, k: round(sorted(z)[int(len(z)*k)], 1) if z else None; hand = [(v[n][0]-q[n])/1e6 for n in mine]
    return dict(press=at(press, .5), press_p90=at(press, .9), answered=len(press), handed=at(hand, .5), handed_p95=at(hand, .95), held=sum(x > 1 for x in stays), lost=lost, probed=len(mine))
if sys.argv[1] == 'sum':
    rows = [json.loads(x) for x in open(sys.argv[2])]; bad = 0; mid = lambda v: sorted(v)[len(v)//2] if v else None
    for g in dict.fromkeys(x['label'] for x in rows):
        arms = list(dict.fromkeys(x['arm'] for x in rows if x['label'] == g)); side = {a: [x for x in rows if x['label'] == g and x['arm'] == a] for a in arms}; why = [f"{x['arm']}: {x['error']}" for a in side.values() for x in a if 'error' in x]
        ok = {a: [x for x in v if 'error' not in x] for a, v in side.items()}; m = lambda a, k: mid([x[k] for x in ok[a] if x.get(k) is not None]); print(g)
        if len(arms) != 2 or not all(ok.values()): why.append('no runs to compare')
        else:
            old, new = arms; print(f'  {"":13} {old} -> {new}')
            for k in ('kiosk_gpu_ms', 'game_gpu_ms', 'shown', 'longest', 'cma_min', 'leave_ms', 'press', 'press_p90', 'handed', 'handed_p95', 'held', 'lost'):
                if m(old, k) is not None: print(f"  {k:13} {m(old, k)} -> {m(new, k)}")
            for a in arms:
                if not a.startswith('scanout'):
                    if any(x['enabled'] for x in ok[a]): why.append(f'{a} shows the picture directly too')
                    continue
                if not all(x['direct'] for x in ok[a]): why.append('the picture was drawn again')
                if not all(x['direct_after_bar'] for x in ok[a]): why.append('the picture was drawn again after the volume bar')
            if m(new, 'shown') < m(old, 'shown')*.99: why.append('fewer pictures')
            if min(x['cma_min'] for x in ok[new]) < 8192: why.append('less than 8 MB left in one piece')
            if any(x['cma_after'] < x['cma_before']-512 for x in ok[new]): why.append('memory did not come back')
            if m(old, 'press') is not None:
                if min(x.get('answered') or 0 for v in ok.values() for x in v) < 30: why.append('too few presses answered')
                elif m(new, 'press') > m(old, 'press')+1 or m(new, 'press_p90') > m(old, 'press_p90')+1: why.append('a press takes longer')
                if (m(new, 'held') or 0)+(m(new, 'lost') or 0) > ((m(old, 'held') or 0)+(m(old, 'lost') or 0))*1.05+2: why.append('more pictures repeated or lost')
        bad += bool(why); print('  FAILS: '+'; '.join(why) if why else '  passes')
    sys.exit(bool(bad) or not rows)
A = sys.argv; HERE = A[0].rpartition('/')[0] or '.'; sys.argv = [A[0], A[1], '0']; exec(open(HERE+'/starts.py').read().split('\nKINDS = ')[0])
import random, socket
PROBE, TAPS, PRESS = os.environ.get('PROBE'), int(os.environ.get('TAPS', 40)), int(os.environ.get('PRESS', 305)); ARMS = os.environ.get('ARMS', 'control,scanout').split(','); assert len(ARMS) == 2; boot = lambda: time.clock_gettime_ns(time.CLOCK_BOOTTIME)
WARM, SECONDS, BARS = (int(os.environ.get(k, d)) for k, d in (('WARM', 25), ('SECONDS', 30), ('BARS', 5))); KIOSK = '/flash/bird/bird-kiosk'; PROF = '/sys/devices/platform/soc/1800000.gpu/profiling'
free = lambda: int(re.search(r'CmaFree:\s+(\d+)', r('/proc/meminfo'))[1])
log = lambda f, t: r(f).count(t)
direct = lambda f: r(f).rfind('Direct scan-out enabled') > r(f).rfind('Direct scan-out disabled')
def gpu():   # GPU ns so far: [the kiosk, everybody else]. One client can be open more than once
    seen = {}
    for p in glob.glob('/proc/[0-9]*'):
        mine = r(p+'/comm') == 'bird-kiosk'
        for d in glob.glob(p+'/fdinfo/*'):
            x = r(d)
            if re.search(r'(?m)^drm-driver:\s*panfrost$', x): seen[re.search(r'drm-client-id:\s*(\d+)', x)[1]] = mine, sum(int(n) for n in re.findall(r'(?m)^drm-engine-(?:fragment|vertex-tiler):\s*(\d+) ns', x))
    return [sum(n for m, n in seen.values() if m == k) for k in (True, False)]
class Flips(threading.Thread):   # which buffer the panel holds after each refresh
    def __init__(s): super().__init__(daemon=True); s.go, s.n, s.new, s.longest, s.err = True, 0, 0, 0, None; s.start()
    def run(s):
        try:
            f = os.open('/dev/dri/card1', os.O_RDWR | os.O_CLOEXEC); a = (ctypes.c_uint32*8)(); b = bytearray(64); struct.pack_into('4Q', b, 0, 0, ctypes.addressof(a), 0, 0); struct.pack_into('4I', b, 32, 0, 8, 0, 0)
            try: fcntl.ioctl(f, 0x641f)   # not the master
            except OSError: pass
            fcntl.ioctl(f, 0xc04064a0, b); last = at = None
            while s.go:
                v = bytearray(24); struct.pack_into('IIQ', v, 0, 1, 1, 0); fcntl.ioctl(f, 0xc018643a, v); q = struct.unpack_from('I', v, 4)[0]
                c = bytearray(104); struct.pack_into('I', c, 12, a[0]); fcntl.ioctl(f, 0xc06864a1, c); fb = struct.unpack_from('I', c, 16)[0]; s.n += 1
                if fb != last:
                    if at is not None: s.new += 1; s.longest = max(s.longest, q-at)
                    last, at = fb, q
            os.close(f)
        except Exception as x: s.err = repr(x)
def run(label, kind, rel, arm, i):
    o = dict(label=label, arm=arm, round=i, heat=gate(), cma_before=free()); build, _, lead = arm.partition('+'); real = f'{L}kiosks/{build}/bird-kiosk'; extra = (f'export BIRD_KIOSK_COMMIT_LEAD_MS={int(lead)}\n' if lead else '')+(f'export LD_PRELOAD={L}probe3.so\n' if PROBE else ''); text = f'{L}kiosk-{label}-{arm}-{i}.log'; wrap = L+'kiosk-wrap'; f = '/storage/roms/'+rel
    assert os.path.exists(f) and not busy() and not claims(), 'no such game, or something is open'
    open(wrap, 'w').write(f'#!/bin/sh\nexport BIRD_KIOSK_DEBUG=1\n{extra}exec {real} 2>{text}\n'); os.chmod(wrap, 0o755); sp.run(['mount', '--bind', wrap, KIOSK], check=True); was = r(PROF)
    for x in glob.glob(L+'trace3-*')+glob.glob(L+'dump3'): os.unlink(x)
    try:
        open(PROF, 'w').write('1')
        for n, b in (('bird-launch-request', f'{kind}\nx\nG\n{f}\n'), ('bird-launch-action', '10\n')): open(P+n+'.lab', 'w').write(b); os.rename(P+n+'.lab', P+n)
        e = r(P+'initramfs-launcher.pid')
        if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e), signal.SIGTERM)
        else: sp.run(['systemctl', '--no-block', 'restart', 'essway'], timeout=20)
        wait(lambda: re.search('^control_group=/', r(REC), re.M), 30, 'no session'); wait(lambda: os.path.exists(text), 20, 'this game has no kiosk'); time.sleep(WARM)
        assert os.path.exists(REC), 'the game is gone'
        g, t, w, low = gpu(), now(), Flips(), free()
        while now()-t < SECONDS: low = min(low, free()); time.sleep(.5)
        w.go = False; w.join(2); s = now()-t; h = gpu(); assert not w.err, w.err
        o.update(kiosk_gpu_ms=round((h[0]-g[0])/1e6/s, 2), game_gpu_ms=round((h[1]-g[1])/1e6/s, 2), shown=round(w.new/s, 2), longest=w.longest, seen=round(w.n/s, 1), cma_min=low, enabled=log(text, 'Direct scan-out enabled'), disabled=log(text, 'Direct scan-out disabled'), refused=log(text, 'cannot be scanned out'), direct=direct(text))
        sp.run([sys.executable, '-B', L+'grab.py', f'{L}shot-{label}-{arm}-{i}'], capture_output=True, timeout=20)
        if PROBE:
            random.seed(7); a = boot(); taps = []
            for _ in range(TAPS): taps.append(boot()); key(PRESS, 1); time.sleep(.08); key(PRESS, 0); time.sleep(.4+random.random()*.05)
            b = boot(); time.sleep(.5); open(L+'dump3', 'w').close(); wait(lambda: glob.glob(L+'trace3-*'), 10, 'no trace'); time.sleep(1)
            o.update(trace(max((r(x) for x in glob.glob(L+'trace3-*')), key=len).splitlines(), taps, a, b))
        for n in range(BARS): socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM).sendto(b'Volume %d\n' % (20+n*10), '\0bird-kiosk-osd'); time.sleep(4)
        o['direct_after_bar'] = direct(text); o['bars_seen'] = log(text, 'Direct scan-out disabled')-o['disabled']; gate()
        key(314, 1); time.sleep(.1); t = now(); key(315, 1); time.sleep(.1); key(315, 0); key(314, 0); wait(lambda: not os.path.exists(REC), 20, 'it did not leave'); o['leave_ms'] = round((wait(menu, 25, 'no menu')-t)*1000)
    except BaseException as x: o['error'] = repr(x)
    finally:
        for c in list(held): key(c, 0)
        rec = r(REC)
        if rec: u, v = (re.search('^%s=(.*)' % k, rec, re.M)[1] for k in ('unit', 'invocation_id')); o['stopped'] = True; sp.run(['bird-scope', 'stop', u, v], capture_output=True, timeout=30)
        try: wait(lambda: not busy() and not claims(), 90, 'the last game stayed')
        finally: open(PROF, 'w').write(was or '0'); sp.run(['umount', KIOSK], check=True)
    time.sleep(4); o['cma_after'] = free(); print(json.dumps(o), file=open(out, 'a')); return 'error' not in o
if __name__ == '__main__':
    jobs = [re.fullmatch(r'([\w-]+)=([0-9]):(.+)', x).groups() for x in A[3:]]; assert jobs
    for label, kind, rel in jobs:
        for i in range(int(A[2])):
            for arm in ARMS+ARMS[::-1]:
                if os.path.exists(L+'stop'): sys.exit('stopped')
                run(label, int(kind), rel, arm, i)
