"""On the unit, from /run/bird-lab, shadow.sh on (run.sh's step "closing" does all of this).
  closing.py make                 three ports of our own, ZZTEST, that differ in what runs beside the game, as PortMaster's do
  closing.py run OUT KIND ARM N   N times: start it, leave with Select + Start, and look whether its save, the script's own
                                  last steps, its log and the mounts are whole, and how long the menu took
  closing.py away                 their folder and scripts are gone"""
import os, shutil, sys

PORTS = '/storage/roms/Ports/'
HOME = PORTS + 'zztest/'
# map1 and map2 start gptokeyb and gptokeyb2, but are not called so: PortMaster's own ending kills everything with gptokeyb in its command line, this test too.
KINDS = {'tee': '', 'map1': '$GPTOKEYB "zzgame" -c "$GAMEDIR/keys.gptk" &', 'map2': '$GPTOKEYB2 "zzgame" -c "$GAMEDIR/keys.gptk" > /dev/null 2>&1 &'}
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
./zzgame "$(cat number)"
cp save.bin copied.bin
umount /tmp/zztest-mount
echo "script ended" >> notes.txt
pm_finish
'''


def make():
    os.makedirs(HOME, exist_ok=True)
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'zzgame'), HOME)
    open(HOME + 'keys.gptk', 'w').write('back = esc\nstart = enter\na = z\nb = x\n')
    open(HOME + 'number', 'w').write('0')
    for kind, mapper in KINDS.items():
        open(f'{PORTS}ZZTEST-{kind}.sh', 'w').write(SCRIPT.replace('MAPPER', mapper))
        os.chmod(f'{PORTS}ZZTEST-{kind}.sh', 0o755)


def away():
    os.system('umount /tmp/zztest-mount 2>/dev/null')
    for kind in KINDS:
        if os.path.exists(f'{PORTS}ZZTEST-{kind}.sh'):
            os.unlink(f'{PORTS}ZZTEST-{kind}.sh')
    shutil.rmtree(HOME, ignore_errors=True)


def text(name):
    try:
        return open(HOME + name, 'rb').read()
    except OSError:
        return b''


def main_run(out, kind, arm, n):
    here = os.path.dirname(os.path.abspath(__file__)) + '/'
    sys.argv = [here + 'drive.py', 'nothing']
    drive = {'__file__': here + 'drive.py', '__name__': 'drive'}
    exec(compile(open(here + 'drive.py').read(), 'drive.py', 'exec'), drive)
    import json, time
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
        key(314, 1); time.sleep(.1); key(315, 1); t = now(); time.sleep(.1); key(315, 0); key(314, 0)
        wait(menu, 40, 'no menu')
        usable = round((os.stat(drive['MARKER']).st_mtime - time.time() + now() - t) * 1000)
        wait(lambda: not busy() and not claims(), 60, 'the port stayed')
        watch.join(5); watch.go = False; watch.join(1)
        want = b''.join(f'{number} piece {k}\n'.encode() * 2000 for k in range(10))
        notes = text('notes.txt').decode()
        row = dict(kind=kind, arm=arm, n=i, menu_ms=usable, save_whole=text('save.bin') == want,
                   script_went_on='script ended' in notes and text('copied.bin') == want, log_whole=b'saved ' + number.encode() in text('log.txt'),
                   mounts_same=mounts() == before, notes=notes.split('\n')[:-1],
                   group=[(round((x - t) * 1000), names) for x, names in watch.seen])
        print(json.dumps(row), file=open(out, 'a'), flush=True)
        print(json.dumps({k: v for k, v in row.items() if k not in ('group', 'notes')}), flush=True)
        time.sleep(2)


if sys.argv[1] == 'make': make()
elif sys.argv[1] == 'away': away()
elif sys.argv[1] == 'run': main_run(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]))
