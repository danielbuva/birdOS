# On the unit, under quiet.sh, with shadow.sh, aside.sh and lab.sh on, `mode` empty.   python3 -B players.py OUT GAME...   PL2 of docs/PLAYERS.md, by itself.
# GAME is SYSTEM/FILE below /storage/roms, among them rom.py's counting games: their battery memory says how far a game got and whether it went on or began again.
# PLAYER 1 plays every game, a player is added and chosen on the real screen, plays them all, then PLAYER 1, player 2, and PLAYER 1 once more, chosen right after leaving a game.
# After every single game the files of the one who does NOT play must have the same checksums as before. The first difference ends the run with everything left as it is.
# One JSON line for each step. shots/ gets the players' screen and each game at its 10th second: who has gone on, and who has begun anew, has to be looked at for PSP, DS and N64.
import sys; A = ARGV = sys.argv; L = '/run/bird-lab/'; sys.argv = [A[0], A[1], '-']
exec(open(L+'many.py').read().split("\nLOG = os.environ")[0])
import runpy, traceback
rom = runpy.run_path(L+'rom.py'); GAMES = ARGV[2:]; SH = '/run/bird-shadow/'; B = SH+'Bird/'; CARD = '/storage/bird-data/Bird/'; NOW = P+'player'; LOGFILE = CARD+'log/stock-root-content-latest.log'; KIT_A, UP, DOWN = 305, 544, 545
os.makedirs(L+'shots', exist_ok=True); counting = lambda g: 'ZZTEST-count.' in g; comms = lambda *n: [p for p in glob.glob('/proc/[0-9]*') if r(p+'/comm') in n]; stat = {}
note = lambda **o: print(json.dumps(o), file=open(out, 'a'), flush=True)
under = open(SH+'list').read().split('\n')
FIRST = {n: SH+str(under.index(d)+1)+more for n, d, more in (('Saves', '/storage/bird-data/Saves', ''), ('States', '/storage/bird-data/States', ''), ('savestates', '/storage/roms/savestates', ''), ('SAVEDATA', '/storage/roms/PSP/PSP', '/SAVEDATA'), ('dc', '/storage/roms/bios/dc', ''), ('drastic', '/storage/.config/drastic', '')) if d in under}
if os.path.isdir(SH+'games/NDS'): FIRST['nds'] = SH+'games/NDS'
SECOND = lambda who: {'bird': B+'players/'+who, 'private': SH+'apart/bird-players/'+who}
LISTS = 'recent.txt', 'favorites.txt'
def tree(places, lists=False):   # what somebody has: each file's checksum. Recent changes with every start and is looked at apart
    o = {}
    for n, top in places.items():
        for d, _, files in os.walk(top):
            for f in files:
                x = os.path.join(d, f)
                if os.path.islink(x) or (f in LISTS and not lists): continue
                if n == 'nds' and not f.lower().endswith('.dsv'): continue   # the games lie there as well
                if n == 'dc' and not (f.startswith('vmu_save_') or 'nvmem' in f): continue   # the BIOS files are everybody's
                o[n+x[len(top):]] = hashlib.sha256(open(x, 'rb').read()).hexdigest()
    return o
def differ(a, b): return sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
def files(rel, places): stem = os.path.splitext(os.path.basename(rel))[0]; return sorted(k for k in tree(places) if stem in k)
def battery(rel, places):   # a counting game's own words, from the player's own folder
    f = glob.glob(glob.escape(places['Saves'] if 'Saves' in places else places['bird']+'/Saves')+'/*/'+rel+'/*.srm'); assert len(f) == 1, (rel, f); return rom['read'](open(f[0], 'rb').read())
def recent(path):   # as the menu writes it at a start
    who = r(NOW); f = CARD+(f'players/{who}/' if who else 'state/')+'recent.txt'; open(f, 'a').write(f'\n{ROMS+path}\n')
def settled(): wait(lambda: not busy() and not claims() and comms('bird-launcher'), 90, 'a save stays, or no menu'); time.sleep(1)
def out_of(rel):   # many.py's way, for DraStic too
    key(SELECT, 1); time.sleep(.1); t = now(); key(START, 1); time.sleep(.1); release(); wait(lambda: not busy(), 40, 'it did not leave'); return round((wait(lambda: comms('bird-launcher'), 40, 'no menu')-t)*1000)
