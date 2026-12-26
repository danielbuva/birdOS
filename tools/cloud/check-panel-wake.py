#!/usr/bin/env python3
"""Start a kernel built with panel_early=1 on the emulated RG34XX-SP and judge
what its panel driver does on the panel's own bus.

    check-panel-wake.py QEMU IMAGE DTB REVISED_DTB

QEMU is qemu-system-aarch64 8.2.2 with h700-qemu.patch. Its panel records
supply, reset, wake, picture and a sum of all commands, and calls out a broken rule: a
reset that is too short, a command too soon after it, a picture while asleep.
Checks the early wake, the old order on the same kernel, the trial waits, from
the start and set while it runs, a panel the loader woke, and that each
switches off and on again. The times are
emulated. They rank two orders of work and are not device latency.
Needs aarch64-linux-gnu-gcc (or CC), cpio, dtc and fdtput.
"""
import gzip
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
import time

CMDLINE = ('quiet fbcon=map:1 vt.global_cursor_default=0 panic=5 '
           'pty.legacy_count=0 8250.nr_uarts=2 ')
INIT = r'''
#include <fcntl.h>
#include <linux/fb.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/klog.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

/* "trial=5,20,-1,20": what root sets on a running system before the screen comes on again. */
static void trial(void)
{
    static const char *const names[] = { "reset_ms", "init_ms", "wake_ms", "light_ms" };
    char line[1024] = "", path[80];
    int ms[4];
    mkdir("/proc", 0755);
    mkdir("/sys", 0755);
    mount("proc", "/proc", "proc", 0, 0);
    mount("sysfs", "/sys", "sysfs", 0, 0);
    int fd = open("/proc/cmdline", O_RDONLY);
    if (read(fd, line, sizeof line - 1) < 0) return;
    char *set = strstr(line, " trial=");
    if (!set || sscanf(set, " trial=%d,%d,%d,%d", ms, ms + 1, ms + 2, ms + 3) != 4) return;
    for (int i = 0; i < 4; i++) {
        snprintf(path, sizeof path, "/sys/module/panel_mipi/parameters/%s", names[i]);
        fd = open(path, O_WRONLY);
        int bad = fd < 0 || dprintf(fd, "%d", ms[i]) < 0;
        printf("%s %s\n", bad ? "not set" : "set", names[i]);
        close(fd);
    }
}

static double now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

int main(void)
{
    static char log[1 << 20];
    mkdir("/dev", 0755);
    mount("devtmpfs", "/dev", "devtmpfs", 0, 0);
    int tty = open("/dev/ttyS0", O_RDWR);
    dup2(tty, 1);
    int fb = open("/dev/fb0", O_RDWR);
    sleep(2);
    printf("off %d\n", ioctl(fb, FBIOBLANK, FB_BLANK_POWERDOWN));
    trial();
    usleep(300000);
    double from = now();
    int on = ioctl(fb, FBIOBLANK, FB_BLANK_UNBLANK);
    printf("on %d after %.0f ms\n", on, now() - from);
    usleep(700000);
    int n = klogctl(3, log, sizeof log);
    fwrite(log, 1, n > 0 ? n : 0, stdout);
    puts("\nEND");
    fflush(stdout);
    pause();
}
'''
AWAKE_MS = 250


def boot(qemu, image, dtb, work, options, awake):
    out, trace = work / 'console', work / 'panel'
    out.unlink(missing_ok=True)
    trace.unlink(missing_ok=True)
    env = {**os.environ, 'H700_SLOW': '5', 'H700_PANEL': str(trace)}
    if awake:
        env['H700_PANEL_AWAKE'] = '1'
    guest = subprocess.Popen(
        [qemu, '-M', 'h700', '-m', '2G', '-display', 'none', '-monitor', 'none',
         '-serial', f'file:{out}', '-kernel', image, '-dtb', dtb,
         '-initrd', work / 'initrd', '-append', CMDLINE + options,
         '-drive', f'if=sd,index=0,format=raw,file={work / "card"}'],
        env=env, stdin=subprocess.DEVNULL)
    try:
        end = time.monotonic() + 90
        text = ''
        while time.monotonic() < end and guest.poll() is None:
            text = out.read_text(errors='replace').replace('\r', '') if out.exists() else ''
            if '\nEND' in text:
                break
            time.sleep(0.1)
        else:
            sys.exit(f'no end within 90 s\n{text[-2000:]}')
    finally:
        guest.kill()
        guest.wait()
    steps = [(float(at), what) for at, what in
             (line.split(' ', 1) for line in trace.read_text().splitlines())]
    return text, steps


def when(steps, what, nth=0):
    return [at for at, said in steps if said.startswith(what)][nth]


