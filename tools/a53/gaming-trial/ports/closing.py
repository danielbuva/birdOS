"""On the unit, from /run/bird-lab, shadow.sh on (run.sh's step "closing" does all of this).
  closing.py make                 three ports of our own, ZZTEST, that differ in what runs beside the game, as PortMaster's do. A fourth, net,
                                  runs on PortMaster's .NET if zznet.dll and zznet.runtimeconfig.json lie here (dotnet build -c Release -o OUT)
  closing.py run OUT KIND ARM N   N times: start it, leave with Select + Start, and look whether its save, the script's own
                                  last steps, its log and the mounts are whole, and how long the menu took
  closing.py while OUT            the menu first, on the port the menu stands on: what a person does while it still closes. The same port chosen at once, the
                                  buttons pressed again, the lid closed, the program that waits for it killed, and a port that hangs
  closing.py loop OUT KIND        the port that the menu stands on has a sound thread that never sleeps, on the first core and then on the third: the lid,
                                  Select + Start and the save. The thread ends by itself after a minute
  closing.py away                 their folder and scripts are gone"""
import os, shutil, sys

PORTS = '/storage/roms/Ports/'
HOME = PORTS + 'zztest/'
# map1 and map2 start gptokeyb and gptokeyb2, but are not called so: PortMaster's own ending kills everything with gptokeyb in its command line, this test too.
KINDS = {'tee': '', 'map1': '$GPTOKEYB "zzgame" -c "$GAMEDIR/keys.gptk" &', 'map2': '$GPTOKEYB2 "zzgame" -c "$GAMEDIR/keys.gptk" > /dev/null 2>&1 &',
         'net': 'mkdir -p /tmp/zztest-net; mount $controlfolder/libs/dotnet-8.0.12.squashfs /tmp/zztest-net; export PATH="/tmp/zztest-net:$PATH"\n$GPTOKEYB "dotnet" -c "$GAMEDIR/keys.gptk" &'}
NET = 'zznet.dll', 'zznet.runtimeconfig.json'
SCRIPT = '''#!/bin/bash
XDG_DATA_HOME=${XDG_DATA_HOME:-$HOME/.local/share}
if [ -d "/opt/system/Tools/PortMaster/" ]; then controlfolder="/opt/system/Tools/PortMaster"
elif [ -d "/opt/tools/PortMaster/" ]; then controlfolder="/opt/tools/PortMaster"
elif [ -d "$XDG_DATA_HOME/PortMaster/" ]; then controlfolder="$XDG_DATA_HOME/PortMaster"
else controlfolder="/roms/ports/PortMaster"; fi
source $controlfolder/control.txt
[ -f "${controlfolder}/mod_${CFW_NAME}.txt" ] && source "${controlfolder}/mod_${CFW_NAME}.txt"
get_controls
GAMEDIR=/$directory/ports/zztest
cd "$GAMEDIR"
> "$GAMEDIR/log.txt" && exec > >(tee "$GAMEDIR/log.txt") 2>&1
mkdir -p /tmp/zztest-mount; mount -t tmpfs zztest /tmp/zztest-mount
MAPPER
GAME "$(cat number)"
cp save.bin copied.bin
umount /tmp/zztest-mount
[ ! -d /tmp/zztest-net ] || umount /tmp/zztest-net
echo "script ended" >> notes.txt
pm_finish
'''


def make():
    os.makedirs(HOME, exist_ok=True)
    here = os.path.dirname(os.path.abspath(__file__)) + '/'
    shutil.copy(here + 'zzgame', HOME)
    net = all(os.path.exists(here + name) for name in NET)
    for name in NET if net else ():
        shutil.copy(here + name, HOME)
    open(HOME + 'keys.gptk', 'w').write('back = esc\nstart = enter\na = z\nb = x\n')
    open(HOME + 'number', 'w').write('0')
    open(HOME + 'pieces', 'w').write('10')
    for kind, mapper in KINDS.items():
        if kind == 'net' and not net:
            continue
        game = 'dotnet zznet.dll' if kind == 'net' else './zzgame'
        open(f'{PORTS}ZZTEST-{kind}.sh', 'w').write(SCRIPT.replace('MAPPER', mapper).replace('GAME "', game + ' "'))
        os.chmod(f'{PORTS}ZZTEST-{kind}.sh', 0o755)


def away():
    os.system('umount /tmp/zztest-mount 2>/dev/null; umount /tmp/zztest-net 2>/dev/null')
    for kind in KINDS:
        if os.path.exists(f'{PORTS}ZZTEST-{kind}.sh'):
            os.unlink(f'{PORTS}ZZTEST-{kind}.sh')
    shutil.rmtree(HOME, ignore_errors=True)


def text(name):
    try:
        return open(HOME + name, 'rb').read()
    except OSError:
        return b''


def drive_py():
    here = os.path.dirname(os.path.abspath(__file__)) + '/'
    sys.argv = [here + 'drive.py', 'nothing']
    drive = {'__file__': here + 'drive.py', '__name__': 'drive'}
    exec(compile(open(here + 'drive.py').read(), 'drive.py', 'exec'), drive)
    return drive


