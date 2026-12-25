# On the unit, under quiet.sh, with shadow.sh on and lab.sh on but its `mode` file EMPTY: the menu's program inherits LD_PRELOAD, and probe2.so ends any program without page flips.
# The menu inside a game and the performance display, by themselves (docs/GAME_MENU.md GM1 to GM6, docs/PERFORMANCE_DISPLAY.md PD1 and PD5). One JSON line each:
#   visits.py planes          which planes the panel has and what lies above the game. Reads only
#   visits.py rows GAME       opens the menu and walks down its rows, one picture for each
#   visits.py open GAME [N]   N visits (20), closed with Menu and with B by turns, the display at another size each time. Press to menu, close to the game's next picture, buttons and planes left over
#   visits.py save GAME       saves in place 1, plays on, loads it, takes that back, leaves with Quit, starts again
#   visits.py keys GAME       what Menu did before with another button, and a slow tap: none may open the menu. Volume and brightness, with the menu open too
#   visits.py now N           N visits in whatever game is open, also one under the kiosk
#   visits.py png FILE...     on the host: the pictures (all planes on top of each other) as PNG
import ctypes, fcntl, glob, json, mmap, os, struct, sys, time, zlib
what, args = sys.argv[1], sys.argv[2:]; L = '/run/bird-lab/'
SWITCH = '/run/bird/game-menu'; PANEL = '/storage/bird-data/Bird/state/perf-look'
MENU, A, B, X, Y, L1, R1, UP, DOWN, LEFT, RIGHT, QUIETER, LOUDER = 316, 305, 304, 308, 307, 310, 311, 544, 545, 546, 547, 114, 115

def png(name):
    head, data = open(name, 'rb').read().split(b'\n', 1); w, h = 720, 480; out = [[0, 0, 0] for _ in range(w*h)]; at = 0
    for q in json.loads(head):   # from the lowest plane up
        four, pitch, size = q['fourcc'], q['pitch'], q['pitch']*q['h']; b = data[at:at+size]; at += size
        for y in range(q['ch']):
            for x in range(q['cw']):
                X, Y_ = q['x']+x, q['y']+y
                if not (0 <= X < w and 0 <= Y_ < h): continue
                n = (q['sy']+y)*pitch
                if four == 'RA12': v, = struct.unpack_from('<H', b, n+(q['sx']+x)*2); c = [(v >> s & 15)*17 for s in (12, 8, 4)]; a = (v & 15)/15
                elif four in ('RG16',): v, = struct.unpack_from('<H', b, n+(q['sx']+x)*2); c = [(v >> 11)*255//31, (v >> 5 & 63)*255//63, (v & 31)*255//31]; a = 1
                else: v = b[n+(q['sx']+x)*4:][:4]; c = [v[0], v[1], v[2]] if four in ('XB24', 'AB24') else [v[2], v[1], v[0]]; a = v[3]/255 if four[0] == 'A' and q['z'] > 1 else 1
                p = out[Y_*w+X]; out[Y_*w+X] = c if a == 1 else [int(c[i]*a+p[i]*(1-a)) for i in range(3)]
    raw = b''.join(b'\0'+bytes(v for p in out[y*w:y*w+w] for v in p) for y in range(h)); part = lambda k, d: struct.pack('>I', len(d))+k+d+struct.pack('>I', zlib.crc32(k+d))
    open(name+'.png', 'wb').write(b'\x89PNG\r\n\x1a\n'+part(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))+part(b'IDAT', zlib.compress(raw, 6))+part(b'IEND', b''))
if what == 'png': [png(f) for f in args]; sys.exit()

