# On the unit, detached, under quiet.sh, at the menu. argv: OUT GAMES HOURS [SOURCE:TARGET...]   Start, play, save, leave, for hours, on the REAL files of the card.
# So shadow.sh and lab.sh must be off. GAMES holds one SYSTEM/FILE a line, and every FILE starts with ZZTEST: rom.py's counting games and copies of real ones, so that nobody's saves are near.
# SOURCE:TARGET are programs to lay over the installed ones (RetroArch and bird-scope of a newer build), taken off again at the end.
# rom.py (tools/system/save-count) lies beside this file. After every round it reads the battery memory from the card, not from memory, and the position beside it.
# Rounds, by chance (SEED, written in the first line): leave = Select and Start. quick = the same game two or three times, each start as soon as the menu is back, without waiting for the save.
# other = leave one, start another at once. twice = two TERMs within 0.3 s. cut = TERM, then killed within 0.6 s, in the middle of the save. kill = killed while playing.
# After cut and kill the newest pictures may be missing, what was saved before may not, and the next start may go on from the battery save instead of the position (docs/DATA_V1.md). What such a round
# leaves in memory stays there for that start and is removed once a later save has replaced it. OUT gets one line a round. The first wrong save ends it: evidence/ holds the files, nothing is cleaned up.
# It also ends with a file `stop`, under 25 % charge, over 85 °C, under 5 GB of room, or when a program of ours does not come back. It restarts nothing and cuts no power.
import glob, hashlib, json, os, random, re, runpy, shutil, signal, struct, subprocess as sp, sys, time
L = os.path.dirname(os.path.abspath(__file__))+'/'; P = '/run/bird/'; REC = P+'content-session.pid'; ROMS = '/storage/roms/'; DATA = '/storage/bird-data/'; LOG = DATA+'Bird/log/stock-root-content-latest.log'
rom = runpy.run_path(L+'rom.py'); now = time.monotonic; SELECT, START = 314, 315
KINDS = dict(leave=36, quick=22, other=12, twice=12, cut=10, kill=8)


def r(p, d=''):
    try: return open(p, errors='replace').read().strip()
    except OSError: return d


def wait(f, s, why):
    t = now()
    while not f():
        if now()-t > s: raise TimeoutError(why)
        time.sleep(.01)
    return now()


busy = lambda: os.path.exists(REC) or glob.glob(P+'content-runner-*.state')
claims = lambda: glob.glob(P+'unsaved-*')+glob.glob(P+'done-*')+glob.glob(P+'saving-*')
sounds = lambda: 'RUNNING' in r('/proc/asound/card0/pcm0p/sub0/status')
pids = lambda name: [int(p[6:]) for p in glob.glob('/proc/[0-9]*') if r(p+'/comm') == name]
heat = lambda: max(int(r(f'/sys/class/thermal/thermal_zone{i}/temp', '0')) for i in range(4))//1000
charge = lambda: int(r('/sys/class/power_supply/battery/capacity', '0'))
counting = lambda rel: 'ZZTEST-count.' in rel


def fresh(f):   # what the card holds: pages that are already written leave the memory first
    fd = os.open(f, os.O_RDONLY)
    try: os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED); return b''.join(iter(lambda: os.read(fd, 1 << 20), b''))
    finally: os.close(fd)


def files(rel):
    a = [f for d in glob.glob(DATA+'Saves/*/'+glob.escape(rel)) for f in glob.glob(glob.escape(d)+'/**', recursive=True) if os.path.isfile(f)]
    return a, [f for f in glob.glob(DATA+'States/*/'+glob.escape(rel)+'/*') if os.path.isfile(f)]


def launch(rel):
    t = now()
    for n, b in (('bird-launch-request', f'1\nx\nG\n{ROMS+rel}\n'), ('bird-launch-action', '10\n')): open(P+n+'.lab', 'w').write(b); os.rename(P+n+'.lab', P+n)
    e = r(P+'initramfs-launcher.pid')
    if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e), signal.SIGTERM)
    else: sp.run(['systemctl', '--no-block', 'restart', 'essway'], timeout=20)
    wait(lambda: re.search('^control_group=/', r(REC), re.M) and pids('retroarch'), 25, 'no session'); wait(sounds, 60, 'no sound'); return round((now()-t)*1000)


