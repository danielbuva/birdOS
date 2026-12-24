# On the unit. The pad's driver reports each stick every few ms, so an injected position is gone at once. Here the kernel's own noise filter (fuzz) holds it:
# with a fuzz wider than the stick's whole way, small changes, which are all the driver can report, are dropped. free() puts the filter back; the driver's next report follows.
# python3 axis.py   gives all sticks back, after a script that was killed.
import fcntl, glob, os, struct, time
FUZZ, WIDE = 32, 20000   # 32 is the driver's own
def get(fd, c): b = bytearray(24); fcntl.ioctl(fd, 0x80184540+c, b); return list(struct.unpack('6i', b))
def put(fd, c, v): fcntl.ioctl(fd, 0x401845c0+c, struct.pack('6i', *v))
def hold(fd, c, value):
    a = get(fd, c)
    for _ in range(20):
        put(fd, c, [90000, a[1], a[2], WIDE, a[4], a[5]])   # as if it stood far away, so that this one change passes
        os.write(fd, struct.pack('=qqHHi', 0, 0, 3, c, value)+struct.pack('=qqHHi', 0, 0, 0, 0, 0))
        if get(fd, c)[0] == value: return True
    free(fd, c); return False
def free(fd, c): a = get(fd, c); put(fd, c, [a[0], a[1], a[2], FUZZ, a[4], a[5]])
def pad(): return os.open('/dev/input/'+os.path.basename(next(e for e in glob.glob('/sys/class/input/event*') if open(e+'/device/name').read().strip() == 'H700 Gamepad')), os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
if __name__ == '__main__':
    f = pad(); [free(f, c) for c in (0, 1, 3, 4)]; time.sleep(.1); print(*[(c, get(f, c)) for c in (0, 1, 3, 4)])
