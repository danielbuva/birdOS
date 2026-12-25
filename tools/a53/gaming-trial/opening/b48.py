# b48.py OUT.jsonl N GAME GAME...   (GAME below /storage/roms). On the unit, shadow.sh on, under quiet.sh, the menu on a list of games,
# away from its first row. Made from tools/a53/gaming-trial/ahead.py: what reading the game under the cursor (B48) and its emulator (B44)
# gains and costs. The menu's side is played here, so the build on the unit (20 or 21) needs no part of it; bird-ready is our own, static.
#   none / rest              the game out of memory, the rest in (everyday, a minute after the start); "rest": a one-second rest first
#   usual / usual-rest       the game and its emulator's own files out, as when its console was not used yet
# A start's line is starts.py's ("picture" is the number). Then "browse": 5 minutes down a list, a press each second, without and with the
# reader on every rest: ms until the menu's picture changes (median, worst, presses without a change), MB read from the card and the battery's
# current. On a charger the current says nothing about drain ("status" tells).
import sys
A = sys.argv; sys.argv = [A[0], A[1], '0']
exec(open('/run/bird-lab/starts.py').read().split('KINDS =')[0])
import mmap, random, zlib
N = int(A[2]); GAMES = [x.partition('=')[::2] for x in A[3:]]; LIST = '/usr/lib/bird/first-game'; WISH = P+'ahead'; FB = '/sys/class/graphics/fb0/'
folder = lambda game: game.split('/')[0]
LINES = [l.split()[:2] if l[0] != '/' else ['', l.split()[0]] for l in open(L+'first-game') if l.strip() and l[0] != '#']
named = lambda *names: [f for n, f in LINES if n in names and os.path.exists(f)]
OWN = {folder(g): named(folder(g)) for g, _ in GAMES}
for f, names in OWN.items(): assert names, ('nothing in the list for', f)
FILES = {f: names+named('', *([] if '/libretro/' in names[0] else ['kiosk'])) for f, names in OWN.items()}
free = lambda: int(re.search(r'MemFree: *(\d+)', r('/proc/meminfo'))[1])//1024
card = lambda: int(r('/sys/block/mmcblk0/stat').split()[2])/2048
def note(**o): print(json.dumps(o), file=open(out, 'a'))
def forget(f): [cache(x, False) for x in FILES[f]+['/flash/SYSTEM']]
def last(): os.setpriority(os.PRIO_PROCESS, 0, 19); assert not libc.syscall(30, 1, 0, 3 << 13)
class Reader:
    def __init__(s, game): open(WISH, 'w').write('/storage/roms/'+game); s.t = now(); s.p = sp.Popen([L+'bird-ready', 'ahead', folder(game), '-', '/storage/roms/'+game], preexec_fn=last)
    def end(s, chosen=False):   # chosen: the menu takes the wish away, and the reader stops at its next block
        ended = s.p.poll() is not None; chosen and os.unlink(WISH); assert s.p.wait(30) == 0, 'reader'; s.took = [round((now()-s.t)*1000, 1), ended]; chosen or os.unlink(WISH); return s.took
class Ahead(Panel):   # starts.py starts this one 0.3 s before it presses
    way, game, disc, start_of = 'none', None, None, Panel.start
    def start(s):
        if s.way.startswith('usual'):    # a part's packed pages too, where this build mounts emulators as parts
            for b in glob.glob('/sys/block/loop*/loop/backing_file'):
                f = r(b).strip(); 'birdpack' in f and os.path.exists(f) and cache(f, False)
        s.reader = None; s.card = card()
        if s.way.endswith('rest'):
            reader = Reader(s.game); time.sleep(.5); s.reader = reader.end(True)
        s.start_of()
    def join(s, *a): Ahead.said = dict(reader=s.reader, card=round(card()-s.card, 2)); super().join(*a)
Panel = Ahead
def felt():
    f = os.open(big, os.O_RDONLY); n = os.path.getsize(big); reads, sleeps = [], []
    for _ in range(60):
        at = random.randrange(n >> 15) << 15; os.posix_fadvise(f, at, 1 << 15, os.POSIX_FADV_DONTNEED); t = now(); os.pread(f, 1 << 15, at); reads.append(now()-t); t = now(); time.sleep(.005); sleeps.append(now()-t-.005)
    os.close(f); return [round(sorted(x)[i]*1000, 2) for x in (reads, sleeps) for i in (30, 57)]
def pictures():
    width, height = map(int, r(FB+'virtual_size').split(',')); stride = int(r(FB+'stride')); f = os.open('/dev/fb0', os.O_RDONLY); m = mmap.mmap(f, stride*height, mmap.MAP_SHARED, mmap.PROT_READ); os.close(f)
    return lambda: zlib.crc32(b''.join(m[y*stride:y*stride+stride] for y in range(4, height, 16)))
def power():
    for d in glob.glob('/sys/class/power_supply/*battery*')+glob.glob('/sys/class/power_supply/*BAT*'):
        return r(d+'/status').strip(), int(r(d+'/current_now', '0').strip() or 0), r(d+'/capacity').strip()
    return None, 0, None
def browse(game, reading, seconds=300):
    see = pictures(); here = '/storage/roms/'+folder(game); names = sorted(x for x in os.listdir(here) if os.path.isfile(here+'/'+x))
    took, missed, amps, reader, i, c, start = [], 0, [], None, 0, card(), now()
    while now()-start < seconds:
        i += 1; was = see(); t = now(); key(545, 1); at = None
        while now()-t < .3 and at is None: at = now() if see() != was else None
        key(545, 0); took += [(at-t)*1000] if at else []; missed += not at
        if reader: reader.end(True); reader = None
        one = folder(game)+'/'+names[i % len(names)]; cache('/storage/roms/'+one, False)     # as on a list not browsed yet
        time.sleep(.2); reading and (reader := Reader(one)); time.sleep(.8); amps.append(power()[1])
    if reader: reader.end(True)
    took.sort(); note(kind='browse', reading=reading, game=folder(game), presses=i, missed=missed, ms=[round(took[len(took)//2], 2), round(took[len(took)*95//100], 2), round(took[-1], 2)] if took else None,
                      card_mb=round(card()-c, 1), current_ua=round(sum(amps)/max(1, len(amps))), status=power()[0], percent=power()[2])
sp.run(['mount', '--bind', L+'first-game', LIST], check=True)
try:
    for g, _ in GAMES:
        gate(); cache('/storage/roms/'+g, False); c = card(); reader = Reader(g); t = reader.end(); note(kind='read', game=g, ms=t[0], card=round(card()-c, 2), free=free())
    for i in range(N):
        for g, more in GAMES:
            ways = ['none', 'rest', 'usual', 'usual-rest']; ways = ways[i % 4:]+ways[:i % 4]
            for way in ways:
                Ahead.way, Ahead.game, Ahead.said, Ahead.disc = way, g, {}, '/storage/roms/'+g
                good = once(way, g, ','.join(OWN[folder(g)]) if way.startswith('usual') else '', 'system'); note(kind='with the start above', way=way, game=g, **Ahead.said)
                assert good, 'a start failed'
    if not os.environ.get('NOBROWSE'):
        for reading in (False, True): gate(); browse(GAMES[0][0], reading)
finally:
    sp.run(['umount', LIST]); os.path.exists(WISH) and os.unlink(WISH)
