#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Files in many pieces on exFAT: are they read right with fewer reads, and does a new one get one piece?

    check-exfat-pieces.py [--ahead-only] OLD NEW [ROUNDS]

OLD and NEW are AArch64 Linux images without and with exfat-chain-ahead.patch and exfat-one-piece.patch (EXFAT_FS,
VIRTIO_BLK, VIRTIO_MMIO). Each round has a new exFAT volume with clusters of 512 bytes to 128 KB and does this:

  written   five files grow in turn, so that each lies in many pieces. Then a file whose length is given at once has to
            lie in one piece whenever the volume has a free run that long, also in a hole, and has to hold what is
            written when it has not, down to the last free cluster. Both volumes have to pass fsck.exfat.
  read      both kernels read places in OLD's files with nothing in memory. The bytes have to be right, and NEW may
            not read more often than OLD.
  damaged   the same with entries of the FAT overwritten (free, bad, the end, beyond the volume, another cluster).
            Both kernels have to give the same bytes and the same errors.

With --ahead-only NEW has only the first patch and both volumes have to be the same byte for byte, but for times.
"""
import difflib
import random
import re
import struct
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARGS = [a for a in sys.argv[1:] if a != '--ahead-only']
AHEAD_ONLY = len(ARGS) < len(sys.argv) - 1
SIZES = {'512': 160, '4K': 160, '32K': 320, '128K': 600}  # MB


def run(*args):
    return subprocess.run([str(a) for a in args], capture_output=True, text=True, errors='replace', stdin=subprocess.DEVNULL, timeout=1800)


def boot(kernel, card, words):
    text = run('qemu-system-aarch64', '-M', 'virt', '-cpu', 'cortex-a53', '-m', '192', '-nographic', '-no-reboot', '-net', 'none',
               '-kernel', kernel, '-initrd', ROOT/'initrd', '-append', f'console=ttyAMA0 quiet panic=-1 rdinit=/init {words}',
               '-drive', f'if=none,id=d,format=raw,file={card}', '-device', 'virtio-blk-device,drive=d').stdout
    return [line.strip() for line in text.splitlines()
            if re.match(r'NO |BAD|READS|PIECES|FREE|NAMELESS|DONE|.*(exFAT-fs|BUG|WARN|Oops|panic)', line)]


def quiet(lines):
    """Without the numbers that may differ and the kernel's message that is rationed by time."""
    return [line for line in lines if not line.startswith('READS') and 'failed to bmap' not in line]


def differ(one, two):
    return list(difflib.unified_diff(quiet(one), quiet(two), 'OLD', 'NEW', '', '', 0))


def copy(card, name):
    run('cp', '--sparse=always', card, card.with_name(name))
    return card.with_name(name)


def damage(card, chance):
    """Entries that the files' chains use get a wrong value."""
    with card.open('r+b') as f:
        boot_sector = f.read(512)
        table, = struct.unpack_from('<I', boot_sector, 80)
        count, = struct.unpack_from('<I', boot_sector, 92)
        table <<= boot_sector[108]
        f.seek(table)
        fat = bytearray(f.read(4 * (count + 2)))
        used = [i for i in range(2, count + 2) if 2 <= struct.unpack_from('<I', fat, 4 * i)[0] < count + 2]
        for at in chance.sample(used, min(len(used), 6)):
            value = chance.choice((0, 0xfffffff7, 0xffffffff, count + 2, 0xfffffff0, chance.choice(used)))
            struct.pack_into('<I', fat, 4 * at, value)
        f.seek(table)
        f.write(fat)


def same(one, two):
    """No row of 32 bytes differs, but for a file's times and exFAT's sum over them."""
    rows = []
    with one.open('rb') as a, two.open('rb') as b:
        while x := a.read(1 << 20):
            y = b.read(1 << 20)
            if x != y:
                rows += [(i, x[i:i+32].hex(), y[i:i+32].hex()) for i in range(0, len(x), 32)
                         if any(p != q and k not in (2, 3, *range(8, 25)) for k, (p, q) in enumerate(zip(x[i:i+32], y[i:i+32])))]
    return rows


