# On the unit, from /run/bird-lab, shadow.sh on, the menu up.
#   drive.py recent SYSTEM/FILE     make the game the only Recent entry and stand the menu on it
#   drive.py sp5 ROUNDS             counting games, RetroArch and bird-play by turns, every save read back
#   drive.py exits OUT N LABEL      N games from the row the menu stands on. From the exit chord, ms: black = how long the panel had no
#                                   picture, picture = the menu's is back, menu = its first own frame, so the buttons work again
#   drive.py port OUT N LABEL SECONDS   N starts of the port, PSP or DS game the menu stands on, each left with the exit chord after SECONDS. What exits
#                                   measures, and who was still running when: ms from the chord to each change of the port's processes
#   drive.py button OUT N LABEL SYSTEM/FILE   button.py's game under the cursor: N presses and N releases, ms to the refresh that shows the answer
#   drive.py scene OUT SECONDS LABEL SYSTEM/FILE   the game under the cursor from its kept position, watched from outside: refreshes
#                                   without a new picture, sound breaks (with dry-sound there), processor, memory, heat. The position is put back
import fcntl, glob, json, os, random, shutil, struct, subprocess as sp, sys, threading, time
A = sys.argv; L = os.path.dirname(os.path.abspath(__file__))+'/'
sys.argv = [A[0], '/dev/null', '0']; exec(open(L+'starts.py').read().split('KINDS =')[0])
import rom
RECENT = '/storage/bird-data/Bird/state/recent.txt'
COUNT = (('gambatte', 'GB', 'gb'), ('mgba', 'GBA', 'gba'), ('nestopia', 'FC', 'nes'), ('snes9x', 'SNES', 'sfc'), ('genesis_plus_gx', 'MD', 'md'), ('gearsystem', 'MS', 'sms'))
def tap(c): key(c, 1); time.sleep(.05); key(c, 0); time.sleep(.4)
def recent(rel):
    assert f' {os.path.dirname(RECENT)} ' in open('/proc/self/mountinfo').read(), 'Bird/state is not covered'
    open(RECENT, 'w').write('\n/storage/roms/'+rel+'\n')
    # The menu reads the list once and carries it over a game, so only a menu started afresh sees this one.
    wait(lambda: not busy() and not claims() and menu(), 60, 'something is open'); old = menu()
    if os.path.exists(P+'bird-launcher-ui-resume'): os.unlink(P+'bird-launcher-ui-resume')
    sp.run(['systemctl', 'restart', 'essway'], timeout=20, check=True); wait(lambda: menu() and menu() != old, 20, 'the menu did not come back'); time.sleep(3)
    for c in (304, 304, 544, 544, 544, 305): tap(c)   # B B up up up A: Recent, its first game under the cursor
MARKER = '/run/bird/bird-first-frame-ready'
def scanned(f, a=[]):   # the buffer on the panel, 0 for none
    import ctypes
    if not a:
        a += [(ctypes.c_uint32*8)()]; b = bytearray(64); struct.pack_into('Q', b, 8, ctypes.addressof(a[0])); struct.pack_into('I', b, 36, 8); fcntl.ioctl(f, 0xc04064a0, b)
    c = bytearray(104); struct.pack_into('I', c, 12, a[0][0]); fcntl.ioctl(f, 0xc06864a1, c); return struct.unpack_from('I', c, 16)[0]
def display():
    f = os.open('/dev/dri/card1', os.O_RDWR | os.O_CLOEXEC)
    try: fcntl.ioctl(f, 0x641f)   # not the master
    except OSError: pass
    return f
class Leave(threading.Thread):   # closed the moment the menu's picture is back: the last to close the display makes the kernel set it up again, and that has to stay the game
    def __init__(s, menu): super().__init__(daemon=True); s.menu, s.seen, s.fd, s.stop = menu, [], display(), False
    def run(s):
        end = now()+30
        while now() < end and not s.stop:
            fb = scanned(s.fd)
            if not s.seen or s.seen[-1][1] != fb: s.seen.append((now(), fb))
            if fb == s.menu: break
            time.sleep(.0003)
        os.close(s.fd)
