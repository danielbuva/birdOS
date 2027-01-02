#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# On the unit, first and last in every trial that opens a game, whatever the game is.
#   shadow.sh on [FOLDER...]   lays memory copies over all saves, states, memory cards, lists and settings, by every path that leads to them.
#                              FOLDER: more of them below /storage/roms, where a tested program writes beside its files (ports/NAME)
#   shadow.sh off              takes them away again and compares the whole card with how it was before
#   shadow.sh drop [WORD...]   deletes the memory copies. Refuses while a save changed in them whose path holds none of the WORDs
# Small files are copies. Larger ones (games) show through and can't be written. Put a trial's own games into ROMS/NDS or ROMS/PSP after "on":
# then they never reach the card. If a person played meanwhile, "off" lists their game: put it on the card before "drop".
# A restart takes the covers and the copies away, and with them what was played.
exec python3 -B - "$@" <<'END'
import ctypes, glob, hashlib, json, os, re, shutil, stat, subprocess as sp, sys, time
S, D, R = '/run/bird-shadow', '/storage/bird-data', '/storage/roms'
MB = 1 << 20; ALL = 1 << 60
# Folder, and up to which size a file in it is copied.
COVER = [(D+'/States', ALL), (D+'/Saves', ALL)] + [(f'{D}/Bird/{n}', 16*MB) for n in ('state', 'dev', 'log', 'library', 'sync')] + [
    # RetroArch creates a folder for each core here. The overlay was mounted
    # at startup, so covering /storage/database later cannot catch its writes.
    ('/tmp/database', 16*MB),
    (R+'/savestates', ALL), (R+'/bios', MB), (R+'/PSP', 16*MB), (R+'/NDS', 16*MB), (R+'/nds', 16*MB),
    ('/storage/openbor', 16*MB), ('/storage/playlists', 16*MB), ('/storage/.config', 16*MB), ('/storage/.cache', 16*MB)]
LIVE = {'/storage/.cache/iwd', '/storage/.cache/bluetooth', '/storage/.cache/rfkill'}    # radios write there at any time, and a trial doesn't
OURS = {'retroarch', 'ppsspp', 'drastic', 'dsperate', 'mesa_shader_cache', 'ParallelN64'}
SAVES = ('/States/', '/Saves/', '/savestates/', '/bios/', '/PSP/', '/NDS/', '/nds/', '/ports/', '/Ports/', '/openbor/')
SYSTEM = '/storage/.config/ppsspp/PSP/SYSTEM/'     # settings, not saves
libc = ctypes.CDLL(None, use_errno=True)
save = lambda p: p.startswith('/tmp/database/') or (any(k in p for k in SAVES) and not p.startswith(SYSTEM))
say = lambda *a: print(*a, flush=True)
def stop(why): say('STOP:', why); sys.exit(1)
def mounts():   # (device, folder of it, where it shows), in the order they were made
    plain = lambda s: re.sub(r'\\([0-7]{3})', lambda m: chr(int(m[1], 8)), s)
    return [(f[2], plain(f[3]), plain(f[4])) for f in (l.split(' ') for l in open('/proc/self/mountinfo', encoding='utf-8', errors='surrogateescape'))]
def mount(a, b, flags):
    if libc.mount(os.fsencode(a) if a else None, os.fsencode(b), None, flags, None): raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()), b)
BIND, REC, RO, AGAIN = 4096, 16384, 1, 32
def others():   # a process in every other mount namespace: services with mounts of their own don't see what is laid over here
    o = {}
    for n in os.listdir('/proc'):
        try: o.setdefault(os.readlink(f'/proc/{n}/ns/mnt'), n) if n.isdigit() else None
        except OSError: pass
    o.pop(os.readlink('/proc/self/ns/mnt'), None); return o.values()
