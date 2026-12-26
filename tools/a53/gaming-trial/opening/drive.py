# On the unit, from /run/bird-lab, shadow.sh on, the menu up.
#   drive.py recent SYSTEM/FILE     make the game the only Recent entry and stand the menu on it
#   drive.py sp5 ROUNDS             counting games, RetroArch and bird-play by turns, every save read back
#   drive.py exits OUT N LABEL      N games from the row the menu stands on. From the exit chord, ms: black = how long the panel had no
#                                   picture, picture = the menu's is back, menu = its first own frame, so the buttons work again
import fcntl, glob, json, os, struct, subprocess as sp, sys, threading, time
A = sys.argv; L = os.path.dirname(os.path.abspath(__file__))+'/'
sys.argv = [A[0], '/dev/null', '0']; exec(open(L+'starts.py').read().split('KINDS =')[0])
import rom
RECENT = '/storage/bird-data/Bird/state/recent.txt'
COUNT = (('gambatte', 'GB', 'gb'), ('mgba', 'GBA', 'gba'), ('nestopia', 'FC', 'nes'), ('snes9x', 'SNES', 'sfc'), ('genesis_plus_gx', 'MD', 'md'), ('gearsystem', 'MS', 'sms'))
def tap(c): key(c, 1); time.sleep(.05); key(c, 0); time.sleep(.4)
def recent(rel):
    assert f' {os.path.dirname(RECENT)} ' in open('/proc/self/mountinfo').read(), 'Bird/state is not covered'
    open(RECENT, 'w').write('\n/storage/roms/'+rel+'\n')
    # The menu reads the list once and carries it over a game, so only a menu started afresh sees this one.
    wait(lambda: not busy() and not claims() and menu(), 60, 'something is open'); old = menu()
    if os.path.exists(P+'bird-launcher-ui-resume'): os.unlink(P+'bird-launcher-ui-resume')
    sp.run(['systemctl', 'restart', 'essway'], timeout=20, check=True); wait(lambda: menu() and menu() != old, 20, 'the menu did not come back'); time.sleep(3)
    for c in (304, 304, 544, 544, 544, 305): tap(c)   # B B up up up A: Recent, its first game under the cursor
MARKER = '/run/bird/bird-first-frame-ready'
def scanned(f, a=[]):   # the buffer on the panel, 0 for none
    import ctypes
    if not a:
        a += [(ctypes.c_uint32*8)()]; b = bytearray(64); struct.pack_into('Q', b, 8, ctypes.addressof(a[0])); struct.pack_into('I', b, 36, 8); fcntl.ioctl(f, 0xc04064a0, b)
    c = bytearray(104); struct.pack_into('I', c, 12, a[0][0]); fcntl.ioctl(f, 0xc06864a1, c); return struct.unpack_from('I', c, 16)[0]
def display():
    f = os.open('/dev/dri/card1', os.O_RDWR | os.O_CLOEXEC)
    try: fcntl.ioctl(f, 0x641f)   # not the master
    except OSError: pass
    return f
class Leave(threading.Thread):   # closed the moment the menu's picture is back: the last to close the display makes the kernel set it up again, and that has to stay the game
    def __init__(s, menu): super().__init__(daemon=True); s.menu, s.seen, s.fd = menu, [], display()
    def run(s):
        end = now()+30
        while now() < end:
            fb = scanned(s.fd)
            if not s.seen or s.seen[-1][1] != fb: s.seen.append((now(), fb))
            if fb == s.menu: break
            time.sleep(.0003)
        os.close(s.fd)
def menu_buffer():
    f = display(); fb = scanned(f); os.close(f); assert fb, 'the menu has no buffer'; return fb
def play(seconds, rel=None, buffer=None):
    wait(lambda: not busy() and not claims() and menu(), 60, 'something is open'); gate()
    tap(305); wait(sounds, 60, 'no sound'); assert not rel or '/storage/roms/'+rel in r('/proc/'+sp.check_output(['pidof', 'retroarch', 'bird-play'], text=True).split()[0]+'/cmdline').split('\0'), 'another game'; time.sleep(seconds)
    if buffer: w = Leave(buffer); w.start(); time.sleep(.05)
    key(314, 1); time.sleep(.1); key(315, 1); t = now(); time.sleep(.1); key(315, 0); key(314, 0)
    wait(menu, 30, 'no menu'); wait(lambda: not busy() and not claims(), 60, 'the game stayed'); wait(lambda: not sounds(), 20, 'the sound stayed')
    if not buffer: return
    w.join(5); assert not w.is_alive() and w.seen[-1][1] == buffer, ("the menu's picture did not come back", w.seen[-3:])
    ms = lambda x: round((x-t)*1000, 1); off = [i for i, (x, fb) in enumerate(w.seen) if not fb]
    return dict(black=round(sum(w.seen[i+1][0]-w.seen[i][0] for i in off)*1000, 1), picture=ms(w.seen[-1][0]), menu=ms(os.stat(MARKER).st_mtime-time.time()+now()))
if A[1] == 'recent': recent(A[2])
elif A[1] == 'exits':
    buffer = menu_buffer()
    for i in range(int(A[3])): print(json.dumps(dict(label=A[4], n=i, **play(5, None, buffer))), file=open(A[2], 'a'), flush=True); time.sleep(2)
elif A[1] == 'sp5':
    last = {}; player = False
    try:
        for i in range(int(A[2])):
            core, system, ext = COUNT[i//2 % len(COUNT)]; want = bool(i % 2); rel = f'{system}/{rom.NAME}.{ext}'
            if want != player: sp.run(['sh', L+'small-player/trial.sh', 'on' if want else 'off'], check=True); player = want
            recent(rel); play(10, rel); tap(304)
            found = glob.glob(f'/storage/bird-data/Saves/*/{rel}/*.srm'); assert len(found) == 1, ('save files', found)
            pictures, starts, wrong = rom.read(open(found[0], 'rb').read())
            print(f"SP5 round {i} {system} {'bird-play' if player else 'RetroArch'}: pictures {pictures}, power-ons {starts}, wrong {wrong}", flush=True)
            assert not wrong and pictures > last.get(system, 0), 'STOP: a save is lost or damaged'
            last[system] = pictures
        print('PASS SP5')
    finally:
        if player: sp.run(['sh', L+'small-player/trial.sh', 'off'])
