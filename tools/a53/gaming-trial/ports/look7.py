# With a port open: who holds the display and who is its master; then, with "give", the compositor's master is taken away for GIVE seconds while the port runs on, the text console's buffer (the menu's) is asked for, and all is put back.
# argv: OUT REL [give]     Under quiet.sh and shadow.sh like drive.py. Nothing is written outside memory.
import sys; B = sys.argv; sys.argv = [B[0], 'none']; exec(open('/run/bird-lab/drive.py').read().split("if A[1] == 'recent'")[0])
import ctypes, errno; libc = ctypes.CDLL(None, use_errno=True); O = {'rel': B[2]}
def theirs(pid, fd):   # a copy of another process's descriptor
    p = os.pidfd_open(pid); n = libc.syscall(438, p, fd, 0); os.close(p); assert n >= 0, os.strerror(ctypes.get_errno()); return n
def master(fd):   # AUTH_MAGIC 0 changes nothing: refused with EACCES to all but the master, EINVAL for the master
    try: fcntl.ioctl(fd, 0x40046411, struct.pack('I', 0)); return 'yes'
    except OSError as e: return {errno.EACCES: 'no', errno.EINVAL: 'yes'}.get(e.errno, e.strerror)
def holders():
    out = []
    for d in glob.glob('/proc/[0-9]*/fd/*'):
        try: t = os.readlink(d)
        except OSError: continue
        if not t.startswith(('/dev/dri', '/dev/fb')): continue
        _, _, pid, _, fd = d.split('/'); m = None
        if int(pid) == os.getpid(): continue
        if 'card' in t:
            n = theirs(int(pid), int(fd)); m = master(n); os.close(n)
        info = dict(l.split(':', 1) for l in r(f'/proc/{pid}/fdinfo/{fd}').split('\n') if ':' in l)
        out.append((r(f'/proc/{pid}/comm').strip(), int(pid), int(fd), t, 'master '+m if m else '', (info.get('drm-driver') or '').strip(), 'client '+(info.get('drm-client-id') or '-').strip()))
    return sorted(out, key=lambda x: (x[3], x[1], x[2]))
def crtc(f):
    c = bytearray(104)
    import ctypes as C
    a = (C.c_uint32*8)(); b = bytearray(64); struct.pack_into('Q', b, 8, C.addressof(a)); struct.pack_into('I', b, 36, 8); fcntl.ioctl(f, 0xc04064a0, b)
    struct.pack_into('I', c, 12, a[0]); fcntl.ioctl(f, 0xc06864a1, c); return dict(crtc=a[0], buffer=struct.unpack_from('I', c, 16)[0], mode_valid=struct.unpack_from('I', c, 32)[0])
def light(): return r('/sys/class/graphics/fb0/blank').strip(), [r(p).strip() for p in glob.glob('/sys/class/backlight/*/actual_brightness')+glob.glob('/sys/class/backlight/*/bl_power')]
def fbpic(at=None):   # the text console's buffer: how much of it is not black, and how much differs from an earlier look
    import mmap
    fd = os.open('/dev/fb0', os.O_RDONLY); m = mmap.mmap(fd, 720*480*4, mmap.MAP_SHARED, mmap.PROT_READ); b = m[:]; m.close(); os.close(fd)
    px = memoryview(b).cast('I'); lit = sum(1 for p in px[::7] if p & 0xffffff)*7/len(px); return b, round(lit, 3), None if at is None else round(sum(1 for p, q in zip(px[::7], memoryview(at).cast('I')[::7]) if p != q)*7/len(px), 3)
def cpu(): return [(r(p+'/comm').strip(), sum(map(int, r(p+'/stat').rsplit(')', 1)[1].split()[11:13]))) for p in glob.glob('/proc/[0-9]*') if r(p+'/comm').startswith(('gmloader', 'frt_', 'bird-kiosk', 'Xwayland'))]
O['at the menu'] = dict(holders=holders(), light=light())
wait(lambda: not busy() and not claims() and menu(), 60, 'something is open'); gate(); f = display(); old = scanned(f); O['menu buffer'] = old; pic = fbpic(); O['menu lit'] = pic[1]; tap(305)
try:
    wait(lambda: scanned(f) not in (0, old), 60, 'no picture'); os.close(f); f = None; time.sleep(12)
    O['port open'] = dict(holders=holders(), light=light()); 
    if len(B) > 3:
        k = [h for h in holders() if h[4] == 'master yes']; assert k, 'no master'; O['same open file as the first'] = [(h[0], h[2], libc.syscall(272, k[0][1], h[1], 0, k[0][2], h[2])) for h in k]; k = [h for h in k if h[0] == 'seatd'][0]; O['taken from'] = k
        w = Leave(None); w.start(); time.sleep(.3); O['cpu before'] = cpu(); n = theirs(k[1], k[2]); fb = os.open('/dev/fb0', os.O_RDWR | os.O_CLOEXEC)
        try:
            t = now(); fcntl.ioctl(n, 0x641f); a = now()   # the compositor is no master any more
            v = bytearray(160); fcntl.ioctl(fb, 0x4600, v); struct.pack_into('I', v, 84, 128); 
            try: fcntl.ioctl(fb, 0x4601, v); O['ask'] = 'ok'   # same settings, force: the kernel puts its own buffer up
            except OSError as e: O['ask'] = str(e)
            b = now(); time.sleep(.5); O['given'] = dict(crtc=crtc(w.fd), light=light(), master=master(n), lit_and_changed=fbpic(pic[0])[1:]); time.sleep(2.5); O['cpu given'] = cpu()
            c = now()
            try: fcntl.ioctl(n, 0x641e); O['back'] = 'ok'
            except OSError as e: O['back'] = str(e)
            time.sleep(4); O['cpu back'] = cpu(); O['after back'] = dict(crtc=crtc(w.fd), master=master(n), light=light())
        finally:
            if master(n) != 'yes':
                try: fcntl.ioctl(n, 0x641e)
                except OSError: pass
            os.close(n); os.close(fb); w.stop = True; w.join(5)
        ms = lambda x: round((x-t)*1000, 1); O['ms'] = dict(dropped=ms(a), asked=ms(b), returned=ms(c)); s = [(ms(x), i) for x, i in w.seen]; O['flips'] = [x for x in s if -60 < x[0] < 200] + ['...'] + [x for x in s if 200 <= x[0]][:14] + ['...', len(s)]
finally:
    if f is not None: os.close(f)
    w = Leave(None); w.start(); time.sleep(.05); key(314, 1); time.sleep(.1); key(315, 1); t = now(); time.sleep(.1); key(315, 0); key(314, 0); H = []
    while now() < t+4.2 and not (menu() and not busy()):
        h = [x[:5] for x in holders()]
        if not H or H[-1][1] != h: H.append((round((now()-t)*1000), h))
        time.sleep(.01)
    wait(menu, 30, 'no menu'); wait(lambda: not busy() and not claims(), 60, 'the port stayed'); time.sleep(1); w.stop = True; w.join(5)
    O['leaving'] = dict(menu=round((os.stat(MARKER).st_mtime-time.time()+now()-t)*1000), flips=[(round((x-t)*1000, 1), i) for x, i in w.seen[-8:]], holders=H, after=holders(), light=light())
    print(json.dumps(O), file=open(B[1], 'a'), flush=True)