def there(n, do):   # do(back, to) in the mount namespace of process n
    to = os.open(f'/proc/{n}/ns/mnt', os.O_RDONLY); back = os.open('/proc/self/ns/mnt', os.O_RDONLY); mine = os.stat(S).st_ino; pid = os.fork()
    def go(fd):
        if libc.setns(fd, 0x20000): raise OSError(ctypes.get_errno(), 'setns')
    if not pid:
        try:
            go(to)
            if os.path.isdir(S) and os.stat(S).st_ino == mine: do(lambda: go(back), lambda: go(to))   # else it has another /run, or none
            os._exit(0)
        except BaseException as e: say(f'in the mounts of process {n}: {e!r}'); os._exit(1)
    os.close(to); os.close(back); return os.waitpid(pid, 0)[1] == 0
def lay(of, back, to):   # every copy over its folder there. A mount made here gets there only as a detached copy
    todo = [(i, q) for i, p in of.items() if os.path.isdir(p) and os.stat(p).st_dev != os.stat(S).st_dev for q in paths(p)]
    back(); have = [(libc.syscall(428, -100, os.fsencode(f'{S}/{i}'), 0x88001), q) for i, q in todo]; to()   # open_tree: clone, recursive
    for fd, q in have:
        if fd < 0 or libc.syscall(429, fd, b'', -100, os.fsencode(q), 4): raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()), q)   # move_mount
def inside(p, top): return p == top or p.startswith(top.rstrip('/')+'/')
def paths(p):   # every way to this folder: the card's DATA shows in three places
    m = mounts(); dev, root, at = [x for x in m if inside(p, x[2])][-1]; own = (root.rstrip('/')+p[len(at.rstrip('/')):]) or '/'; found = []
    for d, r, w in m:
        if d == dev and inside(own, r):
            q = w.rstrip('/')+own[len(r.rstrip('/')):]
            if q not in found and os.path.isdir(q) and os.path.samefile(q, p): found.append(q)
    return found
def size(p):
    return sum(os.lstat(os.path.join(d, f)).st_size for d, _, fs in os.walk(p) for f in fs)
def same(a, b): st = os.lstat(a); os.lchown(b, st.st_uid, st.st_gid); shutil.copystat(a, b, follow_symlinks=False)
def copy(a, b, limit, points, through):   # folder a into the new folder b
    os.mkdir(b)
    for n in sorted(os.listdir(a)):
        x, y = a+'/'+n, b+'/'+n; st = os.lstat(x)
        if stat.S_ISDIR(st.st_mode):
            big = os.path.dirname(x) in ('/storage/.config', '/storage/.cache') and n not in OURS and size(x) > 48*MB
            if x in points or x in LIVE or big:
                os.mkdir(y); mount(x, y, BIND | REC); through.append(x)
            else: copy(x, y, limit, points, through)
        elif stat.S_ISLNK(st.st_mode): os.symlink(os.readlink(x), y); same(x, y)
        elif stat.S_ISREG(st.st_mode):
            if x in points or st.st_size > limit:
                open(y, 'x').close(); mount(x, y, BIND)
                if x not in points: mount(None, y, BIND | AGAIN | RO)
            else: shutil.copyfile(x, y); same(x, y)
    same(a, b)
def walk(root):
    # os.walk lists a link to a directory among the folders only while its target exists.
    # An optional pack can appear between "on" and "off". Compare the link itself both times.
    for d, ds, fs in os.walk(root):
        for x in list(ds):
            if os.path.islink(d+'/'+x):
                ds.remove(x)
                fs.append(x)
        yield d, ds, fs
def mark(p):
    st = os.lstat(p)
    return [st.st_size, st.st_mtime_ns] + ([os.readlink(p)] if stat.S_ISLNK(st.st_mode) else [])
