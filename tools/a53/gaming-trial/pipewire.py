# On the unit, detached: python3 -B pipewire.py OUT ARM...   ARM is I (installed) or T (trial, from /storage/pw). docs/PIPEWIRE_UPDATE.md's table, one JSON line per arm.
# The first I and the first T also play the heavy game for five minutes with four busy loops in the last one, and open a stream from each kind of program.
import glob, json, os, re, signal, subprocess as sp, sys, time
sys.path.insert(0, '/run/bird-lab'); L = '/run/bird-lab/'; P = '/run/bird/'; REC = P+'content-session.pid'; PCM = '/proc/asound/card0/pcm0p/sub0/status'
E = dict(os.environ, XDG_RUNTIME_DIR='/var/run/0-runtime-dir', PIPEWIRE_RUNTIME_DIR='/var/run/0-runtime-dir'); out = open(sys.argv[1], 'a', buffering=1); MARK = '/run/bird-pipewire-trial'
signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))
def r(p):
    try: return open(p, errors='replace').read().strip()
    except OSError: return ''
def sh(c, t=20):
    try: return sp.run(c, shell=True, env=E, capture_output=True, text=True, timeout=t).stdout.strip()
    except sp.TimeoutExpired: return 'timeout'
def gate():
    t = max(int(r(f'/sys/class/thermal/thermal_zone{i}/temp') or 99999) for i in range(4)); assert t < 85000 and int(r('/sys/class/power_supply/battery/capacity') or 0) >= 20, 'gate'; return t
def daemon(): return [p[6:] for p in glob.glob('/proc/[0-9]*') if r(p+'/comm') == 'pipewire']
def cpu(p): f = r(f'/proc/{p}/stat').rsplit(')', 1)[1].split(); return (int(f[11])+int(f[12]))/os.sysconf('SC_CLK_TCK')
def pss(p): m = re.search(r'^Pss:\s+(\d+)', r(f'/proc/{p}/smaps_rollup'), re.M); return int(m[1]) if m else None
def sink(): return sh('pactl get-default-sink; pactl get-sink-volume @DEFAULT_SINK@ | head -n1; pactl get-sink-mute @DEFAULT_SINK@')
def launch(rel):
    gate(); t = time.monotonic()
    while 'RUNNING' in r(PCM) and time.monotonic()-t < 15: time.sleep(.05)
    was = r(PCM).split('\n')[0]; assert not os.path.exists(REC)
    for n, x in (('bird-launch-request', f'1\nx\nG\n/storage/roms/{rel}\n'), ('bird-launch-action', '10\n')): open(P+n+'.lab', 'w').write(x); os.rename(P+n+'.lab', P+n)
    e = r(P+'initramfs-launcher.pid'); t = time.monotonic()
    if e and 'bird-launcher' in r(f'/proc/{e}/comm'): os.kill(int(e), signal.SIGTERM)
    else: sp.run(['systemctl', 'restart', 'essway'], timeout=20)
    while 'RUNNING' not in r(PCM): assert time.monotonic()-t < 25, 'no sound'; time.sleep(.002)
    a = (time.monotonic()-t)*1000
    while not re.search('^control_group=/', r(REC), re.M): assert time.monotonic()-t < 25, 'no session'; time.sleep(.01)
    return round(a), was
def leave():
    u, i = (re.search('^%s=(.*)' % k, r(REC), re.M)[1] for k in ('unit', 'invocation_id')); sp.run(['bird-scope', 'stop', u, i], capture_output=True, timeout=30); t = time.monotonic()
    while (os.path.exists(REC) or glob.glob(P+'content-runner-*.state')) and time.monotonic()-t < 25: time.sleep(.03)
    while (glob.glob(P+'unsaved-*') or glob.glob(P+'done-*')) and time.monotonic()-t < 60: time.sleep(.05)
    time.sleep(3)
