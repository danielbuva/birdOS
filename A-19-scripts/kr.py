"""K against R on A: two kernels, everything else the same. kr.py prepare | watch K|R | run.
The early archive and BIRD files are arms.py's 'line' (build 19, early_warm=2, card-line; no folder-first, no
usefree). No driver_async_probe: both kernels have it built in. bird.arm=K|R only names the image that was read.
prepare: files on BIRD and both images on the card, nothing is started. watch: one start, named K-0 / R-0, not
counted. run: eight each, alternated, then the plain files back and one ordinary restart."""
import json, os, subprocess, sys
from pathlib import Path
W = Path('$HOME/birdOS/kernel/work/device-lab/results/A-19')
mode = sys.argv[1]; which = sys.argv[2:]
KERNELS = {'K': W/'reads/KERNEL-control', 'R': W/'reads/KERNEL-three-reads'}
sums = dict(line.split()[::-1] for line in (W/'reads/SHA256SUMS').read_text().splitlines())
os.environ.pop('APPEND', None); os.environ['LABEL'] = 'K'; sys.argv = ['arms.py', 'line', '9']
source = (W/'arms.py').read_text(); cut = source.index('keep_crash_log()\ntrial.gate()')
# the swap and keep_crash_log, then bench, check, at_home and leave; not the lines that start anything
head = source[:cut] + source[source.index('bench = runpy'):source.index('good = True\nfor n')]
g = {'__name__': 'arms', '__file__': str(W/'arms.py')}; exec(compile(head, 'arms.py', 'exec'), g)
trial, release, sha256 = g['trial'], g['release'], g['hashlib'].sha256
raw = (g['L']/'payload/jump-lab.bin').read_bytes()

def image_on_card(arm):
    """The arm's image on the card, written only if it is not there; the loader's payload that reads it."""
    kernel = KERNELS[arm]; assert sha256(kernel.read_bytes()).hexdigest() == sums[kernel.name]
    _, disk, _ = trial.image(g['boot'], kernel, f'bird.arm={arm}')
    path = f'{trial.IMAGE}.{arm}'
    if trial.ssh(f'sha256sum {path} 2>/dev/null', check=False).split()[:1] != [sha256(disk).hexdigest()]:
        trial.ssh(f"mkdir -p {os.path.dirname(path)} && rm -f {path} && fallocate -l {len(disk)} {path}; dd of={path} bs=64k conv=notrunc 2>/dev/null && sync", disk)
    trial.ssh('sync; echo 3 >/proc/sys/vm/drop_caches')    # the raw read back comes from the card
    lba, sha = trial.ssh('python3 -', trial.EXTENT.replace(trial.IMAGE, path).encode()).split()
    assert sha == sha256(disk).hexdigest(), arm
    print(f'image {arm}: {len(disk)} bytes at sector {lba}, read back from the card', flush=True)
    return raw.replace(trial.LBA, b'bird_fat_lba=%08x' % int(lba))

def start(arm, n, payload):
    g['at_home'](); g['keep_crash_log'](); state = trial.gate()
    old, _ = trial.jump(payload, g['module'])
    now = trial.wait(old, 60)
    line = trial.ssh('cat /proc/cmdline').split()
    if g['running']() != release or 'bird.trial=1' not in line or f'bird.arm={arm}' not in line:
        raise SystemExit(f"{arm}-{n}: {g['running']()} answered instead: the trial did not come up")
    out = W/f'{arm}-{n}'; out.mkdir()
    try:
        trial.ssh(trial.FEEDER)
        for _ in range(60):
            ready = trial.ssh('ls /run/bird/application-contract-ready; pgrep bird-launcher; ! ls /run/bird/boot-failed', check=False)
            if 'application-contract-ready' in ready or 'boot-failed' in ready: break
            time.sleep(.5)
        time.sleep(20)
        with trial.fed():
            (out/'trial.txt').write_text(trial.ssh('dmesg; cat /run/bird/log/init; ps', check=False) + '\n')
            (out/'card-line.txt').write_text(trial.ssh('cat /run/bird/card-line.txt', check=False) + '\n')
            (out/'sample.json').write_text(json.dumps(g['bench']['collect_sample']('boot')) + '\n')
            done = subprocess.run([g['ROOT']/'bird-usb.sh', 'ssh', g['check']], capture_output=True, text=True, timeout=120)
            if n == 0:    # watched starts only, after every measurement: the screen as the framebuffer holds it
                (out/'fb.txt').write_text(trial.ssh('cd /sys/class/graphics/fb0; cat virtual_size stride bits_per_pixel pan', check=False) + '\n')
                (out/'fb.raw').write_bytes(subprocess.run([g['ROOT']/'bird-usb.sh', 'ssh', 'cat /dev/fb0'], capture_output=True, timeout=60).stdout)
        (W/f'{arm}-{n}.log').write_text(done.stdout + done.stderr)
        good = done.returncode == 0 and 'application-contract-ready' in ready and len(ready.split()) >= 2
        m = json.loads((out/'sample.json').read_text())['metrics']
        full = 'fsck.fat skipped' not in (W/f'{arm}-{n}.log').read_text()
        print(f"{arm}-{n}: menu {m['usable']:.0f}, storage {m['storage_ready']:.0f}, apps {m['application_ready']:.0f} ms | "
              f"check {'RAN' if full else 'skipped'} | before it {state}", flush=True)
    except BaseException:
        g['leave'](now, out); raise
    clean = g['leave'](now, out)
    if not good or (not clean and not full):
        raise SystemExit(f'{arm}-{n}: STOPPED')
    errs = subprocess.run(['python3', '-B', W/'errs.py', f'{arm}-{n}'], capture_output=True, text=True, check=True).stdout.strip()
    if n and (full or errs != f'{arm}-{n} new error lines: none | refused or oops: none'):
        raise SystemExit(f'{arm}-{n}: STOPPED: {errs}{" | the card was checked in full" if full else ""}')

import time
if mode == 'prepare':
    g['keep_crash_log']()
    for arm in KERNELS: image_on_card(arm)
elif mode == 'watch':
    start(which[0], 0, image_on_card(which[0]))
elif mode == 'run':
    payloads = {arm: image_on_card(arm) for arm in KERNELS}
    for n in range(1, 9):
        for arm in ('K', 'R'):
            if not (W/f'{arm}-{n}').exists(): start(arm, n, payloads[arm])    # a stopped run goes on where it was
    # The end: trial images away, 19's plain files back, then one ordinary restart of 18 and the card's check.
    trial.ssh(f'rm -f {trial.IMAGE}.K {trial.IMAGE}.R; sync')
    subprocess.run(['python3', W/'arms.py', 'pack', '0'], check=True)
    old = trial.boot_id(); trial.ssh('systemctl --no-block start reboot.target', check=False); trial.wait(old, 90); g['at_home']()
    print(trial.ssh(g['AFTER'], check=False))
    done = subprocess.run([g['ROOT']/'bird-usb.sh', 'ssh', 'python3 -B - /dev/mmcblk0p2'], capture_output=True, text=True, timeout=300,
                          input=(g['ROOT'].parent/'.codex/worktrees/f19/birdOS/kernel/rocknix/provision/card_map.py').read_text())
    print('card check: rc', done.returncode, (done.stdout + done.stderr).strip()[:300] or 'no fault')
else:
    raise SystemExit(__doc__)
trial.ssh(f'rm -f {trial.IMAGE}; sync', check=False)
print('home:', g['running']())
