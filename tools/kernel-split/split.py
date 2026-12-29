#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pack the late code of a kernel that order.py linked, and put it behind the early archive.

    split.py LINKED [ARCHIVE] OUT   LINKED has vmlinux, Image and late. OUT gets Image, KERNEL and late-code,
                                    and with ARCHIVE bird-initramfs.cpio.gz. Needs pyelftools and zstd.
    split.py --halves BROTLI_TGZ LINKED [ARCHIVE] OUT   KERNEL as two Brotli halves, for a kernel
                                    with held-core.patch too (kernel/bird-boot/pair.py). "zstd" in place of BROTLI_TGZ: zstd halves,
                                    "frames": many small zstd frames, for START on four cores
    split.py --join ARCHIVE LATE-CODE FILE      the same late code behind another archive
                                    A kernel with a middle part (middle.py) has a file OUT/middle too. It belongs in front of
                                    ARCHIVE, which has it already without --join.
    split.py --second FILE ...                  first of all: this archive (newc, gzip) among the late code, behind the blocks that
                                    a start runs before its first mount (second.py). ARCHIVE is then the first one

The front keeps a table with every block's place, size and sum, so late code of another
kernel is refused. bird-late.c in kernel-split.patch reads it and brings the blocks in.
In front of the late code stand 64 bytes that name its KERNEL. Only the tools read them:
offline.py refuses a build whose two files don't belong together, before a card starts it.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import runpy
import struct
import subprocess
import sys
import tempfile

BLOCK, BLOCKS, PAGE = 128 << 10, 64, 4096     # as in bird-late.c
ALONE = 2                                       # the same: these are in place before Linux could know what the others are packed against
TABLES, TABLE = 5, 2 << 20                      # as in map_kernel.c: Linux's first page tables, one for each 2 MB
ARCHIVE = 24                                    # the table's words about the second archive, behind those of all blocks
MIDDLE = 32                                     # and behind them those about the middle part
HEAD, NAME = 64, b'BIRDLATE'                    # HEAD as in bird-late.c, both as in offline.py
FURTHER = 0xffff                                # as in bird-late.c
MAGIC = bytes.fromhex('37a430ec')               # of a dictionary made by zstd itself, which this must not look like
PAIR = Path(__file__).resolve().parents[2] / 'kernel/bird-boot/pair.py'
branch = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'kernel/bird-boot/branch.py'))
archives = runpy.run_path(str(Path(__file__).with_name('second.py')))
middle = runpy.run_path(str(Path(__file__).with_name('middle.py')))
pair = runpy.run_path(str(PAIR))
xxh64 = pair['xxh64']                          # as in the kernel's lib/xxhash.c, with seed 0


NAMES = '_text', 'bird_late', 'bird_late_end', 'bird_late_table', 'bird_fixed', 'bird_fixed_end', 'bird_soon_end', 'bird_driver_end'
MIDDLE_END = 'bird_middle_end'                  # the blocks begin here. Without a middle part that is where the late part does


def zstd(data, *more):
    return subprocess.run(['zstd', '-q', '-c', *more], input=data, stdout=subprocess.PIPE, check=True).stdout


def pack(data, *more):
    return zstd(data, '-19', f'--stream-size={len(data)}', *more)


def fits(start, end, blocks):
    """Linux can hold a late part from START to END. One that is too large would stop at its very start, without a word."""
    tables = (end - 1) // TABLE - start // TABLE + 1
    if blocks > BLOCKS or tables > TABLES:
        sys.exit(f'The late part is too large for this kernel: {(end - start) >> 10} KB in {blocks} blocks (at most {BLOCKS}), {tables} page tables '
                 f'(at most {TABLES}). Put more in front, or raise BLOCKS in bird-late.c, EARLY_SEGMENT_EXTRA_PAGES and the numbers here together.')


def functions(linked):
    """Where the late functions begin, from bird_late on, and in a recording kernel also where in the Image its list of them stands and
    its size."""
    from elftools.elf.elffile import ELFFile
    with open(linked / 'vmlinux', 'rb') as f:
        elf = ELFFile(f)
        late, start = elf.get_section_index('.bird_late'), elf.get_section_by_name('.bird_late')['sh_addr']
        symbols = list(elf.get_section_by_name('.symtab').iter_symbols())
    found = {s['st_value'] - start: s.name for s in symbols if s['st_info']['type'] == 'STT_FUNC' and s['st_shndx'] == late}
    text = next(s['st_value'] for s in symbols if s.name == '_text')
    return (dict(sorted(found.items())),
            next(((s['st_value'] - text, s['st_size']) for s in symbols if s.name == 'bird_late_functions'), None))


