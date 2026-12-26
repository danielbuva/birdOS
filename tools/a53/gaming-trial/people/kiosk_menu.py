# On the unit, under quiet.sh, with shadow.sh and aside.sh on, lab off, visits.py beside it.  python3 -B kiosk_menu.py OUT KIND SYSTEM/FILE   GM10 to GM12 of docs/GAME_MENU.md: the menu over PSP (KIND 2), ports (3) and DS (4).
# Keeps one game open and does what lines written to /run/bird-lab/do say, until "leave", "quit" or 10 minutes without a line. One JSON line in OUT for each:
#   tap CODE [TIMES] | wait S | photo NAME        photo: all planes on top of each other, `visits.py png` makes it a PNG
#   visits N NAME      opens and closes N times, by turns with Menu and with B: ms from letting go of Menu to the menu, from the closing press to the game's next picture, how the game's processes stand while it is open
#                      (T = stopped), whether its picture moves behind it, buttons still down, planes left over
#   rows N NAME        opens, a picture of each of N rows, closes with B
#   pick D NAME [CODE...]   opens, D rows down (negative: up), the CODEs, a picture, A, a picture 1 s later
#   lid D NAME CODE...      opens, D rows down, pretends the lid closes (SW_LID on its own device: screen off only), presses the CODEs, opens it, a picture each time, then B
#   quit NAME          the last row. leave: Select + Start. Both: ms to the session's end and to the menu's process
#   rec NAME | recoff  the sound card's monitor (what programs hand over, no microphone) as 16 bit mono 48 kHz
import sys; A = ARGV = sys.argv; L = '/run/bird-lab/'; sys.argv = [A[0], A[1], '-']
exec(open(L+'many.py').read().split("\nLOG = os.environ")[0])
import select, traceback, zlib
exec('class Planes:'+open(L+'visits.py').read().split('class Planes:')[1].split('\nP = Planes()')[0]); PL = Planes()
MENU, B, YES, UP, DOWN = 316, 304, 305, 544, 545; SWITCH = P+'game-menu'; kind, game = ARGV[2:4]; do = L+'do'; note = lambda **o: print(json.dumps(dict(t=round(now(), 2), **o)), file=open(out, 'a'), flush=True); rec = None
ms = lambda a, b: round((b-a)*1000, 1)
def until(f, s=3):
    e = now()+s
    while now() < e:
        if f(): return now()
        time.sleep(.001)
def down(): b = bytearray(96); fcntl.ioctl(fd, 0x80604518, b); return [n for n in range(768) if b[n//8] >> n % 8 & 1]
def procs():   # of the game's session: name and how it stands
    g = re.search(r'^control_group=(.*)', r(REC), re.M); o = {}
    for p in r('/sys/fs/cgroup'+g[1]+'/cgroup.procs').split() if g else []:
        s = r(f'/proc/{p}/stat'); o[s[s.find('(')+1:s.rfind(')')]+' '+p] = s[s.rfind(')')+2:][:1]
    return o
def moves(s):
    t = now(); last = PL.one(PL.game)[1]; n = []
    while now()-t < s:
        x = PL.one(PL.game)[1]
        if x != last: n.append(now()); last = x
        time.sleep(.001)
    return dict(n=len(n), longest=max([ms(a, b) for a, b in zip(n, n[1:])] or [0]))
def opened(): key(MENU, 1); time.sleep(.08); t = now(); key(MENU, 0); at = until(PL.menu); return dict(open_ms=at and ms(t, at))
def closed(code):
    was = PL.one(PL.game)[1]; t = now(); key(code, 1); gone = until(lambda: not PL.menu()); first = until(lambda: PL.one(PL.game)[1] != was); time.sleep(.05); key(code, 0)
    return dict(closed_at=round(t, 3), close_ms=gone and ms(t, gone), game_ms=first and ms(t, first))
def press(c): key(c, 1); time.sleep(.06); key(c, 0); time.sleep(.12)
def ended(t):
    x = until(lambda: not os.path.exists(REC), 25); y = until(lambda: any(r(p+'/comm') == 'bird-launcher' for p in glob.glob('/proc/[0-9]*')), 25); return dict(session_ms=x and ms(t, x), menu_ms=y and ms(t, y))
def go(rel):
    t = now()
    for n, b in (('bird-launch-request', f'{kind}\nx\nG\n{ROMS+rel}\n'), ('bird-launch-action', '10\n')): open(P+n+'.lab', 'w').write(b); os.rename(P+n+'.lab', P+n)
    e = r(P+'initramfs-launcher.pid')
    if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e), signal.SIGTERM)
    else: sp.run(['systemctl', '--no-block', 'restart', 'essway'], timeout=20)
    wait(lambda: re.search('^control_group=/', r(REC), re.M), 30, 'no session'); return ms(t, wait(sounds, 90, 'no sound'))
