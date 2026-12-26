# On the unit, under quiet.sh, with shadow.sh and aside.sh on, nothing over the programs.   python3 -B switch.py OUT N GAME GAME GAME   GS1, GS2 and GS6 of docs/GAME_SWITCH.md, by themselves.
# The three GAMEs are rom.py's counting games in GB, SNES and GBA (SYSTEM/FILE). The switch is on only while this runs, quick-close must be off.
# GS1: from the first to the second and back, N times, and each time the same way over the menu for comparison (Select + Start, and the request half a second after the menu's process is there).
#      ms from letting go of Menu (over the menu: from Start): ended = the first game's session is gone, session = the next one's is there, picture = the panel shows something of it that is
#      not one plain color, sound = the sound card runs. After each: did it go on from its position, and after the writing is done, is the counting right?
# GS2: taps. One, two, a whole round, B, Start, ten seconds of waiting, and a quick tap with Menu let go at once: which game runs afterwards. shots/ has the name as it stood on the panel.
# GS6: B held and then the chord; Menu + volume still dims (and back); Select + Start still leaves; Menu + Select + Start still recovers. The last one ends the game hard and writes a report, so it comes last.
# switch.py OUT pairs GAME GAME [GAME GAME ...]   GS3 to GS5: DS, PSP, Dreamcast, N64 or a port with another game, there and back, each direction once by the switch and once over the menu. The same times
#      (rows: what the panel showed first, ms, buffer, plain), what dry-sound hears in the twelve seconds from the first sound on, and shots/ with the name, the new game and the menu after each game: a person looks whether
#      they are whole. A port is given as "ports/NAME.sh", and its folder has to be covered: PORT=FOLDER aside.sh on.
# switch.py OUT restart GAME GAME | after GAME GAME   GS7, on the card itself, so WITHOUT shadow.sh and aside.sh, and only with rom.py's counting games copied to the card for this. OUT not in /run. restart: switches, and asks for a
#      restart WAIT seconds after Menu was let go (0.1). after: once it is back (copy the kit again, /run is empty), both games' saves are read, then they, their games and what they left in Recent and Playtime are taken
#      away again. If a count is wrong everything stays as it is, with the lists of before in /storage/bird-switch-test.
import sys; A = ARGV = sys.argv; L = '/run/bird-lab/'; sys.argv = [A[0], A[1], '0']
s = open(L+'starts.py').read().split('KINDS =')[0]; MODE = ARGV[2] if not ARGV[2].isdigit() else ''
if MODE in ('restart', 'after'): s = '\n'.join(l for l in s.split('\n') if not l.startswith('assert ') or 'the card is not covered' not in l)
for old, new in (('menu = menu or fb', 'menu = -1'), ('if not fb: continue', 'if not fb: s.gone = t; continue'), ('shown > 60', 'shown > 600')): assert s.count(old) == 1, old; s = s.replace(old, new)   # every buffer is noted, and when there was none: seen() says which is the next game's
exec(s); Panel.gone = 0
import gzip, runpy, traceback
rom = runpy.run_path(L+'rom.py'); N, GAMES = 0 if MODE else int(ARGV[2]), ARGV[3:]; SWITCH = P+'game-switch'; CARD = '/storage/bird-data/Bird/'; LOGFILE = '/var/log/exec.log'; ROMS = '/storage/roms/'
SELECT, START, MENU, B, X_A = 314, 315, 316, 304, 305; os.makedirs(L+'shots', exist_ok=True); note = lambda **o: print(json.dumps(o), file=open(out, 'a'), flush=True); stat = {}
side = os.open('/dev/input/event2', os.O_WRONLY | os.O_CLOEXEC); light = glob.glob('/sys/class/backlight/*/brightness')[0]
def louder(code):
    for v in (1, 0): os.write(side, struct.pack('=qqHHi', 0, 0, 1, code, v)+struct.pack('=qqHHi', 0, 0, 0, 0, 0)); time.sleep(.06)
def token(): m = re.search(r'^invocation_id=(.*)', r(REC), re.M); return m and re.search(r'^control_group=/', r(REC), re.M) and m[1]
def ms(a, b): return round((b-a)*1000)
def recent(g): open(CARD+'state/recent.txt', 'a').write(f'\n{ROMS+g}\n')
def running(): x = [l for l in r(CARD+'state/recent.txt').splitlines() if l]; return x[-1][len(ROMS):] if x else ''   # the supervisor notes a switched game there before it starts
KIND = dict(PSP=2, PORTS=3, NDS=4)
def request(g):
    recent(g)
    for n, b in (('bird-launch-request', f'{KIND.get(g.split("/")[0].upper(), 1)}\nx\nG\n{ROMS+g}\n'), ('bird-launch-action', '10\n')): open(P+n+'.lab', 'w').write(b); os.rename(P+n+'.lab', P+n)
    e = r(P+'initramfs-launcher.pid')
    if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e), signal.SIGTERM)
    else: sp.run(['systemctl', '--no-block', 'restart', 'essway'], timeout=20)
