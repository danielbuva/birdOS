#!/usr/bin/env python3
"""Start Linux from an emulated card through bird-boot, and break it in every way.

    check-bird-boot.py QEMU UBOOT_DIRECTORY UBOOT_TGZ IMAGE DTB REVISED_DTB
    TWO_PARTS=1 check-bird-boot.py --ram 1024 QEMU UBOOT_DIRECTORY UBOOT_TGZ IMAGE SP_DTB

The 1 GiB check builds RG35XX SP START, tests the SPL header and leaves the panel to Linux.

QEMU has h700-qemu.patch, whose card goes on from where it was when the board
restarts, as a real one does. UBOOT_DIRECTORY comes from build-proper.sh with the
item panel-wake, UBOOT_TGZ is the archive both are made from, IMAGE a kernel
built with panel_early=1 and late_archive=1. The card is laid out like a unit's: the release's
long paths, 1 KiB clusters, U-Boot in the loader area. A small program stands
in for the first stage and leaves the card selected; BL31 is not in it.
Checks who started Linux, how often the watchdog had to help, and that the
panel arrives awake, and that this Linux clears the loader's count the way bird-ready
does: **run it with every release's kernel and tree**. No time printed here is a speed.
With BROTLI_TGZ, the archive that build.sh names, IMAGE needs held_core=1 too, and
kernels of two halves for two cores (pair.py) are tested as well, with SPLIT instead of the zstd kernel.
With TWO_PARTS=1 bird-boot is built in two parts (kernel/bird-boot/agreement.h), and what can happen to START is
tested too.
With START_FILE, the START that a build ships, that one is used instead of one from this source.
With HALVES, a directory that keeps the packed kernels, every case has a kernel in two halves, as builds have
it since 26, and START knows no other. Needs TWO_PARTS, BROTLI_TGZ and a U-Boot with the item small-kernel.
With ZSTD_HALVES, the Linux tree that build.sh names, in place of BROTLI_TGZ: zstd halves. U-Boot can't start those, so START tries again.
With FOUR_CORES=1 too: many frames on four cores (frames.c).
With LOCKED, a directory with bird-boot.bin, bird-boot.dtb and bird-boot.elf of a finished loader file, that locked
part is used instead of one from this source.
With LOADER, a finished loader file, it stops unless bird-boot and U-Boot are byte for byte the ones in it.
With SPLIT, a directory of tools/kernel-split/order.py whose kernel has kernel-split.patch and
BIRD_LATE_TEST, only starts with late code are tested (docs/KERNEL_SPLIT.md). IMAGE is not used
then, and UBOOT_DIRECTORY needs the item small-kernel.
With SESSION=1, for a kernel with card-kept.patch, starts in which it goes on with the loader's card session are tested too.
With CARD18=1 START can take the card to 1.8 V before it reads the kernel (faster.c), and only that is tested. QEMU needs
h700-card-1v8.patch too, IMAGE card-1v8.patch and card-1v8-tuning.patch.
With a build of two kernels CARD18=unasked is one that can and whose selector doesn't ask. CARD18=left the same, after one that did.
With SPLIT_CARD=1, WHOLE and IN_TWO, check every late read with h700-late.patch and late-card-test.patch.
With OLDER=/path/to/boot, run just the cross-build recovery cases. See docs/KERNEL_SPLIT.md.
With KERNEL_FIRST=1 every start has the word with which START reads the kernel before the tree.
Needs aarch64-linux-gnu-gcc, cpio, zstd, lz4, dosfstools, mtools and sfdisk.
"""
import argparse
import functools
import gzip
import hashlib
import os
from pathlib import Path
import random
import re
import runpy
import struct
import subprocess
import sys
import tempfile
import time
import zlib

HERE = Path(__file__).resolve().parent
BOOT = HERE.parent.parent / 'kernel/bird-boot'
shared = runpy.run_path(str(HERE / 'check-loader-start.py'))
loader_build = runpy.run_path(str(HERE / 'check-loader-build.py'))
FIRST, UBOOT_SECTOR = 32768, runpy.run_path(str(BOOT / 'package.py'))['UBOOT_SECTOR']
MARKS = range(1, 7)
ARMED, TRIED, FAILED = 0x42545231, 0x42545232, 0x42545230
MARK = runpy.run_path(str(BOOT / 'branch.py'))['MARK']
STAGE = 0x4c000000    # the stand-in for the first stage
RELEASE = '/bird-releases/v0.0.0-check'
SELECTOR = f'''LABEL BIRD
  LINUX {RELEASE}/KERNEL
  INITRD {RELEASE}/bird-initramfs.cpio.gz
  FDT {RELEASE}/dtb.img
  APPEND {shared['APPEND']}
'''
SECOND = b''     # the second part of the early archive, with IN_TWO
TWO, HALVES = bool(os.environ.get('TWO_PARTS')), os.environ.get('HALVES')
ALONE = bool(os.environ.get('ZSTD_HALVES'))
FOUR = bool(os.environ.get('FOUR_CORES'))
PACKER = 'frames' if FOUR else 'zstd' if ALONE else os.environ.get('BROTLI_TGZ')     # what pair.py wants
AGREED = int(re.search(r'^#define AGREED_VERSION\t(\d+)$', (BOOT / 'agreement.h').read_text(), re.M)[1])
if TWO:     # a build with a START has a Linux that says when it runs, and may wait for its archive
    SELECTOR = SELECTOR.replace('APPEND ', 'APPEND bird.unfinished=1 bird.start=1 bird.archive=late ')
# With SPLIT, WHOLE is the Image of the same source linked whole, with the archive's second part inside, and only starts of a build
# that has both kernels are tried (README.md, "Both kernels in one build").
WHOLE = os.environ.get('WHOLE')
SPLIT_CARD = os.environ.get('SPLIT_CARD') == '1'
OLDER = os.environ.get('OLDER')
if OLDER and (SPLIT_CARD or not WHOLE or not os.environ.get('SPLIT') or not os.environ.get('IN_TWO')
              or os.environ.get('CARD18') != '150' or os.environ.get('KERNEL_FIRST')):
    sys.exit('OLDER needs WHOLE, SPLIT, IN_TWO, CARD18=150 and neither SPLIT_CARD nor KERNEL_FIRST')
if SPLIT_CARD:
    if not WHOLE or not os.environ.get('IN_TWO') or not os.environ.get('SPLIT'):
        sys.exit('SPLIT_CARD needs WHOLE, SPLIT and IN_TWO')
    import split_card
SPLIT_COUNT = os.environ.get('SPLIT_COUNT')
if SPLIT_COUNT and (not SPLIT_CARD or os.environ.get('ONLY') != 'TF1 good$'):
    sys.exit("SPLIT_COUNT needs SPLIT_CARD=1 ONLY='TF1 good$'")
if WHOLE:
    SELECTOR = SELECTOR.replace('APPEND ', 'APPEND bird_release=v0.0.0-check ')
# With KERNEL_FIRST=1 the selector names the panel: START reads the kernel before the tree and before the archive's place.
KERNEL_FIRST = bool(os.environ.get('KERNEL_FIRST'))
if KERNEL_FIRST:
    SELECTOR = SELECTOR.replace('APPEND ', 'APPEND bird.panel=original ')
# start.S: the second core's first two instructions
ARRIVE = struct.pack('<2I', 0x52800021, 0xb9000401)
# pair.c: dsb sy, smc #0
REFUSES = struct.pack('<2I', 0xd5033f9f, 0xd4000003)


def run(*command, **more):
    return subprocess.run([str(part) for part in command], check=True, **more)


def place(name):
    """Where a file of a case lies. The selectors are outside the release."""
    return {'selector': '::extlinux/extlinux.conf', 'second': '::extlinux/trial.conf', 'spare': '::extlinux/spare.conf'}.get(name, f'::{RELEASE}/{name}')