def judge(name, text, steps, awake, wait, light):
    """The rules every case keeps. Returns its times in emulated ms."""
    said = [what for _, what in steps]
    bad = [what for what in said if what.startswith('BAD')]
    if awake and bad[:1] == []:
        # The loader's panel is not touched before the first picture.
        first = said.index(next(s for s in said if s.startswith('picture on')))
        if first:
            bad.append(f'before the first picture: {said[:first]}')
    # The original panel's file ends with a wake of its own and the driver
    # sends another, the revised one's does not.
    # Every wake after a reset must send the same commands.
    wakes = [s for s in said if s.startswith('wake')]
    pictures = [s for s in said if s.startswith('picture on')]
    if len(pictures) != 2 or len(wakes) != len(set(wakes)) * (2 - awake) or not wakes:
        bad.append(f'{wakes} {pictures}')
    for picture in pictures[awake:]:
        # Less one tick of the kernel's clock (300 a second), which a busy computer hands to the
        # guest late. The driver from before these waits comes out short here as well.
        if float(picture.split()[2]) < wait - 3.4:
            bad.append(picture)
    status = re.search(r'panel-mipi.*woke (-?\d+) ms.*power mode (\w+) \((-?\d+)\), self-test (\w+)', text)
    if not status or status[2] != '9c' or status[4] != 'c0':
        bad.append(f'status {status and status[0]}')
    if f' waits 120 and {light} ms' not in text and 'trial waits' not in name:
        bad.append(f'not the wait before the light: {light}')
    if awake and status and int(status[1]) != -AWAKE_MS:
        bad.append(status[0])
    if 'trial=' in name and text.count('\nset ') != 4:
        bad.append('a wait can not be set')
    if 'off 0' not in text or 'on 0' not in text:
        bad.append('the screen did not switch off and on')
    if bad:
        print(text[-3000:])
        print('\n'.join(f'{at:.1f} {what}' for at, what in steps))
        sys.exit(f'FAIL {name}: ' + '; '.join(bad))
    # From the start of the machine, like the panel's times: the driver's own clock starts later.
    pad = float(re.search(r'\[ *([\d.]+)\][^\n]*input: H700 Gamepad', text)[1]) * 1000
    init = float(re.search(r'\[ *([\d.]+)\][^\n]*Run /init', text)[1]) * 1000
    return {'last wake': None if awake else when(steps, 'wake', len(set(wakes)) - 1), 'picture': when(steps, 'picture on'),
            'gamepad': pad, '/init': init, 'on again': float(re.search(r'on 0 after (\d+) ms', text)[1])}


def main():
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    qemu, image, dtb, revised = sys.argv[1:]
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        (work / 'init.c').write_text(INIT)
        subprocess.run([os.environ.get('CC', 'aarch64-linux-gnu-gcc'), '-O2', '-static',
                        '-o', work / 'init', work / 'init.c'], check=True)
        archive = subprocess.run(['cpio', '--quiet', '-o', '-H', 'newc'], input=b'init\n',
                                 cwd=work, stdout=subprocess.PIPE, check=True).stdout
        (work / 'initrd').write_bytes(gzip.compress(archive))
        with open(work / 'card', 'wb') as card:
            card.truncate(64 << 20)
        woken = work / 'woken.dtb'
        woken.write_bytes(Path(dtb).read_bytes())
        subprocess.run(['fdtput', '-t', 'u', woken, '/spi/panel@0', 'bird,awake-ms', str(AWAKE_MS)], check=True)
        subprocess.run(['fdtput', '-t', 'x', woken, '/regulator-gpio-lcd-vdd', 'regulator-boot-on'], check=True)
        cases = {
            'old order': (dtb, 'panel_mipi.early_wake=0', 0, 120, 20),
            'early wake': (dtb, '', 0, 120, 20),
            'early wake, revised panel': (revised, '', 0, 120, 120),
            # The second step for a revised screen (docs/UNIT_SETUP.md): the wait after the wake stays.
            'revised panel, trial=5,20,-1,20': (revised, 'trial=5,20,-1,20', 0, 120, 120),
            'early wake, trial waits': (dtb, 'panel_mipi.wake_ms=5 panel_mipi.light_ms=0', 0, 5, 0),
            'woken by the loader': (woken, '', 1, 120, 20),
            'woken by the loader, light without waiting': (woken, 'panel_mipi.light_ms=0', 1, 120, 0),
        }
        again = {}
        for name, (tree, options, awake, wait, light) in cases.items():
            runs = [judge(name, *boot(qemu, image, tree, work, options, awake), awake, wait, light)
                    for _ in range(3)]
            again[name] = statistics.median(r['on again'] for r in runs)
            print(f'ok {name}: ' + ', '.join(
                f'{key} {statistics.median(r[key] for r in runs):.0f}'
                for key in runs[0] if runs[0][key] is not None) + ' (emulated ms)', flush=True)
        long, short = again['early wake, revised panel'], again['revised panel, trial=5,20,-1,20']
        if not 120 < long - short < 160:  # 100 before the light, 5 and 30 at the reset
            sys.exit(f'FAIL the shorter waits change {long:.0f} to {short:.0f} ms')
    print('PASS')


if __name__ == '__main__':
    main()