CLOSING = '/run/bird/content-runner-closing.state'


def meanwhile(out, kind='tee', loop=False):
    import json, subprocess, time
    drive = drive_py()
    wait, busy, claims, menu, now, key, tap = (drive[k] for k in ('wait', 'busy', 'claims', 'menu', 'now', 'key', 'tap'))
    whole = lambda number, pieces: text('save.bin') == b''.join(f'{number} piece {k}\n'.encode() * 2000 for k in range(pieces))
    marker = lambda: os.stat(drive['MARKER']).st_mtime_ns if os.path.exists(drive['MARKER']) else 0
    power = '/sys/class/backlight/backlight/bl_power'

    def begin(number, pieces):
        wait(lambda: not busy() and not claims() and menu(), 60, 'something is open')
        for name in ('notes.txt', 'save.new', 'save.bin', 'log.txt', 'copied.bin'):
            if os.path.exists(HOME + name):
                os.unlink(HOME + name)
        open(HOME + 'number', 'w').write(number)
        open(HOME + 'pieces', 'w').write(str(pieces))
        tap(305)
        wait(lambda: f'{number} runs'.encode() in text('notes.txt'), 60, 'the port did not start')
        time.sleep(3)

    def chord():
        key(314, 1); time.sleep(.1); key(315, 1); t = now(); time.sleep(.1); key(315, 0); key(314, 0)
        return t

    def left(pieces):  # until the menu works
        old = marker(); t = chord(); wait(lambda: menu() and marker() > old, 20, 'no menu')
        usable = round((marker() / 1e9 - time.time() + now() - t) * 1000)
        assert os.path.exists(CLOSING), 'it did not close behind the menu'
        return t, usable

    def say(what, **more):
        row = dict(what=what, notes=text('notes.txt').decode().split('\n')[:-1], **more)
        print(json.dumps(row), file=open(out, 'a'), flush=True)
        print(json.dumps(row), flush=True)

    def lid(t, seconds):  # its program and not the switch, watched meanwhile
        shut, seen = subprocess.Popen(['/usr/bin/bird-standby', 'native', 'lid', 'close']), []
        while now() - t < seconds:
            row = (open(power).read().strip(), open('/sys/devices/system/cpu/online').read().strip(), os.path.exists(CLOSING))
            if not seen or seen[-1][1:] != list(row):
                seen.append([round((now() - t) * 1000), *row])
            time.sleep(.01)
        subprocess.run(['/usr/bin/bird-standby', 'native', 'lid', 'open'], timeout=20)
        shut.wait(20)
        return seen

    if loop:
        ticks = lambda pid: max(sum(map(int, open(f'/proc/{pid}/task/{t}/stat').read().rsplit(')', 1)[1].split()[11:13])) for t in os.listdir(f'/proc/{pid}/task'))
        try:
            for core in (0, 2):
                open(HOME + 'loop', 'w').write(str(core))
                begin(f'loop-{core}', 10)
                pid = int(text('notes.txt').split()[-1])
                before, t = ticks(pid), now()
                time.sleep(2)
                takes = round((ticks(pid) - before) / (now() - t))   # ticks are 10 ms, so this is percent of a core
                seen = lid(now(), 4)
                time.sleep(1)
                lit = open(power).read().strip()
                old = marker(); t = chord(); wait(lambda: menu() and marker() > old, 40, 'no menu')
                usable = round((marker() / 1e9 - time.time() + now() - t) * 1000); behind = os.path.exists(CLOSING)
                wait(lambda: not busy() and not claims(), 60, 'the port stayed')
                say(f'a sound thread that never sleeps, core {core}', takes=takes, lid=seen, lit_after=lit, menu_ms=usable, behind=behind,
                    gone_ms=round((now() - t) * 1000), save_whole=whole(f'loop-{core}', 10))
                time.sleep(3)
        finally:
            os.unlink(HOME + 'loop')
        return
    # 1. The same port at once. It has to wait for the save, and then find it.
    begin('one', 20)
    t, usable = left(20)
    open(HOME + 'number', 'w').write('two')
    tap(305)
    wait(lambda: b'two runs' in text('notes.txt'), 60, 'the same port did not start again')
    say('the same port at once', menu_ms=usable, second_ms=round((now() - t) * 1000), save_whole=whole('one', 20))
    time.sleep(3)
    # 2. The buttons again, in the menu.
    t, usable = left(20)
    chord(); chord()
    old = marker()
    wait(lambda: not busy() and not claims(), 60, 'the port stayed')
    say('the buttons again', menu_ms=usable, gone_ms=round((now() - t) * 1000), save_whole=whole('two', 20), menu_stayed=marker() == old and bool(menu()))
    drive['recent'](f'ports/ZZTEST-{kind}.sh')   # in the menu the buttons open the page with the game's options
    # 3. The lid, by its program and not by the switch.
    begin('three', 30)
    t, usable = left(30)
    seen = lid(t, 9)
    say('the lid', menu_ms=usable, screen_cores_closing=seen, save_whole=whole('three', 30), after=[open(power).read().strip(), open('/sys/devices/system/cpu/online').read().strip()])
    time.sleep(3)
    # 4. Whoever waits for it dies. The next choice takes over.
    begin('four', 30)
    t, usable = left(30)
    lock = [l.split()[4] for l in open('/proc/locks') if l.split()[5].split(':')[2] == str(os.stat(CLOSING).st_ino)]
    assert len(lock) == 1 and 'bird-scope' in open(f'/proc/{lock[0]}/comm').read(), lock
    os.kill(int(lock[0]), 9)
    open(HOME + 'number', 'w').write('five')
    tap(305)
    wait(lambda: b'five runs' in text('notes.txt'), 60, 'the next port did not start')
    say('its keeper killed', menu_ms=usable, second_ms=round((now() - t) * 1000), save_whole=whole('four', 30))
    open(HOME + 'pieces', 'w').write('10')
    time.sleep(3)
    left(10)
    wait(lambda: not busy() and not claims(), 60, 'the port stayed')
    # 5. It hangs and hears nothing. Four seconds, then it is ended. The menu is there meanwhile.
    begin('six', 10)
    game = int(text('notes.txt').split()[3])
    os.kill(game, 19)
    t, usable = left(10)
    old = marker()
    wait(lambda: not busy() and not claims(), 60, 'the port stayed')
    say('it hangs', menu_ms=usable, gone_ms=round((now() - t) * 1000), game_gone=not os.path.exists(f'/proc/{game}'), menu_stayed=marker() == old and bool(menu()))