def menu_buffer():
    f = display(); fb = scanned(f); os.close(f); assert fb, 'the menu has no buffer'; return fb
def probe(t):   # what exit/probe.patch wrote down, ms from the chord
    p = '/run/bird/exit-probe.log'
    if not os.path.exists(p): return {}
    a = r(p).split(); os.unlink(p)
    return dict(probe={k: float(v) if k in ('failed', 'threaded', 'flips') else round(float(v)-t*1000, 1) for k, v in zip(a[::2], a[1::2])})
def play(seconds, rel=None, buffer=None):
    wait(lambda: not busy() and not claims() and menu(), 60, 'something is open'); gate()
    tap(305); wait(sounds, 60, 'no sound'); assert not rel or '/storage/roms/'+rel in r('/proc/'+sp.check_output(['pidof', 'retroarch', 'bird-play'], text=True).split()[0]+'/cmdline').split('\0'), 'another game'; time.sleep(seconds)
    if buffer: w = Leave(buffer); w.start(); time.sleep(.05)
    key(314, 1); time.sleep(.1); key(315, 1); t = now(); time.sleep(.1); key(315, 0); key(314, 0)
    wait(menu, 30, 'no menu'); wait(lambda: not busy() and not claims(), 60, 'the game stayed'); wait(lambda: not sounds(), 20, 'the sound stayed')
    if not buffer: return
    w.join(5); assert not w.is_alive() and w.seen[-1][1] == buffer, ("the menu's picture did not come back", w.seen[-3:])
    ms = lambda x: round((x-t)*1000, 1); off = [i for i, (x, fb) in enumerate(w.seen) if not fb]
    return dict(black=round(sum(w.seen[i+1][0]-w.seen[i][0] for i in off)*1000, 1), picture=ms(w.seen[-1][0]), menu=ms(os.stat(MARKER).st_mtime-time.time()+now()), **probe(t))
class Group(threading.Thread):   # the names of the port's processes, each time they change
    def __init__(s, path): super().__init__(daemon=True); s.path, s.seen, s.go = path, [], True
    def run(s):
        while s.go:
            names = sorted(r(f'/proc/{p}/comm', '?') for p in r(s.path).split())
            if not s.seen or s.seen[-1][1] != names: s.seen.append((now(), names))
            if not names and s.seen[1:]: break
            time.sleep(.005)
OWN = 'gptokeyb', 'PPSSPP', 'ppsspp', 'drastic', 'dsperate', 'retroarch'   # what tells the game's group: a port's helper, or the emulator
def port(seconds, buffer):   # as play(), for a program under the compositor, which may have no sound
    wait(lambda: not busy() and not claims() and menu(), 60, 'something is open'); gate(); f = display(); t = now(); tap(305)
    try: wait(lambda: scanned(f) not in (0, buffer), 60, 'no picture')
    finally: os.close(f)
    first = round((now()-t)*1000); time.sleep(seconds)
    where = {r(p+'/cgroup').split('::')[-1] for p in glob.glob('/proc/[0-9]*') if r(p+'/comm').startswith(OWN)}; assert len(where) == 1, ('no program of the port, or more than one', where)
    group = Group('/sys/fs/cgroup'+where.pop()+'/cgroup.procs'); group.start(); w = Leave(None); w.start(); time.sleep(.05)
    key(314, 1); time.sleep(.1); key(315, 1); t = now(); time.sleep(.1); key(315, 0); key(314, 0)
    wait(menu, 30, 'no menu'); wait(lambda: not busy() and not claims(), 60, 'the port stayed'); time.sleep(1); w.stop = True; w.join(5); group.go = False; group.join(1)
    assert not w.is_alive() and w.seen[-1][1], ("the menu's picture did not come back", w.seen[-3:])   # after the compositor the menu's buffer can have another number
    ms = lambda x: round((x-t)*1000, 1)
    return dict(first=first, picture=ms(w.seen[-1][0]), menu=ms(os.stat(MARKER).st_mtime-time.time()+now()), flips=[(ms(x), fb) for x, fb in w.seen[-12:]], group=[(ms(x), names) for x, names in group.seen])
