# On the unit, shadow.sh on, at the menu, under quiet.sh.   python3 -B /run/bird-lab/ahead.py OUT.jsonl N GAME[=PROGRAM,...]...   (GAME below /storage/roms, the first a big emulator's, the last a light one's)
# What reading an emulator ahead gains and costs (docs/APPS_READY_PATH.md, "An emulator before its game is chosen"), with the real reader and nothing installed.
# The menu's and PID 1's side are played here: the wish in /run/bird/ahead, the reader at the service's priority, and the wish gone when a game is chosen.
# Each GAME N times each way, by turns, with SYSTEM out of memory and every file in the list that such a start uses (starts.py):
#   none    as today
#   ahead   the reader has finished before the press
#   usual, usual-ahead   the same two with only the emulator's own files out of memory, as after an ordinary start, which has read what all games share
#   early   the reader has run for 150 ms at the press
#   other   the last GAME, while the emulator of the first is being read for 150 ms: compare with its own "none"
# A start's line is that of starts.py ("picture" is the number), with reader = ms it ran and whether it had ended by itself, and card = MB the card gave until 3 s after the picture.
# Before the starts, lines without a game, N each: "read" the reader alone from nothing, "again" the same with all of it in memory (card must be 0), and "beside", what the
# menu would feel: how long 60 random reads of 32 KB take and how late 60 sleeps of 5 ms end, middle and 95th of 100, without and with the reader.
# "scroll" presses down and up in the menu itself, where it stands, 24 times: ms until the menu's picture changes, middle, longest and presses without a change, without and
# with the reader. Leave the menu on a list of games with pictures beside it, away from its first and last row, before starting.
# The game itself is in memory every time, below 300 MB, so "card" shows what a start still reads of the system.
# PROGRAM adds files to those that leave memory first, which are the ones in the list. Beside it in /run/bird-lab: starts.py with grab.py
# (branch claude/project-thread-w1xkyd until it is on main), bird-ready and first-game:
#   aarch64-linux-gnu-gcc -mcpu=cortex-a53 -Os -static -s -o bird-ready tools/system/bird-ready.c
#   first-game: tools/system/first-game.txt and a line "GB /usr/lib/libretro/gambatte_libretro.so" for each core, as console.sh writes it
# "free" is the memory left in MB: under 64 the reader stops, so a full memory shows as little "card".
# It lays first-game over /usr/lib/bird/first-game and takes it off again. It stops above 70 degrees and outside 20 to 70 % battery.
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
    def __init__(s, game): open(WISH, 'w').write('/storage/roms/'+game); s.t = now(); s.p = sp.Popen([L+'bird-ready', 'ahead', folder(game)], preexec_fn=last)
    def end(s, chosen=False):   # chosen: the menu takes the wish away, and the reader stops at its next block
        ended = s.p.poll() is not None; chosen and os.unlink(WISH); assert s.p.wait(30) == 0, 'reader'; s.took = [round((now()-s.t)*1000, 1), ended]; chosen or os.unlink(WISH); return s.took
class Ahead(Panel):   # starts.py starts this one 0.3 s before it presses
    way, game, disc, start_of = 'none', None, None, Panel.start
    def start(s):
        os.path.getsize(s.disc) < 3e8 and cache(s.disc, True); s.reader = None; s.card = card()
        if s.way.endswith('ahead'): Reader(s.game).end()
        if s.way in ('early', 'other'): threading.Thread(target=s.beside, daemon=True).start()
        s.start_of()
    def beside(s):
        time.sleep(.15); reader = Reader(s.game)
        while not os.path.exists(P+'bird-launch-action') and not os.path.exists(REC): time.sleep(.0005)
        s.reader = reader.end(True)
    def join(s, *a): Ahead.said = dict(reader=s.reader, card=round(card()-s.card, 2)); super().join(*a)
Panel = Ahead
def felt():
    f = os.open(big, os.O_RDONLY); n = os.path.getsize(big); reads, sleeps = [], []
    for _ in range(60):
        at = random.randrange(n >> 15) << 15; os.posix_fadvise(f, at, 1 << 15, os.POSIX_FADV_DONTNEED); t = now(); os.pread(f, 1 << 15, at); reads.append(now()-t); t = now(); time.sleep(.005); sleeps.append(now()-t-.005)
    os.close(f); return [round(sorted(x)[i]*1000, 2) for x in (reads, sleeps) for i in (30, 57)]
def scroll():   # down and up by turns: ms from the press until the menu's own framebuffer changes. A press without a change in 0.3 s is a miss
    width, height = map(int, r(FB+'virtual_size').split(',')); stride = int(r(FB+'stride')); f = os.open('/dev/fb0', os.O_RDONLY); m = mmap.mmap(f, stride*height, mmap.MAP_SHARED, mmap.PROT_READ); os.close(f)
    see = lambda: zlib.crc32(b''.join(m[y*stride:y*stride+stride] for y in range(4, height, 16))); took, missed = [], 0
    for i in range(24):
        was = see(); t = now(); key(545-i % 2, 1); at = None
        while now()-t < .3 and at is None: at = now() if see() != was else None
        key(545-i % 2, 0); time.sleep(.025); took += [round((at-t)*1000, 2)] if at else []; missed += not at
    m.close(); return sorted(took)[len(took)//2::max(1, len(took)-1-len(took)//2)][:2]+[missed]
sp.run(['mount', '--bind', L+'first-game', LIST], check=True)
try:
    big = max((os.path.join(d, x) for d, _, n in os.walk('/storage/roms') for x in n), key=os.path.getsize)
    for i in range(N):
        for g, _ in GAMES:
            gate(); forget(folder(g)); time.sleep(.5); c = card(); t = Reader(g).end(); note(kind='read', game=g, ms=t[0], card=round(card()-c, 2), free=free()); c = card(); t = Reader(g).end(); note(kind='again', game=g, ms=t[0], card=round(card()-c, 2))
        alone = felt(); forget(folder(GAMES[0][0])); time.sleep(.5); reader = Reader(GAMES[0][0]); beside = felt(); note(kind='beside', alone=alone, beside=beside, reader=reader.end())
        alone = scroll(); forget(folder(GAMES[0][0])); time.sleep(.5); reader = Reader(GAMES[0][0]); beside = scroll(); note(kind='scroll', alone=alone, beside=beside, reader=reader.end())
    for i in range(N):
        for g, more in GAMES:
            ways = ['none', 'ahead', 'early', 'usual', 'usual-ahead']+(['other'] if g == GAMES[-1][0] != GAMES[0][0] else []); ways = ways[i % len(ways):]+ways[:i % len(ways)]
            for way in ways:
                Ahead.way, Ahead.game, Ahead.said, Ahead.disc = way, GAMES[0][0] if way == 'other' else g, {}, '/storage/roms/'+g
                if way == 'other': forget(folder(Ahead.game))
                good = once(way, g, ','.join((OWN if way.startswith('usual') else FILES)[folder(g)]+[x for x in more.split(',') if x]), 'system'); note(kind='with the start above', way=way, game=g, **Ahead.said)
                assert good, 'a start failed'
finally:
    sp.run(['umount', LIST]); os.path.exists(WISH) and os.unlink(WISH)