# The library scanner may replace this derived index after the menu
# reopens. Check even a same-size, same-second replacement by content.
MARKS = D+'/Bird/library/address-marks.json'
def sheet():   # every file of the card, small ones with their sum
    o = {}; m = {w for _, _, w in mounts()}
    for top in (D, '/storage'):
        for d, ds, fs in walk(top):
            if d != top: ds[:] = [x for x in ds if d+'/'+x not in m]
            elif top == '/storage': ds[:] = [x for x in ds if '/storage/'+x not in m]
            for x in ds: o[d+'/'+x+'/'] = 0
            for f in fs:
                p = d+'/'+f; st = os.lstat(p); s = ['link', os.readlink(p)] if stat.S_ISLNK(st.st_mode) else None
                if p == MARKS and stat.S_ISREG(st.st_mode) and st.st_size <= 16*MB:
                    with open(p, 'rb') as h:
                        digest = hashlib.sha256()
                        while b := h.read(MB): digest.update(b)
                        s = digest.hexdigest()
                elif stat.S_ISREG(st.st_mode) and st.st_size <= 16*MB and (save(p) or '/state/' in p):
                    h = os.open(p, os.O_RDONLY); s = hashlib.sha256()
                    while b := os.read(h, MB): s.update(b)
                    os.posix_fadvise(h, 0, 0, os.POSIX_FADV_DONTNEED); os.close(h); s = s.hexdigest()[:16]
                o[p] = [st.st_size, int(st.st_mtime), s]
    return o
def quiet():
    if sp.run(['pidof', 'retroarch', 'bird-play', 'ppsspp', 'PPSSPPSDL', 'drastic', 'dsperate', 'bird-players'], capture_output=True).stdout.strip(): stop('a game is open')
    if glob.glob('/run/bird/unsaved-*')+glob.glob('/run/bird/saving-*')+glob.glob('/run/bird/content-runner-*.state'): stop('a save is on its way')
def menu():   # it holds files open, so it has to open them anew
    if shutil.which('systemctl'): sp.run(['systemctl', 'restart', 'essway'], timeout=30)
def away():
    for n in others(): there(n, lambda *_: off_here()) or stop('something is still covered for process '+n)
    off_here()
    for w in [w for _, _, w in mounts() if inside(w, S+'/') and w != S][::-1]: sp.run(['umount', '-l', w], capture_output=True)
def off_here():
    left = 0
    while True:
        m = [w for _, r, w in mounts() if '/bird-shadow/' in r+'/' and not inside(w, S)]
        if not m: break
        left += sp.run(['umount', '-R', m[-1]], capture_output=True).returncode and sp.run(['umount', '-R', '-l', m[-1]], capture_output=True).returncode
        if left > 50: raise OSError('busy: '+m[-1])
def changed():   # what a trial, or a person, changed in the copies
    was = json.load(open(S+'/copies')); o = []
    for i, p in was['of'].items():
        now = {}; held = {w for _, _, w in mounts() if inside(w, f'{S}/{i}/')}
        for d, ds, fs in walk(f'{S}/{i}'):
            ds[:] = [x for x in ds if d+'/'+x not in held]   # the card's own, compared as such
            for f in fs:
                q = d+'/'+f; now[q[len(f'{S}/{i}'):]] = mark(q)
        for f in sorted(set(now) | set(was['files'][i])):
            a, b = was['files'][i].get(f), now.get(f)
            if a != b: o.append(('new' if not a else 'gone' if not b else 'changed', p+f))
    return o