def listed(places, room):
    """The same as bird-late.c reads it: words of 16 bits, each the distance from the last function in instructions."""
    words, last = [], 0
    for at in places:
        further, last = (at - last) // 4, at
        while further >= FURTHER:
            words.append(FURTHER)
            further -= FURTHER - 1
        words.append(further)
    if len(words) >= room:
        sys.exit(f'{len(words)} late functions, and the recording kernel has room for {room - 1}: raise FUNCTIONS in bird-late.c')
    return struct.pack(f'<{len(words)}H', *words)


def with_list(image, words, at):
    if len(image) < at + len(words):
        sys.exit('the recording kernel has no place for its list of functions')
    return image[:at] + words + image[at + len(words):]


def places_of(linked):
    """Where the names above lie in the Image."""
    from elftools.elf.elffile import ELFFile
    with open(linked / 'vmlinux', 'rb') as f:
        at = {s.name: s['st_value'] for s in ELFFile(f).get_section_by_name('.symtab').iter_symbols()
              if s.name in (*NAMES, MIDDLE_END)}
    assert not at['_text'] % BLOCK
    return {name: at.get(name, at['bird_late']) - at['_text'] for name in (*NAMES, MIDDLE_END)}


def split(linked, second=None, packer=None, many=False):
    """The Image with its table of the blocks, the blocks, with the plain archive SECOND among them if there is one, and what
    stands in front of the first archive: the middle part as PACKER, for START, packed it (pack and unpack), or nothing.
    many: that START works on four cores and wants many small frames."""
    image, behind = (linked / 'Image').read_bytes(), (linked / 'late').read_bytes()
    at = places_of(linked)
    ahead, end, table, fixed, fixed_end, soon, driver = (at[name] for name in NAMES[1:])
    start = at[MIDDLE_END]
    assert ahead <= start < end and not (ahead | start | end) % PAGE
    assert table < len(image) <= ahead and len(behind) == end - ahead
    cuts = [start, *range((start // BLOCK + 1) * BLOCK, end, BLOCK), end]
    fits(ahead, end, len(cuts) - 1)
    assert not any(image[table:table + 16 + 16 * BLOCKS + ARCHIVE])
    if ahead < start and not packer:
        sys.exit('A kernel with a middle part needs --halves: only START unpacks it')
    places, recorder = functions(linked)
    if recorder:
        image = with_list(image, listed(places, recorder[1] // 2), recorder[0])
    whole = image + bytes(ahead - len(image)) + behind      # with what Linux clears, as calls are packed by place
    changed = branch['change'](whole, 1)
    # What the front already has isn't packed again. Linux makes the same bytes from its own code (learn() there).
    # The blocks behind what a start runs next may also refer to that: it is in place before them.
    known = changed[fixed:fixed_end]
    first, last = (next((i for i, cut in enumerate(cuts) if cut >= wanted), len(cuts) - 1) for wanted in (soon, driver))
    assert not known[:4] == MAGIC and not len(known) % 4 and not fixed % 4 and changed[start:start + 4] != MAGIC and first >= ALONE
    with tempfile.NamedTemporaryFile() as near, tempfile.NamedTemporaryFile() as far, ThreadPoolExecutor() as pool:
        near.write(known)
        far.write(changed[start:cuts[first]] + known)
        near.flush()
        far.flush()
        against = [[] if i < ALONE else ['-D', near.name if i < first else far.name] for i in range(len(cuts) - 1)]
        frames = list(pool.map(lambda i: pack(changed[cuts[i]:cuts[i + 1]], '--no-check', *against[i]), range(len(against))))
        # Linux checks the packed bytes only, so here is where the finished code is compared.
        plain = b''.join(pool.map(lambda i: zstd(frames[i], '-d', *against[i]), range(len(against))))
    assert branch['change'](changed[:start] + plain, -1) == whole
    rows, place, other = [], 0, bytes(ARCHIVE)
    for i, frame in enumerate(frames):
        rows.append(struct.pack('<2IQ', place, len(frame), xxh64(frame)))
        place += len(frame)
        # A start asks for the second archive after its menu, so it comes last of all that the card's driver waits for.
        # Among the blocks in front of it is what switches the screen on.
        if second and i == last - 1:
            packed = pack(second, '--no-check')
            assert zstd(packed, '-d') == second
            other = struct.pack('<4IQ', place, len(packed), len(second), last, xxh64(packed))
            place += len(packed)
            frames[i] += packed
    before = b''
    if ahead < start:
        plain = changed[ahead:start]
        if many:
            head, packed = middle['in_frames'](ahead, plain, packer)
        else:
            packed = packer[0](plain)
            assert packer[1](packed, len(plain)) == plain
            head = middle['head'](ahead, whole[ahead:start], packed)
        before = middle['wrap'](head + packed)
        # U-Boot doesn't unpack it, so it is here once more, behind all that START sends
        packed = pack(plain, '--no-check')
        assert zstd(packed, '-d') == plain
        other += struct.pack('<2I2Q2I', place, len(packed), xxh64(packed), xxh64(head), len(before), 0)
        place += len(packed)
    words = (struct.pack('<2IQ', place, len(rows), xxh64(known)) + b''.join(rows)).ljust(16 + 16 * BLOCKS, b'\0') + other
    return image[:table] + words + image[table + len(words):], b''.join(frames) + (packed if before else b''), before


def rest(linked, front):
    """So many bytes at the end of the archive's file START leaves to Linux: the blocks that the card's driver doesn't wait for."""
    at = places_of(linked)
    table = at['bird_late_table']
    packed, blocks = struct.unpack_from('<2I', front, table)
    driver = -(-at['bird_driver_end'] // BLOCK) - at[MIDDLE_END] // BLOCK
    return packed - struct.unpack_from('<I', front, table + 16 + 16 * driver)[0] if driver < blocks else 0


def named(kernel, late):
    """The late code behind its 64 bytes: a name, its size, the KERNEL it belongs to and its own sum."""
    return struct.pack('<8sQ', NAME, len(late)) + hashlib.sha256(kernel).digest() + hashlib.sha256(late).digest()[:16] + late


def join(archive, late):
    """The archive's file, with what named() gave. The kernel finds the late code from the file's end, on a page of its own."""
    return archive + bytes(-(len(archive) + HEAD) % PAGE) + late


def halves(tgz, image, late, left, out, before=0):
    """The front for two cores. The late blocks stay in zstd: Linux unpacks them, and has no Brotli.

    late: their bytes. left: so many of them, at the end, START leaves to Linux (rest()). before: bytes in front of the first archive."""
    subprocess.run([sys.executable, '-B', PAIR, tgz, image, out], check=True)
    kernel = bytearray(out.read_bytes())
    struct.pack_into('<Q2I', kernel, 48, late, left, before)    # offline.py misses the late part by the first, START reads the others
    out.write_bytes(kernel)


def main():
    tgz = second = None
    if sys.argv[1] == '--second':
        second = archives['plain'](Path(sys.argv.pop(2)).read_bytes())
        del sys.argv[1]
    if sys.argv[1] == '--halves':
        tgz = sys.argv.pop(2)
        del sys.argv[1]
    if sys.argv[1] == '--join':
        archive, late, out = map(Path, sys.argv[2:])
        out.write_bytes(join(archive.read_bytes(), late.read_bytes()))
        return
    linked, *archive, out = map(Path, sys.argv[1:])
    if second:
        for one in archive or [None]:
            try:
                archives['fit'](one and archives['plain'](one.read_bytes()), second)
            except ValueError as wrong:
                sys.exit(str(wrong))
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        packer = None if not tgz else pair['frames']() if tgz in ('zstd', 'frames') else pair['encoder'](tgz, Path(work))
        front, late, before = split(linked, second, packer, tgz == 'frames')
    (out / 'Image').write_bytes(front)
    if tgz:
        halves(tgz, out / 'Image', len(late), rest(linked, front), out / 'KERNEL', len(before))
    else:
        (out / 'KERNEL').write_bytes(branch['MARK'] + pack(branch['change'](front, 1), '--check'))
    late = named((out / 'KERNEL').read_bytes(), late)
    (out / 'late-code').write_bytes(late)
    if before:
        (out / 'middle').write_bytes(before)
    for one in archive:
        (out / 'bird-initramfs.cpio.gz').write_bytes(join(before + one.read_bytes(), late))
    print(*(f'{path.name} {path.stat().st_size}' for path in sorted(out.iterdir())))


if __name__ == '__main__':
    main()