class Unit:
    def __init__(s):
        pad = next(e for e in glob.glob('/sys/class/input/event*') if r(e+'/device/name') == 'H700 Gamepad')
        s.fd = os.open('/dev/input/'+os.path.basename(pad), os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC); s.mine = open(L+'mine.log', 'a', buffering=1)

    def key(s, c, v):
        s.mine.write(f'{now():.4f} {c} {v}\n')
        os.write(s.fd, struct.pack('=qqHHi', 0, 0, 1, c, v)+struct.pack('=qqHHi', 0, 0, 0, 0, 0))

    def end(s, kind, o):
        pid, = pids('retroarch'); p = os.pidfd_open(pid); t = now(); send = lambda n: signal.pidfd_send_signal(p, n)
        try:
            if kind == 'kill': send(signal.SIGKILL)
            elif kind in ('twice', 'cut'):
                gap = random.uniform(.002, .3 if kind == 'twice' else .6); send(signal.SIGTERM); time.sleep(gap); o['gap'] = round(gap*1000)
                try: send(signal.SIGTERM if kind == 'twice' else signal.SIGKILL)
                except ProcessLookupError: o['gap'] = 'already gone'
            else: s.key(SELECT, 1); time.sleep(.1); s.key(START, 1); time.sleep(.1); s.key(START, 0); s.key(SELECT, 0)
        finally: os.close(p)
        wait(lambda: pid not in pids('retroarch'), 30, 'the game did not end'); o.setdefault('exit', []).append(round((now()-t)*1000))
        wait(lambda: not os.path.exists(REC) and pids('bird-launcher'), 40, 'no menu'); o.setdefault('menu', []).append(round((now()-t)*1000))


def positions(rel): return [f for f in files(rel)[1] if f.endswith('.state.auto')]
def digest(rel): return [hashlib.sha256(fresh(f)).hexdigest() for f in positions(rel)]


def check(rel, least, starts, forced, old):
    """The faults of one game's files, and how far it is."""
    wrong, reach, memory = [], None, b''; saves, states = files(rel); position = positions(rel)
    if len(position) != 1 and not forced: wrong.append(f'{len(position)} positions')
    for f in states:
        data = fresh(f)
        if f.endswith('.png'): data[-8:-4] == b'IEND' or wrong.append('the picture is cut')
        elif '.state' in f:
            try: m = rom['unpack'](data); memory = m if f in position else memory
            except Exception as x: wrong.append(f'{f}: {x!r}')
    if not forced and old and digest(rel) == old: wrong.append('the position is the one from before')
    if counting(rel):
        battery = [f for f in saves if f.endswith('.srm')]
        if len(battery) != 1: return wrong+[f'{len(battery)} battery saves'], None
        try: reach = rom['read'](fresh(battery[0]))
        except Exception as x: return wrong+[f'battery save: {x!r}'], None
        wrong += rom['judge'](reach, least, starts)
        if not forced and memory and not rom['holds'](memory, reach[0]): wrong.append('position and battery save are not from the same moment')
    return wrong, reach


def settle(forced, left):
    """Waits until every save is on the card. After a kill nobody may be left to write: such a claim stays, and an empty one goes."""
    t = now()
    while w := [c for c in claims() if c not in left]:
        if forced and now()-t > 3 and not any(os.path.exists(c+'/job') or '/done-' in c for c in w):
            for c in w:
                if not os.path.isdir(c): os.unlink(c)
                elif not os.listdir(c): os.rmdir(c)
                else: left[c] = {f: os.path.getsize(c+'/'+f) for f in os.listdir(c)}
        if now()-t > 90: raise TimeoutError(f'a save still waits: {w}')
        time.sleep(.02)
    for c in list(left):
        if os.path.exists(c+'/superseded') and 'ZZTEST' in r(c+'/0.path'): shutil.rmtree(c); del left[c]
    return round((now()-t)*1000)


def health():
    m = dict(re.findall(r'^(MemAvailable|Shmem|SUnreclaim|SwapFree):\s+(\d+)', r('/proc/meminfo'), re.M)); i = r('/proc/1/status')
    return dict(heat=heat(), charge=charge(), **{k: int(v) for k, v in m.items()}, init=int((re.search(r'VmRSS:\s+(\d+)', i) or [0, 0])[1]), files=len(os.listdir('/proc/1/fd')), run=len(os.listdir(P)),
                mounts=len(r('/proc/self/mountinfo').splitlines()), room=os.statvfs('/storage').f_bavail*os.statvfs('/storage').f_frsize >> 20)


def keep(rels, o):
    d = L+'evidence/'; os.makedirs(d)
    for rel in rels:
        for f in sum(files(rel), []): t = d+f[len(DATA):]; os.makedirs(os.path.dirname(t), exist_ok=True); shutil.copy2(f, t)
    for f in glob.glob(DATA+'Bird/log/*'): os.path.isfile(f) and shutil.copy2(f, d)
    open(d+'dmesg', 'w').write(sp.run(['dmesg'], capture_output=True, text=True).stdout); open(d+'round.json', 'w').write(json.dumps(o, indent=1))