def play(who, rel, turn, seconds, own, other, before, rest=True):
    gate(); mine = tree(own); recent(rel); o = dict(who=who, turn=turn, game=rel, sound=launch(rel)); time.sleep(10); write(f'{turn}-{who}-{rel.split("/")[0]}', panel(), True)
    if not counting(rel) and rel[:3] in ('PSP', 'NDS', 'N64'):   # past a title, so that something is there to save
        t = now()
        while now()-t < seconds: tap((START, KIT_A)[int(now()-t) % 2] if turn < 3 else KIT_A); time.sleep(.9)
    else: time.sleep(seconds)
    o['leave'] = out_of(rel); wrong = []
    log = r(LOGFILE) if rel[:3] not in ('PSP', 'NDS') else ''   # whole only once the game is left. PSP and DS: by the picture
    o['from'] = 'position' if 'Resume applied' in log else 'battery' if 'Started from your in-game save' in log else 'new'   # RetroArch's words. PSP and DS: by the picture
    if rest:
        settled(); o['files'] = differ(mine, tree(own))   # PSP names its files by the disc, not by the game's file
        d = differ(before, tree(other)); d and wrong.append(['THE OTHER PLAYER CHANGED', d])
        if counting(rel): judge(who, rel, own, turn, o, wrong)
        elif not o['files'] and rel[:3] != 'NDS': wrong.append('nothing was saved')   # DraStic saves nothing by itself
    if wrong: o['WRONG'] = wrong
    note(**o); assert not wrong, wrong; return o
def judge(who, rel, own, turn, o, wrong):
    was = stat.get((who, rel)); o['at'] = at = battery(rel, own); wrong += rom['judge'](at, was[0]+60 if was else 60, {was[1]} if was else {0, 1}); stat[who, rel] = at
    if (o['from'] == 'new') != (was is None): wrong.append('it began as: '+o['from'])
def screen(presses, want, shot):
    open(P+'bird-launch-action.lab', 'w').write('27\n'); os.rename(P+'bird-launch-action.lab', P+'bird-launch-action'); e = r(P+'initramfs-launcher.pid')
    if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e), signal.SIGTERM)
    else: sp.run(['systemctl', '--no-block', 'restart', 'essway'], timeout=20)
    wait(lambda: comms('bird-players'), 20, 'no players screen'); time.sleep(1.5); write(shot+'-before', panel(), True); t = now()
    for i, c in enumerate(presses):
        if not comms('bird-players'): break
        tap(c); time.sleep(.5); write(f'{shot}-{i}', panel(), True)
    wait(lambda: not comms('bird-players') and comms('bird-launcher'), 60, 'the players screen stays: look at shots/'+shot); ms = round((now()-t)*1000); time.sleep(3)
    who = r(NOW) or '1'; mounts2 = [l.split()[4] for l in open('/proc/self/mountinfo') if '/Bird/players/' in l.split()[3] or '/bird-players/' in l.split()[3]]; write(shot+'-home', panel(), True)
    note(chosen=who, ms=ms, mounts=mounts2, choice=r(CARD+'state/player'), names=r(CARD+'players/names')); assert who == want, (who, want); assert bool(mounts2) == (want != '1'), mounts2
try:
    assert GAMES and all(os.path.isfile(ROMS+g) for g in GAMES), [g for g in GAMES if not os.path.isfile(ROMS+g)]; assert os.path.isdir(B) and not os.path.exists(NOW), 'aside.sh first'
    again = os.environ.get('AGAIN')   # the earlier OUT of a run that stopped in turn 3: goes on there
    for l in open(again) if again else (): d = json.loads(l); 'at' in d and stat.__setitem__((d['who'], d['game']), d['at'])
    for g in GAMES: assert again or not counting(g) or not files(g, FIRST), 'counting saves of before'
    settled(); note(start=time.strftime('%F %T', time.gmtime()), first=len(tree(FIRST)), places=FIRST)
    if not again:
        for g in GAMES: play('1', g, 1, 20, FIRST, SECOND('2'), {})
        one = tree(FIRST); lists = [r(CARD+'state/'+f) for f in LISTS]
        screen([DOWN, DOWN, KIT_A, KIT_A, KIT_A, START, KIT_A], '2', 'add'); two = SECOND('2')   # ADD A PLAYER is the third row; the first key twice is the name; the new row is chosen then
        note(empty={f: not os.path.exists(B+'players/2/'+f) for f in LISTS}); assert not differ(one, tree(FIRST)), 'choosing changed the first player'
        for g in GAMES: play('2', g, 2, 14, two, FIRST, one)
        own = tree(two); assert [r(CARD+'state/'+f) for f in LISTS] == lists, 'the first player has another list'
        screen([UP, KIT_A], '1', 'back')
    two = SECOND('2'); own = tree(two)
    for g in GAMES: play('1', g, 3, 10, FIRST, two, own)
    one = tree(FIRST); screen([DOWN, KIT_A], '2', 'again')
    for g in GAMES: play('2', g, 4, 10, two, FIRST, one)
    # Without a pause: the save is on its way when somebody else is chosen, and must still land with its owner
    quick = next(g for g in GAMES if counting(g)); play('2', quick, 5, 8, two, FIRST, one, rest=False); screen([UP, KIT_A], '1', 'quick'); settled()
    o, wrong = {'from': 'position', 'quick change': quick}, []; judge('2', quick, two, 5, o, wrong); d = differ(one, tree(FIRST)); d and wrong.append(['THE OTHER PLAYER CHANGED', d]); note(**o, WRONG=wrong); assert not wrong, wrong
    own = tree(two); play('1', quick, 6, 6, FIRST, two, own); note(end='every save where it belongs')
except BaseException: note(stopped=traceback.format_exc()[-1500:]); release(); raise