class Planes:
    '''What the display engine shows now. Its own file, so it never owns the display.'''
    def __init__(s):
        s.fd = os.open('/dev/dri/card1', os.O_RDWR | os.O_CLOEXEC)
        try: fcntl.ioctl(s.fd, 0x641f)   # not the master, if this was the first to open it
        except OSError: pass
        for cap in (2, 3): fcntl.ioctl(s.fd, 0x4010640d, struct.pack('QQ', cap, 1))   # all planes, and their place on the screen
        ids = (ctypes.c_uint32*16)(); n = struct.unpack('QII', s.call(0xc01064b5, struct.pack('QII', ctypes.addressof(ids), 16, 0)))[1]; s.names = {}; s.all = {}
        for i in ids[:n]: v = s.values(i); s.all[i] = dict(z=v.get('zpos', 0), kind=v.get('type'), crtcs=s.one(i)[2])
        a = (ctypes.c_uint32*8)(); b = bytearray(64); struct.pack_into('4Q', b, 0, 0, ctypes.addressof(a), 0, 0); struct.pack_into('4I', b, 32, 0, 8, 0, 0); fcntl.ioctl(s.fd, 0xc04064a0, b); s.crtc = a[0]
        mine = [i for i, p in s.all.items() if p['crtcs'] & 1]; s.game = next(i for i in mine if s.all[i]['kind'] == 1); s.above = [i for i in mine if s.all[i]['z'] > s.all[s.game]['z']]
    def call(s, number, data): b = bytearray(data); fcntl.ioctl(s.fd, number, b); return bytes(b)
    def one(s, plane): f = struct.unpack('6IQ', s.call(0xc02064b6, struct.pack('6IQ', plane, 0, 0, 0, 0, 0, 0))); return f[1], f[2], f[3]   # CRTC, picture, CRTCs it can serve
    def values(s, plane):
        k = (ctypes.c_uint32*64)(); v = (ctypes.c_uint64*64)(); n = struct.unpack('QQIIII', s.call(0xc02064b9, struct.pack('QQIIII', ctypes.addressof(k), ctypes.addressof(v), 64, plane, 0xeeeeeeee, 0)))[2]; o = {}
        for key, value in zip(k[:n], v[:n]):
            if key not in s.names: s.names[key] = s.call(0xc04064aa, struct.pack('QQII32sII', 0, 0, key, 0, b'', 0, 0))[24:56].split(b'\0')[0].decode()
            o[s.names[key]] = value
        return o
    def picture(s, fb):   # its layout and an own handle, which has to be closed
        g = s.call(0xc06864ce, struct.pack('I', fb)+bytes(100)); w, h, four = struct.unpack_from('III', g, 4); hd, pitch, off = (struct.unpack_from('I', g, o)[0] for o in (20, 36, 52)); return dict(w=w, h=h, fourcc=struct.pack('I', four).decode('latin1'), pitch=pitch, off=off), hd
    def close(s, handle):
        if handle: fcntl.ioctl(s.fd, 0x40086409, struct.pack('II', handle, 0))
    def over(s):   # sizes of what lies above the game: the menu's picture is as big as the panel, the display's 232 wide
        o = []
        for i in s.above:
            fb = s.one(i)[1]
            if not fb: continue
            try: q, hd = s.picture(fb); s.close(hd); o.append((q['w'], q['h'], q['fourcc']))
            except OSError: pass   # gone between the two questions
        return o
    def menu(s): return any(w == 720 and four[1:] == 'R24' for w, h, four in s.over())   # a bezel has RGBA4444
    def photo(s, name):
        out, data = [], []
        for i in sorted([s.game]+s.above+[i for i in s.all if s.all[i]['crtcs'] & 1 and i != s.game and i not in s.above], key=lambda i: s.all[i]['z']):
            crtc, fb, _ = s.one(i)
            if not fb or crtc != s.crtc: continue
            q, hd = s.picture(fb); v = s.values(i); d = struct.unpack('IIi', s.call(0xc00c642d, struct.pack('IIi', hd, 0x80000, -1)))[2]
            m = mmap.mmap(d, os.lseek(d, 0, 2), mmap.MAP_SHARED, mmap.PROT_READ); data.append(m[q['off']:q['off']+q['pitch']*q['h']]); m.close(); os.close(d); s.close(hd)
            signed = lambda n: n-(1 << 64) if n >> 63 else n
            q.update(z=s.all[i]['z'], x=signed(v['CRTC_X']), y=signed(v['CRTC_Y']), cw=v['CRTC_W'], ch=v['CRTC_H'], sx=v['SRC_X'] >> 16, sy=v['SRC_Y'] >> 16); out.append(q)
        with open(L+name, 'wb') as f: f.write(json.dumps(out).encode()+b'\n'+b''.join(data))
        return [(q['z'], q['w'], q['h'], q['fourcc'], q['x'], q['y'], q['cw'], q['ch']) for q in out]
P = Planes()
if what == 'planes':
    print(json.dumps(dict(planes=P.all, game=P.game, above=P.above, shown={i: P.picture(P.one(i)[1])[0] for i in P.all if P.one(i)[1]}))); sys.exit()

game = args[0] if what != 'now' else 'GB'; count = int((args if what == 'now' else args[1:] or ['20'])[0]); sys.argv = ['pace2.py', game, '1', 'default']; sys.path.insert(0, L)
import atexit, subprocess as sp
import pace2 as p
ms = lambda a, b: round((b-a)/1e6, 1)
def lay(path, text):
    if text is not None: open(path, 'w').write(text)
    elif os.path.exists(path): os.unlink(path)