def main_run(out, kind, arm, n):
    import json, time
    drive = drive_py()
    wait, busy, claims, menu, now, key = (drive[k] for k in ('wait', 'busy', 'claims', 'menu', 'now', 'key'))
    mounts = lambda: sorted(' '.join(l.split()[:3]) for l in open('/proc/mounts'))
    for i in range(n):
        number = f'{arm}-{kind}-{i}-{int(time.time())}'
        open(HOME + 'number', 'w').write(number)
        for name in ('notes.txt', 'save.new', 'log.txt', 'copied.bin'):
            if os.path.exists(HOME + name):
                os.unlink(HOME + name)
        wait(lambda: not busy() and not claims() and menu(), 60, 'something is open')
        os.system('umount /tmp/zztest-mount 2>/dev/null')   # an old way of closing leaves it
        before = mounts()
        drive['tap'](305)
        wait(lambda: b'runs' in text('notes.txt'), 60, 'the port did not start')
        time.sleep(4)
        pid = text('notes.txt').split()[3].decode()
        group = [l.split('::')[-1].strip() for l in open(f'/proc/{pid}/cgroup') if '::' in l][0]
        watch = drive['Group']('/sys/fs/cgroup' + group + '/cgroup.procs')
        watch.start()
        time.sleep(.05)
        old = os.stat(drive['MARKER']).st_mtime_ns if os.path.exists(drive['MARKER']) else 0
        key(314, 1); time.sleep(.1); key(315, 1); t = now(); time.sleep(.1); key(315, 0); key(314, 0)
        wait(lambda: menu() and os.path.exists(drive['MARKER']) and os.stat(drive['MARKER']).st_mtime_ns > old, 40, 'no menu')
        behind = os.path.exists(CLOSING)
        usable = round((os.stat(drive['MARKER']).st_mtime - time.time() + now() - t) * 1000)
        wait(lambda: not busy() and not claims(), 60, 'the port stayed')
        gone = round((now() - t) * 1000)
        watch.join(5); watch.go = False; watch.join(1)
        want = b''.join(f'{number} piece {k}\n'.encode() * 2000 for k in range(10))
        notes = text('notes.txt').decode()
        row = dict(kind=kind, arm=arm, n=i, menu_ms=usable, gone_ms=gone, behind=behind, save_whole=text('save.bin') == want,
                   script_went_on='script ended' in notes and text('copied.bin') == want, log_whole=b'saved ' + number.encode() in text('log.txt'),
                   mounts_same=mounts() == before, notes=notes.split('\n')[:-1],
                   group=[(round((x - t) * 1000), names) for x, names in watch.seen])
        print(json.dumps(row), file=open(out, 'a'), flush=True)
        print(json.dumps({k: v for k, v in row.items() if k not in ('group', 'notes')}), flush=True)
        time.sleep(2)


if sys.argv[1] == 'make': make()
elif sys.argv[1] == 'away': away()
elif sys.argv[1] == 'loop': meanwhile(*sys.argv[2:], loop=True)
elif sys.argv[1] == 'while':
    try: meanwhile(*sys.argv[2:])
    finally: open(HOME + 'pieces', 'w').write('10')   # also when a part fails: the runs after it count on ten
elif sys.argv[1] == 'run': main_run(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]))
