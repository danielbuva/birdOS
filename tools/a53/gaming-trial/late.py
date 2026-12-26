# On the unit, under quiet.sh, with probe2.so as the mode (lab.sh on, shadow.sh on). argv: BLOCK... of late, hidden, queue, shrink, sound, beside, cores (fix/arq_gba_libretro.so against the installed mGBA), or GAME=ARM,ARM,...
# Checks B6 and B19 and what the longer queue costs (docs/FRAME_LATENCY.md). Prints one JSON line a launch: late.py late >> late.jsonl, then latesum.py late.jsonl on the host.
# One launch: 26 s to settle (late reading remembers the slow pictures of the start for 17 s, then climbs 5 ms a second), 40 presses of START, 40 s of play with the card's sound counter, 0.7 s of eight busy processes.
import atexit, json, os, subprocess as sp, sys, threading, time, zlib
args = sys.argv[1:]; L = '/run/bird-lab/'; sys.path.insert(0, L)
SHORT = 'video_threaded = "false"\nvideo_max_swapchain_images = "2"\n'; LATE = 'video_frame_delay_auto = "true"\nvideo_frame_delay = "0"\n'
SHRINK = SHORT.replace('"2"', '"4"')   # needs a RetroArch of build 19 or newer
AHEAD = 'run_ahead_enabled = "false"\nrun_ahead_frames = "1"\npreemptive_frames_enable = "true"\n'
ARMS = dict(off='', late=LATE, late6=LATE.replace('"0"', '"6"'),   # never reads more than 6 ms after the flip
            hidden=AHEAD, both=LATE+AHEAD, short=SHORT, shortlate=SHORT+LATE,
            shrink=SHRINK, shrinklate=SHRINK+LATE, sound='audio_latency = "48"\n', closed='', small='', medium='', large='', arqgba='')
# (Builds before 21 only: from then on the menu is always there, so "off" is the same as "closed".)
# beside: does the in-game menu cost anything while it is closed, and the performance display while it shows (docs/GAME_MENU.md, docs/PERFORMANCE_DISPLAY.md)?
SWITCH = '/run/bird/game-menu'; PANEL = '/storage/bird-data/Bird/state/perf-look'; BESIDE = 'off,closed,small,large,large,small,closed,off'
ABBA = 'off,late,late,off'; HID = 'off,hidden,both,both,hidden,off'; QUE = 'off,short,shortlate,shortlate,short,off'; SHR = 'off,shrink,shrinklate,shrinklate,shrink,off'
BLOCKS = dict(late=[(g, ABBA) for g in ('GB', 'SNES', 'FC', 'MD', 'PCE', 'GG')], hidden=[(g, HID) for g in ('FC', 'SNES')], queue=[(g, QUE) for g in ('GBA', 'PS')],
              shrink=[(g, SHR) for g in ('GBA', 'PS')], sound=[(g, 'off,sound,sound,off') for g in ('GB', 'SNES')], cores=[(g, 'off,arqgba,arqgba,off') for g in ('GBA', 'CASTLE')],
              beside=[(g, BESIDE) for g in ('GB', 'SNES', 'PS')])
plan = [x for a in args for x in (BLOCKS[a] if a in BLOCKS else [tuple(a.split('='))])]
if len(plan) > 1:   # one process a game: pace2 takes its game once
    for g, arms in plan:
        if os.path.exists(L+'stop'): break
        sp.run([sys.executable, '-B', os.path.abspath(__file__), g+'='+arms])
    sys.exit()
game, arms = plan[0]; arms = arms.split(','); sys.argv = ['pace2.py', game, '20', 'default']
import pace2 as p
# Always look at the panel's buffer too. With a video thread (off) the first picture queued after a press can be the
# one before it, so only a changed picture compares that with the other arms, or shows a frame saved inside the game.
look = True
E = dict(os.environ, ANY='1', XDG_RUNTIME_DIR='/var/run/0-runtime-dir', PIPEWIRE_RUNTIME_DIR='/var/run/0-runtime-dir')
class Watch(p.Watch):
    '''As in pace2.py with a sixth of the rows, because the buffer is slow memory, and a checksum for each: something may blink in a paused picture.'''
    def run(s):
        p.zlib = type('', (), dict(crc32=staticmethod(lambda b: [zlib.crc32(b[i:i+2880]) for i in range(0, len(b), 2880)])))
        p.range = lambda *a: range(a[0], a[1], a[2]*6) if len(a) == 3 else range(*a)
        super().run()
def lay(path, text):
    if text is not None: open(path, 'w').write(text)
    elif os.path.exists(path): os.unlink(path)
