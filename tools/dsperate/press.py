# SPDX-License-Identifier: GPL-2.0-or-later
# Press to picture on the panel, for any program that shows key-test.nds (both screens white while a button is held).
#   python3 -B press.py LABEL [PRESSES] [BUTTON CODE]
# Presses the pad's button through its own device, and at every refresh reads two dots of the buffer the panel
# shows. Prints one JSON line. Run it while the cartridge is on the screen. Reads the screen, changes nothing there.
import ctypes, fcntl, glob, json, mmap, os, random, struct, sys, threading, time
label = sys.argv[1]; count = int(sys.argv[2]) if len(sys.argv) > 2 else 60; button = int(sys.argv[3]) if len(sys.argv) > 3 else 305
now = lambda: time.clock_gettime_ns(time.CLOCK_MONOTONIC)
name = lambda e: open(e+'/device/name').read().strip()
pad = next(e for e in glob.glob('/sys/class/input/event*') if name(e) == 'H700 Gamepad')
padfd = os.open('/dev/input/'+os.path.basename(pad), os.O_RDWR | os.O_CLOEXEC | os.O_NONBLOCK)
def key(v): os.write(padfd, struct.pack('=qqHHi', 0, 0, 1, button, v) + struct.pack('=qqHHi', 0, 0, 0, 0, 0))
rows = []; go = True; err = None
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
            return memoryview(m)[off:], [y*pitch + x*4 for x, y in ((w//4, h//2), (w//2, h//4), (3*w//4, h//2), (w//2, 3*h//4), (w//2, h//2))]
        while go:
            v = bytearray(24); struct.pack_into('IIQ', v, 0, 1, 1, 0); fcntl.ioctl(fd, 0xc018643a, v)   # the next refresh
            t = now(); c = bytearray(104); struct.pack_into('I', c, 12, crtc); fcntl.ioctl(fd, 0xc06864a1, c); fb = struct.unpack_from('I', c, 16)[0]
            if not fb: continue
            if fb not in maps: maps[fb] = look(fb)
            m, at = maps[fb]; rows.append((t, any(min(m[o:o+3]) > 200 for o in at)))
    except Exception as x: err = repr(x)
w = threading.Thread(target=watch, daemon=True); w.start(); random.seed(5); presses = []; time.sleep(.5)
try:
    for i in range(count):
        t = now(); key(1); time.sleep(.12); key(0); presses.append(t); time.sleep(.25 + random.random()*.05)
finally: key(0); go = False; w.join(1)
ms = []; none = 0
for t in presses:
    r = next(((a-t)/1e6 for a, white in rows if a > t and white), None)
    if r is None or r > 250: none += 1
    else: ms.append(r)
ms.sort(); still = sum(x for _, x in rows[:20])
print(json.dumps(dict(label=label, n=len(ms), none=none, white_before=still, refreshes=len(rows), error=err,
    mean=round(sum(ms)/len(ms), 2) if ms else None, median=round(ms[len(ms)//2], 2) if ms else None, slowest_tenth=round(ms[int(len(ms)*.9)], 2) if ms else None, all=[round(x, 1) for x in ms])), flush=True)
