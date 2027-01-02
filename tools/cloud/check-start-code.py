#!/usr/bin/env python3
"""Do the quicker pieces of Linux's start leave the same system behind?

    check-start-code.py QEMU DTB OLD_IMAGE NEW_IMAGE [RECORDS_IMAGE]
    check-start-code.py --files-at=MS QEMU DTB OLD_IMAGE NEW_IMAGE

With --files-at, compare the ordinary memory layout only. Both kernels
must provide /sys/kernel/files_later. Read it MS after mounting sysfs
and devtmpfs, check the result, print the guest wait and compare all
of /sys and the event replay as usual. To compare the 20 and 100 ms timers,
use 0, 50 and 150 ms. A guest wait is not a handheld time.

QEMU and the images as for check-boot-order.py, which compares devices and their numbers.
OLD_IMAGE is a kernel without, NEW_IMAGE one with start_code=1 in kernel.sh. Compares:

- memory: what Linux manages in all, with five ways to reserve parts of it. A loader decides
  that, so odd addresses and sizes stand in for loaders we don't have yet;
- every file, folder and link in /sys, with its mode and target, once files_later is over;
- the text of every event, asked for by a program that listens only after the start, as
  bird-dev and udev do.

RECORDS_IMAGE is NEW_IMAGE's tree built once more with page-records-check.patch, or with
early-records-check.patch if early_records=1, and less-early-check.patch over it if
less_early=1. It also makes each page record the old way and reports records that differ. Needs aarch64-linux-gnu-gcc
(or CC), dtc and cpio. Takes about two minutes.
"""
from collections import Counter
import gzip
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

CMDLINE = ('fbcon=map:1 vt.global_cursor_default=0 panic=5 pty.legacy_count=0 '
           '8250.nr_uarts=2 loglevel=1')
# Address and size of memory taken away, and bytes added to the archive.
LAYOUTS = {
    'as it is': ([], 0),
    'odd pages': ([(0x41234000, 0x5000), (0x5fffd000, 0x3000), (0x9abcd000, 0x1000)], 0),
    'across blocks': ([(0x503ff000, 0x2000), (0x70200000, 0x400000), (0x8fc00000, 0x801000)], 0),
    'whole blocks': ([(0x60000000, 0x8000000), (0xa0400000, 0x400000)], 0),
    'large archive': ([(0x4c000000, 0x100000)], 23_456_789),
}
INIT = r'''
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <ftw.h>
#include <linux/netlink.h>
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <sys/klog.h>
#include <sys/mount.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>

#ifdef FILES_AT
#include <time.h>
static long us(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000L + t.tv_nsec / 1000;
}

static void wait_files(void)
{
    if (FILES_AT) usleep(1000 * FILES_AT);
    char b[4];
    long start = us();
    int fd = open("/sys/kernel/files_later", O_RDONLY);
    int ready = fd >= 0 && read(fd, b, sizeof b) == 2 && b[0] == '1' && b[1] == '\n';
    long took = us() - start;
    if (fd >= 0) close(fd);
    /* A deferred property and a power directory, as soon as a service
     * would see them. Compare the complete tree after enumeration. */
    if (ready && !access("/sys/firmware/devicetree/base/cpus/cpu@0/compatible", R_OK) &&
        !access("/sys/devices/system/cpu/cpu0/power", X_OK))
        printf("FILES ready after %ld us\n", took);
}
#endif

static int sock;

static void cat(const char *path)
{
    char b[4096];
    int n, f = open(path, O_RDONLY);
    printf("== %s\n", path);
    while ((n = read(f, b, sizeof b)) > 0) fwrite(b, 1, n, stdout);
    close(f);
}

static int show(const char *path, const struct stat *s, int type, struct FTW *ftw)
{
    char link[600] = "";
    if (!strcmp(path, "/sys/kernel/files_later")) return 0;
    if (S_ISLNK(s->st_mode)) {
        ssize_t n = readlink(path, link, sizeof link - 1);
        link[n > 0 ? n : 0] = 0;
    }
    printf("SYS %s %o %s\n", path, s->st_mode, link);
    return 0;
}

static void hear(int wait)
{
    static char b[1 << 16];
    struct pollfd p = {sock, POLLIN, 0};
    while (poll(&p, 1, wait) > 0) {
        int n = recv(sock, b, sizeof b, 0);
        if (n <= 0) { printf("LOST %d\n", errno); continue; }
        printf("EVENT ");
        for (int i = 0; i < n; i++) putchar(b[i] ? b[i] == '\n' ? ' ' : b[i] : '|');
        putchar('\n');
        wait = 0;
    }
}

static int ask(const char *path, const struct stat *s, int type, struct FTW *ftw)
{
    if (type != FTW_F || strcmp(path + ftw->base, "uevent")) return 0;
    int f = open(path, O_WRONLY);
    if (f < 0) return 0;
    if (write(f, "add", 3) != 3) printf("REFUSED %s %d\n", path, errno);
    close(f);
    hear(0);
    return 0;
}

int main(void)
{
    static char log[1 << 20];
    mkdir("/proc", 0755); mkdir("/dev", 0755); mkdir("/sys", 0755);
    mount("proc", "/proc", "proc", 0, 0);
    mount("sysfs", "/sys", "sysfs", 0, 0);
    mount("devtmpfs", "/dev", "devtmpfs", 0, 0);
    dup2(open("/dev/ttyS0", O_RDWR), 1);
#ifdef FILES_AT
    wait_files();
#endif
    sleep(3);
    cat("/proc/meminfo");
    cat("/proc/zoneinfo");
    if (!access("/all", F_OK)) {
        /* files_later=1: the rest of /sys is there once this can be read. */
        cat("/sys/kernel/files_later");
        nftw("/sys", show, 32, FTW_PHYS);
        sock = socket(AF_NETLINK, SOCK_DGRAM | SOCK_CLOEXEC, NETLINK_KOBJECT_UEVENT);
        struct sockaddr_nl a = {.nl_family = AF_NETLINK, .nl_groups = 1};
        int size = 1 << 22;
        setsockopt(sock, SOL_SOCKET, SO_RCVBUFFORCE, &size, sizeof size);
        bind(sock, (void *)&a, sizeof a);
        nftw("/sys/devices", ask, 32, FTW_PHYS);
        nftw("/sys/module", ask, 32, FTW_PHYS);
        nftw("/sys/bus", ask, 32, FTW_PHYS);
        nftw("/sys/class", ask, 32, FTW_PHYS);
        hear(500);
    }
    int n = klogctl(3, log, sizeof log);
    fwrite(log, 1, n > 0 ? n : 0, stdout);
    puts("\nEND");
    fflush(stdout);
    for (;;) pause();
}
'''


