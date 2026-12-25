#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Do exfat-folder-pages.patch and loop-read-only.patch change anything but what is read?

    check-folder-writes.py OLD NEW [ROUNDS]

OLD and NEW are AArch64 Linux images without and with the patches (EXFAT_FS, VFAT_FS, BLK_DEV_LOOP, VIRTIO_BLK, VIRTIO_MMIO).
Both do the same work on copies of the same card: folders that grow over several clusters, get holes and are renamed in,
memory dropped in between, a full volume, clusters from 512 bytes to 128 KB, a heap that doesn't begin on a page. Then
a file on a FAT32 volume is attached read-only and an update writes, also until it is full, with a free space noted on the
card that is right, zero, too large or too small. Both volumes must end the same byte for byte, but for times.
"""
import random
import re
import struct
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
KERNELS = sys.argv[1:3]
ROUNDS = int(sys.argv[3]) if len(sys.argv) > 3 else 40


def run(*args):
    return subprocess.run([str(a) for a in args], capture_output=True, text=True, errors='replace', stdin=subprocess.DEVNULL, timeout=900)


def same(one, two, times):
    """No row of 32 bytes differs, but for a file's times (and exFAT's checksum over them)."""
    if one == two:
        return []
    rows = []
    for at in range(0, len(one), 4096):
        if one[at:at+4096] != two[at:at+4096]:
            for i in range(at, at+4096, 32):
                a, b = one[i:i+32], two[i:i+32]
                if any(x != y and k not in times for k, (x, y) in enumerate(zip(a, b))):
                    rows.append((i, a.hex(), b.hex()))
    return rows


def one_round(seed):
    chance = random.Random(seed)
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        work, texts, cards, reads = Path(temp), [], [], []
        cluster = chance.choice(('512', '4K', '32K', '128K', '128K'))
        size = 24 if cluster == '512' else 200
        run('truncate', '-s', f'{size}M', work/'data')
        made = run('mkfs.exfat', '-c', cluster, '-b', chance.choice(('512', '1M')), work/'data')
        assert not made.returncode, made
        run('truncate', '-s', '40M', work/'fat')
        assert not run('mkfs.vfat', '-F', '32', '-s', '1', work/'fat').returncode
        (work/'pack').write_bytes(bytes(300000))
        assert not run('mcopy', '-i', work/'fat', work/'pack', '::PACK').returncode
        noted = chance.choice(('right', 'right', 0, 7, 0xffffffff, 60000))
        if noted != 'right':
            with (work/'fat').open('r+b') as f:
                f.seek(512+488)
                f.write(struct.pack('<I', noted))
        for n, kernel in enumerate(KERNELS):
            pair = [work/f'{name}{n}' for name in ('data', 'fat')]
            for name, copy in zip(('data', 'fat'), pair):
                run('cp', '--sparse=always', work/name, copy)
            devices = [x for k in (1, 0) for x in ('-drive', f'if=none,id=d{k},format=raw,file={pair[k]}', '-device', f'virtio-blk-device,drive=d{k}')]
            text = run('qemu-system-aarch64', '-M', 'virt', '-cpu', 'cortex-a53', '-m', '160', '-nographic', '-no-reboot', '-net', 'none',
                       '-kernel', kernel, '-initrd', ROOT/'initrd', '-append', f'console=ttyAMA0 quiet panic=-1 rdinit=/init seed={seed}', *devices).stdout
            texts.append([line.strip() for line in text.splitlines() if re.match('LISTED|ROOM|WRITTEN|NO |DONE|.*(exFAT-fs|FAT-fs|BUG|WARN)', line)])
            cards.append([p.read_bytes() for p in pair])
            for p, check in zip(pair, (('fsck.exfat', '-n'), ('fsck.fat', '-n'))):
                done = run(*check, p)
                if done.returncode and not (n and noted != 'right' and re.search('[Ff]ree cluster summary wrong', done.stdout)):
                    texts[-1].append('CHECK '+done.stdout[-400:])
        wrong = []
        if texts[0] != texts[1] or 'DONE' not in texts[0] or any(line.startswith(('NO', 'CHECK')) for line in texts[0]):
            wrong.append(texts)
        # exFAT: byte 2, 3 the sum, 8 to 24 the times. FAT: 13 to 19 and 22 to 25.
        wrong += same(cards[0][0], cards[1][0], {2, 3, *range(8, 25)})[:3]
        rows = same(cards[0][1], cards[1][1], {*range(13, 20), *range(22, 26)})
        wrong += [r for r in rows if not (512+480 <= r[0] < 1024 and noted != 'right')][:3]
        return f'round {seed}, clusters {cluster}, noted {noted}: {" / ".join(texts[1][:4])}', wrong


with tempfile.TemporaryDirectory(prefix='bird-folders.') as temp:
    ROOT = Path(temp)
    (ROOT/'root').mkdir()
    subprocess.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-Wall', '-Wno-unused-result', '-o', ROOT/'root/init',
                    HERE/'check-folder-writes.c'], check=True)
    with (ROOT/'initrd').open('wb') as f:
        subprocess.run(['cpio', '-o', '-H', 'newc', '--quiet'], cwd=ROOT/'root', input=b'init\n', stdout=f, check=True)
    faults = 0
    with ThreadPoolExecutor(4) as pool:
        for text, wrong in pool.map(one_round, range(ROUNDS)):
            print('FAIL' if wrong else 'ok', text, *wrong, sep='\n     ' if wrong else ' ', flush=True)
            faults += bool(wrong)
    print(f'{ROUNDS} rounds, {faults} with a difference')
    sys.exit(bool(faults))
