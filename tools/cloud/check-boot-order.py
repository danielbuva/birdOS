#!/usr/bin/env python3
"""Boot a real kernel Image and device tree on an emulated RG34XX-SP.

    check-boot-order.py [--all-devices] [--tree OTHER.dtb] QEMU DTB IMAGE [IMAGE...]

QEMU is qemu-system-aarch64 8.2.2 with h700-qemu.patch. The board has the
clocks, pins, power chip, SD slot and other registers the kernel's drivers
touch before /init, so they probe in the order they use on the device.
Each Image must number the built-in devices as tools/system/dev-table.txt
does, at three power-chip bus speeds: a driver order that only holds when the
bus is fast is a race. Prints the median time of each milestone too. Those
are emulated times. Use them to compare two kernels, never as device latency.
The serial port takes no time here, but 87 us a character on the device, and
Linux stands still for it. So what "quiet" still prints is counted, and more
of it than the first image prints is a fault.
Needs aarch64-linux-gnu-gcc (or CC) and cpio.
--all-devices additionally compares every reported sysfs number/path and
class mapping with the first image of each matched run. It requires the
MUSB controller name used by bird-dev. The first argument must be the control kernel.
--tree starts the first image with another device tree as one more trial, and
lists the kernel messages that only one of the two trees gives.
"""
import gzip
import argparse
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
import time

TABLE = Path(__file__).resolve().parents[1] / 'system/dev-table.txt'
CMDLINE = ('quiet fbcon=map:1 vt.global_cursor_default=0 panic=5 '
           'pty.legacy_count=0 8250.nr_uarts=2')
# Bus slowdowns. 5 is about how much slower the emulated CPU is, so it keeps
# the device's balance between CPU and bus time.
SLOW = (1, 5, 40)
MARKS = {'power chip': 'AXP717 found', 'pins': r'300b000\.pinctrl: init',
         'fb0': 'fb0:', 'gamepad': 'input: H700 Gamepad', '/init': 'Run /init'}
# Not in the table, but numbered by probe order and used by name.
EXTRA = {'4:64': '/devices/platform/soc/5000000.serial/',
         'b179:0': '/devices/platform/soc/4020000.mmc/'}
INIT = r'''
#include <dirent.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/klog.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>

static void nodes(const char *kind, const char *dir)
{
    struct dirent *e;
    DIR *d = opendir(dir);
    while (d && (e = readdir(d))) {
        char path[400], link[600];
        snprintf(path, sizeof path, "%s/%s", dir, e->d_name);
        ssize_t n = readlink(path, link, sizeof link - 1);
        if (n <= 0) continue;
        link[n] = 0;
        char *p = strstr(link, "/devices/");
        if (p) printf("NODE %s%s %s\n", kind, e->d_name, p);
    }
}

/* Use the same character-device identity as bird-dev, before waiting for TF1. */
static const char *owner(const char *node, unsigned int maj, unsigned int min,
                         char link[600])
{
    struct stat st;
    char path[80];
    if (stat(node, &st) || !S_ISCHR(st.st_mode) || st.st_rdev != makedev(maj, min))
        return "missing-or-wrong-number";
    snprintf(path, sizeof path, "/sys/dev/char/%u:%u", maj, min);
    ssize_t n = readlink(path, link, 599);
    if (n <= 0 || n == 599) return "unreadable";
    link[n] = 0;
    char *p = strstr(link, "/devices/");
    return p ? p : "unknown-owner";
}

int main(void)
{
    static char log[1 << 20];
    mkdir("/sys", 0755); mkdir("/dev", 0755);
    mount("sysfs", "/sys", "sysfs", 0, 0);
    mount("devtmpfs", "/dev", "devtmpfs", 0, 0);
    char pad[600], fb[600];
    const char *input = owner("/dev/input/event4", 13, 68, pad);
    const char *display = owner("/dev/fb0", 29, 0, fb);
    int fd = open("/dev/ttyS0", O_RDWR);
    dup2(fd, 1);
    for (int i = 0; i < 1000 && access("/dev/mmcblk0", F_OK); i++) usleep(1000);
    printf("NODE early:13:68 %s\nNODE early:29:0 %s\n", input, display);
    nodes("", "/sys/dev/char");
    nodes("b", "/sys/dev/block");
    nodes("+drm:", "/sys/class/drm");
    nodes("+input:", "/sys/class/input");
    nodes("+power_supply:", "/sys/class/power_supply");
    nodes("+sound:", "/sys/class/sound");
    nodes("+udc:", "/sys/class/udc");
    int n = klogctl(3, log, sizeof log);
    fwrite(log, 1, n > 0 ? n : 0, stdout);
    puts("\nEND");
    fflush(stdout);
    pause();
}
'''


