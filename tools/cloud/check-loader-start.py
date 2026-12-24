#!/usr/bin/env python3
"""Start Linux from an emulated card through our U-Boot proper.

    check-loader-start.py QEMU UBOOT_DIRECTORY IMAGE DTB REVISED_DTB

QEMU has h700-qemu.patch, UBOOT_DIRECTORY comes from build-proper.sh with the
item panel-wake, IMAGE is a kernel built with panel_early=1. Proper starts where
BL31 enters it and finds extlinux.conf, a zstd kernel, the early archive and
the device tree on a FAT32 card that delivers 23.8 MB/s, or a tenth of that:
the emulated CPU is slower too, and unpacking must not outrun the card.
Checks that the panel woken by the loader reaches Linux awake, with the same
commands Linux sends, and that every other case ends as today. The first stage
and BL31 are not in it. No time printed here is a speed.
Needs aarch64-linux-gnu-gcc (or CC), cpio, zstd, dosfstools, mtools and sfdisk.
"""
import gzip
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import time

APPEND = 'quiet fbcon=map:1 vt.global_cursor_default=0 panic=5 pty.legacy_count=0 8250.nr_uarts=2'
PROPER, SRAM = 0x4a000000, 0x20000
AWAKE = 6    # bird-panel.h, BIRD_PANEL_AWAKE
INIT = r'''
#include <fcntl.h>
#include <stdio.h>
#include <sys/klog.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <unistd.h>

static void property(const char *name, const char *path)
{
    unsigned char b[256];
    int f = open(path, O_RDONLY), n = f < 0 ? 0 : read(f, b, sizeof b);
    printf("%s=", name);
    for (int i = 0; i < n; i++) printf("%02x", b[i]);
    puts("");
}

int main(void)
{
    static char log[1 << 20];
    mkdir("/dev", 0755); mkdir("/sys", 0755);
    mount("devtmpfs", "/dev", "devtmpfs", 0, 0);
    mount("sysfs", "/sys", "sysfs", 0, 0);
    dup2(open("/dev/ttyS0", O_RDWR), 1);
    sleep(1);
#define T "/sys/firmware/devicetree/base/"
    property("report", T "chosen/bird,boot-panel");
    property("awake", T "spi/panel@0/bird,awake-ms");
    property("safe", T "chosen/bird,boot-safe");
    int n = klogctl(3, log, sizeof log);
    fwrite(log, 1, n > 0 ? n : 0, stdout);
    puts("\nEND");
    fflush(stdout);
    pause();
}
'''


