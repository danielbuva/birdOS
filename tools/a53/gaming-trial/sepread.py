# On the unit, at the menu.   python3 -B /run/bird-lab/sep/sepread.py OUT.jsonl N
# Measures whether the place on the card makes a difference: the same 12 MB from an image on the exFAT partition and from the place in SYSTEM on the FAT partition where
# the same blocks lie (looked for by content), N times by turns: 128 KB at a time, in one read, and 128 KB at a time through each file's loop device with read_ahead_kb 0.
# Before each try posix_fadvise drops both files and that part of the loop device. First lines: where the blocks were found, the loop devices' settings,
# cluster sizes and in how many pieces the 12 MB lie on the card (FIBMAP). Nothing is written but OUT. Beside it: /storage/roms/bird-sep/fbneo.sq, see sepload.py.
import ctypes, fcntl, glob, json, mmap, os, struct, sys, time
I = '/storage/roms/bird-sep/fbneo.sq'; Y = '/flash/SYSTEM'; M = 12 << 20; out, N = sys.argv[1], int(sys.argv[2]); buf = bytearray(M); view = memoryview(buf); r = lambda p: open(p).read().strip()
def drop(p, at=0, n=0): h = os.open(p, os.O_RDONLY); os.posix_fadvise(h, at, n, os.POSIX_FADV_DONTNEED); os.close(h)
card = lambda: int(r('/sys/block/mmcblk0/stat').split()[2])/2048
say = lambda **o: print(json.dumps(o), file=open(out, 'a'))
# where FBNeo lies in SYSTEM: its blocks are packed the same way, so a piece of the image is found there again
m = mmap.mmap((h := os.open(Y, os.O_RDONLY)), 0, prot=mmap.PROT_READ); hits = {}
for at in range(1 << 20, 11 << 20, 1 << 20):
    with open(I, 'rb') as f: f.seek(at); p = f.read(64)
    x = m.find(p); hits[at] = x-at if x >= 0 else None
m.close(); os.close(h); good = [v for v in hits.values() if v is not None]; base = (max(0, good[0]) if good else (os.path.getsize(Y)-M)//2) & ~4095; base = min(base, (os.path.getsize(Y)-M) & ~4095); say(hits=hits, base=base)
c = os.open('/dev/loop-control', os.O_RDWR); n = fcntl.ioctl(c, 0x4C82); os.close(c); loop, data = os.open(f'/dev/loop{n}', os.O_RDONLY), os.open(I, os.O_RDONLY)
fcntl.ioctl(loop, 0x4C0A, struct.pack('II', data, 0)+struct.pack('QQQQQIIII64s64s32sQQ', 0, 0, 0, 0, 0, n, 0, 0, 5, b'', b'', b'', 0, 0)+bytes(64)); os.close(data); open(f'/sys/block/loop{n}/queue/read_ahead_kb', 'w').write('0')
sysloop = next(p.split('/')[3] for p in glob.glob('/sys/block/loop*/loop/backing_file') if r(p) == Y)
for k in (f'loop{n}', sysloop): say(loop=k, file=r(f'/sys/block/{k}/loop/backing_file'), dio=r(f'/sys/block/{k}/loop/dio'), ahead=r(f'/sys/block/{k}/queue/read_ahead_kb'), sector=r(f'/sys/block/{k}/queue/logical_block_size'), most=r(f'/sys/block/{k}/queue/max_sectors_kb'), scheduler=r(f'/sys/block/{k}/queue/scheduler'))
say(card_ahead=r('/sys/block/mmcblk0/queue/read_ahead_kb'), most=r('/sys/block/mmcblk0/queue/max_sectors_kb'))
for f, a in ((I, 0), (Y, base)):
    st = os.statvfs(f); o = dict(file=f, bsize=st.f_bsize, frsize=st.f_frsize, where=[l.split()[:4] for l in open('/proc/mounts') if f.startswith(l.split()[1]+'/')][-1]); h = os.open(f, os.O_RDONLY)
    try:
        b = bytearray(struct.pack('QQIIII', a, M, 1, 0, 500, 0)+bytes(56*500)); fcntl.ioctl(h, 0xC020660B, b); k = struct.unpack_from('I', b, 20)[0]; o['fiemap'] = [struct.unpack_from('QQQ', b, 32+56*i) for i in range(min(k, 30))]; o['pieces'] = k
    except OSError as x: o['fiemap'] = str(x)
    if 'pieces' not in o:
        try:
            v = []; bs = struct.unpack('i', fcntl.ioctl(h, 2, bytes(4)))[0]
            for i in range(a//bs, (a+M)//bs): v.append(struct.unpack('i', fcntl.ioctl(h, 1, struct.pack('i', i)))[0])
            o['fibmap block'] = bs; o['pieces'] = 1+sum(q != p+1 for p, q in zip(v, v[1:])); o['first block'] = v[0]
        except OSError as x: o['fibmap'] = str(x)
    os.close(h); say(**o)
ways = [('exfat', '128K', I, 0), ('fat', '128K', Y, base), ('exfat', 'one', I, 0), ('fat', 'one', Y, base), ('exfat', 'loop', f'/dev/loop{n}', 0), ('fat', 'loop', f'/dev/{sysloop}', base)]
for i in range(N):
    for where, how, p, at in ways[i % 6:]+ways[:i % 6]:
        drop(I); drop(Y); drop(p, at, M); time.sleep(.2); h = os.open(p, os.O_RDONLY); step = M if how == 'one' else 1 << 17; a = card(); t = time.perf_counter(); x = 0
        while x < M: k = os.preadv(h, [view[x:x+step]], at+x); assert k > 0, (p, x); x += k
        t = time.perf_counter()-t; say(where=where, how=how, ms=round(t*1000, 1), card=round(card()-a, 2)); os.close(h)
os.close(loop)
