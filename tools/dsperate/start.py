# SPDX-License-Identifier: GPL-2.0-or-later
# From starting a program to its first pictures on the panel, for any program.
#   python3 -B start.py LABEL SECONDS COMMAND...
# Starts the command, reads a grid of dots of the buffer the panel shows at every refresh for SECONDS, then ends
# the command (TERM, after 5 s KILL). Prints one JSON line: ms from the start to
#   own     the first buffer that was not on the panel before
#   shown   the first picture of it with two or more colours in the middle of the panel
#   full    the first with eight or more
# and every change as [ms, colours], the first 60. Reads the screen, changes nothing there.
import ctypes, fcntl, json, mmap, os, signal, struct, subprocess, sys, threading, time, zlib
label = sys.argv[1]; secs = float(sys.argv[2]); cmd = sys.argv[3:]
now = lambda: time.clock_gettime_ns(time.CLOCK_MONOTONIC)
rows = []; go = True; err = None; ready = threading.Event()
def watch():
    global err
    try:
        fd = os.open('/dev/dri/card1', os.O_RDWR | os.O_CLOEXEC)
        try: fcntl.ioctl(fd, 0x641f)   # not master, should this have become it
        except OSError: pass
        a = (ctypes.c_uint32*8)(); b = bytearray(64); struct.pack_into('4Q', b, 0, 0, ctypes.addressof(a), 0, 0); struct.pack_into('4I', b, 32, 0, 8, 0, 0)
        fcntl.ioctl(fd, 0xc04064a0, b); crtc = a[0]; maps = {}
        def look(fb):
            g = bytearray(104); struct.pack_into('I', g, 0, fb); fcntl.ioctl(fd, 0xc06864ce, g)
            w, h = struct.unpack_from('II', g, 4); handle, = struct.unpack_from('I', g, 20); pitch, = struct.unpack_from('I', g, 36); off, = struct.unpack_from('I', g, 52)
            p = bytearray(12); struct.pack_into('IIi', p, 0, handle, 0x80000, -1); fcntl.ioctl(fd, 0xc00c642d, p); d = struct.unpack_from('i', p, 8)[0]
            m = mmap.mmap(d, os.lseek(d, 0, 2), mmap.MAP_SHARED, mmap.PROT_READ); os.close(d)
            # The middle third across, where every layout of the two screens has a picture.
            return memoryview(m)[off:], [y*pitch + x*4 for y in range(h//32, h, h//16) for x in range(w//3, 2*w//3, w//36)]
        while go:
            v = bytearray(24); struct.pack_into('IIQ', v, 0, 1, 1, 0)
            try: fcntl.ioctl(fd, 0xc018643a, v)   # the next refresh
            except OSError: time.sleep(.01)       # the panel is off while a program sets it up
            t = now(); c = bytearray(104); struct.pack_into('I', c, 12, crtc); fcntl.ioctl(fd, 0xc06864a1, c); fb = struct.unpack_from('I', c, 16)[0]
            ready.set()
            if not fb: continue
            try:
                if fb not in maps: maps[fb] = look(fb)
                m, at = maps[fb]; dots = [bytes(m[o:o+3]) for o in at]
            except (OSError, ValueError): maps.pop(fb, None); continue
            rows.append((t, fb, len(set(dots)), zlib.crc32(b''.join(dots))))
    except Exception as x: err = repr(x)
    ready.set()
w = threading.Thread(target=watch, daemon=True); w.start(); ready.wait(3); time.sleep(.3)
t0 = now(); child = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=sys.stderr, start_new_session=True)
try:
    end = t0 + secs*1e9
    while now() < end and child.poll() is None: time.sleep(.02)
finally:
    early = child.poll()
    if early is None:
        os.killpg(child.pid, signal.SIGTERM)
        try: child.wait(5)
        except subprocess.TimeoutExpired: os.killpg(child.pid, signal.SIGKILL); child.wait()
    go = False; w.join(1)
old = {fb for t, fb, n, h in rows if t < t0}; mine = [r for r in rows if r[0] >= t0 and r[1] not in old]
first = lambda least: next((round((t-t0)/1e6, 1) for t, fb, n, h in mine if n >= least), None)
changes = []; last = None
for t, fb, n, h in mine:
    if h != last: changes.append([round((t-t0)/1e6), n]); last = h
print(json.dumps(dict(label=label, own=first(1), shown=first(2), full=first(8), changed=len(changes), refreshes=len(mine), ended_itself=early, error=err, changes=changes[:60])), flush=True)