def card(work, dtb):
    """A FAT32 partition at sector 32768 with one entry, as birdOS writes it."""
    fat, image = work / 'fat', work / 'card'
    for path, size in ((fat, 100 << 20), (image, 128 << 20)):
        path.unlink(missing_ok=True)
        with open(path, 'wb') as file:
            file.truncate(size)
    quiet = dict(check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(['mkfs.vfat', '-F32', '-s1', '-n', 'BIRD', fat], **quiet)
    subprocess.run(['mmd', '-i', fat, '::extlinux'], check=True)
    subprocess.run(['mcopy', '-i', fat, work / 'extlinux.conf', '::extlinux/'], check=True)
    subprocess.run(['mcopy', '-i', fat, work / 'KERNEL', work / 'INITRD', '::'], check=True)
    subprocess.run(['mcopy', '-i', fat, dtb, '::BOARD.DTB'], check=True)
    subprocess.run(['sfdisk', '-q', image], input=b'32768,,c,*\n', **quiet)
    with open(image, 'r+b') as file:
        file.seek(32768 * 512)
        file.write(fat.read_bytes())
    return image


def boot(qemu, uboot, work, image, slow, unfinished, memory=2048):
    out, trace = work / 'console', work / 'panel'
    out.unlink(missing_ok=True)
    trace.unlink(missing_ok=True)
    command = [qemu, '-M', 'h700', '-m', str(memory), '-display', 'none', '-monitor', 'none',
               '-serial', f'file:{out}', '-drive', f'if=sd,index=0,format=raw,file={image}',
               '-device', f'loader,file={work / "sram"},addr={SRAM:#x},force-raw=on',
               '-device', f'loader,file={uboot},addr={PROPER:#x},force-raw=on',
               '-device', f'loader,addr={PROPER:#x},cpu-num=0']
    guest = subprocess.Popen(command, stdin=subprocess.DEVNULL, env={
        **os.environ, 'H700_PANEL': str(trace), 'H700_CARD_SLOW': str(slow),
        'H700_UNFINISHED': str(unfinished)})
    try:
        end = time.monotonic() + 90
        text = ''
        while time.monotonic() < end and guest.poll() is None:
            text = out.read_text(errors='replace').replace('\r', '') if out.exists() else ''
            if '\nEND' in text:
                return text, [line.split(' ', 1)[1] for line in trace.read_text().splitlines()]
            time.sleep(0.1)
        sys.exit(f'Linux did not start\n{text[-2000:]}\n{trace.read_text()}')
    finally:
        guest.kill()
        guest.wait()


def main():
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    qemu, folder, image, dtb, revised = sys.argv[1:]
    folder = Path(folder)
    proper = (folder / 'u-boot-dtb.bin').read_bytes()
    switch = b'bird-panel-wake=1'
    if proper.count(switch) != 1:
        sys.exit('this U-Boot has no panel-wake')
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        (work / 'init.c').write_text(INIT)
        subprocess.run([os.environ.get('CC', 'aarch64-linux-gnu-gcc'), '-O2', '-static',
                        '-o', work / 'init', work / 'init.c'], check=True)
        archive = subprocess.run(['cpio', '--quiet', '-o', '-H', 'newc'], input=b'init\n',
                                 cwd=work, stdout=subprocess.PIPE, check=True).stdout
        (work / 'INITRD').write_bytes(gzip.compress(archive))
        subprocess.run(['zstd', '-q', '-19', '--check', image, '-o', work / 'KERNEL'], check=True)
        # The first stage leaves its header and the size of the RAM in SRAM.
        sram = bytearray((folder / 'spl/sunxi-spl.bin').read_bytes())
        struct.pack_into('<I', sram, 0x24, 2048)
        (work / 'sram').write_bytes(sram)
        (work / 'on').write_bytes(proper)
        (work / 'off').write_bytes(proper.replace(switch, b'bird-panel-wake=0'))
        old = 'panel_mipi.early_wake=0'
        cases = (    # name, tree, file, card, unfinished starts, options, taken over
            ('original panel', dtb, 'on', 10, 0, '', True),
            ('revised panel', revised, 'on', 10, 0, '', True),
            ('a card faster than the CPU', dtb, 'on', 1, 0, '', None),
            ('a kernel that ignores the marks', dtb, 'on', 10, 0, old, False),
            ('switched off in the loader', dtb, 'off', 10, 0, '', False),
            ('after an unfinished start', dtb, 'on', 10, 1, '', False),
        )
        sums = {}
        for name, tree, file, slow, unfinished, options, taken in cases:
            (work / 'extlinux.conf').write_text(
                f'LABEL BIRD\n  LINUX /KERNEL\n  INITRD /INITRD\n  FDT /BOARD.DTB\n  APPEND {APPEND} {options}\n')
            text, said = boot(qemu, work / file, work, card(work, tree), slow, unfinished)
            found = {key: bytes.fromhex(re.search(f'^{key}=(.*)$', text, re.M)[1])
                     for key in ('report', 'awake', 'safe')}
            status = re.search(r'panel-mipi.*woke (-?\d+) ms.*power mode (\w+) \(0\), self-test (\w+)', text)
            wakes = [line for line in said if line.startswith('wake')]
            pictures = [line for line in said if line.startswith('picture on')]
            bad = [line for line in said if line.startswith('BAD')]
            if not status or (status[2], status[3]) != ('9c', 'c0'):
                bad.append('status')
            if len(pictures) != 1 or not wakes:
                bad.append('picture')
            if (int.from_bytes(found['safe'][:4], 'big') != 0) != bool(unfinished):
                bad.append('safe mode')
            over = bool(status) and int(status[1]) < 0
            loader = bool(found['report']) and struct.unpack('>6Q', found['report'])[0] == AWAKE
            if loader != (file == 'on' and not unfinished) and taken is not None:
                bad.append('report')
            if loader != bool(found['awake']):
                bad.append('mark without a panel that is awake')
            if taken is not None and over != taken or taken is None and over != loader:
                bad.append('hand-over')
            if over and (said[-1] != pictures[0] or any(line in ('reset', 'supply off') for line in said)):
                bad.append('Linux reset a panel that was awake')
            # Whoever wakes it sends the same commands.
            if sums.setdefault(tree, set(wakes)) != set(wakes):
                bad.append('other commands')
            if bad:
                sys.exit(f'FAIL {name}: {bad}\n{found}\n{status and status[0]}\n' + '\n'.join(said))
            print(f'ok {name}: ' + ('Linux took it over awake' if over else 'Linux woke it'), flush=True)
    print('PASS')


if __name__ == '__main__':
    main()