def streams(): return re.findall(r'(?:application\.name|application\.process\.binary) = "(.*)"', sh('pactl list sink-inputs'))
def arm(a, first):
    o = dict(arm=a); d0 = daemon(); on = os.path.exists(MARK)
    if (a == 'T') != on:
        t = time.monotonic(); o['switch'] = sh(f'sh /storage/pw/pipewire-trial.sh {"on" if a == "T" else "off"} 2>&1')
        while not (daemon() and daemon() != d0 and 'alsa_output' in sink()): assert time.monotonic()-t < 20, 'no speaker'; time.sleep(.05)
        o['speaker_ms'] = round((time.monotonic()-t)*1000)
    time.sleep(10); o['sink'] = sink(); o['version'] = sh('pipewire --version | tail -n1'); time.sleep(20); p = daemon(); o['pids'] = p; o['pss'] = [pss(x) for x in p]
    launch('GB/KirbysDreamLand.gb'); time.sleep(4); leave(); o['sound_ms'] = []
    for n in range(3):
        o['sound_ms'].append(launch('GB/KirbysDreamLand.gb')); time.sleep(5)
        if n == 2: c = cpu(p[0]); time.sleep(60); o['cpu_s_per_min'] = round(cpu(p[0])-c, 2); o['streams'] = streams()
        leave()
    if first:
        # Both arms start the game from power-on and get its own demo.
        for f in glob.glob(f'/storage/bird-data/States/*/{HEAVY}/*.state.auto*'): os.unlink(f)
        launch(HEAVY); time.sleep(15); p = daemon(); c = cpu(p[0])
        q = sp.Popen([L+'dry-sound', '--presses', '0', '--settle', '0', '--listen', '300'], env=dict(E, ANY='1'), stdout=sp.PIPE, stderr=sp.STDOUT, text=True); time.sleep(240)
        b = [sp.Popen(['sh', '-c', 'while :; do :; done']) for _ in range(4)]
        try: o['heavy'] = q.communicate(timeout=100)[0].strip()[-700:]
        finally: [x.kill() for x in b]; [x.wait() for x in b]
        o['heavy_cpu'] = round(cpu(p[0])-c, 2); o['heavy_game'] = r(L+'speed.txt').splitlines()[-40:]; o['heavy_mC'] = gate(); leave(); o['same_daemon'] = daemon() == p
        o['open'] = {}
        for k, g in (('psp', 'PSP/WipeoutPulse.cso'), ('ds', 'NDS/MarioKartDS.nds')): launch(g); time.sleep(8); o['open'][k] = streams(); leave()
        w = L+'tone.wav'
        import wave, math, array
        with wave.open(w, 'wb') as f: f.setnchannels(2); f.setsampwidth(2); f.setframerate(48000); f.writeframes(array.array('h', [int(900*math.sin(i//2*.0576)) for i in range(48000*2*8)]).tobytes())
        for k, c in (('mpv', ['mpv', '--no-video', '--no-config', '--really-quiet', w]), ('sdl', [L+'press-sdl', '48000', '0'])):
            m = sp.Popen(c, env=dict(E, HOME='/storage', SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='pulseaudio'), stdout=sp.DEVNULL, stderr=sp.DEVNULL); time.sleep(4); o['open'][k] = streams(); m.terminate(); m.wait(10)
        os.unlink(w)
    o['log'] = [l[-160:] for l in sh('cat /var/log/messages /run/bird/log/* /storage/bird-data/Bird/log/*pipewire* 2>/dev/null | grep -i pipewire | grep -iE "xrun|error|underrun|fail" | tail -n 12').splitlines()]
    return o
HEAVY = os.environ.get('HEAVY', 'DREAMCAST/CrazyTaxi.chd'); seen = set()
try:
    for a in sys.argv[2:]:
        try: x = arm(a, a not in seen)
        except Exception as e:
            x = dict(arm=a, error=repr(e))
            if os.path.exists(REC): leave()
        seen.add(a); out.write(json.dumps(x)+'\n')
finally:
    if os.path.exists(MARK): sh('sh /storage/pw/pipewire-trial.sh off')
    out.write('DONE\n')