def playing():   # what the session's own processes were started with: the supervisor and request() both write Recent, so that proves nothing
    m = re.search(r'^control_group=(/.+)', r(REC), re.M); return ' '.join(r(f'/proc/{p}/cmdline').replace('\0', ' ') for d, _, _ in os.walk('/sys/fs/cgroup'+m[1]) for p in r(d+'/cgroup.procs').split()) if m else ''
def seen(t0, was, secs=0):   # the next game, from its session to its picture and its sound. secs: and how it sounds from the first sound on
    w = Panel(None); w.start(); snd = dict(off=None, on=None)
    def ear():   # the card may still run for the last game, or for the menu: only a start after it stood still is this game's
        if not sounds(): snd.update(off=now(), on=None)
        elif snd['off'] and not snd['on']: snd['on'] = now()
    o = dict(ended=ms(t0, wait(lambda: ear() or token() != was, 20, 'the first game did not end'))); at = wait(lambda: ear() or (token() and token() != was), 40, 'no second game'); o['session'] = ms(t0, at)
    last = ([x for x in list(w.rows) if x[0] <= at] or [(0, None, True)])[-1]   # what stood on the panel when the session began is the old game's or the menu's, until it was taken away or another buffer came
    new = lambda: next((t for t, fb, plain in list(w.rows) if t > at and not plain and (fb != last[1] or last[0] < w.gone < t)), None)
    q = now()
    while now()-q < 15 and not new(): ear(); time.sleep(.004)
    q = now()
    while now()-q < 1.5 and not snd['on']: ear(); time.sleep(.004)
    d = sp.Popen([L+'dry-sound', '--presses', '0', '--settle', '0', '--listen', str(secs)], env=dict(os.environ, ANY='1', XDG_RUNTIME_DIR='/var/run/0-runtime-dir'), stdout=sp.PIPE, stderr=sp.STDOUT, text=True) if secs else None
    w.go = False; w.join(2); o.update(picture=ms(t0, new()) if new() else None, sound=ms(t0, snd['on']) if snd['on'] else None, rows=[[ms(t0, t), fb, bool(plain)] for t, fb, plain in w.rows if t > at-.5][:12], panel_err=w.err)
    if d: o['ear'] = d.communicate(timeout=secs+30)[0].strip()[-600:]
    else: time.sleep(3)
    o['went on'] = 'Resume applied' in r(LOGFILE) if 'retroarch' in playing() else None; return o   # the others leave no such line: look at the picture
def shot(name):
    f = L+'shots/'+name; sp.run([sys.executable, '-B', L+'grab.py', f], capture_output=True)
    if os.path.exists(f): gzip.open(f+'.gz', 'wb', 1).write(open(f, 'rb').read()); os.unlink(f)
def chord(taps, name='', end=None):   # Menu held, Select tapped, a picture of what it says, Menu let go. The moment of letting go
    key(MENU, 1); time.sleep(.25)
    for i in range(taps):
        key(SELECT, 1); time.sleep(.09); key(SELECT, 0); time.sleep(.5)
        if name: shot(f'{name}-{i+1}')
    if end is not None: key(end, 1); time.sleep(.09); key(end, 0); time.sleep(.5); name and shot(name+'-end')
    t = now(); key(MENU, 0); return t
def out_of():
    key(SELECT, 1); time.sleep(.1); t = now(); key(START, 1); time.sleep(.1); key(START, 0); key(SELECT, 0); return t
def count(g):   # what the card's folder holds of a game that was left: whole, further than before, and no second power-on
    wait(lambda: not [c for c in glob.glob(P+'unsaved-*')+glob.glob(P+'saving-*') if not (token() and token() in c)], 60, 'a save stays'); time.sleep(.5); f = glob.glob('/storage/bird-data/Saves/*/'+g+'/*.srm'); assert len(f) == 1, (g, f); at = rom['read'](open(f[0], 'rb').read()); was = stat.get(g)   # the running game holds one of its own
    bad = rom['judge'](at, was[0]+60 if was else 60, {was[1]} if was else {0, 1}); stat[g] = at; note(game=g, at=at, wrong=bad); assert not bad, bad
