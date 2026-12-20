#!/usr/bin/env python3
"""Host half of the birdjump harness for B with Card B (README.md).

run.py OUT LABEL=PAYLOAD[,...] [--rounds N] [--normal]
Alternates the labelled payloads (ABBA ...) and, with --normal, an ordinary
restart through the card's own loader. Each boot is collected with
bird-bench boot-sample --clock into OUT/LABEL/boot.jsonl.
"""
import argparse, json, os, subprocess as sp, sys, time
from pathlib import Path

MAIN = Path(os.environ.get('BIRD_MAIN', Path.home() / 'birdOS'))
LAB = MAIN / 'kernel/work/device-lab'
KEY = LAB / 'usb-B/usb_ed25519'
HOSTS = LAB / 'usb-B/known_hosts'
OPTS = ['-i', str(KEY), '-o', 'IdentitiesOnly=yes', '-o', f'UserKnownHostsFile={HOSTS}',
        '-o', 'GlobalKnownHostsFile=/dev/null', '-o', 'StrictHostKeyChecking=yes',
        '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=3']
HERE = Path(__file__).resolve().parent

def ssh(cmd, check=True, timeout=60):
    # USB networking can drop a connection while the fresh boot settles:
    # retry connection failures (ssh exit 255) a few times before failing.
    for attempt in range(4):
        p = sp.run(['ssh', *OPTS, 'root@10.55.2.1', cmd], capture_output=True, text=True, timeout=timeout)
        if p.returncode != 255 or not check:
            break
        time.sleep(5)
    if check and p.returncode:
        raise SystemExit(f'ssh failed: {cmd}: {p.stdout} {p.stderr}')
    return p.stdout

def scp(*files):
    sp.run(['scp', '-q', *OPTS, *map(str, files), 'root@10.55.2.1:/run/birdjump/'], check=True, timeout=60)

def boot_id():
    try:
        return ssh('cat /proc/sys/kernel/random/boot_id', check=False, timeout=6).strip() or None
    except Exception:
        return None

def health():
    out = ssh('cat /sys/class/power_supply/battery/capacity /sys/class/power_supply/axp20x-usb/online '
              '/sys/class/power_supply/battery/voltage_now; cat /sys/class/thermal/thermal_zone*/temp | sort -n | tail -1')
    cap, usb, volt, temp = (int(x) for x in out.split())
    ok = cap >= 25 and usb == 1 and volt > 3500000 and temp < 55000
    return ok, dict(capacity=cap, usb=usb, voltage_uv=volt, max_temp_mc=temp)

def settle(previous, settle_s=15, timeout=120):
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        current = boot_id()
        if current and current != previous:
            up = float(ssh('cut -d" " -f1 /proc/uptime'))
            if up < settle_s:
                time.sleep(settle_s - up)
            # closed lid parks CPUs 1-3; give the suspend helper time
            for _ in range(30):
                if ssh('cat /sys/devices/system/cpu/online').strip() == '0':
                    return current
                time.sleep(2)
            raise SystemExit('secondary CPUs stayed online')
        time.sleep(1)
    raise SystemExit('no new boot')

def sample(dest):
    dest.mkdir(parents=True, exist_ok=True)
    sp.run([sys.executable, str(LAB / 'lab.py'), 'B', 'bench', 'boot-sample', '--clock', '--out', str(dest)],
           check=True, cwd=MAIN, stdout=sp.DEVNULL, timeout=120)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('out', type=Path)
    ap.add_argument('arms', nargs='+', help='LABEL=PAYLOAD or LABEL=normal')
    ap.add_argument('--rounds', type=int, default=5)
    a = ap.parse_args()
    a.out = a.out.resolve()
    arms = [x.split('=', 1) for x in a.arms]
    module = Path(os.environ.get('BIRDJUMP_KO', HERE / 'birdjump.ko'))
    if not module.is_file():
        raise SystemExit(f'no module: {module} (set BIRDJUMP_KO)')
    for label, payload in arms:
        # Stock U-Boot stops the watchdog half way through init_r. Without
        # this patch a failed candidate waits at its prompt for ever.
        if payload != 'normal' and b'bird-harness-watchdog-kept' not in Path(payload).read_bytes():
            raise SystemExit(f'{label}: payload built without harness-watchdog.patch')
    log = (a.out / 'trials.jsonl'); a.out.mkdir(parents=True, exist_ok=True)
    prev = boot_id()
    if not prev:
        raise SystemExit('device unreachable')
    for r in range(a.rounds):
        order = arms if r % 2 == 0 else arms[::-1]
        for label, payload in order:
            ok, h = health()
            if not ok:
                raise SystemExit(f'health stop: {h}')
            if payload == 'normal':
                ssh('systemctl --no-block start reboot.target', check=False)
            else:
                ssh('mkdir -p /run/birdjump')
                scp(module, payload, HERE / 'device.sh')
                p = sp.run(['ssh', *OPTS, 'root@10.55.2.1', f'sh /run/birdjump/device.sh {Path(payload).name}'],
                           capture_output=True, text=True, timeout=60)
                if 'staged at' not in p.stdout:
                    raise SystemExit(f'device.sh refused: {p.stdout} {p.stderr}')
            t = time.time()
            cur = settle(prev)
            extra = {}
            for prop in ('jump', 'jump-detail', 'stream', 'soak', 'place', 'cmds', 'sd', 'fail', 'cpu', 'safe'):
                v = ssh(f'od -v -An -tx1 /proc/device-tree/chosen/bird,boot-{prop} 2>/dev/null | tr -d " \\n"',
                        check=False).strip()
                extra[prop] = v or None
            # Unfinished-start count left by patches/safe.patch, 0 after a good start.
            extra['safe_word'] = ssh('devmem 0x07000118', check=False).strip()
            # Where Linux itself says it runs, independent of the loader's record.
            extra['kernel_phys'] = ssh("awk '/Kernel code/ {print $1}' /proc/iomem", check=False).strip()
            # Counter readings from an instrumented lab kernel, if it printed them.
            extra['early'] = ssh("dmesg | sed -n 's/.*bird-early: *//p'", check=False).strip() or None
            # Diagnostic string property (patches/rdm-detail.patch), if present.
            extra['rdm'] = ssh('cat /proc/device-tree/chosen/bird,boot-rdm 2>/dev/null | tr -d "\\0"',
                               check=False).strip() or None
            sample(a.out / label)
            rec = dict(round=r, label=label, payload=payload, previous=prev, boot_id=cur, host_time=t,
                       **extra, **h)
            with log.open('a') as f:
                f.write(json.dumps(rec) + '\n')
            print(json.dumps(rec), flush=True)
            prev = cur

if __name__ == '__main__':
    main()
