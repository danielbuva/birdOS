# On the unit, under quiet.sh, shadow.sh on, nothing else over the programs. argv: OUT N OLD NEW GAME GAME   Two bird-scope programs by turns: how long the way out of a game takes, and the way into the next one.
# A round, for each program: GAME A, out, 6 s at the menu; GAME B, out, 6 s; then twice A, out, and B .3 s or 1 s after the menu's process is there. Every second round starts with NEW.
# In the rounds FILES (1 and 2) one more way out of A, with 4 MB written just before by hand and without fsync into each of /storage and the games partition: `left` = [ms, kB not yet on the card] for up to 36 s.
# ms: sound, picture = from the launch request (starts.py), menu = from Start (Select held) to the menu's process, claims = to the last waiting save gone, group = to the save group empty.
# OLD: group is the save. NEW: the save, 1 s of waiting (5 s more if a game starts meanwhile) and the card's sync, so sync = group - claims - 1000 at the menu. last group = from the menu's process to the group empty while the next game starts. dirty = kB not yet on the card, at the menu and 6 s later.
import sys; A = sys.argv; sys.argv = [A[0], A[1], '0']; exec(open(A[0].rsplit('/', 1)[0]+'/starts.py' if '/' in A[0] else 'starts.py').read().split('KINDS =')[0])
N, old, new, one, two = int(A[2]), *A[3:7]; FILES = 2; HAND = '/storage/.bird-lab-sync', '/storage/bird-data/.bird-lab-sync'; SCOPE = '/usr/bin/bird-scope'; GROUP = '/sys/fs/cgroup/system.slice/bird-save.scope/cgroup.procs'; full = lambda g: '/storage/roms/'+g
dirty = lambda: sum(int(x) for x in re.findall(r'(?:Dirty|Writeback):\s+(\d+)', r('/proc/meminfo')))
def go(game, settled=True):
    if settled: wait(lambda: not busy() and not claims() and not r(GROUP) and not sounds(), 60, 'something is open'); time.sleep(1)
    for f in glob.glob(S+'*/'+glob.escape(game)+'/*.state.auto*'): os.unlink(f)
    w = Panel(None); w.start(); time.sleep(.05 if not settled else .3); t = now(); ms = lambda x: round((x-t)*1000)
    for n, b in (('bird-launch-request', f'1\nx\nG\n{full(game)}\n'), ('bird-launch-action', '10\n')): open(P+n+'.lab', 'w').write(b); os.rename(P+n+'.lab', P+n)
    e = r(P+'initramfs-launcher.pid')
    if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e), signal.SIGTERM)
    else: sp.run(['systemctl', '--no-block', 'restart', 'essway'], timeout=20)
    wait(lambda: re.search('^control_group=/', r(REC), re.M), 20, 'no session'); o = dict(sound=ms(wait(sounds, 60, 'no sound')) if settled else None);   # right after a game the card may still run from the last one
    q = now()
    while now()-q < 20 and not any(not p for _, _, p in w.rows): time.sleep(.01)
    w.go = False; w.join(2); o['buffer'] = ms(w.rows[0][0]) if w.rows else None; o['picture'] = next((ms(x) for x, _, p in w.rows if not p), None); return o
def by_hand():   # 4 MB each, left to Linux
    for f in HAND:
        with open(f, 'wb') as h: h.write(os.urandom(4 << 20))
def out_of(rest=6, hand=False):
    time.sleep(8); hand and by_hand(); key(314, 1); time.sleep(.1); t = now(); key(315, 1); time.sleep(.1); key(315, 0); key(314, 0); ms = lambda x: round((x-t)*1000)
    wait(lambda: not os.path.exists(REC), 15, 'it did not leave'); o = dict(menu=ms(wait(menu, 25, 'no menu')), dirty=[dirty()])
    if rest: o['claims'] = ms(wait(lambda: not claims(), 60, 'the save stayed')); time.sleep(.05); o['group'] = ms(wait(lambda: not r(GROUP), 60, 'the group stayed')); time.sleep(max(0, rest-(now()-t))); o['dirty'].append(dirty())
    if hand:
        o['left'] = []
        while now()-t < 36: o['left'].append((ms(now()), dirty())); time.sleep(.1 if now()-t < 8 else .5)
        [os.unlink(f) for f in HAND]; os.sync()
    return o
class Empty(threading.Thread):   # when the save group is empty, while a game starts
    def __init__(s): super().__init__(daemon=True); s.at = None; s.start()
    def run(s):
        while r(GROUP): time.sleep(.02)
        s.at = now()
on = None
def off():
    global on
    if on: wait(lambda: sp.run(['umount', SCOPE], capture_output=True).returncode == 0, 30, 'still in use'); on = None
try:
    for i in range(N):
        for arm in ((old, new) if i % 2 == 0 else (new, old)):
            o = dict(round=i+1, arm=os.path.basename(arm), heat=gate()); wait(lambda: not busy() and not claims() and not r(GROUP), 60, 'something is open'); sp.run(['mount', '--bind', arm, SCOPE], check=True); on = arm
            for g in (one, two): o[g] = dict(go(g), **out_of())
            for gap in (.3, 1.):
                a = dict(go(one), **out_of(0)); left = now(); e = Empty(); time.sleep(gap); b = go(two, False); e.join(60); b['last group'] = round((e.at-left)*1000); b.update(out_of()); o[f'next {gap}'] = [a, b]
            if i < FILES: o['by hand'] = dict(go(one), **out_of(0, True))
            wait(lambda: not r(GROUP), 60, 'the group stayed'); off(); print(json.dumps(o), file=open(out, 'a'))
finally:
    [os.unlink(f) for f in HAND if os.path.exists(f)]
    for c in list(held): key(c, 0)
    rec = r(REC)
    if rec: u, v = (re.search('^%s=(.*)' % k, rec, re.M)[1] for k in ('unit', 'invocation_id')); sp.run(['bird-scope', 'stop', u, v], capture_output=True, timeout=30)
    wait(lambda: not busy() and not claims() and not r(GROUP), 60, 'the last game stayed'); off()