def boot(qemu, dtb, image, archive, work):
    out = work / 'console'
    out.unlink(missing_ok=True)
    guest = subprocess.Popen(
        [qemu, '-M', 'h700', '-m', '2G', '-display', 'none', '-monitor', 'none',
         '-serial', f'file:{out}', '-kernel', image, '-dtb', dtb, '-initrd', archive,
         '-append', CMDLINE, '-drive', f'if=sd,index=0,format=raw,file={work / "card"}'],
        env={**os.environ, 'H700_SLOW': '1'}, stdin=subprocess.DEVNULL)
    try:
        end = time.monotonic() + 120
        text = ''
        while time.monotonic() < end and guest.poll() is None:
            text = out.read_text(errors='replace').replace('\r', '') if out.exists() else ''
            if '\nEND' in text:
                return text
            time.sleep(0.2)
        sys.exit(f'{image}: no end within 120 s\n{text[-2000:]}')
    finally:
        guest.kill()
        guest.wait()


def memory(text):
    """What Linux manages, without what is free or used at the moment."""
    kept = re.findall(r'^(MemTotal:.*|CmaTotal:.*|Node \d+, zone.*|\s+(?:spanned|present|managed) .*)$',
                      text, re.M)
    # records-beside.patch prints this line once the DMA pool no longer counts as reserved.
    # MemTotal above holds all that is reserved in the end. The sizes of the kernel's own parts are
    # left out: another 4 KB of constants is not a difference in what Linux manages.
    return kept + re.findall(r'\] Memory: \S+?/(\S+) available \(.*, \d+K reserved,(.*)$', text, re.M)


def plain(line):
    """Drivers that wait for the power chip start side by side, so with one and the same kernel
    these numbers go to one or the other. check-boot-order.py watches those that must not."""
    return re.sub(r'(hwmon|wakeup|regulator\.|usb_power_supply)\d+', r'\1N', line)


