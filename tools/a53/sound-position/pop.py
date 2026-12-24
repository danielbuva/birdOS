# On the unit, shadow.sh on. argv: OUT WAY GAME N   Start, 15 s, normal exit, 10 s at the menu, N times. What the sound chip and its amplifier switch, one line for each change. Reads only.
# control = events of the codec's controls; amp = the amplifier's line PI5, from the pin controller's data register, every ms; dapm = the codec's power, and pcm = the stream, every 2 ms.
# WAY zero: nothing mutes; the volume must already be 0, and a line output that opens ends the game.
import fcntl, glob, json, mmap, os, re, runpy, signal, struct, sys, threading, time
L = '/run/bird-lab/'; out, way, game, n = sys.argv[1:]; N = runpy.run_path(L+'save-night.py'); now = time.monotonic; W = open(out, 'a', buffering=1); lock = threading.Lock(); on = True; loud = False
assert '/bird-shadow/2 /storage/bird-data/Saves ' in open('/proc/self/mountinfo').read(), 'the card is not covered'
def put(what, v, t=None):
    with lock: print(json.dumps([round((t or now())*1000, 1), what, v]), file=W)
C = os.open('/dev/snd/controlC0', os.O_RDWR | os.O_CLOEXEC | os.O_NONBLOCK); NAMES = {1: 'dac volume', 2: 'line volume', 3: 'line switch', 4: 'jack', 5: 'speaker', 6: 'dac switch'}
def value(i): b = bytearray(1224); struct.pack_into('I', b, 0, i); fcntl.ioctl(C, 0xc4c85512, b); return list(struct.unpack_from('2q', b, 72))
def controls():
    global loud
    import select
    fcntl.ioctl(C, 0xc0045516, bytearray(struct.pack('i', 1)))
    for i in NAMES: put(NAMES[i], value(i))
    while on:
        if not select.select([C], [], [], .5)[0]: continue
        d = os.read(C, 72*16); t = now()
        for a in range(0, len(d), 72):
            i = struct.unpack_from('I', d, a+8)[0]
            if i in NAMES: put(NAMES[i], value(i), t)
        if way != 'muted' and value(2)[0] > dict(zero=1, steps=8)[way] and any(value(3)) and not loud: loud = True; put('LOUD', True); [os.kill(p, 15) for p in N['pids']('retroarch')]
def watch(what, f, s):
    last = None
    while on:
        t = now(); v = f()
        if v != last: put(what, v, t); last = v
        time.sleep(s)
m = memoryview(mmap.mmap(os.open('/dev/mem', os.O_RDONLY | os.O_SYNC), 4096, mmap.MAP_SHARED, mmap.PROT_READ, offset=0x300b000)).cast('I'); amp = lambda: m[0x130//4] >> 5 & 1
put('pins', dict(power_led=m[0x130//4] >> 12 & 1, lcd=m[0x130//4] >> 15 & 1))
D = glob.glob('/sys/devices/platform/soc/5096000.codec/*/dapm_widget')[0]; dapm = lambda: ' '.join(l.split(': ')[0]+'='+l.split(': ')[1] for l in N['r'](D).splitlines() if ': On' in l or 'PM' in l)
S = '/proc/asound/card0/pcm0p/sub0/'
def pcm(): s = N['r'](S+'status'); g = lambda k: (re.search(k+r'\s*: (\S+)', s) or [0, ''])[1]; return [s if s == 'closed' else g('state'), g('trigger_time')]
moving = lambda: 0 < int((re.search(r'hw_ptr\s*: (\d+)', N['r'](S+'status')) or [0, 0])[1])
for f, a in ((controls, ()), (watch, ('amp', amp, .001)), (watch, ('dapm', dapm, .002)), (watch, ('pcm', pcm, .002)), (watch, ('first samples taken', moving, .002)), (watch, ('period', lambda: re.findall(r'(?:period|buffer)_size: (\d+)', N['r'](S+'hw_params')), .02))): threading.Thread(target=f, args=a, daemon=True).start()
time.sleep(1); assert way == 'muted' or value(2)[0] <= 1 or not any(value(3)), 'the line output is open'
u = N['Unit']()
try:
    for i in range(int(n)):
        put('START', i); put('sound runs', N['launch'](game)); time.sleep(15); assert not loud, 'loud'; put('LEAVE', i); o = {}; u.end('leave', o); put('menu', o); N['settle'](False, {}); put('saved', i); time.sleep(float(os.environ.get('MENU', 10)))
finally:
    [os.kill(p, 15) for p in N['pids']('retroarch')]; time.sleep(.5); on = False; put('end', 0)