def begin(rel):   # the row under the cursor, and the game's process
    wait(lambda: not busy() and not claims() and menu(), 60, 'something is open'); gate(); tap(305)
    try:
        wait(sounds, 60, 'no sound')
        pid = sp.check_output(['pidof', 'retroarch', 'bird-play'], text=True).split()[0]; assert '/storage/roms/'+rel in r('/proc/'+pid+'/cmdline').split('\0'), 'another game'; return pid
    except Exception:
        if busy(): leave()
        raise
def leave():
    for c in list(held): key(c, 0)
    key(314, 1); time.sleep(.1); key(315, 1); time.sleep(.1); key(315, 0); key(314, 0); wait(menu, 30, 'no menu'); wait(lambda: not busy() and not claims(), 60, 'the game stayed')
class Lit:   # the buffer a refresh shows: the last one handed over before it began, not one handed over since
    def __init__(s, f): s.f, s.fb, s.lit, s.at, s.seq, s.unseen = f, scanned(f), None, 0, None, 0
    def step(s):   # True when a refresh has begun since the last call, at s.at
        time.sleep(.0003); fb = scanned(s.f); v = bytearray(24); struct.pack_into('IIQ', v, 0, 1, 0, 0); fcntl.ioctl(s.f, 0xc018643a, v); seq, = struct.unpack_from('I', v, 4); sec, us = struct.unpack_from('qq', v, 8)
        new = s.seq is not None and seq != s.seq
        if new: s.unseen += (seq-s.seq-1) & 0xffffffff; s.lit, s.at = s.fb, sec+us/1e6
        s.fb, s.seq = fb, seq; return new
def button(n, rel):
    begin(rel); time.sleep(4); p = Panel(None); p.fd = display(); panel = Lit(p.fd); took = {1: [], 0: []}
    def look():   # the next refresh and the color in the middle of its picture. One that the graphics chip has not finished still shows its old color, and so does the panel
        while not panel.step(): pass
        m = p.maps.get(panel.lit) or p.map(panel.lit); at = m[2]//2*m[1]+360*4; return panel.at, bytes(m[0][at:at+3])
    try:
        for i in range(n):
            for value in (1, 0):
                time.sleep(random.uniform(.25, .4)); look(); old = look()[1]; time.sleep(random.uniform(0, .0167)); t = now(); key(305, value)
                while True:
                    at, color = look()
                    if color != old: break
                    assert at-t < 1, ('no answer to the button', i, value, old.hex())
                took[value].append(round((at-t)*1000, 1))
        time.sleep(.3)
    finally:
        [m[3].close() for m in p.maps.values() if not m[0].release()]; os.close(p.fd); leave()
    return dict(press=took[1], release=took[0])