if os.path.exists(do): os.unlink(do)
os.mkfifo(do); f = os.open(do, os.O_RDWR | os.O_CLOEXEC); lines = []; had = os.path.exists(SWITCH); gone = False
try:
    assert not busy(), 'a game is open'; os.environ.get('NOMENU') or open(SWITCH, 'w').close(); gate(); note(game=game, sound_ms=go(game)); time.sleep(5); note(ready=1, procs=procs(), over=PL.over())
    while True:
        if not lines:
            if not select.select([f], [], [], 600)[0]: note(idle=1); break
            lines = os.read(f, 4096).decode().splitlines()
        w = lines.pop(0).split(); c, a = (w or [''])[0], w[1:]; o = {}
        if not w: continue
        gate()
        if not os.path.exists(REC): note(FAULT='the game is gone', did=w); gone = True; break
        if c == 'leave': break
        elif c == 'tap':
            for _ in range(int(a[1]) if len(a) > 1 else 1): tap(int(a[0])); time.sleep(.35)
        elif c == 'brief':   # down and up in one write, or MS apart: does the program see a press that is over before it looks?
            ev = lambda v: struct.pack('=qqHHi', 0, 0, 1, int(a[0]), v)+struct.pack('=qqHHi', 0, 0, 0, 0, 0); gap = float(a[1])/1000; MINE.write(f'{now():.4f} {a[0]} 1\n{now():.4f} {a[0]} 0\n')
            if gap: os.write(fd, ev(1)); time.sleep(gap); os.write(fd, ev(0))
            else: os.write(fd, ev(1)+ev(0))
        elif c == 'wait': time.sleep(float(a[0]))
        elif c == 'photo': o['planes'] = PL.photo(a[0])
        elif c == 'rec':
            E = dict(os.environ, XDG_RUNTIME_DIR='/var/run/0-runtime-dir', PIPEWIRE_RUNTIME_DIR='/var/run/0-runtime-dir'); rec = sp.Popen(['parec', '--raw', '-d', '@DEFAULT_MONITOR@', '--format=s16le', '--rate=48000', '--channels=1', '--latency-msec=20'], env=E, stdout=open(L+a[0]+'.s16', 'wb'), stderr=sp.DEVNULL); time.sleep(1)
        elif c == 'recoff': rec and rec.terminate(); rec = None
        elif c == 'visits':
            for i in range(int(a[0])):
                q = dict(n=i, before=moves(1)); q.update(opened()); time.sleep(.3); q['open'] = procs(); q['behind'] = moves(.5)['n']
                if not q['open_ms']: note(**q, FAULT='the menu did not open', over=PL.over()); break
                if i == 0: q['planes'] = PL.photo(a[1]+'-menu')
                q.update(closed((MENU, B)[i % 2])); q['after'] = moves(1); q['down'] = down(); q['over'] = PL.over(); q['closed'] = procs(); q['log'] = [x[-150:] for x in r('/var/log/exec.log').splitlines()[-2:]]
                if i == 0: PL.photo(a[1]+'-after')
                note(**q); time.sleep(1)
        elif c == 'rows':
            o = opened()
            for i in range(int(a[0])): time.sleep(.1); PL.photo(f'{a[1]}-row{i:02d}'); press(DOWN)
            o.update(closed(B))
        elif c == 'pick':
            o = opened(); n = int(a[0])
            for k in [DOWN if n > 0 else UP]*abs(n)+[int(x) for x in a[2:]]: press(k)
            time.sleep(.1); PL.photo(a[1]+'-pick'); press(YES); time.sleep(1); o.update(menu=PL.menu(), after=moves(.5)); PL.photo(a[1]+'-done')
        elif c == 'lid':
            BL = glob.glob('/sys/class/backlight/*')[0]; light = lambda: (r(BL+'/bl_power').strip(), r(BL+'/actual_brightness').strip()); lit = light(); pick = lambda: r(P+'menu-pick').replace('\0', ''); lf = os.open('/dev/input/event3', os.O_RDWR | os.O_CLOEXEC)
            lid = lambda v: os.write(lf, struct.pack('=qqHHi', 0, 0, 5, 0, v)+struct.pack('=qqHHi', 0, 0, 0, 0, 0))
            o = opened(); o['lit'] = lit
            for k in range(int(a[0])): press(DOWN)
            time.sleep(.2); PL.photo(a[1]+'-a'); was = pick(); t = now(); lid(1)
            try:
                x = until(lambda: light() != lit, 8); o['dark_ms'] = x and ms(t, x); time.sleep(3); o['dark'] = light(); o['shut'] = procs()
                for k in a[2:]: press(int(k)); time.sleep(.3)
                time.sleep(1); o['still_dark'] = light(); o['shut2'] = procs(); o['menu_shut'] = PL.menu()
            finally: t = now(); lid(0); os.close(lf)
            x = until(lambda: light() == lit, 60); o['light_ms'] = x and ms(t, x); time.sleep(2); PL.photo(a[1]+'-b'); o.update(menu=PL.menu(), same=was == pick(), light=light(), behind=moves(.5)['n']); o.update(closed(B)); time.sleep(.5); o['after'] = moves(1); PL.photo(a[1]+'-c')
        elif c == 'quit':
            opened(); press(UP); time.sleep(.1); PL.photo(a[0]+'-quit'); t = now(); key(YES, 1); e = ended(t); release(); note(did=w, **e); gone = True; break
        note(did=' '.join(w), procs=procs(), down=down(), **o)
except BaseException: note(stopped=traceback.format_exc()[-1200:]); raise
finally:
    rec and rec.terminate(); os.unlink(do); release()
    if not gone and busy(): key(314, 1); time.sleep(.1); t = now(); key(315, 1); e = ended(t); release(); note(did='Select + Start', **e)
    time.sleep(2); had or not os.path.exists(SWITCH) or os.unlink(SWITCH); note(left=1, claims=[os.path.basename(x) for x in claims()], log=[x[-170:] for x in r('/storage/bird-data/Bird/log/stock-root-content-latest.log').splitlines()[-6:]])
