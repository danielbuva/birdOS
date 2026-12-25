#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Does ext4-closed-list.patch lose a deleted open file after a power cut?

    check-ext4-orphans.py OLD NEW [CUTS]

OLD and NEW are user-mode Linux 7.0.11 (make ARCH=um, EXT4_FS built in) without and
with tools/system/ext4-closed-list.patch. A volume like /storage is opened and closed,
then a program deletes files that are still open until the machine is killed. Every
fourth volume is also killed twice at a random moment of its next starts. Then OLD and
NEW, in turn, must open it and free those files, and e2fsck must find nothing.
The kill keeps every write that reached the volume in its order. It does not lose or
reorder writes as a real card may.
"""
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

KERNEL = {'old': Path(sys.argv[1]).resolve(), 'new': Path(sys.argv[2]).resolve()}
CUTS = int(sys.argv[3]) if len(sys.argv) > 3 else 60


def start(work, which, mode):
    return subprocess.Popen(
        [KERNEL[which], 'mem=128M', 'ubd0=/dev/null', f'ubd1={work}/x.img', 'root=/dev/root', 'rootfstype=hostfs',
         f'rootflags={work}/root', 'rw', 'init=/init', 'con=null', 'con0=fd:0,fd:1', 'quiet', f'mode={mode}'],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace',
        start_new_session=True)


def kill(machine, work):
    subprocess.run(['pkill', '-9', '-f', f'ubd1={work}/x.img'], check=False)
    machine.wait()


def closed(work, which):
    return start(work, which, 'clean').communicate(timeout=60)[0]


def cut(work, after):
    machine = start(work, 'new', 'work')
    for line in machine.stdout:
        if 'RUNNING' in line:
            break
    time.sleep(after)
    kill(machine, work)


def cut_early(work, after):
    machine = start(work, 'new', 'work')
    time.sleep(after)
    kill(machine, work)


def main():
    random.seed(5)
    with tempfile.TemporaryDirectory(prefix='bird-orphans.') as work:
        image, base = f'{work}/x.img', f'{work}/base.img'
        for name in ('proc', 'sys', 'dev', 'm'):
            Path(work, 'root', name).mkdir(parents=True)
        subprocess.run(['gcc', '-static', '-O2', '-w', '-o', f'{work}/root/init',
                        Path(__file__).with_suffix('.c')], check=True)
        subprocess.run(['truncate', '-s', '128M', base], check=True)
        subprocess.run(['mkfs.ext4', '-q', '-O', 'orphan_file,metadata_csum', base], check=True)
        for which in KERNEL:
            shutil.copy(base, image)
            print(which, re.search('MOUNT.*', closed(work, which))[0])
        bad = freed = 0
        for turn in range(CUTS):
            shutil.copy(base, image)
            closed(work, 'new')
            cut(work, random.uniform(.02, 1.2))
            if turn % 4 == 2:
                for _ in range(2):
                    cut_early(work, random.uniform(.15, .6))
            first, second = ('new', 'old') if turn % 2 == 0 else ('old', 'new')
            text = closed(work, first)
            check = subprocess.run(['e2fsck', '-fn', image], capture_output=True, text=True)
            again = closed(work, second)
            freed += 'orphan inode' in text or 'truncate' in text
            if check.returncode or 'MOUNT 0' not in text or 'MOUNT 0' not in again or 'error' in text + again:
                bad += 1
                print(turn, first, check.stdout[-600:], text[-400:])
        print(f'{CUTS} cuts, {freed} left deleted files to free, {bad} bad')
        return 1 if bad or not freed else 0


if __name__ == '__main__':
    sys.exit(main())