def main(out, games, hours, *over):
    seed = int(os.environ.get('SEED', time.time_ns() % 10**9)); random.seed(seed); write = lambda o: print(json.dumps(o), file=open(out, 'a'), flush=True); games = [x.strip() for x in open(games) if x.strip()]; on = []
    assert games and all(x.split('/')[-1].startswith('ZZTEST') and os.path.isfile(ROMS+x) for x in games), 'only ZZTEST games'
    assert 'bird-shadow' not in r('/proc/self/mountinfo'), 'the card is covered'; assert not busy() and not claims() and pids('bird-launcher'), 'not at the menu'
    # base: pictures that are safe and the power-ons a good save may show; loose: what the battery save held after a kill; last: the position's digest, and how often the game was left well
    unit = Unit(); base = {}; loose = {}; last = {}; left = {}; n = 0; until = now()+float(hours)*3600
    for x in games:   # an earlier run of ours may have left saves: go on from them
        if positions(x): last[x] = digest(x), 0
        if counting(x) and x in last: q = rom['read'](fresh(next(f for f in files(x)[0] if f.endswith('.srm')))); base[x] = q[0], {q[1]}
    write(dict(seed=seed, games=games, over=over, base={x: [q[0], *q[1]] for x, q in base.items()}, **health()))
    try:
        for x in over: a, b = x.split(':'); sp.run(['mount', '--bind', a, b], check=True); on.append(b)
        while now() < until:
            h = health(); why = 'stop' if os.path.exists(L+'stop') else 'charge' if h['charge'] < 25 else 'heat' if h['heat'] > 85 else 'room' if h['room'] < 5000 else ''
            if why: write(dict(end=why, rounds=n, **h)); return 0
            if h['heat'] > 70: write(dict(pause=h['heat'])); time.sleep(120); continue
            n += 1; rel = random.choice(games); kind = random.choices(list(KINDS), list(KINDS.values()))[0]
            if kind in ('cut', 'kill') and last.get(rel, (0, 0))[1] < 2: kind = 'leave'   # something has to be there to lose
            chain = [rel]*random.choice((2, 2, 3)) if kind == 'quick' else [rel, random.choice([x for x in games if x != rel] or games)] if kind == 'other' else [rel]
            o = dict(n=n, kind=kind, games=chain, **h); played = {}; forced = kind in ('cut', 'kill'); wrong = {}; had = {x: base.get(x, (0, {0})) for x in chain}
            try:
                for i, x in enumerate(chain):
                    s = random.uniform(3, 14) if counting(x) else random.uniform(5, 20)
                    try: ms = launch(x)
                    except TimeoutError:   # a menu that is only just back may not have taken it: once more, slower, and it is written down
                        if i == 0 or busy(): raise
                        o['again'] = True; time.sleep(3); ms = launch(x)
                    o.setdefault('start', []).append(ms); p, = pids('retroarch'); t = now(); time.sleep(s)
                    if pids('retroarch') != [p]: raise RuntimeError('the game ended by itself')
                    played.setdefault(x, []).append(now()-t); unit.end(kind, o); log = r(LOG)
                    src = 'position' if 'Resume applied' in log else 'battery' if 'Started from your in-game save' in log else 'new'; o.setdefault('from', []).append(src); pics, ons = had[x]; again = {k+1 for k in ons}
                    if x not in last and len(played[x]) == 1: ons = again
                    elif src == 'battery' and x in loose: pics = max(pics, loose[x][0]); ons = again
                    elif src == 'new' and forced: ons = ons | again   # the killed player's last words may be missing
                    elif src != 'position': wrong.setdefault(x, []).append(f'it did not go on: {src}')
                    had[x] = pics, ons; forced or loose.pop(x, None)
                o['down'] = settle(forced, left); o['left'] = left
                for x, q in played.items():
                    pics, ons = had[x]; ons = ons | base.get(x, (0, set()))[1] if forced else ons; w, reach = check(x, pics if forced else pics+int(40*max(0, sum(q)-1.5*len(q))), ons, forced, last.get(x, [0])[0])
                    if w: wrong.setdefault(x, []).extend(w)
                    if reach:
                        o.setdefault('at', {})[x] = reach[:2]
                        if forced: loose[x] = reach; base[x] = base[x][0], base[x][1] | ons | {reach[1]}
                        else: o.setdefault('rate', {})[x] = round((reach[0]-pics)/sum(q), 1); base[x] = reach[0], {reach[1]}
                    elif forced: loose[x] = 0, 0
                    last[x] = digest(x), last.get(x, (0, 0))[1]+(not forced)
                o['played'] = {x: round(sum(q), 1) for x, q in played.items()}
            except Exception as x: wrong.setdefault(rel, []).append(repr(x))
            if wrong: o['WRONG'] = wrong; keep(set(chain), o); write(o); return 1
            write(o); time.sleep(random.choice((0, 0, .3, 2)))
        write(dict(end='time', rounds=n, **health())); return 0
    finally:
        time.sleep(1)
        while on and not pids('retroarch'): sp.run(['umount', on.pop()])


if __name__ == '__main__': sys.exit(main(*sys.argv[1:]))
