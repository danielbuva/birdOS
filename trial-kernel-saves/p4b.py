"""P4b on the unit: what a save costs. python3 p4b.py [long]  -> one line of JSON; long adds the rows that wait, 4 minutes. Makes and removes only its own folder."""
import json, os, statistics, sys, threading, time
FOLDER, SETTING = '/run/bird-data/Bird/p4b-trial', '/storage/.p4b-trial'
os.mkdir(FOLDER)
def flush_folder(path):
    fd = os.open(os.path.dirname(path), os.O_RDONLY)
    try: os.fsync(fd)
    finally: os.close(fd)
def save(path, size, fill):
    """As a save is written: a new file, synced, renamed over the old one, the folder synced. ms."""
    data = bytes([fill & 255]) * size
    since = time.monotonic()
    with open(path + '.new', 'wb') as f:
        f.write(data); f.flush(); os.fsync(f.fileno())
    os.rename(path + '.new', path); flush_folder(path)
    return (time.monotonic() - since) * 1000
def make(count):
    for i in range(count):
        with open(f'{FOLDER}/gone-{i:04}', 'wb') as f: f.write(b'x' * 4096)
    os.sync()
def written():
    """Writes and 512-byte sectors the card has taken since the start."""
    v = open('/sys/block/mmcblk0/stat').read().split(); return int(v[4]), int(v[6])
def told(v): return dict(n=len(v), median=round(statistics.median(v), 2), least=round(min(v), 2), most=round(max(v), 2))
out = {}
try:
    save(FOLDER + '/warm', 32 << 10, 0)
    for name, size in (('save_32k', 32 << 10), ('state_2m', 2 << 20)):
        out[name + '_new'] = told([save(f'{FOLDER}/{name}-{i}', size, i) for i in range(20)])
        out[name + '_again'] = told([save(f'{FOLDER}/{name}-0', size, i) for i in range(20)])
    out['setting'] = told([save(SETTING, 512, i) for i in range(20)])
    big = FOLDER + '/big'
    with open(big, 'wb') as f:
        for i in range(48): f.write(os.urandom(1 << 20))
        f.flush(); os.fsync(f.fileno())
    def load(saving):
        """A game that loads: 48 MB in pieces of 128 KB, another file opened every 16th. Whole time and longest piece, ms."""
        fd = os.open(big, os.O_RDONLY); os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        open('/proc/sys/vm/drop_caches', 'w').write('3')
        stop, count, pieces = threading.Event(), [0], []
        def saver():
            while not stop.is_set():
                save(FOLDER + '/state_2m-0', 2 << 20, count[0]); count[0] += 1; time.sleep(.1)
        t = threading.Thread(target=saver)
        if saving: t.start()
        begin = time.monotonic()
        for i in range(48 * 8):
            since = time.monotonic(); os.read(fd, 128 << 10)
            if i % 16 == 0: os.close(os.open(f'{FOLDER}/save_32k-{i // 16 % 20}', os.O_RDONLY))
            pieces.append((time.monotonic() - since) * 1000)
        whole = (time.monotonic() - begin) * 1000
        stop.set()
        if saving: t.join()
        os.close(fd)
        return whole, max(pieces), count[0]
    for name, saving in (('load_alone', 0), ('load_while_saving', 1)):
        runs = [load(saving) for _ in range(5)]
        out[name] = dict(whole=told([r[0] for r in runs]), longest_piece=told([r[1] for r in runs]), saves=sum(r[2] for r in runs))
    def deletes(count):
        """Many small files go, then one save in the same folder. ms: all deletes, the longest, that save."""
        make(count); each = []
        for i in range(count):
            since = time.monotonic(); os.unlink(f'{FOLDER}/gone-{i:04}'); each.append((time.monotonic() - since) * 1000)
        return sum(each), max(each), save(FOLDER + '/save_32k-0', 32 << 10, count)
    for count in (100, 400):
        runs = [deletes(count) for _ in range(5)]
        out[f'delete_{count}'] = dict(whole=told([r[0] for r in runs]), longest=told([r[1] for r in runs]), save_after=told([r[2] for r in runs]))
    syncs = []
    for _ in range(5):
        make(100)
        for i in range(100): os.unlink(f'{FOLDER}/gone-{i:04}')
        since = time.monotonic(); os.sync(); syncs.append((time.monotonic() - since) * 1000)
    out['sync_after_100_deletes'] = told(syncs)
    if sys.argv[1:] == ['long']:
        def quiet(job):
            os.sync(); time.sleep(5); a = written(); job(); time.sleep(60); b = written()
            return [b[0] - a[0], b[1] - a[1]]
        out['card_writes_idle'] = quiet(lambda: None)
        out['card_writes_one_save'] = quiet(lambda: save(FOLDER + '/save_32k-0', 32 << 10, 7))
        def play(count):
            """60 s of reading 128 KB ten times a second, after deletes that nobody synced. ms of each read."""
            make(count or 1)
            for i in range(count): os.unlink(f'{FOLDER}/gone-{i:04}')
            fd = os.open(big, os.O_RDONLY); took = []; begin = time.monotonic()
            for i in range(600):
                if i % 384 == 0: os.lseek(fd, 0, 0); os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
                since = time.monotonic(); os.read(fd, 128 << 10); took.append((time.monotonic() - since) * 1000)
                time.sleep(max(0, begin + (i + 1) / 10 - time.monotonic()))
            os.close(fd); late = sorted(range(600), key=took.__getitem__)[-3:]
            return dict(told(took), slowest_at_s={round(i / 10, 1): round(took[i], 1) for i in late})
        out['reads_without_deletes'] = play(0)
        out['reads_after_400_deletes'] = play(400)
finally:
    for name in os.listdir(FOLDER): os.unlink(f'{FOLDER}/{name}')
    os.sync(); os.rmdir(FOLDER)
    for path in (SETTING, SETTING + '.new'):
        if os.path.exists(path): os.unlink(path)
    os.sync()
print(json.dumps(out))