def one_round(seed):
    chance, wrong = random.Random(seed), []
    cluster = ('4K', '128K', '32K', '512')[seed % 4]
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        card = Path(temp)/'card'
        run('truncate', '-s', f'{SIZES[cluster]}M', card)
        made = run('mkfs.exfat', '-c', cluster, card)
        assert not made.returncode, made
        cards = [copy(card, 'old'), copy(card, 'new')]
        written = [boot(kernel, c, f'seed={seed}') for kernel, c in zip(KERNELS, cards)]
        for lines, c in zip(written, cards):
            checked = run('fsck.exfat', '-n', c)
            wrong += [line for line in lines if not re.match('READS|PIECES|FREE|DONE', line)]
            wrong += [] if lines[-1:] == ['DONE'] else [('not done', lines)]
            wrong += [checked.stdout[-400:]] if checked.returncode else []
        pieces = 0, 0
        for old, new in zip(*([line for line in lines if line.startswith('PIECES')] for lines in written)):
            what, need, most, found = re.match(r'PIECES (.*), (\d+) clusters, longest run (\d+): (.*)', new).groups()
            pieces = pieces[0] + (not old.endswith(': 1')), pieces[1] + (found != '1')
            if what.startswith('more'):
                right = found == 'errno 28'
            else:
                right = found.isdigit() and (AHEAD_ONLY or (found == '1') == (int(most) >= int(need)))
            wrong += [] if right else [new]
        if AHEAD_ONLY:
            wrong += same(*cards)[:3] + differ(*written)
        reads = [boot(kernel, copy(cards[0], 'read'), f'seed={seed} read=1') for kernel in KERNELS]
        count = [[int(n) for line in lines if line.startswith('READS') for n in line.split()[1:]] for lines in reads]
        if any(quiet(lines) != ['DONE'] for lines in reads) or count[1][0] > count[0][0]:
            wrong.append(reads)
        damage(cards[0], chance)
        torn = [boot(kernel, copy(cards[0], 'read'), f'seed={seed} read=1') for kernel in KERNELS]
        wrong += differ(*torn) + ([] if torn[0][-1:] == ['DONE'] else [('not done', torn[0])])
        return (f'round {seed}, clusters {cluster}: {count[0][0]} reads of {count[0][1] // 2} KB before, {count[1][0]} of {count[1][1] // 2} KB after, '
                f'files not in one piece {pieces[0]} before, {pieces[1]} after, {len(quiet(torn[0])) - 1} errors with a damaged FAT'), wrong


if len(ARGS) not in (2, 3) or {'-h', '--help'} & set(ARGS):
    sys.exit(__doc__)
KERNELS, ROUNDS = ARGS[:2], int(ARGS[2]) if len(ARGS) > 2 else 16
with tempfile.TemporaryDirectory(prefix='bird-pieces.') as temp:
    ROOT = Path(temp)
    (ROOT/'root').mkdir()
    subprocess.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-Wall', '-Wno-unused-result', '-o', ROOT/'root/init',
                    HERE/'check-exfat-pieces.c'], check=True)
    with (ROOT/'initrd').open('wb') as f:
        subprocess.run(['cpio', '-o', '-H', 'newc', '--quiet'], cwd=ROOT/'root', input=b'init\n', stdout=f, check=True)
    faults = 0
    with ThreadPoolExecutor(4) as pool:
        for text, wrong in pool.map(one_round, range(ROUNDS)):
            print('FAIL' if wrong else 'ok', text, *wrong, sep='\n     ' if wrong else ' ', flush=True)
            faults += bool(wrong)
    print(f'{ROUNDS} rounds, {faults} with a fault')
    sys.exit(bool(faults))