def card(work, files, scattered, close_data=False):
    """files: name in the release, bytes. Returns the image, where each file starts and KERNEL's pieces."""
    fat, image, small = work / 'fat', work / 'card', work / 'small'
    for path, size in ((fat, 100 << 20), (image, 4 << 30)):    # above 2 GiB: block addresses
        path.unlink(missing_ok=True)
        with open(path, 'wb') as file:
            file.truncate(size)
    run('mkfs.vfat', '-F32', '-s2', '-n', 'BIRD', fat, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    run('mmd', '-i', fat, '::extlinux', '::bird-releases', f'::{RELEASE}', f'::{RELEASE}/new')
    if scattered:
        # Fill the card, then open holes of 300 KiB, 15 MB in all. What comes after is in pieces.
        run('mmd', '-i', fat, '::hole')
        small.write_bytes(bytes(300 << 10))
        for i in range(100):
            run('mcopy', '-i', fat, small, f'::hole/{i}')
        free = re.search(r'([\d ]+) bytes free', subprocess.run(
            ['mdir', '-i', fat, '::'], stdout=subprocess.PIPE, text=True, check=True).stdout)[1]
        with open(small, 'wb') as file:
            file.truncate(int(free.replace(' ', '')) - 4096)
        run('mcopy', '-i', fat, small, '::hole/rest')
        run('mdel', '-i', fat, *(f'::hole/{i}' for i in range(0, 100, 2)))
    # The archive last, as a build for this order lies: what comes before it shares one piece of the FAT.
    for name, data in sorted(files.items(), key=lambda file: KERNEL_FIRST and 'initramfs' in file[0]):
        small.write_bytes(data)
        run('mcopy', '-i', fat, small, place(name))
    partitions = f'{FIRST},,c,*\n'
    if close_data:
        partitions = (f'{FIRST},{fat.stat().st_size // 512},c,*\n'
                      f'{split_card.DATA_START // 512},{split_card.DATA_SIZE // 512},7\n')
    run('sfdisk', '-q', image, input=partitions.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if close_data:
        split_card.make_data(image)
    ranges = {name: re.findall(r'<(\d+)(?:-\d+)?>', subprocess.run(
        ['mshowfat', '-i', fat, place(name)],
        stdout=subprocess.PIPE, text=True, check=True).stdout) for name in files}
    data = fat.read_bytes()
    reserved, tables, size = struct.unpack_from('<H', data, 14)[0], data[16], struct.unpack_from('<I', data, 36)[0]
    with open(image, 'r+b') as file:
        file.seek(FIRST * 512)
        file.write(data)
        file.seek(UBOOT_SECTOR * 512)
        file.write((work / 'uboot').read_bytes())
    starts = {name: FIRST + reserved + tables * size + (int(at[0]) - 2) * 2 for name, at in ranges.items()}
    return image, {**starts, 'FAT': FIRST + reserved}, len(ranges['KERNEL'])


def halves(work, image):
    """This Image as pair.py packs it. That takes minutes, so HALVES keeps the file."""
    key = hashlib.sha256(str(PACKER).encode() + b'\0')
    key.update(Path(image).read_bytes())
    made = Path(HALVES) / key.hexdigest()
    if not made.exists():
        run(sys.executable, '-B', BOOT / 'pair.py', PACKER, image, work / 'packed', stdout=subprocess.DEVNULL)
        made.write_bytes((work / 'packed').read_bytes())
    return made.read_bytes()


def hanging(work, image, always=False, pack=None):
    """A kernel that never begins when bird-boot starts it, or never at all. The watchdog bites half a second later, U-Boot's start goes on."""
    cc = os.environ.get('CROSS_COMPILE', 'aarch64-linux-gnu-')
    data, at = bytearray(Path(image).read_bytes()), 0x8000    # nothing lies between the header and the code
    assert not any(data[at:at + 256])
    first, = struct.unpack_from('<I', data, 4)
    assert first >> 26 == 5
    (work / 'hang.S').write_text('''
        .globl _start
_start: ldr     x9, =0x07000118
        ldr     w10, [x9]
        ldr     w11, =0x42534601
        cmp     w10, w11
        b.eq    1f
        b       ''' + ('1f' if always else 'kernel') + '''
1:      ldr     x9, =0x030090a0
        mov     w10, #1
        str     w10, [x9, #0x14]
        str     w10, [x9, #0x18]
        mov     w10, #0x14af
        str     w10, [x9, #0x10]
        b       .
''')
    run(cc + 'gcc', '-nostdlib', '-static', f'-Wl,-Ttext={at:#x}',
        f'-Wl,--defsym=kernel={4 + (first & 0x3ffffff) * 4:#x}', '-Wl,--build-id=none', work / 'hang.S', '-o', work / 'hang.elf')
    run(cc + 'objcopy', '-O', 'binary', '-j', '.text', work / 'hang.elf', work / 'hang.bin')
    code = (work / 'hang.bin').read_bytes()
    data[at:at + len(code)] = code
    struct.pack_into('<I', data, 4, 5 << 26 | (at - 4) // 4)
    (work / 'hang').write_bytes(data)
    if pack:
        return pack(work / 'hang')
    if HALVES:
        return halves(work, work / 'hang')
    run('zstd', '-q', '-f', '-3', '--check', work / 'hang', '-o', work / 'hang.zst')
    return (work / 'hang.zst').read_bytes()


ROUNDS = 4                  # of check/stress.h: two through the caches, two from RAM


def trial(work, image, files, lab, form='lab', spare=None):
    """What trial.py puts on a unit: its files and U-Boot in one piece on the card. None of ours stay."""
    trials = runpy.run_path(str(BOOT.parent / 'uboot-fast/jump/trial.py'))
    folder, place = work / 'release', 5 << 20    # behind BIRD
    (folder / 'extlinux').mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        if data is None:
            continue
        (folder / ('extlinux/extlinux.conf' if name == 'selector' else name)).write_bytes(
            data.replace(b'APPEND ', b'APPEND bird_release=v0 ') if name == 'selector' else data)
    trials['image'].__globals__['device_tree'] = lambda tree: tree    # its watchdog stays: nobody feeds it here
    trials['image'].__globals__['stays_on'] = lambda archive: archive    # our small one has no such script
    start = files.get('START')
    if start and form == 'stress':
        start = (work / form / 'START').read_bytes()
    _, disk, uboot_at = trials['image'](folder, uboot=(work / 'uboot').read_bytes(), start=start, spare=spare)
    with open(image, 'r+b') as file:
        file.seek(UBOOT_SECTOR * 512)
        file.write(bytes(4096))
        file.seek(place * 512)
        file.write(disk)
        if lab != 'way back':       # there U-Boot has to find the card's own build
            file.seek(FIRST * 512)
            file.write(bytes(4096))
    payload = (work / form / 'jump.bin').read_bytes()
    for mark, value in ((trials['LBA'], b'bird_fat_lba=%08x' % place), (trials['UBOOT'], b'bird_uboot_at=%08x' % (place + uboot_at))):
        assert payload.count(mark) == 1
        payload = payload.replace(mark, value)
    (work / 'payload').write_bytes(payload)


def signed(start, flags=0, version=None, at=None, instruction=0):
    """START with other words in its head, or one other instruction, and the right checksum."""
    data = bytearray(start)
    if version is not None:
        struct.pack_into('<I', data, 8, version)
    struct.pack_into('<I', data, 24, flags)
    if at is not None:
        struct.pack_into('<I', data, at, instruction)
    struct.pack_into('<I', data, 4, zlib.crc32(data[8:]))
    return bytes(data)


def two_parts(start, damaged, unchecked, update, dies):
    """START missing, damaged, refused, hanging, and one whose kernel U-Boot can't start."""
    def spoiled(at):
        data = bytearray(start)
        data[at] ^= 1
        return bytes(data)
    ours, theirs, entry, alone = 'bird-boot', 'U-Boot', struct.unpack_from('<Q', start, 16)[0] - 0x4a100000, 1
    endless, back = 0x14000000, 0xd65f03c0
    hangs = signed(start, at=entry, instruction=endless)
    other = update['second'].replace(b'/KERNEL-new', b'/new/KERNEL')
    # The updater's word, by which Linux knows that the loader took the spare (offline.py).
    spared = {'spare': re.sub(rb'(?m)^(  APPEND .*)$', rb'\1 bird.spare=1', other), 'new/START': start, 'new/KERNEL': update['KERNEL-new']}
    return (
        ('no START', {'START': None}, {}, theirs, 0),
        ('START is damaged', {'START': spoiled(len(start) // 2)}, {}, theirs, 0),
        ("START's head is damaged", {'START': spoiled(17)}, {}, theirs, 0),
        ("START's last byte is damaged", {'START': spoiled(len(start) - 1)}, {}, theirs, 0),
        ('START is cut off', {'START': start[:-1]}, {}, theirs, 0),
        ('START goes on', {'START': start + b'\0'}, {}, theirs, 0),
        ('START is empty', {'START': b'x'}, {}, theirs, 0),
        ('START is for a later loader', {'START': signed(start, version=AGREED + 1)}, {}, theirs, 0),
        ('START never arrives', {}, {'lost': 'START'}, theirs, 1),
        ('the card stops in START', {}, {'fault': 'START'}, theirs, 1),
        ('START in pieces', {'START': start}, {'scattered': True}, ours, 0),
        ('START hangs', {'START': hangs}, {}, theirs, 1),
        # U-Boot must never be asked. A kernel without a checksum is one that only it starts.
        ('only START can start it', {'START': signed(start, alone)}, {}, ours, 0),
        ('only START can, after an unfinished start', {'START': signed(start, alone)}, {'unfinished': 1, 'count': 0x42534602}, ours, 0),
        ('only START can, after two', {'START': signed(start, alone)}, {'unfinished': 2, 'count': 0x42534603}, ours, 0),
        ('only START can, after three', {'START': signed(start, alone), 'KERNEL': unchecked}, {'unfinished': 3}, theirs, 0),
        ('only START can, and it hangs', {'START': signed(start, alone, at=entry, instruction=endless), 'KERNEL': unchecked}, {}, theirs, 3),
        ('only START can, and it gives up', {'START': signed(start, alone), 'KERNEL': unchecked}, {}, theirs, 3),
        ('only START can, and the card stops in the kernel', {'START': signed(start, alone)}, {'fault': 'KERNEL', 'count': 0x42534602}, ours, 1),
        ('only START can, and the selector never arrives', {'START': signed(start, alone)}, {'lost': 'selector', 'count': 0x42534602}, ours, 1),
        # The new build's folder has no START.
        ('a new build on trial has no START', {**update, 'second': other},
         {'trial': ARMED, 'after': FAILED}, ours, 1),
        ('a new build on trial, and START hangs', {**update, 'second': other,
                                                   'new/START': hangs}, {'trial': ARMED, 'after': FAILED}, ours, 1),
        # Only a START that is proven bad leads to the spare, and only once until somebody switches on again.
        ('START is damaged, with a spare', {'START': spoiled(len(start) // 2), **spared}, {'count': 0x42534604, 'new': True}, ours, 0),
        ('no START after two unfinished starts, with a spare', {'START': None, **spared}, {'unfinished': 2, 'count': 0x42534604, 'new': True}, ours, 0),
        ('a build from before the split, with a spare', {'selector': SELECTOR.replace('bird.start=1 ', '').encode(), 'START': None, **spared}, {}, theirs, 0),
        ('no selector names a kernel, with a spare', {'selector': None, **spared}, {'count': 0x42534604, 'new': True}, ours, 0),
        ('no START after three, with a spare', {'START': None, **spared}, {'unfinished': 3, 'count': 0x42534604, 'new': True}, ours, 0),
        ("START can't be read after three, with a spare", spared, {'dead': 'START', 'unfinished': 3, 'count': 0x42534604, 'new': True}, ours, 0),
        ('START is damaged, and the spare has had its turn', {'START': None, **spared}, {'unfinished': 4}, theirs, 0),
        ('START is damaged, and the spare hangs', {'START': None, **spared, 'new/START': hangs}, {}, theirs, 1),
        ('START is damaged, and the spare too', {'START': None, **spared, 'new/START': spoiled(17)}, {}, theirs, 0),
        ('START is damaged, and the spare has none', {'START': None, 'spare': other, 'new/KERNEL': update['KERNEL-new']}, {}, theirs, 0),
        ('START is damaged, and the spare says nothing', {'START': None, **spared, 'spare': bytes(300)}, {}, theirs, 0),
        ('an unfinished start is no reason for the spare', spared, {'unfinished': 1}, theirs, 0),
        ("a person's selector is no reason for the spare", {**spared, 'selector': SELECTOR.replace('LINUX', 'kernel').encode()}, {'unfinished': 1}, theirs, 0),
        # A build that was never tried is no spare.
        ('START is damaged, with a new build', {'START': None, **spared, 'spare': None, 'second': other}, {'unfinished': 1}, theirs, 0),
        ('a new build on trial has no START, with a spare', {**update, **spared, 'second': other, 'new/START': None}, {'trial': ARMED, 'after': FAILED}, ours, 1),
        ('only START can, after three, with a spare', {'START': signed(start, alone), 'KERNEL': unchecked, **spared},
         {'unfinished': 3, 'count': 0x42534604, 'new': True}, ours, 0),
        ('only START can, after three, and the spare hangs', {'START': signed(start, alone), 'KERNEL': unchecked, **spared, 'new/START': hangs},
         {'unfinished': 3}, theirs, 1),     # nobody reads START again, so U-Boot is asked
        # Whoever starts it, this Linux ends before it says that it runs. U-Boot cleared the count before it, for ever.
        ('Linux ends early every time', {'KERNEL': dies}, {'stops': True}, None, 5),
        ('Linux ends early every time, with a spare', {'KERNEL': dies, **spared}, {'count': 0x42534604, 'new': True}, ours, 3),
        ('Linux ends early every time, and the spare hangs', {'KERNEL': dies, **spared, 'new/START': hangs}, {'stops': True}, None, 5),
        ("nobody can read the kernel, with a spare", spared, {'dead': 'KERNEL', 'count': 0x42534604, 'new': True}, ours, 3),
        # 3 KiB long and dead near its end, or the folders beside it would come with the same read.
        ("nobody can read the selector, but the second", {'selector': SELECTOR.encode().ljust(3000), 'second': SELECTOR.encode()}, {'dead': 'selector', 'at': 2900, 'count': 0x42534603}, ours, 2),
        ('no selector but the second, after an unfinished start', {'selector': None, 'second': SELECTOR.encode()},
         {'unfinished': 1, 'count': 0x42534602}, ours, 0),
        # A program error at every start, as an unknown card could cause it. The count goes to U-Boot all the same.
        ('looking for a file goes wrong', {}, {'wrong': ('file_find', 0)}, theirs, 3),
        ('looking for a file never ends', {}, {'wrong': ('file_find', endless)}, theirs, 3),
        ('looking for a file goes wrong after two', {}, {'wrong': ('file_find', 0), 'unfinished': 2}, theirs, 2),
        ('looking for a file goes wrong on a trial', update, {'wrong': ('file_find', 0), 'trial': ARMED, 'after': FAILED}, theirs, 4),
        ('looking for the spare goes wrong', {'START': None, **spared}, {'wrong': ('spare', 0)}, theirs, 3),
        # Not even U-Boot can be read: the light, and all tries again for the next switch-on.
        ('opening the card goes wrong', {}, {'wrong': ('card_open', 0), 'stops': True}, None, 12),
        ('no selector but the second, after three', {'selector': None, 'second': SELECTOR.encode()}, {'unfinished': 3, 'stops': True}, None, 2),
    )


def whole_kernel(work, name, image):
    """The whole Image as a build with both kernels packs it: one zstd frame, which START and the loader's U-Boot unpack."""
    (work / name).write_bytes(image)
    run('zstd', '-q', '-f', '-19' if name == 'whole' else '-1', '--check', work / name, '-o', work / 'packed')
    return (work / 'packed').read_bytes()


def form_word(form, name='v0.0.0-check'):
    """The clock chip's word (README.md, "The word"): the build's name and what is known of its two kernels."""
    total = 2166136261
    for letter in name.encode():
        total = (total ^ letter) * 16777619 & 0xffffffff
    return total & ~255 | form


def recovery_build(folder, work):
    """Use the previous build's two kernels with their own late code and first program.

    Replace its early userspace with the check's observer, outside the signed
    build directory. This exercises kernel selection and startup, not signatures.
    """
    names = ('START', 'FAST', 'KERNEL', 'dtb.img', 'bird-initramfs.cpio.gz')
    files = {name: (folder / name).read_bytes() for name in names}
    archive = files['bird-initramfs.cpio.gz']
    sys.path.insert(0, str(BOOT.parent / 'rocknix/provision'))
    import offline
    front, late = offline.apart(archive)
    fast = files['FAST']
    if not late or not offline.belong(fast, hashlib.sha256(fast).hexdigest(), late):
        raise ValueError('recovery FAST and late code do not match')
    before = offline.middle(fast)
    split = HERE.parent / 'kernel-split'
    cpio = runpy.run_path(str(split / 'second.py'))
    init, = cpio['names'](cpio['plain'](front[before:]))['init']
    directory, program, link = 0o40755, 0o100755, 0o120777
    sleep = (work / 'sleep').read_bytes()
    first = newc({
        **{name: (directory, b'') for name in ('dev', 'proc', 'sys', 'run', 'opt', 'opt/bird')},
        'init': (program, init[2]),
        'opt/bird/bird-launcher': (link, b'/sleep'),
        'bird-init-shell': (link, b'/check-init'),
        'check-init': (program, (work / 'init').read_bytes()),
        'sleep': (program, sleep), 'bird-early.sh': (link, b'/sleep'),
    })
    # The gzip extra fields before the CPIO are code, even though
    # unpacking them as a filesystem produces no regular files.
    files['bird-initramfs.cpio.gz'] = offline.together(front[:before] + gzip.compress(first, 1), late)
    return files


def beside(files, work, start, revised):
    """A build with both kernels: the selector names the whole one, and START takes FAST beside it, as the clock chip's word says.
    files: of a good start of the split kernel."""
    image = Path(WHOLE).read_bytes()
    first = struct.unpack_from('<I', image, 4)[0]
    assert first >> 26 == 5     # its second instruction jumps to the start of the code
    looping = struct.pack('<I', 0x14000000).join((image[:4], image[8:]))
    fast, archive = files['KERNEL'], files['bird-initramfs.cpio.gz']
    files = {**files, 'KERNEL': whole_kernel(work, 'whole', image), 'FAST': fast}
    ours, theirs, new = 'bird-boot', 'U-Boot', 'v0.0.0-new'
    card = os.environ.get('CARD18')
    at18 = card not in (None, *UNASKED)
    if at18:
        files['selector'] = files['selector'].replace(b'APPEND ', b'APPEND bird.card18=150 ')
    late = archive.rindex(b'BIRDLATE')

    def spoiled(name, at):
        data = bytearray(files[name])
        data[at] ^= 1
        return {**files, name: bytes(data)}

    def words(text):
        return {**files, 'selector': files['selector'].replace(b'APPEND ', b'APPEND ' + text.encode())}

    def as_fast(image):
        late_bytes, rest, middle = struct.unpack_from('<Q2I', fast, 48)
        runpy.run_path(str(HERE.parent / 'kernel-split/split.py'))['halves'](PACKER, image, late_bytes, rest, work / 'fast-hangs', middle)
        return (work / 'fast-hangs').read_bytes()
    # What ran: the fast one, the same with the card at 3.3 V, the whole one from START, or from U-Boot.
    ran = {
        'fast': (ours, {'boot form': b'fast\0', 'late': True, 'held': True, 'count': 0x42534601, 'mhz': 150 if at18 else 0,
                        **({'steps': (r'clock 150000000, mode 3',)} if at18 else {})}),
        'slow card': (ours, {'boot form': b'fast\0', 'late': True, 'held': True, 'count': 0x42534601, 'without': ('supply 1.8',)}),
        'whole': (ours, {'boot form': b'whole\0', 'late': False, 'held': False, 'count': 0x42534601, 'without': ('supply 1.8',)}),
        'U-Boot': (theirs, {'boot form': b'', 'late': False, 'held': False}),
    }

    def row(name, what, word, moved, change=files, restarts=0, **options):
        who, usual = ran[what]
        if what == 'U-Boot' and restarts:
            usual = {**usual, 'count': 0x42534601 + restarts}
        for key, build in ('before', word), ('after', moved):
            if not isinstance(build, tuple):
                build = (build,) if build is not None else None
            options[f'form {key}'] = form_word(*build) if build else 0
        if at18 and who == ours:
            usual = {'note': 0, **usual}
        if card in UNASKED:     # whatever happens, nobody asks the card and nobody touches the supply of its pins
            options = {**UNASKED[card], **options, 'without': ('supply', 'command 11', r'asked for 1\.8 V')}
        return (f'both kernels, {name}', change, {**({'session': 0x4567, 'v18': 'on,eye=50:60,step=30'} if card else {}), 'again': False, **usual, **options}, who, restarts)
    if SPLIT_CARD:
        linked = os.environ['SPLIT']
        layout = runpy.run_path(str(HERE.parent / 'kernel-split/split.py'))
        table = layout['places_of'](Path(linked))['bird_late_table']
        cases = tuple(split_card.cases(row, words, divided(linked)[0], table, fast, archive, layout))
        plan = cases[0][2]['plan']
        first, prefix, rest = split_card.payload_sectors(fast, archive, plan)
        print(f'TF1 payload without faults, 512-byte sectors: FAST {first}, archive prefix {prefix}, '
              f'Linux {rest} in {len(plan)} reads, total {first + prefix + rest}', flush=True)
        return cases
    entry = struct.unpack_from('<Q', start, 16)[0] - 0x4a100000
    hangs = signed(start, at=entry, instruction=0x14000000)
    (work / 'fast-front').write_bytes(divided(os.environ['SPLIT'])[0])
    fast_hangs, fast_spoiled = hanging(work, work / 'fast-front', pack=as_fast), spoiled('FAST', len(fast) // 4)['FAST']
    # The next build, as the updater leaves it for its one try.
    newer = files['selector'].replace(b'/KERNEL', b'/new/KERNEL').replace(b'bird_release=v0.0.0-check', b'bird_release=' + new.encode() + b' bird.is=new')
    update = {**files, 'second': newer, 'new/START': start, 'new/KERNEL': files['KERNEL'], 'new/FAST': fast}
    trial = {'trial': ARMED, 'after': FAILED}
    tried = {'trial': ARMED, 'after': TRIED, 'new': True}
    half = spoiled('KERNEL', len(files['KERNEL']) // 2)['KERNEL']
    if OLDER:
        previous = recovery_build(Path(OLDER), work)
        if all(previous[name] == files[name] for name in ('FAST', 'KERNEL', 'START')):
            raise ValueError('expected a distinct recovery build')
        prefix = RELEASE.encode() + b'/'
        second = newer.replace(prefix + b'bird-initramfs', prefix + b'new/bird-initramfs').replace(
            prefix + b'dtb.img', prefix + b'new/dtb.img')
        armed = {**files, **previous, 'second': second, **{'new/' + k: files[k] for k in previous}}
        fallback = {**files, 'spare': second.replace(b'APPEND ', b'APPEND bird.spare=1 '),
                    **{'new/' + k: v for k, v in previous.items()}}
        return (
            row('previous fast control', 'fast', None, None, {**files, **previous}),
            row('previous whole control', 'whole', 0x10, 0x11, {**files, **previous}),
            # A retry after FAST inherits a card already at 1.8 V. The two
            # marks for resuming it replace the seven for a fresh switch.
            row('previous fast after a damaged trial', 'fast', None, None,
                {**armed, 'new/FAST': fast_spoiled}, 1, marks=2, **trial),
            row('previous fast after a trial hangs', 'fast', None, None,
                {**armed, 'new/FAST': fast_hangs}, 1, marks=2, **trial),
            row('previous whole after a damaged second try', 'whole', 0x15, 0x16,
                {**armed, 'new/KERNEL': half}, 1, **trial),
            row('previous whole after START damage', 'whole', None, None,
                {**fallback, 'START': start[:-1] + b'?'}, count=0x42534604, new=True),
            row('previous whole after both kernels fail', 'whole', None, None,
                {**fallback, 'FAST': fast[:-5000], 'KERNEL': files['KERNEL'][:-5000]}, 3, count=0x42534604, new=True,
                without=(), note=1),
        )
    spared = {**{key: data for key, data in update.items() if key != 'second'}, 'spare': newer.replace(b'APPEND ', b'APPEND bird.spare=1 ')}
    blocks = archive[late + 64:]
    strange = {**files, 'bird-initramfs.cpio.gz': archive[:late + 64] + blocks[8192:] + blocks[:8192]}      # late code of another build: as long, and no block in its place
    linux_ends = dict(restarts=1, again=True)
    sys.path.insert(0, str(BOOT.parent / 'rocknix/provision'))
    import offline
    before = offline.middle(fast[:64])
    whole, code = offline.apart(archive)
    theme = gzip.compress(newc({'theme': (0o100644, random.Random(1).randbytes(300_000))}), 9, mtime=0)
    themed = offline.together(whole + theme, code)
    first = ()
    if KERNEL_FIRST:
        other = files['selector'].replace(b'bird.panel=original ', b'bird.panel=revised ')
        assert other != files['selector']
        first = (
            row('the revised panel named', 'fast', None, None, {**files, 'dtb.img': Path(revised).read_bytes(), 'selector': other}),
            row('the wrong panel named', 'U-Boot', None, 0x01, {**files, 'selector': other}, 1),
        )
    cores = ()
    if FOUR:
        cores = (
            row('all three cores refused', 'fast', None, None, held=False, refused=True, split=True),
            *(row(f'core {core} never comes and the others are refused', 'fast', None, None, refused=core, cores=online, split=True)
              for core, online in MISSING_CORES),
        )
    return (
        row('a good start', 'fast', None, None),
        *first, *cores,
        # What fails in the fast one leads to the whole one, by U-Boot.
        row('after an unfinished start', 'U-Boot', None, 0x01, unfinished=1, count=0x42534602),
        row('after two unfinished starts', 'U-Boot', None, 0x01, unfinished=2, count=0x42534603),
        row('no START', 'U-Boot', None, None, {**files, 'START': None}),
        row('START hangs', 'U-Boot', None, 0x01, {**files, 'START': hangs}, 1),
        row('no fast one', 'U-Boot', None, None, {**files, 'FAST': None}),
        row('the fast one damaged in its head', 'U-Boot', None, 0x01 if at18 else None, spoiled('FAST', 8), int(at18)),
        *(row(f'the fast one damaged {where}', 'U-Boot', None, 0x01, spoiled('FAST', at), 1)
          for where, at in (('in its first half', len(fast) // 4), ('at its end', len(fast) - 100))),
        row('the fast one cut off', 'U-Boot', None, 0x01 if at18 else None, {**files, 'FAST': fast[:-5000]}, int(at18)),
        row('the card stops in the fast one', 'U-Boot', None, 0x01, files, 1, fault='FAST'),
        # Linux itself finds what is wrong with its late code.
        row('late code from another build', 'U-Boot', None, 0x01, strange, **linux_ends),
        row('late code damaged', 'U-Boot', None, 0x01, spoiled('bird-initramfs.cpio.gz', (late + len(archive)) // 2), **linux_ends),
        row('no late code', 'U-Boot', None, 0x01, {**files, 'bird-initramfs.cpio.gz': archive[:late]}, **linux_ends),
        row('the middle part damaged', 'U-Boot', None, 0x01, spoiled('bird-initramfs.cpio.gz', 1000), **linux_ends),
        row('the fast Linux ends early', 'U-Boot', None, 0x01, words('bird.late_own=1 '), **linux_ends),
        # The word. One failure is forgotten with the next good start, two in a row are not.
        row('the fast one failed once and runs', 'fast', 0x01, 0x00),
        row('the fast one failed once and fails again', 'U-Boot', 0x01, 0x10, strange, **linux_ends),
        # START reads only the archive between the split kernel's pieces, or the whole file if it can't tell where that lies.
        row('the first good slow start', 'whole', 0x10, 0x11, lines=(r'Freeing initrd memory: \d{2,3}K',)),
        *(row(f'a slow start, {what}', 'whole', 0x10, 0x11, {**files, 'FAST': other}, lines=(rf'Freeing initrd memory: {len(archive) >> 20 or ""}\d+K',), never=(r'Freeing initrd memory: \d{2,3}K',))
          for what, other in (('and no fast one', None), ('and the fast one is another build\'s', fast[:48] + struct.pack('<Q', struct.unpack_from('<Q', fast, 48)[0] - 4096) + fast[56:]))),
        # A theme lies behind the archive, as themes.py puts it there, in a file of another length.
        *(row(f'{name}, with a theme', what, word, moved, {**files, 'bird-initramfs.cpio.gz': themed}, **options) for name, what, word, moved, options in (
            ('a good start', 'fast', None, None, {}),
            ('a slow start', 'whole', 0x10, 0x11, {'lines': (rf'Freeing initrd memory: {(len(themed) - len(archive[late:]) - before) // 4096 * 4}K',)}),
            ("U-Boot's start", 'U-Boot', 0x40, 0x40, {}))),
        row('the tenth good slow start', 'whole', 0x19, 0x1a),
        row('the whole one fails for the first time', 'U-Boot', 0x14, 0x1f, files, 1, fault='KERNEL'),
        row('the whole one failed once and runs', 'whole', 0x1f, 0x11),
        row('the whole one fails twice', 'U-Boot', 0x1f, 0x40, files, 1, fault='KERNEL'),
        row("the whole one is U-Boot's", 'U-Boot', 0x40, 0x40),
        # The one try, with the card at 3.3 V.
        row('the one try', 'slow card', 0x1a, 0x30),
        row('the one try with an empty battery', 'whole', 0x1a, 0x1a, tells='a4:13'),
        row('the one try with just enough battery', 'slow card', 0x1a, 0x30, tells='a4:14'),
        row('the one try fails in START', 'U-Boot', 0x1a, 0x20, spoiled('FAST', len(fast) // 4), 1),
        row('the one try fails in Linux', 'U-Boot', 0x1a, 0x20, strange, **linux_ends),
        row('the one try finds no fast one', 'U-Boot', 0x1a, 0x20, {**files, 'FAST': None}),
        row('switched off after the word and before the try', 'whole', 0x21, 0x20),
        row('the whole one for good', 'whole', 0x20, 0x20),
        row('the whole one for good fails', 'U-Boot', 0x20, 0x2f, files, 1, fault='KERNEL'),
        row('the whole one for good failed once and runs', 'whole', 0x2f, 0x20),
        row('the whole one for good fails twice', 'U-Boot', 0x2f, 0x40, files, 1, fault='KERNEL'),
        row('the fast one at 3.3 V', 'slow card', 0x30, 0x30),
        row('the fast one at 3.3 V fails', 'U-Boot', 0x30, 0x31, strange, **linux_ends),
        row('the fast one at 3.3 V failed once and runs', 'slow card', 0x31, 0x30),
        row('the fast one at 3.3 V fails twice', 'U-Boot', 0x31, 0x20, strange, **linux_ends),
        # Another build's word: its caution stays, its counts don't. Here after an update or back without a try, or the spare was selected.
        row("another build's failure", 'fast', (0x01, 'v0'), (0x01, 'v0')),
        row("another build's failure, and the fast one fails", 'U-Boot', (0x01, 'v0'), 0x01, strange, **linux_ends),
        row("another build's ten slow starts", 'whole', (0x1a, 'v0'), 0x11),
        row("another build's whole one for good, and it fails", 'U-Boot', (0x20, 'v0'), 0x1f, files, 1, fault='KERNEL'),
        row("another build's fast one at 3.3 V", 'slow card', (0x31, 'v0'), 0x30),
        row("another build's fast one at 3.3 V, and it fails", 'U-Boot', (0x30, 'v0'), 0x31, strange, **linux_ends),
        row('another build left it to U-Boot', 'whole', (0x40, 'v0'), 0x11),
        row('another build left it to U-Boot, and START fails', 'U-Boot', (0x40, 'v0'), 0x40, files, 1, fault='KERNEL'),
        # An update that is simply selected, as long as no build arms a try. The new build's fast one runs, hangs or is damaged.
        *(row(f"a new build selected, {told}, its fast one {how}", what if how == 'runs' else 'U-Boot' if fails else 'whole', (before, 'v0.0.0-check'),
              (before, 'v0.0.0-check') if before < 2 and how == 'runs' else (fails if fails and how != 'runs' else 0x30 if fails else 0x11, new),
              {**update, 'selector': newer, 'new/FAST': form}, int(bool(fails) and how != 'runs'), new=True)
          for before, told, what, fails in ((0x00, 'the fast one before', 'fast', 0x01), (0x01, 'the fast one had failed', 'fast', 0x01), (0x10, 'the whole one before', 'whole', 0),
                                            (0x20, 'the whole one for good', 'whole', 0), (0x30, 'the fast one at 3.3 V', 'slow card', 0x31), (0x40, "U-Boot's", 'whole', 0))
          for how, form in (('runs', fast), ('hangs', fast_hangs), ('is damaged', fast_spoiled))),
        # An update with a try. Nobody moves the word in the new build's try, so the old one finds it as it was.
        row('a new build on trial', 'fast', 0x00, 0x00, update, **tried),
        row('a new build on trial, from the fast one at 3.3 V', 'slow card', 0x30, 0x30, update, **tried),
        row('a new build on trial, from the whole one', 'whole', 0x15, 0x15, update, **tried),
        row("a new build on trial, from U-Boot's", 'whole', 0x40, 0x40, update, **tried),
        row('a new build on trial, its fast one damaged', 'slow card', 0x30, 0x30, {**update, 'new/FAST': fast_spoiled}, 1, **trial),
        row('a new build on trial, from the whole one, its whole one damaged', 'whole', 0x15, 0x16, {**update, 'new/KERNEL': half}, 1, **trial),
        # The second try, with the whole one. The updater has written that with the new build's name.
        row('a second try', 'whole', (0x50, new), (0x50, new), update, **tried),
        *(row(f'a second try, {what}', 'whole', (before, new), after, {**update, **change}, 1, **trial) for what, before, after, change in (
            ('and START hangs', 0x51, 0x30, {'new/START': hangs}),
            ('START damaged', 0x50, 0x00, {'new/START': start[:-1] + b'?'}),
            ('no START', 0x51, 0x30, {'new/START': None}),
            ('the whole kernel damaged', 0x50, 0x00, {'new/KERNEL': half}),
            ('Linux hangs', 0x50, 0x00, {'new/KERNEL': whole_kernel(work, 'looping', looping)}))),
        row('a second try went well, but the power went before the new build was selected', 'whole', (0x50, new), 0x00, update, **{**trial, 'trial': TRIED}),
        row('a second try that never began', 'whole', (0x51, new), 0x30, update),
        row('the old build after a failed second try', 'fast', 0x00, 0x00),
        row('the new build after a good second try', 'whole', 0x50, 0x11),
        row('the new build after a good second try, and START fails', 'U-Boot', 0x51, 0x1f, files, 1, fault='KERNEL'),
        *(() if card not in UNASKED else (
            row('Linux restarts in order', 'fast', None, None, words('check.restart=1 '), 1, note=0),
            row('the whole Linux restarts in order', 'whole', 0x10, 0x12, words('check.restart=1 '), 1, note=0))),
        *(() if card != 'left' else (
            row('the power was off after all', 'fast', None, None, v18='on,eye=50:60,step=30'),
            row('a crash that noted nothing', 'fast', None, None, before=0, note=0))),
        # The spare build starts because this one failed, so it takes no risk.
        row('START is damaged, with a spare', 'whole', None, None, {**spared, 'START': start[:-1] + b'?'}, count=0x42534604, new=True),
        row('START is damaged, with a spare, from the fast one at 3.3 V', 'whole', 0x30, 0x30, {**spared, 'START': start[:-1] + b'?'}, count=0x42534604, new=True),
        row('both damaged, with a spare', 'whole', None, None, {**spared, 'FAST': fast[:-5000], 'KERNEL': files['KERNEL'][:-5000]}, 3, count=0x42534604, new=True,
            **({'without': (), 'note': 1} if at18 else {})),       # the fast one had asked for 1.8 V
    )


def card_session(files, ran):
    """Linux goes on with the loader's card session (card-kept.patch). The emulated card's address is 4567.
    files and ran: of a case in which Linux starts well."""
    first, second, refused = r'\] +mmcblk0: p1\n', r'\] +mmcblk1: p1\n', "can't be taken over"
    return tuple((f'the card taken over{name}', files, {**ran, 'session': 0x4567, **options}, 'bird-boot', 0) for name, options in (
        ('', {'lines': (first,), 'never': (refused,), 'reset': False}),
        (', but under another address', {'session': 0x1234, 'lines': (first, refused), 'reset': True}),
        # Linux resets the card before its sixth and last try of a read. That has to find the same one again.
        (', its first sector unreadable five times', {'bad': 'crc@0x5', 'lines': (first,), 'never': (refused,), 'reset': True}),
        (', and one in the second slot', {'two cards': True, 'lines': (first, second), 'never': (refused,)}),
    ))


# START and both kernels can take the card to 1.8 V, and the selector doesn't ask. The card as after switching on, or as a build that
# did ask left it with a restart: at 1.8 V, with "restarts" noted. Its session is the loader's.
UNASKED = {'unasked': {'note': 0}, 'left': {'v18': 'card=18,eye=50:60,step=30', 'before': 4, 'note': 3}}
# The transfer at 1.8 V that is Linux's first of its own, in these starts. Before it: the kernel's two first parts, its rest, then
# the archive. With KERNEL_FIRST also the archive's chain and the tree.
GOES_ON = 7 if KERNEL_FIRST else 5


def card_faster(files, ran):
    """START takes the card to 1.8 V. v18 is the emulated card's behavior, note what the clock chip holds afterwards."""
    def at(asked_mhz, words='on', who='bird-boot', restarts=0, note=0, **options):
        asked = {**files, 'selector': files['selector'].replace(b'APPEND ', b'APPEND bird.card18=%d ' % asked_mhz)}
        lines = tuple(options.pop('lines', ()))
        words += '' if 'eye=' in words else ',eye=50:60'
        words += ',step=30'         # a guess, like the 70 of check-card-1v8.py
        options['lines'] = options.pop('says', ())
        return asked, {**(ran if who == 'bird-boot' else {}), 'session': 0x4567, 'v18': words, 'note': note, **options,
                       'steps': lines}, who, restarts
    def linux(mhz, up, note, who='bird-boot', **options):
        speed = {100: 'SDR50', 150: 'SDR104'}[mhz]
        asked, options, who, restarts = at(0, options.pop('v18'), who, 0, note, says=(f'new UHS-I speed {speed} ' if up else 'new high speed', r'mmcblk0: p1\n'), **options)
        return {**asked, 'selector': files['selector'].replace(b'APPEND ', b'APPEND bird.linux18=%d ' % mhz)}, options, who, restarts
    def ordered(case):
        asked, options, who, restarts = case        # its second start finds the card at 1.8 V, or doesn't ask it
        return {**asked, 'selector': asked['selector'].replace(b'APPEND ', b'APPEND check.restart=1 ')}, {**options, 'marks': 2}, who, restarts + 1
    never, fast, slow = 2, r'clock 100000000, mode 2, card 1.8, pins 1.8', r'clock 150000000, mode 3, card 1.8, pins 1.8'
    theirs = 'U-Boot'
    # Linux goes on with that card (card-1v8-start.patch). Whatever goes wrong there, it finds the card once more.
    goes_on = (
        (', and Linux goes on', at(100, mhz=100, lines=[fast], says=['new UHS-I speed SDR50 .* at address 4567', r'mmcblk0: p1\n'], reset=False)),
        (', and Linux goes on at 150 MHz', at(150, mhz=150, lines=[slow], says=['new UHS-I speed SDR104 .* at address 4567', r'mmcblk0: p1\n'], reset=False)),
        (', and Linux doesn\'t go on at 50 MHz', at(100, 'eye=0:30', mhz=50, note=never, says=['new high speed', r'mmcblk0: p1\n'], without=('restarts',))),
        (', and Linux reads badly', at(100, f'fail=rcrc@{GOES_ON}', mhz=100, says=['new UHS-I speed SDR50', r'back from 1.8 V \(error\): 50 MHz', r'mmcblk0: p1\n'])),
        # The window shrinks to a point as Linux begins. What START's read still brings comes well, the test to both sides fails.
        (', and Linux finds no room', at(100, f'eye2=35:3@{GOES_ON - 1}', mhz=100, says=["can't be taken over", 'new high speed', r'mmcblk0: p1\n'])),
        (', and Linux hears nothing', at(100, f'fail=resp@{GOES_ON}', mhz=100, says=['new UHS-I speed SDR50', r'back from 1.8 V \(error\): 50 MHz', r'mmcblk0: p1\n'])),
        (', from memory, 100 MHz, and Linux goes on', at(100, mhz=100, lines=[fast], says=['new UHS-I speed SDR50 .* at address 4567'], reset=False, session=0x1111, lab='files')),
        (', from memory, 150 MHz, and Linux goes on', at(150, mhz=150, lines=[slow], says=['new UHS-I speed SDR104 .* at address 4567'], reset=False, session=0x1111, lab='files')),
    ) + tuple((f' by Linux{name}', linux(*case[:3], **{'v18': 'on', **case[3]})) for name, case in (    # bird.linux18, START leaves the card alone
        ('', (100, True, 0, {})), (' at 150 MHz', (150, True, 0, {})),
        (', left there by a restart', (150, True, 0, {'v18': 'card=18', 'without': ('command 11',)})),
        (', and it can\'t', (100, False, never, {'v18': 'offer=0', 'without': ('supply 1.8',)})),
        (', no answer to command 11', (100, False, never, {'v18': 'cmd11=refuse'})),
        (', an answer, and nothing happens', (100, False, never, {'v18': 'cmd11=nolow'})),
        (', the pins stay at 3.3 V', (100, False, never, {'v18': 'pins=stuck'})),
        (', no reading point', (150, False, never, {'v18': 'eye=50:0'})),
        (', it failed before', (150, False, never, {'before': 2, 'without': ('supply 1.8',)})),
        (', a start broke off in the middle', (150, False, never, {'before': 1, 'without': ('supply 1.8',)})),
        (', another card failed before', (150, True, 0, {'before': 3})),
        (', a start by U-Boot', (150, False, 0, {'who': theirs, 'without': ('supply 1.8',), 'unfinished': 1})),
        (', from memory', (100, True, 0, {'session': 0x1111, 'lab': 'files'})), (', from memory, at 150 MHz', (150, True, 0, {'session': 0x1111, 'lab': 'files'})),
    )) if os.environ['CARD18'] == 'kept' else ()
    # The kernel's first parts are read at the two sides of the reading point. One that doesn't come whole means today's clock,
    # and it is read again there. No restart, and nothing of it is kept.
    sides = tuple((f': the read at {side} side fails, {what} {where}', at(mhz, mhz=50, note=never, lines=['mode 1'], without=('restarts',),
                                                                           spoiled=(kind, 'KERNEL', number * (64 << 10) + offset, 1)))
                  for number, side in enumerate(('one', 'the other')) for mhz, kind, what, where, offset in (
                      (100, 'crc', 'a checksum in', 'its first block', 0), (150, 'crc', 'a checksum in', 'the middle', 32 << 10),
                      (100, 'crc', 'a checksum in', 'its last block', (64 << 10) - 512), (150, 'stop', 'cut off in', 'the middle', 32 << 10),
                      (100, 'none', 'no answer for', 'its first block', 0)))
    return tuple((f'the card at 1.8 V{name}', *case) for name, case in goes_on + sides + (
        (', 100 MHz', at(100, mhz=100, lines=[fast])),
        (', 150 MHz', at(150, mhz=150, lines=[slow])),
        (', left there by a restart', at(100, 'card=18', mhz=100, lines=[fast], without=('command 11',))),
        (', files in pieces', at(100, mhz=100, lines=[fast], scattered=True)),
        (': it can\'t', at(100, 'offer=0', note=never, without=('supply 1.8',))),
        (': not after an unfinished start', at(100, 'on', theirs, unfinished=1, without=('command 11',))),
        (': no answer to command 11', at(100, 'cmd11=refuse', theirs, 1, 1, without=('supply 1.8',))),
        (': an answer, and nothing happens', at(100, 'cmd11=nolow', theirs, 1, 1, without=('supply 1.8',))),
        (': command 11 is told in another way', at(100, 'cmd11=done10', theirs, 1, 1, without=('supply 1.8',))),
        (': command done comes twice', at(100, 'cmd11=echo', mhz=100, lines=[fast])),
        (': no 100 MHz', at(100, 'modes=3', mhz=50, note=never, lines=['mode 1'], without=('restarts',))),
        (': it misses resets afterwards', at(100, 'mute=3', mhz=100, lines=[fast])),
        # Dark until a real power off. The note then keeps this card at 3.3 V.
        (': it holds its lines low', at(100, 'low=99', None, 1)),
        (': the pins stay at 3.3 V', at(100, 'pins=stuck', theirs, 1, 1)),
        # It runs at 1.8 V and today's clock, and isn't asked again.
        (': another reading point', at(100, 'eye=0:30', mhz=50, note=never, lines=['mode 1'], without=('restarts',))),
        (': another reading point at 150 MHz', at(150, 'eye=0:30', mhz=50, note=never, lines=['mode 1'], without=('restarts',))),
        (': room on one side only', at(100, 'eye=62:30', mhz=50, note=never, lines=['mode 1'], without=('restarts',))),
        (': another reading point, left there by a restart', at(100, 'card=18,eye=0:30', mhz=50, note=never, without=('command 11', 'restarts'))),
        (': the chip measures 3.3 V', at(100, 'pins=blind', theirs, 1, 1)),
        (': damaged reads', at(100, 'fail=rcrc@3', theirs, 1, 1)),
        (': a read never ends', at(100, 'fail=hang@3', theirs, 1, 1)),
        (': no answers', at(100, 'fail=resp@3', theirs, 1, 1)),
        (': the card resets itself', at(100, 'fail=reset@3', theirs, 1, 1)),
        # The clock chip's note with this card's number, which an earlier case has shown.
        (': it failed before', at(100, before=2, note=2, without=('supply 1.8',))),
        (': a start broke off in the middle', at(100, before=1, note=2, without=('supply 1.8',))),
        (': another card failed before', at(100, before=3, mhz=100, lines=[fast])),
        # Linux says so before a restart. At 3.3 V afterwards, somebody had to switch off, because the ROM couldn't read it.
        (': it came back from a restart', at(100, 'card=18', before=4, mhz=100, lines=[fast], without=('command 11',))),
        (': it did not come back from a restart', at(100, before=4, note=never, without=('supply 1.8',))),
        (', and Linux restarts', ordered(at(100, mhz=100, lines=[fast]))),
        (', and Linux restarts, and the ROM can\'t read it', ordered(at(100, 'gone=1', note=never))),
        # birdjump: the card has another address than the note of the last real start says.
        (', from memory, 100 MHz', at(100, mhz=100, lines=[fast], session=0x1111, lab='files')),
        (', from memory, 150 MHz', at(150, mhz=150, lines=[slow], session=0x1111, lab='files')),
        (': from memory and nobody asks', at(0, session=0x1111, lab='files', without=('supply 1.8',))),
        (', from memory, damaged reads', at(100, 'fail=rcrc@3', theirs, 1, 1, session=0x1111, lab='way back')),
    ))


# What /init says besides (INIT in check-loader-start.py), and what some tests of late code want of it.
MORE = r"""    property("loader", T "chosen/bird,boot-loader");
    property("memory", T "memory/reg");
    printf("supply=%02x\n", !access(T "regulator-gpio-lcd-vdd/regulator-boot-on", F_OK));
    property("spl", T "chosen/bird,spl-ticks");
    property("held", T "chosen/bird,held-core");
    property("rounds", T "chosen/bird,two-cores");
    property("cores", "/sys/devices/system/cpu/online");
    int mem = open("/dev/mem", O_RDWR | O_SYNC);
    volatile unsigned *rtc = mmap(0, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, mem, 0x7000000);
    printf("count=%08x\n", rtc == MAP_FAILED ? ~0u : rtc[0x118 / 4]);
    printf("trial=%08x\n", rtc == MAP_FAILED ? ~0u : rtc[0x11c / 4]);
    printf("note=%08x\n", rtc == MAP_FAILED ? ~0u : rtc[0x120 / 4]);
    property("mhz", T "chosen/bird,card-mhz");
    property("steps", T "chosen/bird,card-ticks");
    property("cpu", T "chosen/bird,boot-cpu");
    property("args", T "chosen/bootargs");
    property("form", T "chosen/bird,boot-form");
    mkdir("/flash", 0755), mkdir("/flash/bird-releases", 0755);        /* bird-unfinished.h looks for the fast kernel */
    for (int i = 0; i < 2; i++) {
        const char *name = i ? "/flash/bird-releases/v0.0.0-new" : "/flash/bird-releases/v0.0.0-check";
        mkdir(name, 0755), close(chdir(name) ? -1 : open("FAST", O_WRONLY | O_CREAT, 0644)), (void)!chdir("/");
    }
    clear_unfinished("", 1);
    printf("word=%08x\n", rtc == MAP_FAILED ? ~0u : rtc[0x10c / 4]);
    printf("cleared=%08x\n", rtc == MAP_FAILED ? ~0u : rtc[0x118 / 4]);
    /* With code still on the card, sleep or switch off. */
    int used = klogctl(3, log, sizeof log - 1);
    log[used > 0 ? used : 0] = 0;
    if (strstr(log, "check.restart=1") && rtc != MAP_FAILED && !rtc[0x100 / 4]) {      /* once */
        rtc[0x100 / 4] = 1;
        reboot(RB_AUTOBOOT);
    }
    /* Only test_wait_end installs the wake hook and final notifier. On a
     * slow host the loader may already have read everything. In that case
     * a freeze would wait forever and power-off would test nothing. */
    int sleep_test = strstr(log, "bird.late_wait=1") != NULL;
    int off_test = strstr(log, "bird.late_wait=2") != NULL;
    int wait_for_load = !off_test;
    if (sleep_test || off_test) {
        const char marker[] = "test: code stays on the card";
        for (int i = 0; i < 1000 && !strstr(log, marker); i++) {
            usleep(10000);
            used = klogctl(3, log, sizeof log - 1);
            log[used > 0 ? used : 0] = 0;
        }
        if (!strstr(log, marker)) {
            puts("late test not armed");
            wait_for_load = sleep_test = off_test = 0;
        }
    }
    if (sleep_test) {
        int f = open("/sys/power/state", O_WRONLY);
        printf("slept=%d\n", (int)write(f, "freeze", 6));
        f = open("/dev/mmcblk0", O_RDONLY);
        lseek(f, 3 << 20, SEEK_SET);
        printf("then=%d\n", (int)read(f, log, 1 << 19));
    }
    /* Linux reads the rest of its code when it likes. */
    for (int i = 0; wait_for_load && i < 6000; i++) {
        used = klogctl(3, log, sizeof log - 1);
        log[used > 0 ? used : 0] = 0;
        if (!(strstr(log, "bird.late_")) || strstr(log, "bird-late: all")) break;
        usleep(10000);
    }
"""
THEN = r"""    if (off_test) klogctl(8, 0, 8), reboot(RB_POWER_OFF);
"""


@functools.cache
def divided(linked):
    """What split.py makes of a kernel that order.py linked: the front, the packed blocks, and the middle part if there is one."""
    split = runpy.run_path(str(HERE.parent / 'kernel-split/split.py'))
    with tempfile.TemporaryDirectory() as work:
        packer = split['pair']['frames']() if ALONE else split['pair']['encoder'](PACKER, Path(work)) if PACKER else None
        return split['split'](Path(linked), SECOND or None, packer, FOUR)


def newc(files):
    """An archive of {name: (mode, content)}."""
    out = b''
    for name, (mode, data) in [*files.items(), ('TRAILER!!!', (0, b''))]:
        out += ('070701' + ''.join(f'{n:08x}' for n in (0, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name) + 1, 0))).encode() + name.encode() + b'\0'
        out += bytes(-len(out) % 4) + data
        out += bytes(-len(out) % 4)
    return out


def archives(work, cc):
    """The archive in two (docs/KERNEL_SPLIT.md#the-archive-in-two), with the real small /init. What stands in for BusyBox is this
    check's own /init, so a start that says END has unpacked the second part. Returns that part, and the first one's files."""
    source = BOOT.parent / 'rocknix/stock-root/bird-early-init.c'
    run(cc, '-Os', '-ffreestanding', '-fno-builtin', '-fno-stack-protector', '-fno-pic', '-no-pie', '-static', '-nostdlib', '-o', work / 'small-init', source)
    (work / 'sleep.c').write_text('#include <unistd.h>\nint main(void) { for (;;) pause(); }\n')
    run(cc, '-O2', '-static', '-o', work / 'sleep', work / 'sleep.c')
    folder, program, link = 0o40755, 0o100755, 0o120777
    first = {**{name: (folder, b'') for name in ('dev', 'proc', 'sys', 'run', 'opt', 'opt/bird')}, 'init': (program, (work / 'small-init').read_bytes()),
             'opt/bird/bird-launcher': (program, (work / 'sleep').read_bytes()), 'bird-init-shell': (link, b'/usr/bin/busybox'),
             'bird-early.sh': (link, b'/usr/bin/sleep'), 'filler': (0o100644, (work / 'filler').read_bytes()[:200 << 10])}
    second = {**{name: (folder, b'') for name in ('usr', 'usr/bin', 'usr/lib')}, 'usr/bin/busybox': (program, (work / 'init').read_bytes()),
              'usr/bin/sleep': (program, (work / 'sleep').read_bytes()), 'usr/lib/filler': (0o100644, (work / 'filler').read_bytes()[200 << 10:])}
    if os.environ.get('WHOLE_SECOND'):      # what WHOLE needs inside, behind usr/default_cpio_list of its Linux
        Path(os.environ['WHOLE_SECOND']).write_bytes(newc({name: file for name, file in second.items() if 'filler' not in name}))
        sys.exit('written')
    return newc(second), first


MISSING_CORES = ((1, b'0,2-3\n'), (2, b'0-1,3\n'), (3, b'0-2\n'))


def held_pages(held, refused):
    """The precise core numbers and the pages Linux has to release (pair.h)."""
    if not held:
        return b''
    cores = (refused,) if refused and refused is not True else range(1, 4 if FOUR else 2)
    return b''.join(struct.pack('>2Q', core, 0x4bff0000 + core * 4096) for core in cores)


def late_code(linked, late, work, parts=None):
    """Starts of a split kernel. The tests in it run into missing code from a task, a read, an interrupt, with a
    lock held and on four cores at once. late: selector and archive of a build whose Linux may wait.
    With BROTLI_TGZ the front is two halves, so Linux also takes over the second core while code is missing."""
    split = runpy.run_path(str(HERE.parent / 'kernel-split/split.py'))
    front, late_part, before = divided(linked)
    archive = before + late['bird-initramfs.cpio.gz']
    two = PACKER
    if two:
        (work / 'front').write_bytes(front)
        split['halves'](two, work / 'front', len(late_part), split['rest'](Path(linked), front), work / 'front-two', len(before))
        kernel = (work / 'front-two').read_bytes()
    else:
        kernel = MARK + split['pack'](split['branch']['change'](front, 1), '--check')
    both = split['join'](archive, split['named'](kernel, late_part))
    first = len(both) - len(late_part)

    def files(words='', data=both):
        return {'selector': late['selector'].replace(b'APPEND ', b'APPEND ' + words.encode()), 'KERNEL': kernel,
                'bird-initramfs.cpio.gz': bytes(data)}

    def spoiled(at):
        data = bytearray(both)
        data[at] ^= 1
        return data
    name, ran, ours, theirs = 'bird-initramfs.cpio.gz', {'count': 0x42534601, 'late': True, 'held': bool(two)}, 'bird-boot', 'U-Boot'
    if WHOLE:
        # beside() supplies the damage cases for a build with two kernels.
        return (('split kernel', files(), ran, ours, 0),)
    again = {'again': True, 'late': False, 'split': True, 'why': 'did not arrive in time|reports an error'}
    none = {'split': False}
    damaged = {**none, 'why': 'a block is damaged'}
    middle = (first + len(both)) // 2
    in_two, in_middle, last = (), (), len(both) - 1000
    if before:      # START's second core unpacks this while Linux starts. U-Boot can't, so for that it is at the file's end once more
        at = {line.split()[2]: int(line.split()[0], 16) for line in subprocess.check_output(['aarch64-linux-gnu-nm', Path(linked) / 'vmlinux'], text=True).splitlines()}
        last -= struct.unpack_from('<2I', front, at['bird_late_table'] - at['_text'] + 16 + 16 * 64 + 24)[1]
        in_middle = (
            # Nobody but START starts zstd halves, and it finds the same damage again. The loader's spare build is for that, as for a damaged block.
            *((f'the middle part damaged, {what}', files(data=spoiled(place)), {**(none if ALONE else again), 'why': 'the middle part is damaged'},
               *((None, 2) if ALONE else (theirs, 1)))
              for what, place in (('its head', 100), ('its first piece', 1000), ('in between', len(before) // 2), ('its last piece', len(before) - 5000))),
            # The first core unpacks it then, and still says so in the page that is the second one's otherwise.
            ('the second core is refused, with a middle part', files(), {**ran, 'held': False, 'split': True, 'refused': True}, ours, 0),
            *(((f'core {core} never comes and the others are refused, with a middle part', files(),
                {**ran, 'split': True, 'refused': core, 'cores': cores}, ours, 0) for core, cores in MISSING_CORES) if FOUR else ()),
            ('U-Boot\'s copy of the middle part damaged', files(data=spoiled(len(both) - 1000)), {**ran, 'split': True}, ours, 0),
        )
    if parts:
        at = {line.split()[2]: int(line.split()[0], 16) for line in subprocess.check_output(['aarch64-linux-gnu-nm', Path(linked) / 'vmlinux'], text=True).splitlines()}
        place, size = struct.unpack_from('<2I', front, at['bird_late_table'] - at['_text'] + 16 + 16 * 64)

        def without(change):
            return split['join'](before + gzip.compress(newc({**parts, **change}), 1), split['named'](kernel, late_part))
        ends = {'init': (0o100755, (work / 'sleep').read_bytes().replace(b'\x7fELF', b'\x7fELG', 1))}
        # Each of those that end in a restart does so twice: from bird-boot, and from U-Boot behind it.
        in_two = (
            *((f'the second archive, {ms} ms after Linux begins', files(f'bird.late_archive={ms} '), {**ran, 'split': True}, ours, 0) for ms in (0, 4000)),
            *((f'the second archive with U-Boot, {ms} ms after Linux begins', files(f'bird.late_archive={ms} '),
               {'unfinished': 1, 'late': False, 'split': True}, theirs, 0) for ms in (0, 2900)),
            ('the second archive never arrives', files('bird.late_archive=90000 '), {**none, 'why': 'it did not arrive in time'}, None, 2),
            ('the second archive damaged', files(data=spoiled(first + place + size // 2)), {**none, 'why': 'the second archive is damaged'}, None, 2),
            ('the reader of the second archive never comes back', files('bird.late_archive_read=1 '), {**none, 'why': 'nothing went on for 10 s'}, None, 2),
            ('the menu is no program', files(data=without({'opt/bird/bird-launcher': (0o100755, b'nothing')})), {**none, 'why': 'no menu, starting over'}, None, 2),
            ('a file of the second archive is there already', files(data=without({'usr': (0o40755, b''), 'usr/lib': (0o40755, b''), 'usr/lib/filler': (0o100644, b'')})),
             {**none, 'why': 'no second part, starting over'}, None, 2),
            ('no deadline can start', files(data=without({'bird-early.sh': (0o120777, b'/nowhere')})), {**none, 'why': 'no deadline, starting over'}, None, 2),
            ('no shell can start', files(data=without({'bird-init-shell': (0o120777, b'/nowhere')})), {**none, 'why': 'no shell, starting over'}, None, 2),
            ('the small /init is no program', files(data=without(ends)), {**none, 'why': 'Kernel panic'}, None, 2),
        )
    return in_two + (
        *((f'late code, {ms} ms after everything else', files(f'bird.late_hold={ms} '), {**ran, 'split': True}, ours, 0)
          for ms in (0, 300)),
        # U-Boot has read everything, so here the time is only what the test says.
        *((f'late code with U-Boot, {ms} ms', files(f'bird.late_hold={ms} '), {'unfinished': 1, 'late': False, 'split': True},
           theirs, 0) for ms in (0, 1, 10, 30, 100, 300)),
        ('the card stops in the archive', files(), {**again, 'fault': name, 'at': len(archive) // 2}, theirs, 1),
        ('the card stops in the late code', files(), {**again, 'fault': name, 'at': middle}, theirs, 1),
        ('the card stops at the end of the late code', files(), {**again, 'fault': name, 'at': len(both) - 1000}, theirs, 1),
        ('the late code never arrives', files(), {**again, 'lost': name, 'why': 'never reached memory|a block is damaged' + ('|the middle part did not arrive in time' if before else '')}, theirs, 1),
        # The limit begins again with each piece that arrives, and here only the end of the hold makes the code usable.
        ('late code after eight seconds', files('bird.late_hold=8000 '), {**none, 'why': 'did not arrive in time'}, None, 2),
        ('missing code where code is brought in', files('bird.late_own=1 '), {**none, 'why': 'bringing in code needs missing code'}, None, 2),
        ('missing code where a core waits for code', files('bird.late_own=2 '), {**none, 'why': 'waiting for code needs missing code'}, None, 2),
        # With the card's driver at work, so the restart meets a card in use. Linux may
        # finish its start in the half second before the watchdog bites.
        ('missing code where code is brought in, after the drivers', files('bird.late_own=3 '), {**none, 'why': 'bringing in code needs missing code', 'on': True}, None, 2),
        ('missing code where a core waits for code, after the drivers', files('bird.late_own=4 '), {**none, 'why': 'waiting for code needs missing code', 'on': True}, None, 2),
        ('the first block damaged', files(data=spoiled(first + 1000)), damaged, None, 2),
        ('the last block damaged', files(data=spoiled(last)), damaged, None, 2),
        ('the file is short', files(data=both[:last - 4000]), damaged, None, 2),
        ('the file has no late code', files(data=archive), {**none, 'why': 'a block is damaged|not in the archive'}, None, 2),
    ) + in_middle     # not in front: main() takes its files from the first case


def out_of_time(trace):
    """bird-boot gives the card 8 s in all (BUDGET in card.c) and restarts half a second later. The emulated
    card is ten times slower than a real one, and time goes on while a busy computer runs something else."""
    first, bite = (float(re.search(f'^([0-9.]+) {what}', trace, re.M)[1]) for what in ('', 'watchdog'))
    return 8000 < bite - first < 15000      # a program that hangs meets the 16 s watchdog


def code_place(linked, length, name):
    """In a file of that length, the middle of the packed block with that function (tools/kernel-split/split.py)."""
    at = {line.split()[2]: int(line.split()[0], 16) for line in subprocess.check_output(['aarch64-linux-gnu-nm', Path(linked) / 'vmlinux'], text=True).splitlines()}
    front = divided(linked)[0]
    table = at['bird_late_table'] - at['_text']
    begin = at.get('bird_middle_end', at['bird_late'])
    packed, block = struct.unpack_from('<I', front, table)[0], (at.get(name, begin) >> 17) - (begin >> 17)
    start, size = struct.unpack_from('<2I', front, table + 16 + 16 * block)
    return length - packed + start + size // 2


def rest_of_code(files, place, ran):
    """The card's driver begins while late code is still on the card. Linux reads that itself, and a core that needs some of it
    in between the driver's own commands. files: of a kernel with BIRD_LATE_TEST. place: where in the archive's file the
    code of a probe is."""
    right = r'bird-late: rest test fff, \d+ misses, \d+ reads, \d+ writes, 0 wrong'
    rounds = r'bird-late: rest rounds: (\d+) of \1 right'
    gap = 'gap test {}, [1-9]\\d* slept'.format
    # Keep the old six-error boundary under test on an ordinary kernel.
    # A kernel with the guard must survive six, then restart on seven.
    symbols = subprocess.check_output(['aarch64-linux-gnu-nm', Path(os.environ['SPLIT']) / 'vmlinux'], text=True)
    attempts = 7 if ' mmc_recheck_boot_card' in symbols else 6
    slow = 16       # with 10 all of it may be there before the card's driver is due

    def case(name, words='bird.late_disk=7 ', who='bird-boot', restarts=0, **options):
        return (f'code still on the card{name}', files(words), {**ran, 'split': False, 'session': 0x4567, 'slow': slow, 'reset': False, 'lines': (right, 'bird-late: Linux read on from sector'),
                                                               **options}, who, restarts)

    def bad(what, times, probe=2):
        return {'spoiled': (what, 'bird-initramfs.cpio.gz', place(f'bird_probe_rest_{probe}'), times)}
    return (
        case(', needed at any moment'),
        case(', needed at any moment, and 300 reads more', 'bird.late_disk=7 bird.late_rounds=300 ', lines=(right, rounds)),
        *(case(f', and a read of it {how}', **bad(what, 4)) for what, how in (
            ('crc', 'damaged four times'), ('none', 'not answered four times'), ('stop', 'cut off four times'), ('late:300', '0.3 s late four times'))),
        case(', and one that nobody waits for is damaged four times', **bad('crc', 4, 1)),
        # Early, or /init has already told the loader that this start went well, and the next one isn't U-Boot's.
        # Each core counts its own failed reads. Two that need the same block share them, so this block is one that only the test needs.
        ('code still on the card, and it can\'t be read', files('bird.late_gap=1 '), {
            'again': True, 'late': False, 'session': 0x4567, 'slow': slow, 'why': "the card can't be read", **bad('crc', attempts, 7)}, 'U-Boot', 1),
        ("code still on the card, and it can't be read after the loader's count is cleared", files('bird.late_wait=3 '), {
            'again': True, 'late': False, 'session': 0x4567, 'slow': slow, 'why': "the card can't be read", **bad('crc', attempts, 11)}, 'U-Boot', 1),
        # The loader's read goes on or has just ended. Then the controller is as the loader left it.
        case(', needed as soon as threads run', 'bird.late_gap=4 ', lines=(r'gap test f, \d+ slept', 'bird-late: Linux read on from sector')),
        case(', needed when the loader has read and the driver isn\'t due', 'bird.late_gap=5 ',
             lines=('gap test f, 0 slept', 'bird-late: Linux read on from sector')),
        case(', needed when the loader has read and the driver isn\'t due, and a read of it damaged four times', 'bird.late_gap=5 ',
             lines=('gap test f', 'bird-late: Linux read on from sector.* [1-9]\\d* errors'), **bad('crc', 4, 5)),
        # Without the ROM's card session START reads all of it.
        case(', but the loader had to set up the card', '', session=0, slow=8, reset=False, lines=('bird-late: all',), never=('Linux read on',)),
        # While the card's driver sets it up.
        *(case(f', needed right before the driver begins, {who}', f'bird.late_gap={gap} ',
               lines=(right, 'bird-late: Linux read on from sector')) for gap, right, who in (
            (1, 'gap test 7, 0 slept', 'by three threads'), (2, 'gap test 8, 0 slept', 'on core 0 with interrupts off'),
            (3, 'test: no restart', 'by the thread that begins it'))),
        case(', needed right before the driver begins, and a read of it damaged four times', 'bird.late_gap=1 ',
             lines=('gap test 7, 0 slept', 'bird-late: Linux read on from sector.* [1-9]\\d* errors'), **bad('crc', 4, 5)),
        *(case(f', needed {when} while the driver sets the card up', f'bird.late_gap={gap} ',
               lines=(r'gap test: \d\d+ moments, [1-9]\d* of \d+ blocks needed', 'bird-late: Linux read on from sector.* 0 errors'), never=("can't be taken over",))
          for gap, when in ((6, 'at every step'), (7, 'on all cores'))),
        case(', and the card is not the one that the loader names', session=0x1234, reset=True),
        case(', and Linux resets the card in between', bad='crc@0x5', reset=True),
        case(', and all of it is overwritten', 'bird.late_over=1 ', lines=(r'test: \d{4} KB overwritten, (\d+) of \1 right, 0 wrong',)),
        case(', and Linux sleeps', 'bird.late_wait=1 ', lines=('test: all code is there before 3', 'slept=6', 'then=524288', 'bird-late: all'), reset=True),
        # A block in which nothing but the probe is in use, or a core would need it before.
        case(', and it can\'t be read when Linux wants to sleep', 'bird.late_wait=1 ', **bad('crc', 14, 8),
             lines=('slept=-1', 'then=524288', 'Linux read on.* 14 errors')),
        case(', and Linux switches off', 'bird.late_wait=2 ', lines=('test: all code is there before 3', 'reboot: Power down')),
    )


def code_at_18(cases, whole):
    """The same starts with the card at 1.8 V since START, every other one at 150 MHz: Linux reads late code at that speed, and one
    that fails is read again at a quarter of it. Then some that only a fast card can bring. In front stand those of late_code() where
    START reads everything itself, and it or the card fails. A card that stops later is Linux's to read again, as in the cases behind."""
    def at(mhz, name, files, options, who, restarts):
        files = {**files, 'selector': files['selector'].replace(b'APPEND ', b'APPEND bird.card18=%d ' % mhz)}
        steps = {100: (r'clock 100000000, mode 2',), 150: (r'clock 150000000, mode 3',)}[mhz]
        if options.pop('slower', 'spoiled' in options and who == 'bird-boot'):
            steps += ({100: r'clock 25000000, mode 2', 150: r'clock 37500000, mode 3'}[mhz],)
        return (f'{mhz} MHz, {name}', files, {'v18': 'on,eye=50:60,step=30', 'note': 0, 'mhz': 0 if restarts else mhz, 'steps': steps, **options}, who, restarts)
    # START itself finds a card with another address.
    cases = [(*case[:2], {**case[2], 'reset': None if 'switches off' in case[0] else case[2].get('reset')}, *case[3:])     # it goes back first
             for case in cases if case[2].get('session') == 0x4567]
    # START takes the card to 1.8 V only when it goes on with the loader's session.
    whole = [(*case[:2], {**case[2], 'session': 0x4567}, *case[3:]) for case in whole if re.search('middle part|second core|the card stops in the archive|the late code never arrives', case[0])]
    here = next(case for case in cases if case[0] == 'code still on the card, needed at any moment')
    early = next(case for case in cases if case[0].endswith('at every step while the driver sets the card up'))
    more = []
    for start in here, early:
        lines = tuple(line.replace(' 0 errors', '') for line in start[2]['lines'])
        for first in GOES_ON, GOES_ON + 1, GOES_ON + 4, GOES_ON + 8, GOES_ON + 16:       # the transfer at 1.8 V from which on all fail, as long as they are fast
            for kind in 'rcrc', 'resp', 'hang':
                name, files, options, who, restarts = start
                more.append((f'{name}, {kind} from transfer {first} on', files, {**options, 'lines': lines, 'never': (), 'reset': None, 'slower': kind == 'rcrc',
                             'v18': f'on,eye=50:60,step=30,fail={kind}@{first}'}, who, restarts))
    # Only a new start finds a card again that began anew at 3.3 V with nobody asking it to.
    more.append((f'{here[0]}, and the card resets itself', here[1], {**{key: value for key, value in here[2].items() if key not in ('count', 'held')},
                 'again': True, 'late': False, 'reset': None, 'lines': (), 'slower': False,
                 'v18': 'on,eye=50:60,step=30,fail=reset@8'}, 'U-Boot', 1))
    for start in here, early:       # late code is left, and nobody gets it any more
        more += [(f'{start[0]}, dead from transfer {first} on', start[1], {**{key: value for key, value in start[2].items() if key not in ('count', 'held')},
                  'again': True, 'late': False, 'reset': None, 'lines': (), 'never': (), 'slower': False, 'why': "the card can't be read|did not arrive in time",
                  'v18': f'on,eye=50:60,step=30,fail=dead@{first}'}, 'U-Boot', 1) for first in (GOES_ON, GOES_ON + 1, GOES_ON + 4, GOES_ON + 8)]
    # A trial's files, whose kernel has no test words.
    plain = {**here[1], 'selector': re.sub(rb'bird\.late_\w+=\d+ ', b'', here[1]['selector'])}
    more += [('late code from memory' + again, plain, {**here[2], 'lines': ('bird-late: Linux read on from sector.* 0 errors', 'mmc0: new UHS-I speed'), 'session': 0x1111, 'lab': 'files'}, *here[3:])
             for again in ('', ', the other speed')]
    asked = tuple(at((100, 150)[i % 2], case[0], case[1], dict(case[2]), *case[3:]) for i, case in enumerate(whole + cases + more))
    return (*asked, ('late code from memory, and nobody asks for 1.8 V', plain, {**more[-1][2], 'lines': ('bird-late: Linux read on from sector.* 0 errors', 'mmc0: new high speed'),
                                                                                 'v18': 'on,eye=50:60,step=30', 'note': 0, 'mhz': 0, 'steps': (), 'without': ('supply 1.8',)}, *here[3:]))


def boot(qemu, work, image, unfinished, fault, lost, dead, deaf, patience, lab=None, on=False, stage='stage', lines=(), bad=None, second=None, slow=10, v18=None, note=None, starts=1, supply=None, form=0, tells=None, ram=2048, tf1=None):
    out, trace = work / 'console', work / 'panel'
    out.unlink(missing_ok=True)
    trace.write_text('')
    guest = subprocess.Popen(
        [qemu, *(('-plugin', f'file={SPLIT_COUNT},counts={work}/counts') if SPLIT_COUNT else ()),
         '-M', 'h700', '-m', f'{ram}M', '-display', 'none', '-monitor', 'none', *(('-trace', 'sdcard_normal_command') if lines else ()),
         '-serial', f'file:{out}', '-drive', f'if=sd,index=0,format=raw,file={image}',
         *(('-drive', f'if=sd,index=2,format=raw,file={second}') if second else ()),
         '-device', f'loader,file={work / "sram"},addr={shared["SRAM"]:#x},force-raw=on',
         '-device', f'loader,file={work / ("payload" if lab else "bird-boot.bin")},addr={shared["PROPER"]:#x},force-raw=on',
         '-device', f'loader,addr={shared["PROPER"]:#x},cpu-num=0' if lab else f'loader,file={work / stage},cpu-num=0'],
        stdin=subprocess.DEVNULL, stderr=open(work / 'card-state', 'w'), env={
            **os.environ, 'H700_CARD_STATE': '1', 'H700_PANEL': str(trace), 'H700_CARD_SLOW': str(slow),
            'H700_UNFINISHED': str(unfinished), 'H700_CARD_FAULT': str(fault),
            'H700_CARD_LOST': str(lost), 'H700_CARD_DEAD': str(dead), **({'H700_PANEL_DEAF': '1'} if deaf else {}),
            **({'H700_1V8': f'log={work}/v18,{v18}', **({'H700_NOTE': hex(note)} if note else {})} if v18 else {}),
            **({'H700_TF1_ABSENT': str(tf1), 'H700_TF1_TRACE': '1'} if tf1 is not None else {}),
            **({'H700_CARD_BAD': bad} if bad else {}), 'H700_PMIC': '1', **({'H700_CPU_SUPPLY': str(supply)} if supply else {}),
            **({'H700_LEFT': f'700010c={form:x}'} if form else {}), **({'H700_PMIC_TELLS': tells} if tells else {})})
    try:
        # A Linux that restarts may come to its own END in the half second before. The last start counts.
        end, text, mark = time.monotonic() + patience, '', 0 if starts == 1 else None
        while time.monotonic() < end and guest.poll() is None and (on or mark is None or '\nEND' not in text[mark:] or not all(re.search(line, text) for line in lines)):
            time.sleep(0.1)
            # The menu's screen clears the console, with codes that have no line of their own.
            bitten = mark is None and trace.read_text().count('watchdog') == starts - 1
            text = re.sub(r'\r|\x1b\[[?\d;]*[A-Za-z]', '', out.read_text(errors='replace')) if out.exists() else ''
            if bitten:
                mark = len(text)
        off = [] if guest.poll() is None else ['switched off']
        return text, off + ([line.split(' ', 1)[1] for line in trace.read_text().splitlines()] +
                      (work / 'card-state').read_text().splitlines())
    finally:
        guest.kill()
        guest.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--ram', type=int, choices=(1024, 2048), default=2048)
    parser.add_argument('inputs', nargs=5, metavar='FILE')
    parser.add_argument('revised', nargs='?', metavar='REVISED_DTB')
    args = parser.parse_args()
    sp = args.ram == 1024
    if sp:
        if not TWO or KERNEL_FIRST:
            parser.error('--ram 1024 needs TWO_PARTS=1 and no named panel')
        os.environ['BIRD_DEVICE'] = 'rg35xxsp'
    elif not args.revised:
        parser.error('missing REVISED_DTB')
    qemu, folder, archive, image, dtb = args.inputs
    revised = args.revised
    folder = Path(folder)
    split = os.environ.get('SPLIT')
    if WHOLE:
        if not (TWO and ALONE and split):
            sys.exit('WHOLE needs TWO_PARTS, ZSTD_HALVES and SPLIT')
        os.environ['BESIDE'] = '1'
    if HALVES or ALONE:
        os.environ['HALVES_ONLY'] = '1'
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        cc = os.environ.get('CROSS_COMPILE', 'aarch64-linux-gnu-') + 'gcc'
        source = f'#include <sys/mman.h>\n#include <sys/reboot.h>\n#include <sys/stat.h>\n#include "{BOOT.parents[1] / "tools/system/bird-unfinished.h"}"\n' + shared['INIT'].replace('    int n = klog', MORE + '    int n = klog').replace('    pause();', THEN + '    pause();')
        if WHOLE:       # the whole kernel has no code to wait for
            wait = 'strstr(log, "bird.late_")'
            assert source.count(wait) == 1
            source = source.replace(wait, f'!access(T "chosen/bird,late-archive", F_OK) && {wait}')
        if SPLIT_CARD:
            wait = '    /* Linux reads the rest of its code when it likes. */'
            assert source.count(wait) == 1
            source = '#define _GNU_SOURCE\n#include <signal.h>\n#include <sys/signalfd.h>\n#include <termios.h>\n' + source
            source = source.replace(wait, split_card.RECLEAR + split_card.CLOSE_DATA + wait)
            source = source.replace('    int n = klog', split_card.READ_CARD + '    int n = klog')
        (work / 'init.c').write_text(source)
        run(cc, '-O2', '-static', '-o', work / 'init', work / 'init.c')
        (work / 'filler').write_bytes(random.Random(1).randbytes(3 << 20))
        listing, large = (subprocess.run(['cpio', '--quiet', '-o', '-H', 'newc'], input=names, cwd=work,
                                         stdout=subprocess.PIPE, check=True).stdout
                          for names in (b'init\n', b'init\nfiller\n'))
        # A split build uses only the front in late_code(). The whole Image
        # may be larger than the 128 frames that fit in FAST.
        if not split:
            run('zstd', '-q', '-19', '--check', image, '-o', work / 'zstd')
            run('zstd', '-q', '-19', '--no-check', image, '-o', work / 'unchecked')
            run(sys.executable, '-B', BOOT / 'branch.py', image, work / 'arm64')
            run('zstd', '-q', '-19', '--check', work / 'arm64', '-o', work / 'arm64.zst')
            if not HALVES:
                run('lz4', '-q', '-9', '-B7', '--content-size', image, work / 'lz4')
        sram = loader_build['spl_header']((folder / 'spl/sunxi-spl.bin').read_bytes(), args.ram)
        struct.pack_into('<7Q', sram, 0x68, *MARKS, 0x31535042)    # what the first stage leaves
        (work / 'sram').write_bytes(sram)
        proper = (folder / 'u-boot-dtb.bin').read_bytes()
        (work / 'proper').write_bytes(proper)
        run(BOOT / 'build.sh', archive, work / 'proper', UBOOT_SECTOR, work / 'build', stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL)
        locked = Path(os.environ.get('LOCKED') or work / 'build')
        loader = b''.join((locked / name).read_bytes() for name in ('bird-boot.bin', 'bird-boot.dtb'))
        if os.environ.get('LOADER') and (loader.rstrip(b'\0') not in Path(os.environ['LOADER']).read_bytes() or proper not in Path(os.environ['LOADER']).read_bytes()):
            sys.exit('FAIL not the bird-boot or the U-Boot of that file')
        symbols = {name: int(at, 16) for at, _, name in (line.split() for line in run(
            'aarch64-linux-gnu-nm', '--defined-only', locked / 'bird-boot.elf', stdout=subprocess.PIPE, text=True).stdout.splitlines())}
        symbols['spare'] = symbols.get('spare_take')
        def build_stage(name, *more):
            run(cc, '-O2', '-ffreestanding', '-nostdlib', '-static', '-mgeneral-regs-only', '-fno-stack-protector', *more,
                '-Wl,-e,begin', f'-Wl,-Ttext={STAGE:#x}', '-Wl,--build-id=none', BOOT / 'check/first-stage.c', '-o', work / name)
        build_stage('stage')
        run(BOOT / 'check/jump-payload.sh', archive, work / 'lab', work / 'proper', stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if os.environ.get('JUMP_FILE'):     # with START_FILE: the very files of a trial
            (work / 'lab/jump.bin').write_bytes(Path(os.environ['JUMP_FILE']).read_bytes())
        kernel = None if split else halves(work, image) if HALVES else (work / 'zstd').read_bytes()
        good = {'selector': SELECTOR.encode(), 'KERNEL': kernel, 'dtb.img': Path(dtb).read_bytes(),
                'bird-initramfs.cpio.gz': gzip.compress(listing)}
        if TWO:
            good['START'] = Path(os.environ.get('START_FILE') or work / 'build/START').read_bytes()
        if not split:
            damaged = bytearray(kernel)
            damaged[len(kernel) // 2] ^= 1
        ours, theirs = 'bird-boot', 'U-Boot'
        # As a build says it whose Linux can wait for the archive. Large enough to be late here.
        late = {'selector': (SELECTOR if TWO else SELECTOR.replace('APPEND ', 'APPEND bird.unfinished=1 bird.archive=late ')).encode(),
                'bird-initramfs.cpio.gz': gzip.compress(large, 1)}
        ran = 0x42534601
        # During an update: the selector names the old build still, trial.conf the new one.
        newer = SELECTOR.replace('/KERNEL\n', '/KERNEL-new\n').replace('APPEND ', 'APPEND bird.is=new ')
        update = {'second': newer.encode(), 'KERNEL-new': kernel}
        sending, quiet = ('card at restart: ' + state for state in ('sendingdata', 'transfer'))
        cases = () if split or sp else (    # name, changed files, options, who starts Linux, restarts by the watchdog
            ('original panel', {}, {}, ours, 0),
            ('revised panel', {'dtb.img': Path(revised).read_bytes(), **({'selector': SELECTOR.replace('=original ', '=revised ').encode()} if KERNEL_FIRST else {})}, {}, ours, 0),
            *((('the selector names the other panel', {'selector': SELECTOR.replace('=original ', '=revised ').encode()}, {'count': ran + 1}, ours, 1),)
              if KERNEL_FIRST else ()),
            ('files in pieces', {}, {'scattered': True}, ours, 0),
            ('a kernel packed for arm64', {'KERNEL': MARK + (work / 'arm64.zst').read_bytes()}, {'scattered': True}, ours, 0),
            ('a kernel packed for arm64 in one piece', {'KERNEL': MARK + (work / 'arm64.zst').read_bytes()}, {}, ours, 0),
            ('a Linux that says when it runs', {'selector': SELECTOR.replace('APPEND ', 'APPEND bird.unfinished=1 ').encode()},
             {'count': ran}, ours, 0),
            ('Linux waits for the archive', late, {'count': ran, 'late': True}, ours, 0),
            ('an archive in pieces, so nobody leaves it', late, {'count': ran, 'late': False, 'scattered': True}, ours, 0),
            ('a late archive never arrives', late, {'lost': 'bird-initramfs.cpio.gz', 'again': True}, theirs, 0),
            ('the card stops after the jump', late, {'fault': 'bird-initramfs.cpio.gz', 'again': True, 'card': quiet}, theirs, 0),
            ('the unit restarts while the card still sends', {**late, 'KERNEL': hanging(work, image)},
             {'again': True, 'card': sending}, theirs, 1),
            ('a trial from memory', {}, {'lab': 'files'}, ours, 0),
            ("a trial's way back to U-Boot", {}, {'lab': 'way back', 'unfinished': 1}, theirs, 0),
            ('the FAT never arrives', {}, {'lost': 'FAT'}, theirs, 1),
            ('the selector never arrives', {}, {'lost': 'selector'}, theirs, 1),
            ('the tree never arrives', {}, {'lost': 'dtb.img'}, theirs, 1),
            # START leaves it to a Linux that may wait, which restarts by itself.
            ('the early archive never arrives', {}, {'lost': 'bird-initramfs.cpio.gz', **({'again': True} if TWO else {})}, theirs, 0 if TWO else 1),
            ('a kernel without a checksum', {'KERNEL': (work / 'unchecked').read_bytes()}, {}, theirs, 0),
            ('one unfinished start', {}, {'unfinished': 1}, theirs, 0),
            # A new build's one try (kernel/bird-boot/README.md). ARMED, TRIED and FAILED are boot.h's.
            ('a new build on trial starts', update, {'trial': ARMED, 'after': TRIED, 'new': True}, ours, 0),
            ('a new build on trial, after an unfinished start', update,
             {'trial': ARMED, 'after': TRIED, 'new': True, 'unfinished': 1}, ours, 0),
            # It says when it runs, so the count is still there as it hangs.
            ('a new build on trial hangs', {**update, 'second': newer.replace('APPEND ', 'APPEND bird.unfinished=1 ').encode(),
                                            'KERNEL-new': hanging(work, image)}, {'trial': ARMED, 'after': FAILED}, ours, 1),
            ('a new build on trial is damaged', {**update, 'KERNEL-new': bytes(damaged)}, {'trial': ARMED, 'after': FAILED}, ours, 1),
            ('the try did not end', update, {'trial': TRIED, 'after': FAILED}, ours, 0),
            ('the try did not end, and left its count', update, {'trial': TRIED, 'after': FAILED, 'unfinished': 1}, ours, 0),
            ('after a failed try', update, {'trial': FAILED, 'after': FAILED}, ours, 0),
            ('the old build did not finish either', update, {'trial': FAILED, 'after': FAILED, 'unfinished': 1}, theirs, 0),
            ('armed with no second selector', {}, {'trial': ARMED, 'after': TRIED}, ours, 0),
            ('no selector but the second', {'selector': None, 'second': SELECTOR.encode()}, {}, ours, 0),
            ('a selector of zeros', {'selector': bytes(300), 'second': SELECTOR.encode()}, {}, ours, 0),
            # U-Boot reads this one, bird-boot does not, and it is not the other selector's turn.
            ('a selector that a person changed', {'selector': SELECTOR.replace('LINUX', 'kernel').encode(), 'second': newer.encode(),
                                                 'KERNEL-new': kernel}, {}, theirs, 0),
            ('a try with a selector of zeros', {**update, 'second': bytes(300)}, {'trial': ARMED, 'after': TRIED}, ours, 0),
            ('two unfinished starts', {}, {'unfinished': 2}, theirs, 0),
            *(() if HALVES else (('an LZ4 kernel', {'KERNEL': (work / 'lz4').read_bytes()}, {}, theirs, 0),)),   # no build has one now
            ('a selector in another form', {'selector': ('# by hand\n' + SELECTOR).encode()}, {}, theirs, 0),
            ('a tree without a panel we know', {'dtb.img': good['dtb.img'].replace(b'anbernic,rg34xx-sp-panel', b'anbernic,rg34xx-sp-other')},
             {'strange': True}, ours, 0),
            ('a panel that says it sleeps', {}, {'deaf': True}, ours, 0),
            ('the card stops in the kernel', {}, {'fault': 'KERNEL'}, theirs, 1),
            ('a damaged kernel', {'KERNEL': bytes(damaged)}, {}, None, 2),
            ('no kernel', {'KERNEL': None}, {}, None, 2),
            ('a selector in another form, U-Boot damaged', {'selector': b'x\n'}, {'uboot': True}, None, 2),
        )
        if PACKER and not split:
            if HALVES:
                pair = kernel
            else:
                run(sys.executable, '-B', BOOT / 'pair.py', PACKER, image, work / 'pair')
                pair = (work / 'pair').read_bytes()

            def spoiled(at):
                data = bytearray(pair)
                data[at] ^= 1
                return {'KERNEL': bytes(data)}
            middle = len(pair) // (128 << 10) // 2 * (128 << 10) + 64    # a turn of the first half begins here
            two = {'KERNEL': pair}
            if not FOUR:
                run(BOOT / 'check/jump-payload.sh', archive, work / 'stress', work / 'proper', stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, env={**os.environ, 'STRESS': str(ROUNDS)})
            small = b'arm64-2\0' in proper
            cases += (
                ('two halves', two, {'held': True}, ours, 0),
                ('two halves in pieces', two, {'held': True, 'scattered': True}, ours, 0),
                ('two halves from memory', two, {'held': True, 'lab': 'files'}, ours, 0),
                # It reads the kernel anew each round, so the card may not be sending the archive meanwhile.
                *(() if FOUR else (('two halves again and again', {**two, 'selector': SELECTOR.replace('bird.archive=late ', '').encode()},
                                    {'held': True, 'lab': 'files', 'stress': True}, ours, 0),)),
                ('two halves, and Linux waits for the archive', {**late, **two}, {'held': True, 'count': ran, 'late': True}, ours, 0),
                # Its first instruction becomes an endless loop, or it finds its half taken.
                ('the second core never comes', two, {'held': True, 'second': (0, 0x14000000), 'cores': b'0\n' if FOUR else b'0,2-3\n'}, ours, 0),
                ('the second core comes too late', two, {'held': True, 'second': (16, 0x14000003)}, ours, 0),
                # U-Boot reads both small files with the item small-kernel, one half after the other.
                ('two halves after an unfinished start', two, *(({'unfinished': 1, 'held': True, 'count': 0x42534602}, ours, 0) if ALONE else
                                                                ({'unfinished': 1}, theirs if small else None, 0 if small else 1))),
                ('a kernel packed for arm64 after an unfinished start', {'KERNEL': MARK + (work / 'arm64.zst').read_bytes()},
                 {'unfinished': 1}, theirs if small else None, 0 if small else 1),
                ('the first half damaged', spoiled(middle + 1000), {}, None, 2),
                ('the second half damaged', spoiled(middle + 65536 + 1000), {}, None, 2),
                ('sizes of the halves damaged', spoiled(24), {}, None, 2),
                ('the cut damaged', spoiled(21), {}, None, 2),
            )
        session = late, {'count': ran, 'late': True, 'held': HALVES}
        if split:
            # The emulated card is ten times slower than a real one, Linux's limit of 3 s is not.
            (work / 'filler').write_bytes(random.Random(1).randbytes(800 << 10))
            parts = None
            if os.environ.get('IN_TWO'):
                global SECOND
                SECOND, parts = archives(work, cc)
            archive_file = newc(parts) if parts else subprocess.run(['cpio', '--quiet', '-o', '-H', 'newc'], input=b'init\nfiller\n', cwd=work,
                                          stdout=subprocess.PIPE, check=True).stdout
            cases = late_code(split, {**late, 'bird-initramfs.cpio.gz': gzip.compress(archive_file, 1)}, work, parts)
            session = cases[0][1:3]
            good['KERNEL'] = kernel = session[0]['KERNEL']

            def late_files(words):
                return {**session[0], 'selector': late['selector'].replace(b'APPEND ', b'APPEND ' + words.encode())}

            def late_place(name):
                return code_place(split, len(session[0]['bird-initramfs.cpio.gz']), name)
        elif TWO and not sp:
            cases += (
                ('from memory, START is damaged', {'START': bytes(good['START'][:-1]) + b'?'}, {'lab': 'way back'}, theirs, 0),
                *((f'the processor finds {500 + 10 * (value & 0x7f)} mV{", with bit 7" * (value > 127)}', {}, {'cpu supply': value}, ours, 0)
                  for value in (39, 40, 60, 64, 65, 66, 67, 0x80 | 40, 0x80 | 65)),
                # START has raised it by then, and U-Boot takes the same steps with 1.10 V.
                ('the processor finds 900 mV, and U-Boot goes on', {'KERNEL': (work / 'unchecked').read_bytes()}, {'cpu supply': 40}, theirs, 0),
                ('from memory, no START', {'START': None}, {'lab': 'way back'}, theirs, 0),
                ('from memory, START is damaged, with a spare', {'START': bytes(good['START'][:-1]) + b'?'},
                 {'lab': 'way back', 'spare': good['START'], 'count': 0x42534604}, ours, 0),
                ('from memory, START hangs', {'START': signed(good['START'], at=struct.unpack_from('<Q', good['START'], 16)[0] - 0x4a100000, instruction=0x14000000)},
                 {'lab': 'way back'}, theirs, 1)) + two_parts(good['START'], bytes(damaged), (work / 'unchecked').read_bytes(), update, hanging(work, image, True))
        if WHOLE:
            cases = beside({**good, **session[0]} if OLDER else session[0], work, good['START'], revised)
        elif os.environ.get('CARD18') and split:
            cases = code_at_18(rest_of_code(late_files, late_place, session[1]), cases)
        elif os.environ.get('CARD18'):
            cases = card_faster({**late, 'selector': late['selector'].replace(b'APPEND ', b'APPEND bird.start=1 ')}, {'held': True})
        if not WHOLE and os.environ.get('SESSION'):
            cases += card_session(*session)
            if split:
                cases += rest_of_code(late_files, late_place, session[1])
        if not WHOLE and HALVES:      # U-Boot starts what START does not know
            cases = tuple((name, change, options, theirs if name.startswith('a kernel packed for arm64') else who, restarts)
                          for name, change, options, who, restarts in cases)
        if not WHOLE and ALONE:       # nobody but START starts these halves
            again = {'count': 0x42534602, 'held': True}
            cases = tuple((name, change, {**{key: value for key, value in options.items() if key != 'late'}, **again}, ours, restarts) if who == theirs else
                          (name, change, options, who, restarts)
                          for name, change, options, who, restarts in cases if not name.startswith('a kernel packed for arm64') and
                          (who != theirs or split or change.get('KERNEL')))
        if sp:
            # Use the regular successful split start, or a single checked Image for a RAM-only test.
            change, options = cases[0][1:3] if split else ({'FAST': kernel}, {})
            cases = (('RG35XX SP', change, {**options, 'strange': True}, ours, 0),)
        card_number = 0x1cbc3d7     # of the emulated card. The first note that START writes confirms it
        only, times = os.environ.get('ONLY'), int(os.environ.get('TIMES', 1))    # some cases, or one of them often
        if times < 1 or not any(not only or re.search(only, case[0]) for case in cases):
            sys.exit('no boot cases selected')
        for name, change, options, who, restarts in cases * times:
            if only and not re.search(only, name):
                continue
            files = {key: data for key, data in {**good, **change}.items() if data is not None}
            damage = bytearray(proper)
            if options.get('uboot'):
                damage[5000] ^= 1
            (work / 'uboot').write_bytes(damage)
            program = bytearray(loader)
            if options.get('second'):
                at, instruction = options['second']
                if TWO:
                    files['START'] = signed(files['START'], at=files['START'].index(ARRIVE) + at, instruction=instruction)
                else:
                    struct.pack_into('<I', program, program.index(ARRIVE) + at, instruction)
            if options.get('refused'):  # START's one call of BL31, for its second core, says no
                # Or it says yes for one of them that never comes, and no for the others: sub x0, x1, #core
                files['START'] = signed(files['START'], files['START'][24], at=files['START'].index(REFUSES) + 4,
                                        instruction=0x92800000 if options['refused'] is True else 0xd1000020 | options['refused'] << 10)
            if options.get('wrong'):    # an undefined instruction in the first part, or an endless loop
                struct.pack_into('<I', program, symbols[options['wrong'][0]] - 0x4a000000, options['wrong'][1])
            (work / 'bird-boot.bin').write_bytes(program)
            if 'KERNEL' not in files:
                files['KERNEL-old'] = kernel
                image_file, start, pieces = *card(work, {**files, 'KERNEL': b'x'}, False)[:2], 1
                run('mdel', '-i', work / 'fat', f'::{RELEASE}/KERNEL')
                with open(image_file, 'r+b') as file:
                    file.seek(FIRST * 512)
                    file.write((work / 'fat').read_bytes())
            else:
                image_file, start, pieces = card(work, files, options.get('scattered'), options.get('close_data'))
            fault = start[options['fault']] + options.get('at', len(files[options['fault']]) // 2) // 512 if options.get('fault') else 0
            lost = start[options['lost']] if options.get('lost') else 0
            # The loader's read ends before that place.
            what, file, at, times = options.get('spoiled', (None,) * 4)
            spoilt = what and f'{what}@{start[file] + at // 512}x{times}'
            dead = start[options['dead']] + options.get('at', 0) // 512 if options.get('dead') else 0
            if options.get('lab'):
                trial(work, image_file, files, options['lab'], 'stress' if options.get('stress') else 'lab', options.get('spare'))
            # What card-session.patch leaves in the first stage, and START tells Linux.
            note = struct.pack('<5I', 0x31534342, 7, 0xc0ff8000, options.get('session', 0), 0x900)
            (work / 'sram').write_bytes(sram[:0xa0] + note + sram[0xa0 + len(note):] if options.get('session') else sram)
            if sp:
                loader_build['check_fallback'](qemu, work, image_file, work / 'bird-boot.bin', sram, work / 'stage')
            second = work / 'tf2' if options.get('two cards') else None
            if second:
                with open(second, 'wb') as file:
                    file.truncate(64 << 20)
                run('sfdisk', '-q', second, input=b'2048,,c\n', stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            stage = 'stage'
            if options.get('trial'):
                stage = 'stage-trial'
                build_stage(stage, f'-DTRIAL={options["trial"]:#x}')
            # 1: trying. 2: never. 3: a failure of a card with another number. 4: Linux was about to restart.
            state = options.get('before', 0)
            note = state and (0x50000000 | (0, 1, 2, 2, 3)[state] << 26 | card_number ^ (state == 3))
            if SPLIT_COUNT:
                symbols = subprocess.check_output(['aarch64-linux-gnu-nm', '-n', '-S', Path(split) / 'vmlinux'], text=True)
                functions = tuple(split_card.areas(symbols))
            for turn in range(3):
                if SPLIT_COUNT:
                    split_card.prepare_count(work / 'counts', functions)
                text, said = boot(qemu, work, image_file, options.get('unfinished', 0), fault, lost, dead,
                                  options.get('deaf'), 90 if who and restarts < (1 if WHOLE else 3) and not options.get('again') else 200, options.get('lab'), options.get('on'), stage,
                                  options.get('lines', ()), options.get('bad') or spoilt, second, options.get('slow', 10), options.get('v18'), note, 2 if options.get('again') and restarts else 1, options.get('cpu supply'),
                                  options.get('form before', 0), options.get('tells'), ram=args.ram, tf1=options.get('tf1'))
                if restarts or 'watchdog' not in said or not out_of_time((work / 'panel').read_text()):
                    break
                print('   the card took more than its 8 s: this computer is too busy. Once more', flush=True)
            # Of the last start: one that Linux ends itself may have got as far as this too.
            last = text.split('\nEND')[-2] if '\nEND' in text else ''
            found = {key: bytes.fromhex((re.findall(f'^{key}=(.*)$', last, re.M) or [''])[-1]) if '\nEND' in text else b''
                     for key in ('report', 'awake', 'safe', 'loader', 'memory', 'spl', 'count', 'trial', 'supply', 'held', 'cores', 'rounds', 'cpu', 'args', 'cleared', 'form', 'word', 'note', 'mhz', 'steps')}
            bad = []
            started = None if options.get('on') or '\nEND' not in text else ours if found['loader'].startswith(b'bird-boot') else theirs
            if started != who:
                bad.append(f'started by {started}')
            if sp and found['loader'] != b'bird-boot 1\0':
                bad.append('wrong bird,boot-loader')
            if who == ours and found['memory'] != struct.pack('>QQ', 0x40000000, args.ram << 20):
                bad.append('wrong /memory/reg')
            if said.count('watchdog') < restarts or (who and said.count('watchdog') > restarts):
                bad.append(f'{said.count("watchdog")} restarts')
            if options.get('stops') and said.count('watchdog') != restarts:
                bad.append('did not stop')
            if options.get('stops') and 'switched off' not in said:
                bad.append('stayed on')
            held = held_pages(options.get('held', HALVES and who == ours), options.get('refused'))
            if who and found['held'] != held:
                bad.append(f'held cores: {found["held"].hex()}, wanted {held.hex()}')
            if who and found['cores'] != options.get('cores', b'0-3\n'):
                bad.append('online cores')
            rounds = struct.unpack('>8Q', found['rounds']) if found['rounds'] else ()
            if (rounds[:3] + rounds[6:7] != (ROUNDS, 0, 0, 0)) if options.get('stress') else rounds:
                bad.append('rounds on two cores')
            if options.get('scattered') and pieces < 3:
                bad.append('not in pieces')
            status = re.search(r'panel-mipi.*woke (-?\d+) ms.*power mode (\w+) \(0\), self-test (\w+)', text)
            strange = options.get('strange')    # neither side has commands for this panel
            if who and not strange and (not status or (status[2], status[3]) != ('9c', 'c0')):
                bad.append('panel status')
            # A restart can cut a frame short. The panel is without power and held in reset by then.
            if who and any(line.startswith('BAD') and before != 'reset' for before, line in zip(['', *said], said)):
                bad.append('panel')
            # bird-boot wakes the panel, or leaves all of it to Linux.
            # After many rounds its wake is too long ago for Linux, which wakes the panel itself.
            if who == ours and not options.get('stress') and (bool(found['awake']) == bool(strange or options.get('deaf')) or (status and (int(status[1]) < 0) != bool(found['awake']))):
                bad.append('hand-over')
            if who == ours and found['supply'] != bytes([bool(found['awake'])]):
                bad.append('supply')
            # START raises the supply to 1.15 V (65) and then the clock, never anything higher. A value it doesn't expect stays, and so does the clock.
            volts = [line.split()[1] for line in said if line.startswith('pmic ')]
            volts = [int(what[3:], 16) for what in volts[:next((i for i, what in enumerate(volts) if what[:2] != '83'), None)]]     # before Linux's first
            cpu = struct.unpack('>4I4Q', found['cpu']) if found['cpu'] else (None,) * 8
            if who == ours and TWO and found['cpu']:
                odd = not 40 <= options.get('cpu supply', 40) & 0x7f <= 66
                want = (3, options['cpu supply'], 0) if odd else (0, cpu[1], max(cpu[1], cpu[1] & 0x80 | 65))
                sent = [cpu[1] & 0x80 | 65] if not odd and cpu[1] & 0x7f < 65 else []
                if cpu[:3] != want or (volts != sent and not restarts) or (not odd and cpu[6] - cpu[5] < 800 * 24):
                    bad.append(f'the processor\'s supply or clock: {cpu}, {volts}')
            elif who == ours and TWO:
                bad.append('no processor settings')
            elif who == theirs and TWO and cpu[0] not in (0, 0xffffffff):     # in safe mode it doesn't ask for the fast clock
                bad.append(f'U-Boot left the clock: {cpu}')
            if who == ours and found['spl'] != struct.pack('>6Q', *MARKS):
                bad.append('marks of the first stage')
            # U-Boot leaves its own count to a build that says when it runs.
            counted = 0x42534601 + found['safe'][3] if b'bird.unfinished=1' in found['args'] else 0
            if who and int.from_bytes(found['count'], 'big') != options.get('count', ran if TWO and who == ours else counted):
                bad.append('count of unfinished starts')
            # As bird-ready does it, with this kernel and this tree: a count that stays would lead to the spare build.
            if who and found['cleared'] != bytes(4):
                bad.append('Linux did not clear the count')
            waited = re.search(r'bird-archive: complete, waited (\d+) us', text)
            if 'late' in options and bool(waited) != options['late']:
                bad.append('who waited for the archive')
            if who and int.from_bytes(found['trial'], 'big') != options.get('after', 0):
                bad.append('the trial word')
            if who and (b'bird.is=new' in found['args']) != bool(options.get('new')):
                bad.append('which build started')
            if TWO and who and 'lab' not in options and (b'bird.spare=1' in found['args']) != bool(options.get('new') and options.get('count') == 0x42534604):
                bad.append('the word that a spare started')
            if 'boot form' in options and (found['form'] != options['boot form'] or int.from_bytes(found['word'], 'big') != options['form after']):
                bad.append(f'which kernel: {found["form"]}, and the word {found["word"].hex()} for {options["form after"]:08x}')
            if options.get('card') and options['card'] not in said:
                bad.append('where the card was at the restart')
            # Linux gave up, not bird-boot: U-Boot knows of one start.
            if options.get('again') and not ALONE and found['safe'][:4] != bytes((0, 0, 0, 1)):
                bad.append('safe mode')
            if 'tf1' in options:
                bad += split_card.check(options, text, said, start)
                if options.get('close_data'):
                    bad += split_card.check_data(image_file)
            if options.get('why') and not re.search(options['why'], text):
                bad.append('the reason')
            # The kernel's test sends one of its four calls to core 1
            done = 'f, 4' if options.get('refused', True) is True else '[bf], 3' if options['refused'] == 1 else 'f, 3'
            if options.get('split') and (not re.search(f'bird-late: test {done} cores', text) or 'bird-late: all' not in text):
                bad.append('late code')
            # The kernel ends such a start itself, long before the loader's 16 s are over.
            ready = re.search(r'bird-late: all \d+ blocks in place at (\d+) ms', text)
            if options.get('again') and options.get('split') and ready and int(ready[1]) > 15000:
                bad.append('restarted by the loader\'s watchdog')
            for line in re.findall(r'bird-late: (?:all|test).*', text) if options.get('split') else ():
                print('   ' + line)
            if 'late test not armed' in text:
                bad.append('kernel did not arm the late-code power test')
            bad += [f'no line {line!r}' for line in options.get('lines', ()) if not re.search(line, text)]
            bad += [f'a line {line!r}' for line in options.get('never', ()) if re.search(line, text)]
            if options.get('reset') is not None:      # Linux's first command to a card that it takes over is 13
                asked = next((i for i, line in enumerate(said) if 'CMD13' in line), len(said))
                if any('CMD00' in line for line in said[asked:]) != options['reset']:
                    bad.append('a reset of the card, or none')
            if options.get('v18'):
                steps = (work / 'v18').read_text()
                bad += [f'no step {step!r}' for step in options.get('steps', ()) if not re.search(step, steps)]
                bad += [f'a step {step!r}' for step in options.get('without', ()) if re.search(step, steps)]
                # The loader itself has the read threshold on at any speed.
                bad += [step for step in steps.splitlines() if ' BAD ' in step and not ((restarts or options.get('mhz') == 50) and 'at an ordinary speed' in step)]
                noted = int.from_bytes(found['note'], 'big') >> 26 & 3
                if who and (options.get('note', noted) != noted or
                            int.from_bytes(found['mhz'][:4], 'big') != options.get('mhz', 0)):
                    bad.append('what is noted of the card')
                taken = [tick for tick in struct.unpack('>7Q', found['steps']) if tick] if found['steps'] else []
                if who == ours and options.get('mhz') and (taken != sorted(taken) or len(taken) != options.get('marks', 2 if 'card=18' in options.get('v18', '') else 7)):
                    bad.append('the times of the switch')
                if bad:
                    text += steps
                if noted and state != 3 and int.from_bytes(found['note'], 'big') & 0x03ffffff != card_number:
                    bad.append('another card is noted')
            if 'unpacking failed' in text:
                bad.append('early archive')
            # Nobody claims the card's clock before its driver, and that waits too.
            if waited and not 0 < waited.start() < text.find('clk: Disabling unused clocks'):
                bad.append('the clock went off first')
            if waited:
                print(f'   Linux waited {waited[1]} us')
            if bad:
                sys.exit(f'FAIL {name}: {bad}\n{found}\n{text[-3000:]}\n' + '\n'.join(said) + '\n' + (work / 'panel').read_text())
            if SPLIT_COUNT:
                split_card.report_count(work / 'counts', functions)
            print(f'ok {name}: ' + (f'{who} started Linux' if who else 'nothing started, as it must') +
                  (f' after {restarts} restarts' if restarts else ''), flush=True)
    print('PASS')


if __name__ == '__main__':
    main()