def events(text):
    """Texts without their number. A battery's readings change between two starts."""
    found = []
    for line in re.findall(r'^EVENT (.*)$', text, re.M):
        keys = [k for k in line.split('|') if k and not k.startswith(('SEQNUM=', 'SYNTH_UUID='))]
        if 'SUBSYSTEM=power_supply' in keys:
            keys = [k.split('=')[0] if k.startswith('POWER_SUPPLY_') else k for k in keys]
        found.append(plain('|'.join(keys)))
    return found


def differ(what, old, new):
    old, new = Counter(old), Counter(new)
    lines = [f'  - {x}' for x in old - new] + [f'  + {x}' for x in new - old]
    print(f'{what}: ' + ('DIFFERENT\n' + '\n'.join(lines[:20]) if lines else 'same'))
    return bool(lines)


def main():
    args = sys.argv[1:]
    wait = None
    if args and args[0].startswith('--files-at='):
        value = args.pop(0).split('=', 1)[1]
        if not value.isdecimal() or int(value) > 900 or len(args) != 4:
            sys.exit(__doc__)
        wait = int(value)
    if len(args) not in (4, 5):
        sys.exit(__doc__)
    qemu, dtb, old, new = args[:4]
    records = args[4] if len(args) == 5 else None
    failed = False
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        prefix = '' if wait is None else f'#define FILES_AT {wait}\n'
        (work / 'init.c').write_text(prefix + INIT)
        subprocess.run([os.environ.get('CC', 'aarch64-linux-gnu-gcc'), '-O2', '-static', '-o',
                        work / 'init', work / 'init.c'], check=True)
        (work / 'all').touch()
        with open(work / 'card', 'wb') as card:
            card.truncate(64 << 20)
        source = subprocess.run(['dtc', '-q', '-I', 'dtb', '-O', 'dts', dtb], check=True,
                                capture_output=True, text=True).stdout
        for name, (taken, more) in LAYOUTS.items():
            full = name == 'as it is'
            if wait is not None and not full:
                continue
            files = b'init\nall\n' if full else b'init\n'
            packed = subprocess.run(['cpio', '--quiet', '-o', '-H', 'newc'], input=files,
                                    cwd=work, stdout=subprocess.PIPE, check=True).stdout
            # Zeros after an archive are skipped, so this only takes memory.
            archive = work / 'initrd'
            archive.write_bytes(gzip.compress(packed) + bytes(more))
            tree = work / 'tree.dtb'
            reserve = ''.join(f'/memreserve/ {a:#x} {n:#x};\n' for a, n in taken)
            subprocess.run(['dtc', '-q', '-I', 'dts', '-O', 'dtb', '-o', tree], check=True,
                           input=source.replace('/dts-v1/;\n', '/dts-v1/;\n' + reserve, 1), text=True)
            one, two = boot(qemu, tree, old, archive, work), boot(qemu, tree, new, archive, work)
            if wait is not None:
                for arm, text in (('old', one), ('new', two)):
                    found = re.findall(r'^FILES ready after (\d+) us$', text, re.M)
                    failed |= len(found) != 1
                    result = f'{found[0]} us' if len(found) == 1 else 'NOT READY'
                    print(f'  files at {wait} ms, {arm} guest wait: {result}')
            failed |= differ(f'memory, {name}', memory(one), memory(two))
            if full:
                parts = [[plain(x) for x in re.findall(r'^SYS (.*)$', t, re.M)] for t in (one, two)]
                failed |= differ(f'/sys, {len(parts[0])} names', *parts)
                parts = [events(t) for t in (one, two)]
                failed |= differ(f'events for a late listener, {len(parts[0])}', *parts)
                failed |= len(parts[0]) < 300 or 'LOST' in one + two
            if records:
                text = boot(qemu, tree, records, archive, work)
                last = re.findall(r'page records: (\d+) blocks, (\d+) differ', text)
                copies = re.findall(r'reserved records: (\d+) copies, (\d+) differ', text)
                first = re.findall(r'first records: (\d+) copies, (\d+) differ', text)
                failed |= bool(copies) and copies[-1][1] != '0' or bool(first) and first[-1][1] != '0'
                if not last or int(last[-1][0]) < 400 or last[-1][1] != '0':
                    failed = True
                print(f'  page records, {name}: ' +
                      ('%s blocks of 1,024, %s differ' % last[-1] if last else 'NO ANSWER') +
                      (', %s copies for reserved memory, %s differ' % copies[-1] if copies else '') +
                      (', %s of the first records, %s differ' % first[-1] if first else ''))
    print('FAIL' if failed else 'PASS')
    return failed


if __name__ == '__main__':
    sys.exit(main())