def on(more):
    if os.path.exists(S): stop(f'{S} is there: on already, or left from a run whose "off" listed something. Look, then "drop"')
    quiet()
    if os.path.exists(D+'/Bird/players') or os.path.exists('/storage/.config/bird-players') or os.path.exists('/run/bird/player'): stop('this card has players of its own: leave them alone')
    for f in more:
        if not os.path.isdir(R+'/'+f): stop(f'no folder {R}/{f}')
    do = [(p, n) for p, n in COVER+[(R+'/'+f, 4*MB) for f in more] if os.path.isdir(p)]
    room = min(shutil.disk_usage('/run').free, int(re.search(r'MemAvailable:\s+(\d+)', open('/proc/meminfo').read())[1])*1024)-200*MB
    if sum(size(p) for p, n in do if n == ALL) > room*2//3: do = [(p, 4*MB if n == ALL else n) for p, n in do]; say('little memory: saves and states above 4 MB show through and can\'t be written')
    os.mkdir(S); os.chmod(S, 0o700); before = sheet(); json.dump(before, open(S+'/before', 'w'))
    copied = 0; was = dict(of={}, files={}); points = {w for _, _, w in mounts()}; i = 0
    try:
        for p, limit in do:
            if os.stat(p).st_dev == os.stat(S).st_dev: continue   # exFAT: NDS and nds are one folder
            i += 1; c = f'{S}/{i}'; through = []; copy(p, c, limit, points, through)
            if shutil.disk_usage('/run').free < 100*MB: raise OSError('no memory left')
            was['of'][i] = p; f = was['files'][i] = {}
            held = {w for _, _, w in mounts() if inside(w, c)}
            for d, ds, fs in walk(c):
                for x in list(ds):
                    if d+'/'+x in held: ds.remove(x)
                for x in fs:
                    q = d+'/'+x; f[q[len(c):]] = m = mark(q)
                    if q not in held: copied += m[0]
            for q in paths(p): mount(c, q, BIND | REC)
            if through: say('shows through and can be written:', *through)
        json.dump(was, open(S+'/copies', 'w'))
        for n in others():
            if not there(n, lambda *ways: lay(was['of'], *ways)): raise OSError('not covered for process '+n)
    except BaseException as e: away(); shutil.rmtree(S, ignore_errors=True); stop(f'nothing is covered: {e!r}')
    for q in (R+'/PSP/PSP', R+'/bios/dc', '/storage/.config/retroarch', '/storage/.config/ppsspp', '/storage/.config/drastic'):
        if os.path.isdir(q): mount(q, q, BIND)   # a mount of their own too: older trials look for one before they start
    for p, _ in do:   # by every path, and nothing of it reaches the card
        for q in paths(p):
            if os.stat(q).st_dev != os.stat(S).st_dev: away(); stop('not covered: '+q)
    menu(); say(f'covered: {len(was["of"])} folders, {copied/MB:.1f} MB of copies')
def off():
    if not os.path.exists(S+'/copies'): stop('not on')
    quiet(); c = changed(); away()
    if any('/bird-shadow/' in r+'/' and not inside(w, S) for _, r, w in mounts()): stop('something is still covered')
    menu()
    for how, p in c: say(f'in memory only, {how}: {p}')
    a, b = json.load(open(S+'/before')), sheet(); d = [p for p in sorted(set(a) | set(b)) if a.get(p) != b.get(p)]
    if (MARKS in d and MARKS in a and MARKS in b and a[MARKS][0] == b[MARKS][0] and
            isinstance(a[MARKS][2], str) and a[MARKS][2] == b[MARKS][2]):
        say('library index timestamp changed, content identical')
        d.remove(MARKS)
    own = lambda p: 'radios' if any(inside(p, x) for x in LIVE) else 'logs' if inside(p, D+'/Bird/log') else 'image of /storage' if p == D+'/Bird/runtime/storage.ext4' else None
    for w in ('radios', 'logs'):   # written by programs that ran before the trial. No names: they hold addresses
        n = sum(own(p) == w for p in d)
        if n: say(f'on the card, as always: {n} files of the {w}')
    d = [p for p in d if not own(p)]
    for p in d: say('ON THE CARD,', 'new:' if p not in a else 'gone:' if p not in b else 'changed:', p)
    json.dump([p for _, p in c if save(p)], open(S+'/kept', 'w'))
    say(f'the card is as before: {len(b)} files and folders' if not d else f'THE CARD CHANGED in {len(d)} places in spite of the covers', f'. The copies stay in {S} until "drop"')
    sys.exit(3 if d else 0)
def drop(words):
    if any(inside(w, S) or '/bird-shadow/' in r+'/' for _, r, w in mounts()): stop('"off" first')
    if not os.path.isdir(S): stop('nothing is there')
    odd = [p for p in json.load(open(S+'/kept')) if not any(w and w in p for w in words)] if os.path.exists(S+'/kept') else ['(no list: "off" did not end)']
    if odd: say('\n'.join('not yours? '+p for p in odd)); stop('somebody may have played these. Put them on the card, or name them')
    shutil.rmtree(S); say('dropped')
what, more = (sys.argv[1:2] or [''])[0], sys.argv[2:]
{'on': lambda: on(more), 'off': off, 'drop': lambda: drop(more)}.get(what, lambda: stop('on | off | drop'))()
END
