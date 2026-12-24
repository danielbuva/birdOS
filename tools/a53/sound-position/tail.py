# On the unit, shadow.sh on, volume 0, nothing muting. argv: OUT GAME...   Records the speaker's monitor (before the volume) over 20 s of play from a position, two openings and closings of the in-game menu, and the normal exit.
# Then the figures: every end of the sound (at least 30 ms of nothing after it): the largest step between two samples in its last 50 ms, against the second before; short holes in the 20 s; how often the chip ran dry.
import array, json, os, re, subprocess as sp, sys, threading, time
out, *games = sys.argv[1:]; L = '/run/bird-lab/'; os.chdir(L); sys.path.insert(0, L); f = open(out, 'a', buffering=1); now = time.monotonic; sys.argv = ['pace2.py', games[0], '1', 'more']; import pace2 as p
r = lambda q: open(q).read(); trig = lambda: (re.search(r'trigger_time\s*: (\S+)', r('/proc/asound/card0/pcm0p/sub0/status')) or [0, ''])[1]
for g in games:
    if g != games[0]: sys.argv[1] = g; del sys.modules['pace2']; import pace2 as p
    open(p.find()[0], 'wb').write(open(p.FIX, 'rb').read()); m = {}; dry = []; go = True; raw = L+'tail.raw'
    def look():
        t = trig()
        while go:
            x = trig()
            if x != t and x: dry.append(now()); t = x
            time.sleep(.01)
    def body(o):
        global rec, th
        time.sleep(3); rec = sp.Popen(['parec', '-d', '@DEFAULT_MONITOR@', '--format=float32le', '--rate=48000', '--channels=2', '--latency-msec=20', '--raw'], stdout=open(raw, 'wb')); th = threading.Thread(target=look, daemon=True); th.start()
        while not os.path.getsize(raw): time.sleep(.002)
        m['rec'] = now(); time.sleep(20); m['played'] = now()
        for i in 1, 2: m[f'open{i}'] = now(); p.tap(316, .1); time.sleep(3); m[f'close{i}'] = now(); p.tap(316, .1); time.sleep(3)
        m['leave'] = now(); o['presses'] = []
    p.prep = body
    try: o = p.session('more', body); err = None
    except Exception as x: err = repr(x)
    time.sleep(1.5); go = False; rec.terminate(); rec.wait(); a = array.array('f'); d = open(raw, 'rb').read(); a.frombytes(d[:len(d)//8*8]); os.unlink(raw); l = a[0::2]; n = len(l); at = lambda i: round(i/48000, 3); ends = []; holes = []; i = 0; last = None
    e = 1e-6; end20 = int((m['played']-m['rec'])*48000)
    k = 0
    while k < n:
        if abs(l[k]) > e: k += 1; continue
        j = k
        while j < n and abs(l[j]) <= e: j += 1
        if j-k >= 24 and k and j < end20 and j-k < 48000: holes.append((at(k), round((j-k)/48, 1), round(abs(l[k-1]), 4), round(abs(l[j]), 4)))
        if j-k >= 1440 and k > 2400:
            s = lambda x, y: max((abs(l[q+1]-l[q]) for q in range(max(x, 0), y)), default=0)
            ends.append(dict(at=at(k), silent_ms=round((j-k)/48), into_silence=round(abs(l[k-1]), 4), last50=round(s(k-2400, k-1), 4), second_before=round(s(k-50400, k-2400), 4), peak=round(max(map(abs, l[max(0, k-48000):k])), 4), back=round(abs(l[j]), 4) if j < n else None))
        k = j
    big = [h for h in holes if h[1] >= 2]; print(json.dumps(dict(game=g, err=err, seconds=at(n), marks={x: round(y-m['rec'], 2) for x, y in m.items()}, ends=ends, holes=len(holes), holes_ms=round(sum(h[1] for h in holes), 1), holes_from_loud=sum(h[2] > .02 for h in holes), longer=big[:12], dry=[round(x-m['rec'], 2) for x in dry])), file=f)