def ran():   # ms each thread of RetroArch has run so far
    pid = sp.run(['pidof', 'retroarch'], capture_output=True, text=True).stdout.split()[0]; o = {}
    for t in os.listdir(f'/proc/{pid}/task'): n = p.r(f'/proc/{pid}/task/{t}/comm'); o[n] = o.get(n, 0) + int((p.r(f'/proc/{pid}/task/{t}/schedstat') or '0').split()[0])/1e6
    return o
def body(out):
    out['kind'] = 'late'; w = Watch(); w.crtc = p.CRTC; time.sleep(float(os.environ.get('SETTLE', 26)))   # 75 for shrink: the queue gets short after 40 to 50 s
    if look: w.start()
    pr = []; p.key(547, 1)
    for i in range(20):
        for kind in ('pause', 'resume'): pr.append((p.tap(p.START), kind)); time.sleep(.42 + (i*7 % 20)/20*.05)   # every phase of three refreshes
    p.key(547, 0); time.sleep(.3); w.go = False; out['presses'] = pr; c = p.r('/proc/stat').splitlines()[0].split(); a = p.now(); work = ran()
    d = sp.run([L+'dry-sound', '--presses', '0', '--settle', '0', '--listen', '40'], env=E, capture_output=True, text=True, timeout=90) if os.path.exists(L+'dry-sound') else None
    if not d: time.sleep(40)
    t = [x for x in d.stdout.splitlines() if x[:1] == '{'] if d else []; out['sound'] = json.loads(t[-1]) if t else (d.stdout+d.stderr)[-200:] if d else None
    out['run'] = [a, p.now()]; out['ran'] = {n: round((v-work.get(n, 0))/(p.now()-a)*1e9, 2) for n, v in ran().items()}   # ms a second
    e = [int(y)-int(x) for x, y in zip(c[1:9], p.r('/proc/stat').splitlines()[0].split()[1:9])]; out['idle'] = (e[3]+e[4])/sum(e)
    s0 = p.now(); q = [sp.Popen([sys.executable, '-c', 'import time\nt=time.monotonic()+.7\nwhile time.monotonic()<t: pass']) for _ in range(8)]
    for x in q: x.wait()
    out['spike'] = [s0, p.now()]; time.sleep(2); out['watch'] = w.rows; out['watch_err'] = w.err
p.OV.update(ARMS)
kept = {f: open(f).read() if os.path.exists(f) else None for f in (SWITCH, PANEL)}
def back(): [lay(f, t) for f, t in kept.items()]
atexit.register(back)
# arqGBA lies over mGBA's file for its launches, so saves, settings and folders stay mGBA's. Both start from one position,
# mGBA's, which arqGBA converts as it loads (arqgba-states.patch): the two stand on the same screen. It has to be in play,
# where START pauses; put such a position at fixture-GBAGAME (or CASTLE...) when the prep presses don't get there.
CORE = '/usr/lib/libretro/mgba_libretro.so'; FIX = p.FIX
def unbind():
    while sp.run(['mountpoint', '-q', CORE]).returncode == 0: sp.run(['umount', CORE], check=True)
def use(arm):
    unbind()
    if arm == 'arqgba': sp.run(['mount', '--bind', L+'fix/arq_gba_libretro.so', CORE], check=True)
    p.FIX = FIX+('-arq' if arm == 'arqgba' else '')
    if p.FIX != FIX:
        assert os.path.exists(FIX), 'mGBA goes first: arqGBA starts from its position'
        for end in ('', '.srm'):
            if os.path.exists(FIX+end): open(p.FIX+end, 'wb').write(open(FIX+end, 'rb').read())
    if os.path.exists(p.FIX): return
    for f in p.find(): os.unlink(f)   # in memory only: shadow.sh
    p.STATES.clear(); p.session('prep', None); made = p.find(); assert len(made) == 1, made
    open(p.FIX, 'wb').write(open(made[0], 'rb').read())
if 'arqgba' in arms:
    atexit.register(unbind)
    assert 'bird-shadow' in open('/proc/self/mountinfo').read(), 'shadow.sh on first: this removes positions'
for arm in arms:
    if os.path.exists(L+'stop'): break
    if set(arms) & {'closed', 'small', 'medium', 'large'}: lay(SWITCH, '' if arm == 'closed' else None); lay(PANEL, arm+' *\n' if arm in ('small', 'medium', 'large') else None)
    if 'arqgba' in arms: use(arm)
    open('/var/log/exec.log', 'a').write(f'late.py {game} {arm}\n')   # the line RetroArch leaves must be this launch's own
    try: o = p.session(arm, body)
    except AssertionError as x: print(json.dumps(dict(kind='late', refused=str(x), game=game, mode=arm)), flush=True); continue
    log = p.r('/var/log/exec.log').split(f'late.py {game} {arm}\n')[-1]; o['exec'] = [x for x in log.splitlines() if 'late reading' in x or 'reempt' in x or 'exact' in x][:4]
    print(json.dumps(o), flush=True)
