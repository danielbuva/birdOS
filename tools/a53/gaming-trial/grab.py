# grab.py OUT : current scanout buffer of the panel, raw, with a one-line header. Read only.
import ctypes, fcntl, mmap, os, struct, sys, json
def grab(path):
    fd = os.open('/dev/dri/card1', os.O_RDWR | os.O_CLOEXEC)
    try: fcntl.ioctl(fd, 0x641f)
    except OSError: pass
    a = (ctypes.c_uint32*8)(); b = bytearray(64); struct.pack_into('4Q', b, 0, 0, ctypes.addressof(a), 0, 0); struct.pack_into('4I', b, 32, 0, 8, 0, 0); fcntl.ioctl(fd, 0xc04064a0, b)
    c = bytearray(104); struct.pack_into('I', c, 12, a[0]); fcntl.ioctl(fd, 0xc06864a1, c); fb = struct.unpack_from('I', c, 16)[0]
    if not fb: os.close(fd); return 'no framebuffer on the CRTC'
    g = bytearray(104); struct.pack_into('I', g, 0, fb); fcntl.ioctl(fd, 0xc06864ce, g); w, h, cc = struct.unpack_from('III', g, 4); hd, pitch, off = (struct.unpack_from('I', g, o)[0] for o in (20, 36, 52)); mod = struct.unpack_from('Q', g, 72)[0]
    p = bytearray(12); struct.pack_into('IIi', p, 0, hd, 0x80000, -1); fcntl.ioctl(fd, 0xc00c642d, p); d = struct.unpack_from('i', p, 8)[0]
    m = mmap.mmap(d, os.lseek(d, 0, 2), mmap.MAP_SHARED, mmap.PROT_READ)
    with open(path, 'wb') as f: f.write((json.dumps(dict(w=w, h=h, fourcc=struct.pack('I', cc).decode('latin1'), pitch=pitch, mod=mod, fb=fb))+'\n').encode()); f.write(m[off:off+pitch*h])
    m.close(); os.close(d); fcntl.ioctl(fd, 0x40086409, struct.pack('II', hd, 0)); os.close(fd); return fb
if __name__ == '__main__': print(grab(sys.argv[1]))