def stays(label, was, game, taps): time.sleep(3); ok = token() == was and running() == game; note(check=label, taps=taps, stayed=ok); assert ok, label
def goes(label, was, want, t): o = seen(t, was); o.update(check=label, to=running(), right=running() == want and os.path.basename(want) in playing()); note(**o); assert o['right'] and o['went on'], label
def idle(): wait(lambda: not busy() and not claims() and menu(), 60, 'not at the menu')
def first(g, s): gate(); request(g); wait(token, 40, 'no game'); wait(sounds, 60, 'no sound'); time.sleep(s)
def pairs():
    assert not os.path.exists(P+'quick-close') and all(os.path.isfile(ROMS+g) for g in GAMES) and len(GAMES) % 2 == 0; assert 'bird-shadow/Bird ' in open('/proc/self/mountinfo').read(), 'aside.sh first'; open(SWITCH, 'w').close()
    for g in GAMES:   # a port writes into its own folder
        if g[:6].lower() == 'ports/': own = re.search(r'ports/([^"/$\s]+)', ''.join(l for l in open(ROMS+g, errors='replace') if l.startswith('GAMEDIR='))); assert own and f' {ROMS}ports/{own[1]} ' in open('/proc/self/mountinfo').read().replace('\\040', ' '), f'PORT={own and own[1]} aside.sh on first'
    for x, y in zip(GAMES[::2], GAMES[1::2]):
        idle(); first(y, 25); out_of(); idle(); first(x, 25)   # each has a place to go on from
        for i in range(4):
            gate(); here, there = (x, y) if i % 2 == 0 else (y, x); was = token(); assert running() == here, running(); name = re.sub('[^A-Za-z0-9]+', '-', there)[:40]
            if i in (0, 3): t = chord(1, f'name-{name}'); o = seen(t, was, 12)   # each direction both ways, and not one way always first
            else: t = out_of(); at = wait(lambda: not os.path.exists(REC) and menu(), 60, 'no menu'); time.sleep(.5); request(there); o = seen(t, was, 12); o['menu'] = ms(t, at)
            shot(f'game-{name}-{i}'); o.update(way='switch' if i in (0, 3) else 'menu', start=here, to=there, right=os.path.basename(there) in playing()); note(**o); assert o['right'], o; time.sleep(8)
        for g in (x, y):   # the menu after each of the two
            if g == y: first(y, 8)
            out_of(); idle(); time.sleep(1); shot('menu-after-'+re.sub('[^A-Za-z0-9]+', '-', g)[:40])
        note(pair=[x, y], end='done')
KEPT = '/storage/bird-switch-test/'
def restart():
    mounts = open('/proc/self/mountinfo').read(); assert 'bird-shadow' not in mounts, 'shadow.sh and aside.sh off first'; assert len(GAMES) == 2 and all('ZZTEST-count.' in g and os.path.isfile(ROMS+g) for g in GAMES)
    assert not glob.glob('/storage/bird-data/Saves/*/*/ZZTEST-count*'), 'counting saves of before'; assert not os.path.exists(KEPT) and not os.path.realpath(out).startswith('/run/'), 'a run of before, or OUT would be gone after the restart'
    shutil.copytree(CARD+'state', KEPT+'state'); open(SWITCH, 'w').close(); idle()
    for g in GAMES: first(g, 12); out_of(); idle(); count(g)
    first(GAMES[0], 12); json.dump(stat, open(KEPT+'counts.json', 'w')); note(check='GS7', counts=stat); os.sync()   # after the chord nothing here may write: a sync would save what this is about
    t = chord(1); time.sleep(float(os.environ.get('WAIT', .1))); sp.Popen(os.environ.get('RESTART', 'reboot').split()); note(check='GS7', asked=ms(t, now()))
def after():
    was = json.load(open(KEPT+'counts.json'))
    try:
        idle()
        for g in GAMES: f, = glob.glob('/storage/bird-data/Saves/*/'+g+'/*.srm'); at = rom['read'](open(f, 'rb').read()); more = 60 if g == GAMES[0] else 0; bad = rom['judge'](at, was[g][0]+more, {was[g][1]}); note(check='GS7 after', game=g, before=was[g], at=at, wrong=bad); assert not bad, bad
    finally: note(state=open(CARD+'state/recent.txt').read().splitlines()[-3:], switched=os.path.exists(P+'switch-next'))
    for g in GAMES:
        for d in ('Saves', 'States'): [shutil.rmtree(x) for x in glob.glob(f'/storage/bird-data/{d}/*/{g}')]
        os.unlink(ROMS+g)
    for f in ('recent.txt', 'play-log'):   # nobody but this played in between
        if os.path.exists(KEPT+'state/'+f): shutil.copy2(KEPT+'state/'+f, CARD+'state/'+f+'.new'); os.replace(CARD+'state/'+f+'.new', CARD+'state/'+f)
        elif os.path.exists(CARD+'state/'+f): os.unlink(CARD+'state/'+f)
    note(index=sp.run([sys.executable, '/flash/bird/bird-library-index.py', '--wait', '/storage/bird-data']).returncode); os.sync(); shutil.rmtree(KEPT); sp.run(['systemctl', '--no-block', 'restart', 'essway'])