def scene(seconds, rel):
    find = lambda: glob.glob(S+'*/'+glob.escape(rel)+'/*'); fix = L+'fix-scene/'+rel.replace('/', '-')
    if not os.path.exists(fix):
        os.makedirs(fix)
        for x in find(): os.makedirs(fix+'/'+os.path.dirname(x[len(S):]), exist_ok=True); shutil.copy2(x, fix+'/'+x[len(S):])
    for x in find(): os.unlink(x)
    shutil.copytree(fix, S, dirs_exist_ok=True); pid = begin(rel); ours = r(f'/proc/{pid}/comm') == 'bird-play'; time.sleep(8); f = display(); panel = Lit(f); a, last, run, o = [], None, 0, dict(refreshes=0, same=0, longest=0)
    cpu = lambda: sum(int(x) for x in r(f'/proc/{pid}/stat').rsplit(')', 1)[-1].split()[11:13])*10; idle = lambda: [int(x) for x in r('/proc/stat').split('\n')[0].split()[1:9]]; c0, i0, t0, w0 = cpu(), idle(), now(), time.process_time()
    # dry-sound hears PipeWire. The small player goes past it and counts its own breaks.
    ear = sp.Popen([L+'dry-sound', '--presses', '0', '--settle', '0', '--listen', str(seconds-2)], env=dict(os.environ, ANY='1', XDG_RUNTIME_DIR='/var/run/0-runtime-dir'), stdout=sp.PIPE, stderr=sp.STDOUT, text=True) if os.path.exists(L+'dry-sound') and not ours else None
    try:
        while now()-t0 < seconds:
            if not panel.step(): continue
            o['refreshes'] += 1
            if panel.lit == last: o['same'] += 1; run += 1; o['longest'] = max(o['longest'], run)
            else: run = 0
            last = panel.lit
            if o['refreshes'] % 60 == 0: a.append((int(r('/sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq', '0'))//1000, gate())); assert os.path.exists('/proc/'+pid), 'the game ended by itself'
        d = [y-x for x, y in zip(i0, idle())]; o.update(unseen=panel.unseen, cpu_ms_s=round((cpu()-c0)/(now()-t0)), watching_ms_s=round((time.process_time()-w0)*1000/(now()-t0)), busy=round(100*(1-(d[3]+d[4])/sum(d)), 1), mhz=round(sum(x for x, _ in a)/len(a)), mC=max(x for _, x in a), pss_kb=int(re.search(r'Pss:\s+(\d+)', r(f'/proc/{pid}/smaps_rollup'))[1]))
        if ear: o['sound'] = ear.communicate(timeout=30)[0].strip()[-900:]
    finally:
        if ear and ear.poll() is None: ear.kill()
        os.close(f); leave()
    if ours: o['sound'] = [l for l in r('/var/log/exec.log').split('\n') if l.startswith('bird-play: first picture')][-1]   # of the whole game, its start too
    return o
if A[1] == 'recent': recent(A[2])
elif A[1] == 'button': print(json.dumps(dict(label=A[4], **button(int(A[3]), A[5]))), file=open(A[2], 'a'), flush=True)
elif A[1] == 'scene': print(json.dumps(dict(label=A[4], **scene(int(A[3]), A[5]))), file=open(A[2], 'a'), flush=True)
elif A[1] == 'exits':
    buffer = menu_buffer()
    for i in range(int(A[3])): print(json.dumps(dict(label=A[4], n=i, **play(5, A[4].rsplit(' ', 1)[0], buffer))), file=open(A[2], 'a'), flush=True); time.sleep(2)
elif A[1] == 'port':
    buffer = menu_buffer()
    for i in range(int(A[3])): print(json.dumps(dict(label=A[4], n=i, **port(float(A[5]), buffer))), file=open(A[2], 'a'), flush=True); time.sleep(2)
elif A[1] == 'sp5':
    last = {}; player = False
    try:
        for i in range(int(A[2])):
            core, system, ext = COUNT[i//2 % len(COUNT)]; want = bool(i % 2); rel = f'{system}/{rom.NAME}.{ext}'
            if want != player: sp.run(['sh', L+'small-player/trial.sh', 'on' if want else 'off'], check=True); player = want
            recent(rel); play(10, rel); tap(304)
            found = glob.glob(f'/storage/bird-data/Saves/*/{rel}/*.srm'); assert len(found) == 1, ('save files', found)
            pictures, starts, wrong = rom.read(open(found[0], 'rb').read())
            print(f"SP5 round {i} {system} {'bird-play' if player else 'RetroArch'}: pictures {pictures}, power-ons {starts}, wrong {wrong}", flush=True)
            assert not wrong and pictures > last.get(system, 0), 'STOP: a save is lost or damaged'
            last[system] = pictures
        print('PASS SP5')
    finally:
        if player: sp.run(['sh', L+'small-player/trial.sh', 'off'])
