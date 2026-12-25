"""Trials 2 and 3 on A, one watched start each, from memory. pt.py module | split-control | split
module: build 19's kernel, its plain early archive with the module test added (publish/pub.cpio.gz).
split-control: KERNEL-control-plain with 19's plain early archive. split: KERNEL-split-plain with the joined one.
Puts 19's plain files back on BIRD if K/R's are there (arms.py 'pack'). bird.arm=... names the image that was read."""
import json, os, re, subprocess, sys, time
from pathlib import Path
W = Path('$HOME/birdOS/kernel/work/device-lab/results/A-19')
mode = sys.argv[1]; number = int(sys.argv[2]) if len(sys.argv) > 2 else 0
PLAIN = Path('$HOME/birdOS/kernel/work/release-main/b19-final/files/boot')
sums = dict(line.split()[::-1] for line in (W/'split/SHA256SUMS').read_text().splitlines())
ARMS = {'module2': (None, W/'publish2/pub.cpio.gz', 400), 'module': (None, W/'publish/pub.cpio.gz', 400), 'split-control': (W/'split/KERNEL-control-plain', None, 90),
        'split': (W/'split/KERNEL-split-plain', W/'split/joined.cpio.gz', 90)}
kernel, initrd, limit = ARMS[mode]
os.environ.pop('APPEND', None); os.environ['LABEL'] = mode; sys.argv = ['arms.py', 'pack', '9']
source = (W/'arms.py').read_text(); cut = source.index('keep_crash_log()\ntrial.gate()')
# the swap and keep_crash_log, then bench, check, at_home and leave; not the lines that start anything
head = source[:cut] + source[source.index('bench = runpy'):source.index('good = True\nfor n')]
g = {'__name__': 'arms', '__file__': str(W/'arms.py')}; exec(compile(head, 'arms.py', 'exec'), g)
trial, release, sha256 = g['trial'], g['release'], g['hashlib'].sha256
if kernel: assert sha256(kernel.read_bytes()).hexdigest() == sums[kernel.name]
if mode == 'module2': assert sha256((W/'publish2/bird_publish.ko').read_bytes()).hexdigest().startswith('86d05419')
if mode == 'module': assert sha256((W/'publish/bird_publish.ko').read_bytes()).hexdigest().startswith('5c589e59')
_, disk, _ = trial.image(g['boot'], kernel, f'bird.arm={mode}', initrd)
path = f'{trial.IMAGE}.{mode}'
trial.ssh(f"mkdir -p {os.path.dirname(path)} && rm -f {path} && fallocate -l {len(disk)} {path}; dd of={path} bs=64k conv=notrunc 2>/dev/null && sync", disk)
trial.ssh('sync; echo 3 >/proc/sys/vm/drop_caches')
lba, sha = trial.ssh('python3 -', trial.EXTENT.replace(trial.IMAGE, path).encode()).split()
assert sha == sha256(disk).hexdigest()
payload = (g['L']/'payload/jump-lab.bin').read_bytes().replace(trial.LBA, b'bird_fat_lba=%08x' % int(lba))

g['at_home'](); g['keep_crash_log'](); state = trial.gate()
print('starting', mode, '| before it', state, flush=True)
old, _ = trial.jump(payload, g['module']); begin = time.time()
now = trial.wait(old, limit)
line = trial.ssh('cat /proc/cmdline').split()
if g['running']() != release or f'bird.arm={mode}' not in line:
    print(f"THE TRIAL DID NOT COME UP: {g['running']()} answered after {time.time() - begin:.0f} s. The newest crash record:", flush=True)
    g['at_home'](); g['keep_crash_log']()
    print(trial.ssh('cd /storage/bird-data/Bird/log && ls -t crash | head -3; head -c 4000 last-restart.txt', check=False))
    raise SystemExit(1)
out = W/f'{mode}-{number}'; out.mkdir()
try:
    trial.ssh(trial.FEEDER)
    print(f'up after {time.time() - begin:.0f} s', flush=True)
    for _ in range(60):
        ready = trial.ssh('ls /run/bird/application-contract-ready; pgrep bird-launcher; ! ls /run/bird/boot-failed', check=False)
        if 'application-contract-ready' in ready or 'boot-failed' in ready: break
        time.sleep(.5)
    time.sleep(20)
    with trial.fed():
        dmesg = trial.ssh('dmesg', check=False)
        (out/'trial.txt').write_text(dmesg + '\n' + trial.ssh('cat /run/bird/log/init; ps', check=False) + '\n')
        (out/'sample.json').write_text(json.dumps(g['bench']['collect_sample']('boot')) + '\n')
        done = subprocess.run([g['ROOT']/'bird-usb.sh', 'ssh', g['check']], capture_output=True, text=True, timeout=120)
    (W/f'{mode}-{number}.log').write_text(done.stdout + done.stderr)
    print('start check', 'passed' if done.returncode == 0 and 'application-contract-ready' in ready else 'FAILED')
    if mode.startswith('module'):
        lines = [l for l in dmesg.splitlines() if 'bird_publish' in l or 'bird-publish-run' in l]
        for verdict in ('PASS', 'TOO FEW', 'FAIL', 'control done'):
            print(verdict, sum(f'bird_publish: {verdict}' in l for l in lines))
        for l in [l for l in lines if ' took ' not in l][:14] + lines[-4:]: print(l)
    else:
        for l in dmesg.splitlines():
            if 'bird-late' in l: print(l)
    m = json.loads((out/'sample.json').read_text())['metrics']
    print(f"menu {m['usable']:.0f}, storage {m['storage_ready']:.0f}, apps {m['application_ready']:.0f} ms (one start, not a measurement)")
except BaseException:
    g['leave'](now, out); raise
g['leave'](now, out)
trial.ssh(f'rm -f {path}; sync', check=False)
print('home:', g['running']())