if MODE:
    try: {'pairs': pairs, 'restart': restart, 'after': after}[MODE]()
    except BaseException: note(stopped=traceback.format_exc()[-1500:]); raise
    finally:
        for k in list(held): key(k, 0)
        if os.path.exists(SWITCH): os.unlink(SWITCH)
    sys.exit()
try:
    a, b, c = GAMES; assert all('ZZTEST-count.' in g and os.path.isfile(ROMS+g) for g in GAMES) and '/run/bird-shadow/' not in SWITCH; assert not os.path.exists(P+'quick-close') and not os.path.exists(P+'player')
    assert 'bird-shadow/Bird ' in open('/proc/self/mountinfo').read(), 'aside.sh first'; assert not glob.glob('/storage/bird-data/Saves/*/*/ZZTEST-count*'), 'counting saves of before'
    open(CARD+'state/recent.txt', 'w').close()   # aside.sh's copy: a whole round is as many taps as there are games in Recent
    open(SWITCH, 'w').close(); wait(lambda: not busy() and not claims() and menu(), 60, 'not at the menu')
    for g in (c, b, a):   # each has a position, and Recent reads a, b, c
        gate(); request(g); wait(token, 40, 'no game'); wait(sounds, 40, 'no sound'); time.sleep(8)
        if g != a: out_of(); wait(lambda: not busy() and menu(), 40, 'no menu'); count(g)
    for i in range(N):   # GS1. The two are always the newest two of Recent
        for x, y in ((a, b), (b, a)):
            gate(); was = token(); assert running() == x, running(); o = seen(chord(1), was); o.update(way='switch', round=i+1, to=running(), right=running() == y and os.path.basename(y) in playing()); note(**o); assert o['right'] and o['went on'], o; count(x); time.sleep(5)
        for x, y in ((a, b), (b, a)):
            gate(); was = token(); t = out_of(); at = wait(lambda: not os.path.exists(REC) and menu(), 40, 'no menu'); time.sleep(.5); request(y); o = seen(t, was); o.update(way='menu', round=i+1, to=y, menu=ms(t, at), right=os.path.basename(y) in playing()); note(**o); assert o['right'] and o['went on'], o; count(x); time.sleep(5)
    # GS2, from a: Recent reads a, b, c
    was = token(); chord(3, 'round'); stays('a whole round', was, a, 3)
    for label, code in (('B', B), ('Start', START)): was = token(); chord(1, 'stay-'+label, code); stays(label, was, a, 1)
    was = token(); key(MENU, 1); time.sleep(.25); key(SELECT, 1); time.sleep(.09); key(SELECT, 0); time.sleep(11); shot('waited'); key(MENU, 0); stays('ten seconds of waiting', was, a, 1)
    was = token(); goes('two taps', was, c, chord(2, 'two')); count(a); time.sleep(5)   # now c, a, b
    was = token(); key(MENU, 1); time.sleep(.04); key(SELECT, 1); time.sleep(.04); key(SELECT, 0); t = now(); key(MENU, 0); goes('a quick tap', was, a, t); count(c); time.sleep(5)   # a, c, b
    # GS6
    was = token(); key(B, 1); time.sleep(1); t = chord(1, 'b-held'); key(B, 0); goes('B held, then the chord', was, c, t); count(a); time.sleep(5)
    level = r(light); key(MENU, 1); time.sleep(.1); louder(114); time.sleep(.4); low = r(light); louder(115); time.sleep(.4); again = r(light); time.sleep(.1); key(MENU, 0); note(check='Menu + volume', light=[level, low, again], right=low != level or again != low)
    was = token(); time.sleep(2); assert token() == was; t = out_of(); wait(lambda: not busy() and menu(), 40, 'no menu'); note(check='Select + Start leaves', ms=ms(t, now()), right=True); count(c)
    request(a); wait(token, 40, 'no game'); wait(sounds, 40, 'no sound'); time.sleep(6); was = token(); t = now()
    for k in (MENU, SELECT, START): key(k, 1); time.sleep(.12)
    time.sleep(1)
    for k in (START, SELECT, MENU): key(k, 0)
    wait(lambda: token() != was, 40, 'no recovery'); wait(lambda: menu() and not token(), 60, 'no menu after the recovery'); time.sleep(3); note(check='Menu + Select + Start recovers', ms=ms(t, now()), menu=bool(menu()), claims=claims(), right=not token())
    note(end='done')
except BaseException: note(stopped=traceback.format_exc()[-1500:]); raise
finally:
    for k in list(held): key(k, 0)
    if os.path.exists(SWITCH): os.unlink(SWITCH)
