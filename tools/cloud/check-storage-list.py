#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Can ext4-closed-list.patch cost a file or space on /storage, whatever happened to the card before?

    check-storage-list.py OLD NEW [CHAINS [FIRST]]

Also for ext4-late-super.patch. OLD and NEW are AArch64 Linux images without and with the patch (EXT4_FS, VIRTIO_BLK, VIRTIO_MMIO,
MAGIC_SYSRQ). One volume goes through several sessions, each with either kernel. A session deletes and
shortens open files, also on a full volume, and ends with a clean close, a cut, a freeze, a turn to
read-only, the emergency read-only of SysRq, or an ext4 error. All its writes are recorded. The power is then cut at
random writes, with up to three of the writes since the last flush missing, and the next session goes on from such a card, sometimes after
an e2fsck. Every cut card is opened by one kernel and then by the other. All files that stand there must be whole, and e2fsck must find nothing,
which it would for a deleted file that nobody freed. After an ext4 error e2fsck has to repair first, and only the files count. Linux without the patch makes one itself when
it is turned to read-only that way with a deleted file still open. e2fsck gets -f: with -p alone 1.47.0 frees the files
on the list, leaves them there and calls the volume clean, and either kernel then finds "bad orphan" files.
"""
import importlib
import random
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
log_entries = importlib.import_module('check-update-writes').log_entries
KERNEL = {'old': sys.argv[1], 'new': sys.argv[2]}
CHAINS = int(sys.argv[3]) if len(sys.argv) > 3 else 40
FIRST = int(sys.argv[4]) if len(sys.argv) > 4 else 0
SESSIONS, CUTS, SIZE = 5, 14, 24 << 20
ENDS = ('close', 'kill', 'kill', 'freeze', 'readonly', 'emergency', 'error')


def boot(work, which, disks, line, log=None):
    command = ['qemu-system-aarch64', '-M', 'virt', '-cpu', 'cortex-a53', '-m', '256', '-nographic', '-no-reboot', '-net', 'none',
               '-kernel', KERNEL[which], '-initrd', work.parent/'initrd', '-append', f'console=ttyAMA0 quiet panic=-1 rdinit=/init {line}']
    for n, disk in reversed(list(enumerate(disks))):  # The board counts its places from the last one.
        drive = f'driver=raw,node-name=n{n},file.driver=file,file.filename={disk}'
        if log:
            log.write_bytes(b'')
            drive = (f'driver=blklogwrites,node-name=n{n},file.driver=raw,file.file.driver=file,file.file.filename={disk},'
                     f'log.driver=raw,log.file.driver=file,log.file.filename={log}')
        command += ['-blockdev', drive, '-device', f'virtio-blk-device,drive=n{n}']
    text = subprocess.run(command, capture_output=True, text=True, errors='replace', timeout=600, stdin=subprocess.DEVNULL).stdout
    if 'DONE' not in text:
        raise SystemExit(f'the guest broke:\n{text[-3000:]}')
    return text


def cut_cards(base, log, chance, work):
    """Cards that a cut can leave: the last write, or any, with up to three missing of those since the last flush."""
    entries = list(log_entries(log, flushes=True))
    stops = sorted({len(entries)-1, *(chance.randrange(len(entries)) for _ in range(CUTS-1))})
    now, begin, before, cards = bytearray(base.read_bytes()), 0, {}, []
    for n, entry in enumerate(entries):
        if entry is None:
            begin, before = n+1, {}
        else:
            at, body = entry
            for i in range(at, at+len(body), 512):
                before.setdefault(i, bytes(now[i:i+512]))
            now[at:at+len(body)] = body
        if n in stops:
            window = [m for m in range(begin, n) if entries[m]]
            missing = set(chance.sample(window, min(len(window), chance.randrange(4)))) if n+1 < len(entries) else set()
            card = bytearray(now)
            if missing:
                for i, body in before.items():
                    card[i:i+512] = body
                for m in range(begin, n+1):
                    if entries[m] and m not in missing:
                        at, body = entries[m]
                        card[at:at+len(body)] = body
            path = work/f'cut{len(cards)}'
            path.write_bytes(card)
            cards.append((f'{n} of {len(entries)} without {sorted(missing)}', path))
    return cards


def chain(number):
    chance = random.Random(number)
    bad, seen, freed, clean = [], 0, 0, 0
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        work = Path(temp)
        card, log, base, copy = (work/name for name in ('card', 'log', 'base', 'copy'))
        subprocess.run(['truncate', '-s', str(SIZE), card], check=True)
        subprocess.run(['mkfs.ext4', '-q', '-b', '4096', '-J', 'size=4', '-O', 'orphan_file,metadata_csum', card], check=True)
        broken, story = False, []
        for session in range(SESSIONS):
            if chance.random() < .25:
                subprocess.run(['e2fsck', '-fy' if broken else '-fp', card], capture_output=True)
                story.append('e2fsck')
                broken = False
            which, end = chance.choice(('old', 'new', 'new')), chance.choice(ENDS)
            broken |= end in ('error', 'emergency')
            story.append(f'{which} {end}')
            shutil.copy(card, base)
            text = boot(work, which, [card], f'mode=work seed={number*100+session} end={end}', log)
            # A volume with an error noted refuses to be writable again while its list isn't empty.
            wrong = [line for line in text.splitlines() if re.search('BUG|WARN', line) or
                     re.search('NO |EXT4-fs error', line) and not broken]
            if wrong:
                bad.append((number, story[:], 'session', wrong[:4]))
            cards = cut_cards(base, log, chance, work)
            following = work/'following'
            shutil.copy(chance.choice(cards)[1], following)
            for turn, opened in enumerate(chance.sample(('old', 'new'), 2)):
                if turn == 1 and broken:
                    for _, path in cards:
                        subprocess.run(['e2fsck', '-fy', path], capture_output=True)
                text = boot(work, opened, [path for _, path in cards], 'mode=look')
                freed += len(re.findall('orphan inode|truncate', text))
                found = dict(re.findall(r'VOLUME (.) (.*)', text))
                if not broken and 'EXT4-fs error' in text or re.search('BUG|WARN', text):
                    bad.append((number, story[:], opened, re.findall('LOG .*', text)[:6]))
                for n, (name, path) in enumerate(cards):
                    seen += 1
                    if found.get(chr(97+n)) != 'damaged 0 close 0':
                        bad.append((number, story[:], opened, name, found.get(chr(97+n)), re.findall('DAMAGED .*', text)[:3]))
                    check = subprocess.run(['e2fsck', '-fn', path], capture_output=True, text=True)
                    clean += not check.returncode
                    if check.returncode and (not broken or turn):
                        bad.append((number, story[:], opened, name, check.stdout[-700:]))
            following.replace(card)
    return bad, seen, freed, clean


with tempfile.TemporaryDirectory(prefix='bird-list.') as temp:
    ROOT = Path(temp)
    (ROOT/'root').mkdir()
    subprocess.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-Wall', '-Wno-unused-result', '-o', ROOT/'root/init',
                    HERE/'check-storage-list.c'], check=True)
    with (ROOT/'initrd').open('wb') as f:
        subprocess.run(['cpio', '-o', '-H', 'newc', '--quiet'], cwd=ROOT/'root', input=b'init\n', stdout=f, check=True)
    totals, faults = [0, 0, 0], 0
    with ThreadPoolExecutor(4) as pool:
        for bad, *counts in pool.map(chain, range(FIRST, FIRST+CHAINS)):
            totals = [a+b for a, b in zip(totals, counts)]
            faults += len(bad)
            for row in bad[:3]:
                print('FAIL', *row, sep='\n     ', flush=True)
    print(f'{CHAINS} volumes, {totals[0]} cut cards opened, {totals[1]} times deleted or shortened files were left to free, '
          f'{totals[2]} clean for e2fsck, {faults} faults')
    sys.exit(bool(faults) or not totals[1])
