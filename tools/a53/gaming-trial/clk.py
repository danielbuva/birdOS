# On B. argv: LABEL   Super Mario 64 (US): its own 30-a-second frame counter and its vertical-blank counter, read from the emulated RAM for 20 s. The RAM is found by the game's first code bytes. Nobody presses anything.
import hashlib, json, os, struct, subprocess as sp, sys, time
label = sys.argv[1]; sys.argv = ['pace2.py', 'N64', '1', 'f1416']; sys.path.insert(0, '/run/bird-lab')
import pace2 as p
A = dict(frames=0x32D5D4, vblanks=0x32D580)
def body(out):
    time.sleep(4); pid = sp.run(['pidof', 'retroarch'], capture_output=True, text=True).stdout.split()[0]; m = open(f'/proc/{pid}/mem', 'rb', 0); S = []
    rom = open(p.ROM, 'rb').read(0x1040)[0x1000:0x1040]; sig = b''.join(rom[i:i+4][::-1] for i in range(0, 64, 4))
    for l in p.r(f'/proc/{pid}/maps').splitlines():
        a, b = (int(x, 16) for x in l.split()[0].split('-'))
        if 'rw' not in l.split()[1] or b-a < 1<<20 or '/dev/dri' in l or 'anon_inode' in l: continue
        q = a; tail = b''
        while q < b and q-a < 600<<20:
            try: m.seek(q); d = m.read(min(4<<20, b-q))
            except (OSError, ValueError): break
            if not d: break
            z = tail+d; i = z.find(sig)
            while i >= 0: S.append(q-len(tail)+i-0x246000); i = z.find(sig, i+1)
            tail = z[-64:]; q += len(d)
    def rd(b, o): m.seek(b+o); return struct.unpack('I', m.read(4))[0]
    def all_(): 
        q = {}
        for b in S:
            try: q[b] = (time.monotonic(), rd(b, A['frames']), rd(b, A['vblanks']))
            except (OSError, ValueError): pass
        return q
    x = all_(); time.sleep(20); y = all_(); R = []
    for b in x:
        if b in y:
            t = y[b][0]-x[b][0]; f, v = (y[b][1]-x[b][1])/t, (y[b][2]-x[b][2])/t
            if 5 < f < 100 and 5 < v < 200: R.append((hex(b), round(f, 2), round(v, 2)))
    out['rates'] = R; out['tried'] = [hex(q) for q in S]; out['presses'] = []
    k = {l.split()[5] for l in p.r(f'/proc/{pid}/maps').splitlines() if len(l.split()) > 5 and ('_libretro.so' in l or '_dri.so' in l)}; out['loaded'] = [hashlib.sha256(open(f'/proc/{pid}/root'+q, 'rb').read()).hexdigest()[:6] for q in k]
o = p.session('f1416', body); print(json.dumps(dict(label=label, rates=o['rates'], tried=o['tried'], loaded=o['loaded'])), flush=True)
