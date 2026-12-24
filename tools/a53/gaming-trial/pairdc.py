# On B. Names the kept memory cards (vmu0) in the two Dreamcast positions, so that they load. Lab copies only.
import hashlib, os, struct, zlib
L = '/run/bird-lab/'; sha = lambda d: hashlib.sha256(d).hexdigest()
t = ''.join(f'dc/{f}\n{sha(open(L+"vmu0/"+f, "rb").read())}\n' for f in sorted(os.listdir(L+'vmu0'))); want = sha(t.encode()); print(want)
for g in ('CrazyTaxi', 'Soulcalibur'):
    d = open(L+'orig/fixture-DREAMCAST'+g, 'rb').read(); cs, tot = struct.unpack_from('<IQ', d, 8); p = 20; u = b''
    while p < len(d): n = struct.unpack_from('<I', d, p)[0]; u += zlib.decompress(d[p+4:p+4+n]); p += 4+n
    assert len(u) == tot; i = u.rindex(b'BIRD\xf8\0\0\0'); h = i+88+88; old = u[h:h+64].decode(); u = u[:h]+want.encode()+u[h+64:]
    assert u[-8:] == b'END \0\0\0\0' and zlib.crc32(d and b'') == 0; u = u[:-16]+struct.pack('<I', zlib.crc32(u[:-16]))+u[-12:]
    open(L+'fixture-DREAMCAST'+g, 'wb').write(b'#RZIPv\x01#'+struct.pack('<IQ', cs, len(u))+b''.join(struct.pack('<I', len(c))+c for c in (zlib.compress(u[o:o+cs], 1) for o in range(0, len(u), cs)))); print(g, old, '->', want)