def boot(qemu, dtb, image, work, slow):
    out = work / 'console'
    out.unlink(missing_ok=True)
    guest = subprocess.Popen(
        [qemu, '-M', 'h700', '-m', '2G', '-display', 'none', '-monitor', 'none',
         '-serial', f'file:{out}', '-kernel', image, '-dtb', dtb,
         '-initrd', work / 'initrd', '-append', CMDLINE,
         '-drive', f'if=sd,index=0,format=raw,file={work / "card"}'],
        env={**os.environ, 'H700_SLOW': str(slow)}, stdin=subprocess.DEVNULL)
    try:
        end = time.monotonic() + 60
        while time.monotonic() < end and guest.poll() is None:
            text = out.read_text(errors='replace') if out.exists() else ''
            if '\nEND' in text.replace('\r', ''):
                return text.replace('\r', '')
            time.sleep(0.1)
        sys.exit(f'{image}: no /init within 60 s\n{text[-2000:]}')
    finally:
        guest.kill()
        guest.wait()


def on_the_port(text):
    """The kernel messages that went out on the serial port, before /init says anything."""
    return [line for line in text.partition('NODE ')[0].split('\n') if line.strip()]


def inventory_differences(control, observed):
    """Exact differences of every reported number/path or class mapping."""
    return [(name, control.get(name), observed.get(name))
            for name in sorted(control.keys() | observed.keys())
            if control.get(name) != observed.get(name)]


def early_errors(want, have, all_devices):
    for name in ("13:68", "29:0"):
        found = have.get("early:" + name)
        if found != want[name]:
            yield f"before card wait {name} is {found}, expected {want[name]}"
    if all_devices:
        name = "musb-hdrc.2.auto"  # tools/system/bird-dev.c usb_hosts
        if f"/{name}/" not in have.get("+udc:" + name, ""):
            yield f"cannot verify UDC {name} under its platform device"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all-devices", action="store_true")
    parser.add_argument("--tree")
    parser.add_argument("qemu")
    parser.add_argument("dtb")
    parser.add_argument("images", nargs="+")
    args = parser.parse_args()
    qemu, dtb, images = args.qemu, args.dtb, args.images
    trials = [(image, dtb, image) for image in images]
    if args.tree:
        trials.append((args.tree, args.tree, images[0]))
    if args.all_devices and len(trials) < 2:
        parser.error("--all-devices needs a control and at least one trial")
    want = {}
    for line in TABLE.read_text().splitlines():
        if line.startswith('device '):
            _, name, path, _ = line.split()
            want[name[1:] if name[0] == 'c' else name] = path
    want.update(EXTRA)
    failed = False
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
        times = {name: [] for name, _, _ in trials}
        said = {name: set() for name in times}
        port = {name: [] for name in times}
        for slow in SLOW:
            for _ in range(3):
                control = None
                for name_of, tree, kernel in trials:
                    text = boot(qemu, tree, kernel, work, slow)
                    said[name_of].update(re.findall(r'^<\d+>\[ *[\d.]+\] (.*)$', text, re.M))
                    port[name_of] = max(port[name_of], on_the_port(text), key=lambda x: sum(map(len, x)))
                    have = dict(re.findall(r'^NODE (\S+) (\S+)$', text, re.M))
                    for error in early_errors(want, have, args.all_devices):
                        failed = True
                        print(f'{name_of}: bus x{slow}: {error}')
                    if args.all_devices:
                        if control is None:
                            control = have
                        else:
                            for name, old, new in inventory_differences(control, have):
                                failed = True
                                print(f'{name_of}: bus x{slow}: inventory {name}: {old} -> {new}')
                    for name, path in want.items():
                        if not have.get(name, '').startswith(path):
                            failed = True
                            print(f'{name_of}: bus x{slow}: {name} is {have.get(name)}, not {path}')
                    if slow == 5:
                        times[name_of].append({
                            mark: float(found[1]) * 1000 if (found := re.search(
                                rf'\[ *([\d.]+)\][^\n]*{pattern}', text)) else float('nan')
                            for mark, pattern in MARKS.items()})
    if args.tree:
        for one, other in ((images[0], args.tree), (args.tree, images[0])):
            for line in sorted(said[one] - said[other]):
                print(f'only with {dtb if one == images[0] else one}: {line}')
    for image, runs in times.items():
        print(image, ', '.join(f'{mark} {statistics.median(r[mark] for r in runs):.0f}'
                               for mark in MARKS), '(emulated ms)')
    most = None
    for image, lines in port.items():
        letters = sum(len(line) + 2 for line in lines)
        most = letters if most is None else most
        failed |= letters > most
        print(f'{image}: {letters} characters on the serial port before /init, '
              f'{letters * 10 / 115.2:.1f} ms on the device', *lines, sep='\n    ')
    print('FAIL' if failed else f'PASS: {len(want)} built-in devices keep their numbers'
          + ('; complete reported sysfs mapping matches control' if args.all_devices else ''))
    return failed


if __name__ == '__main__':
    sys.exit(main())