kept = {f: open(f).read() if os.path.exists(f) else None for f in (SWITCH, PANEL)}; atexit.register(lambda: [lay(f, t) for f, t in kept.items()])
lay(SWITCH, '')
volume = os.open('/dev/input/event2', os.O_WRONLY | os.O_CLOEXEC)
def side(code): [os.write(volume, struct.pack('=qqHHi', 0, 0, 1, code, v) + struct.pack('=qqHHi', 0, 0, 0, 0, 0)) or time.sleep(.06) for v in (1, 0)]; p.MINE.write(f'{time.monotonic():.4f} {code} side\n')
def wait(test, seconds=3):
    end = time.monotonic()+seconds
    while time.monotonic() < end:
        if test(): return p.now()
        time.sleep(.001)
def tap(code, hold=.08): p.key(code, 1); time.sleep(hold); t = p.now(); p.key(code, 0); return t   # Menu opens when it is let go
def press(code): t = p.now(); p.key(code, 1); time.sleep(.06); p.key(code, 0); time.sleep(.12); return t   # everything in the menu acts when it goes down
def held():   # buttons the pad still says are down
    b = bytearray(96); fcntl.ioctl(p.padfd, 0x80604518, b); return [n for n in range(768) if b[n//8] >> n % 8 & 1]
def flips(seconds):
    t, last, seen = p.now(), P.one(P.game)[1], []
    while p.now()-t < seconds*1e9:
        fb = P.one(P.game)[1]
        if fb != last: seen.append(p.now()); last = fb
        time.sleep(.001)
    return seen
def pictures(seconds=1): f = flips(seconds); return dict(n=len(f), longest=max([ms(a, b) for a, b in zip(f, f[1:])] or [0]))
def opened(name=None):
    t = tap(MENU); at = wait(P.menu); o = dict(open_ms=at and ms(t, at))
    if at and name: time.sleep(.05); o['photo'] = P.photo(name)
    return o
def closed(o, code):
    before = P.one(P.game)[1]; t = p.now(); p.key(code, 1); gone = wait(lambda: not P.menu()); first = wait(lambda: P.one(P.game)[1] != before); p.key(code, 0); time.sleep(.1)
    o.update(close_ms=gone and ms(t, gone), game_ms=first and ms(t, first)); o['after'] = pictures(); o['held'] = held(); return o
def visit(i, name=None):
    o = dict(before=pictures()); o.update(opened(name)); time.sleep(.4)
    if not o['open_ms']: return dict(o, FAULT='the menu did not open', over=P.over())
    return closed(o, (MENU, B)[i % 2])
def tell(**o): print(json.dumps(dict(kind='visits', what=what, game=game, t=round(time.monotonic(), 2), **o)), flush=True)
def menu_program(): return sp.run(['pidof', 'bird-game-menu'], capture_output=True, text=True).stdout.split()

def visits(out):
    sizes = ('off', 'small', 'medium', 'large')
    try: frame = bool(open('/storage/bird-data/Bird/state/picture-look').read().strip())
    except OSError: frame = False
    if frame: sizes = ('off',)*4   # build 20 shows a frame or the display, not both
    for i in range(count):
        if os.path.exists(L+'stop'): break
        size = sizes[i % 4]; lay(PANEL, size+' *\n')   # read again when the menu closes
        o = visit(i, f'v-{game}-menu' if i == 0 else f'v-{game}-menu-large' if i == 4 else None)   # the fifth opens over the large display
        time.sleep(1.5); o['size'] = size; o['over'] = P.over()
        if i < 4: o['shown'] = P.photo(f'v-{game}-{size}')
        if menu_program(): o['FAULT'] = 'the menu program is still there'
        if (size == 'off' and not frame) != (not o['over']): o['FAULT'] = 'display and choice differ'
        tell(n=i, **o)
def rows(out):
    o = opened(f'v-{game}-row00'); tell(**o)
    for i in range(1, 16): press(DOWN); time.sleep(.1); P.photo(f'v-{game}-row{i:02d}')
    tell(**closed({}, B))
def states(): d = os.path.dirname(p.find()[0]); return {f: (os.path.getsize(d+'/'+f), zlib.crc32(open(d+'/'+f, 'rb').read())) for f in sorted(os.listdir(d))}
def pick(downs, name, *more):
    '''Opens the menu, goes down, presses what else is asked for, and picks.'''
    o = opened()
    for code in [DOWN]*downs + list(more): press(code)
    time.sleep(.1); P.photo(name); press(A); time.sleep(1); o['menu_gone'] = not P.menu(); return o
def save(out):
    tell(step='before', files=states()); P.photo(f'v-{game}-s0'); o = pick(1, f'v-{game}-s1-save', RIGHT); time.sleep(2); tell(step='saved in place 1', files=states(), **o)
    p.key(RIGHT, 1); time.sleep(6); p.key(RIGHT, 0); P.photo(f'v-{game}-s2-later')
    o = pick(2, f'v-{game}-s3-load'); P.photo(f'v-{game}-s4-loaded'); tell(step='loaded', **o); time.sleep(2)
    o = pick(3, f'v-{game}-s5-undo'); P.photo(f'v-{game}-s6-undone'); tell(step='undone', **o); time.sleep(2)
    P.photo(f'v-{game}-s7-left'); old = states(); opened(); press(UP); time.sleep(.1); P.photo(f'v-{game}-s8-quit'); t = press(A)   # Quit is the last row
    gone = wait(lambda: not os.path.exists(p.REC), 20); tell(step='left with Quit', left_ms=gone and ms(t, gone))
    out['old'] = old
def again(out): time.sleep(1); P.photo(f'v-{game}-s9-again'); time.sleep(2); P.photo(f'v-{game}-s9-play'); out['presses'] = []; tell(step='started again', files=states())
def level(): return dict(volume=sp.run(['pactl', 'get-sink-volume', '@DEFAULT_SINK@'], capture_output=True, text=True).stdout.split('/')[1:2], light=[p.r(f) for f in glob.glob('/sys/class/backlight/*/brightness')])
def keys(out):
    os.environ.update(XDG_RUNTIME_DIR='/var/run/0-runtime-dir', PIPEWIRE_RUNTIME_DIR='/var/run/0-runtime-dir')
    def quiet(name, do): do(); got = wait(P.menu, .6); tell(step=name, FAULT='the menu opened') if got else tell(step=name, held=held(), **level()); got and closed({}, B)
    def chord(code, press_=press): p.key(MENU, 1); time.sleep(.1); press_(code); time.sleep(.1); p.key(MENU, 0)
    quiet('at first', lambda: None); quiet('slow tap', lambda: tap(MENU, .8)); quiet('volume up', lambda: side(LOUDER)); quiet('volume down', lambda: side(QUIETER))
    quiet('Menu and volume up: brighter', lambda: chord(LOUDER, side)); quiet('Menu and volume down', lambda: chord(QUIETER, side)); quiet('Menu and R1: save', lambda: chord(R1)); quiet('Menu and L1: load', lambda: chord(L1)); quiet('Menu and A: pause', lambda: chord(A)); quiet('and on', lambda: chord(A)); tell(step='goes on', **pictures())
    tell(step='menu open', **opened()); side(LOUDER); time.sleep(.5); tell(step='volume up in the menu', open=P.menu(), **level()); side(QUIETER); time.sleep(.5); chord(LOUDER, side); time.sleep(.5); tell(step='brighter in the menu', open=P.menu(), **level()); P.photo(f'v-{game}-keys')
    if not P.menu(): opened()   # Menu itself closes it
    chord(QUIETER, side); time.sleep(.5); P.menu() and closed({}, B); tell(step='at last', open=P.menu(), held=held(), **level(), **pictures())
def both(out):   # Select and Start together while the menu is open: does the menu go, does the game stay?
    tell(step='menu open', **opened()); [p.key(k, 1) for k in (314, 315)]; time.sleep(.1); [p.key(k, 0) for k in (315, 314)]
    time.sleep(1.5); tell(step='Select and Start in the menu', open=P.menu(), program=menu_program(), retroarch=sp.run(["pidof", "retroarch"], capture_output=True, text=True).stdout.split(), session=os.path.exists('/run/bird/content-session.pid')); P.photo(f'v-{game}-both'); P.menu() and closed({}, B)
if what == 'now': visits({}); sys.exit()
def body(out):
    time.sleep(4); out['presses'] = []; {'rows': rows, 'open': visits, 'save': save, 'keys': keys, 'both': both}[what](out)
end = lambda o: tell(step='end', **{k: o.get(k) for k in ('resumed', 'mC', 'gov', 'pcm')}, log=[x[-160:] for x in p.r('/storage/bird-data/Bird/log/stock-root-content-latest.log').splitlines() if 'Menu]' in x or 'no plane' in x or 'State]' in x or 'ERROR' in x][-12:])
o = p.session('default', body); end(o)
if what == 'save':
    # The position left with Quit counts only beside the in-game save of that moment, so pace2.py must not lay its own there again
    tell(step='files after Quit', files=states(), before=o['old']); p.prep = again; p.srm = lambda: None; p.STATES[:] = p.find(); end(p.session('more', body))
