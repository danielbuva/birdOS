# On the unit, no game open. argv: ROUNDS FILE BIRD_READY LIST   Does the card stay quick for others while bird-ready unpacks the first game's files? 4 KiB reads at random places of FILE (large, on the data partition), past the page cache, one after the other.
# By turns: alone, with `unpack` as bird-init starts it (nice 19, the card's idle class), and, as a check of the method, with `unpack` at normal priority. Before each the files of LIST and the packed SYSTEM leave the memory. Prints one JSON line a round: n, median, p95 and worst in ms, and how long unpack took.
import ctypes, json, mmap, os, random, subprocess as sp, sys, time
rounds, name, ready, lst = int(sys.argv[1]), *sys.argv[2:5]; libc = ctypes.CDLL(None); size = os.path.getsize(name); buf = mmap.mmap(-1, 4096); fd = os.open(name, os.O_RDONLY | os.O_DIRECT); now = time.monotonic
files = sorted({os.path.realpath(l.split()[0]) for l in open(lst) if l[:1] == '/'})+['/flash/SYSTEM']; spent = 1.5
def drop(f):
    if os.path.isfile(f): h = os.open(f, os.O_RDONLY); os.posix_fadvise(h, 0, 0, os.POSIX_FADV_DONTNEED); os.close(h)
def one(way):
    global spent
    for f in files: drop(f)
    time.sleep(1); pre = (lambda: (os.nice(19), libc.syscall(30, 1, 0, 3 << 13))) if way == 'idle' else None; p = None if way == 'alone' else sp.Popen([ready, 'unpack'], preexec_fn=pre); t0 = now(); v = []
    while (p.poll() is None) if p else now()-t0 < spent:
        at = random.randrange(size//4096)*4096; t = now(); os.preadv(fd, [buf], at); v.append((now()-t)*1000)
        if now()-t0 > 30: p and p.kill(); break
    if p: spent = min(5, now()-t0)
    v.sort(); print(json.dumps(dict(way=way, n=len(v), median=round(v[len(v)//2], 2), p95=round(v[len(v)*95//100], 2), p99=round(v[len(v)*99//100], 2), worst=round(v[-1], 2), over5=sum(x > 5 for x in v), ms=round((now()-t0)*1000), code=p.returncode if p else None)), flush=True)
for i in range(rounds):
    for w in ('idle', 'alone', 'normal') if i % 2 == 0 else ('normal', 'alone', 'idle'): one(w)
