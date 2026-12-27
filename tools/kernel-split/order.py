#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Link a kernel with its never-run functions last and weigh what is left in front.

    order.py TREE OUT NAME...    NAME is one of the fronts below

TREE is a kernel built with KCFLAGS=-ffunction-sections and without names
(nameless=1). It is only read. OUT/NAME gets the linker script, the kernel and
the Image. Nothing that starts comes out of it. Needs pyelftools, zstd, ld.

    none      nothing late: the kernel to compare with
    dirs      Dot's first rule: arch, kernel, mm, lib and other core folders stay in front
    whole     what ran in a whole start, what a waiting CPU could need, and every function Linux patches
    settled   the same, but of what ran only what comes before the first mount. Until then the card
              brings the late code, and nothing can be mounted before all of it is there. This is the one to build

The late code arrives in its order. First comes what a handheld may need at any moment without having shown it in a
recorded start: whatever the functions that ran before the first mount take the address of (interrupt handlers,
timers, work, a driver's operations) and what those call. Then what a start uses later, then the rest.

The functions in front that Linux never patches stand together, from bird_fixed to bird_fixed_end:
split.py packs the late code against them, and Linux unpacks it with what it has there.
"""
from bisect import bisect_right
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import runpy
import struct
import subprocess
import sys

from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
CROSS = os.getenv('CROSS_COMPILE', 'aarch64-linux-gnu-')
CARD = 23800  # bytes a millisecond, measured on A
DIRS = ('arch/', 'kernel/', 'mm/', 'lib/', 'init/', 'certs/', 'security/', 'crypto/', 'drivers/irqchip/',
        'drivers/clocksource/', 'drivers/watchdog/', 'drivers/power/reset/', 'drivers/firmware/', 'drivers/base/')
ORDINARY = re.compile(r'\.text\.(?!(?:asan|tsan|unknown|split|unlikely|hot|startup|exit|fixup)(?:\.|$))[A-Za-z0-9_][\w.]*')
# The one who waits unpacks, checks and publishes. Every call these make is followed, function by function:
# the sections of the entry code and of the assembler files hold many that have nothing to do with it.
WAITER = re.compile(r'(?:(?:ZSTD|FSE|HUF)_\w*(?:ecompress|DTable|DCtx|DStream|DDict|Frame|ecode|copy|exec|window|'
                    r'readNCount|readStats)\w*|xxh64\w*|zstd_\w*(?:dstream|dctx|decompress)\w*|clean_dcache_range_nopatch|'
                    r'bird_late_(?:serve|miss|restart|has)|mem(?:cpy|set|move|cmp))')
REPORTS = re.compile(r'_*printk|v?panic|__warn\w*|warn_\w*|_dev_\w+|__stack_chk_fail|dump_\w+|die|bird_probe_\w+')
CALLS = (279, 280, 282, 283)  # TSTBR14, CONDBR19, JUMP26, CALL26


def base(name):
    return re.sub(r'(?:\.(?:constprop|isra|part|cold)(?:\.[0-9a-f]+)?)+$', '', name)


def fronts(tree):
    """The sections of ordinary functions, and for every front the ones that come late."""
    whole, missed, soon = ({base(x) for x in (HERE / entry).read_text().splitlines() if x and x[0] != '#'}
                           for entry in ('ran.txt', 'verbose-ran.txt', 'before-mount.txt'))
    with (tree / 'vmlinux.o').open('rb') as f:
        elf = ELFFile(f)
        sections = list(elf.iter_sections())
        symbols = list(elf.get_section_by_name('.symtab').iter_symbols())
        code = {i for i, s in enumerate(sections) if s['sh_flags'] & 6 == 6}
        names, count, inside = defaultdict(list), Counter(), defaultdict(lambda: defaultdict(list))
        for s in symbols:
            if s['st_info']['type'] == 'STT_FUNC' and isinstance(s['st_shndx'], int):
                names[s['st_shndx']].append(base(s.name))
                inside[s['st_shndx']][s['st_value']].append(base(s.name))
                count[base(s.name)] += 1
        starts = {i: sorted(inside[i]) for i in code}

        def function(i, offset):
            """The section, and where in it the function around offset begins."""
            n = bisect_right(starts[i], offset)
            return i, starts[i][n - 1] if n else 0

        calls, points, sites = defaultdict(set), defaultdict(set), defaultdict(Counter)
        for table in sections:
            if table['sh_type'] != 'SHT_RELA' or not sections[table['sh_info']]['sh_flags'] & 2:
                continue
            source = sections[table['sh_info']].name
            for offset, info, more in struct.iter_unpack('<QQq', table.data()):
                symbol = symbols[info >> 32]
                target = symbol['st_shndx']
                if target not in code:
                    continue
                if table['sh_info'] in code and info & 0xffffffff in CALLS:
                    calls[function(table['sh_info'], offset)].add(function(target, symbol['st_value'] + more))
                elif table['sh_info'] in code:
                    points[table['sh_info']].add(target)
                elif source.startswith('.altinstructions') and offset % 12 == 0:
                    sites['alternatives'][target] += 1
                elif source.startswith('__jump_table') and offset % 16 == 0:
                    sites['switches'][target] += 1
                elif source.startswith('runtime_'):
                    sites['runtime constants'][target] += 1
        size = {i: sections[i]['sh_size'] for i in code}
        section = {i: sections[i].name for i in code}
    plain = {i for i in code if ORDINARY.fullmatch(section[i])}
    core = set()
    for path in tree.rglob('*.o'):
        command = path.with_name(f'.{path.name}.cmd')
        if path.relative_to(tree).as_posix().startswith(DIRS) and command.exists() \
                and '\nsource_' in command.read_text(errors='replace'):
            with path.open('rb') as f:
                if f.read(4) == b'\x7fELF':
                    core.update(s.name for s in ELFFile(f).iter_sections())
    waiter = {(i, at) for i in code for at in inside[i] if any(map(WAITER.fullmatch, inside[i][at]))}
    todo = list(waiter)
    while todo:
        for one in calls[todo.pop()] - waiter:
            if not any(map(REPORTS.fullmatch, inside[one[0]][one[1]])):
                waiter.add(one)
                todo.append(one)
    waiter = {i for i, _ in waiter}
    def ran(seen):
        """A name used twice, or none, can't be told apart from one that ran."""
        return {i for i in plain if not names[i] or any(n in seen or count[n] != 1 and n in every for n in names[i])}

    every = whole | missed | soon
    needed = waiter.union(*sites.values())      # Linux patches the places in sites
    used, before = ran(every), ran(missed | soon)
    near = set().union(*(points[i] for i in before))
    near |= {i for (caller, _), some in calls.items() if caller in near for i, _ in some}
    late = {'none': set(), 'dirs': {i for i in plain - used - set(sites['runtime constants']) if section[i] not in core},
            'whole': plain - used - needed, 'settled': plain - before - needed}
    for name, some in late.items():
        print(f'{name:9} {len(some):6} late functions,', ', '.join(
            f'{sum(sites[k][i] for i in some)} of {sum(sites[k].values())} {k}' for k in sites))
    patched = set().union(*sites.values())
    return {name: ([section[i] for i in sorted((plain - some) & patched)], [section[i] for i in sorted(plain - some - patched)],
                   spread([section[i] for i in sorted(some, key=lambda i: (i not in near, i not in used, i))]))
            for name, some in late.items()}


def spread(names):
    """The probes of a test kernel (bird-late-test.h) go to different blocks, the last one to the end."""
    probes = [x for x in names if x.startswith('.text.bird_probe_')]
    names = [x for x in names if x not in probes]
    for i, probe in enumerate(reversed(probes)):
        names.insert(len(names) - i * len(names) // (2 * len(probes)), probe)
    return names


def names(tree, out, linked):
    """The kernel's own list of names, if it has one, as scripts/link-vmlinux.sh makes it: each link moves it once more."""
    if '\nCONFIG_KALLSYMS=y\n' not in (tree / '.config').read_text():
        return False
    every = ['--all-symbols'] if '\nCONFIG_KALLSYMS_ALL=y\n' in (tree / '.config').read_text() else []
    arch = 'arch/arm64/include'
    paths = (arch, arch + '/generated', 'include', arch + '/uapi', arch + '/generated/uapi', 'include/uapi', 'include/generated/uapi')
    old = b''
    for turn in range(5):
        listed, made = out / f'names{turn}', out / f'names{turn}.o'
        listed.write_bytes(old)
        text = subprocess.run([tree / 'scripts/kallsyms', *every, '--pc-relative', listed], capture_output=True, check=True).stdout
        subprocess.run([CROSS + 'gcc', '-nostdinc', *(f'-I{x}' for x in paths), '-include', 'include/linux/kconfig.h', '-D__KERNEL__',
                        '-D__ASSEMBLY__', '-c', '-x', 'assembler-with-cpp', '-', '-o', made], input=text, cwd=tree, check=True)
        linked(out / 'vmlinux', made)
        found = subprocess.check_output([CROSS + 'nm', '-n', out / 'vmlinux'])
        now = subprocess.run(['sed', '-f', tree / 'scripts/mksysmap'], input=found, capture_output=True, check=True).stdout
        if now == old:
            (out / 'System.map').write_bytes(now)
            return True
        old = now
    raise SystemExit('the list of names never fits')


def link(tree, out, name, patched, fixed, late):
    out = out / name
    out.mkdir(parents=True)
    script = (tree / 'arch/arm64/kernel/vmlinux.lds').read_text()
    rest = re.search(r'\*\(\.text \.text\.\[_0-9.*?\.text\.fixup\)', script).group(0)
    script = script.replace(rest, '*(.text .text.fixup)\n' + ''.join(f'*({s})\n' for s in patched)
                            + 'bird_fixed = .;\n' + ''.join(f'*({s})\n' for s in fixed) + 'bird_fixed_end = .;', 1)
    script = script.replace('*(.gnu.warning)', '*(.gnu.warning) . = ALIGN(4096); bird_late = .;\n' + ''.join(
        f'*({s})\n' for s in late) + f'. = ALIGN(4096); bird_late_end = .; {rest} bird_rest_end = .;', 1)
    (out / 'vmlinux.lds').write_text(script)
    drop = ['--gc-sections'] if '\nCONFIG_LD_DEAD_CODE_DATA_ELIMINATION=y\n' in (tree / '.config').read_text() else []
    objects = [x for x in ('.vmlinux.export.o', 'init/version-timestamp.o') if (tree / x).exists()]

    def linked(to, *more):
        subprocess.run([CROSS + 'ld', '-EL', '-maarch64elf', '-z', 'noexecstack', '--no-warn-rwx-segments',
                        '--no-undefined', '-X', '--pic-veneer', '--fix-cortex-a53-843419', *drop, '-o', to,
                        '-T', out / 'vmlinux.lds', '--whole-archive', 'vmlinux.o', *objects, '--no-whole-archive', *more],
                       cwd=tree, check=True)
    if not names(tree, out, linked):
        linked(out / 'vmlinux')
    if (tree / 'scripts/sorttable').exists():    # as Linux's own last step, or the start sorts its faults itself
        subprocess.run([tree / 'scripts/sorttable', out / 'vmlinux'], check=True)
    subprocess.run([CROSS + 'objcopy', '-O', 'binary', '-S', '-R', '.modinfo', out / 'vmlinux', out / 'Image'], check=True)
    lines = subprocess.check_output([CROSS + 'nm', out / 'vmlinux'], text=True).splitlines()
    at = {line.split()[2]: int(line.split()[0], 16) for line in lines}
    a, b = at['bird_late'] - at['_text'], at['bird_late_end'] - at['_text']
    assert at['bird_rest_end'] == at['bird_late_end'], 'a function is in neither list'
    change = runpy.run_path(str(HERE.parents[1] / 'kernel/bird-boot/branch.py'))['change']
    image = change((out / 'Image').read_bytes(), 1)

    def packed(data):
        done = subprocess.run(['zstd', '-q', '-19', '-T1', '--check', '-c'], input=data, capture_output=True, check=True)
        return 16 + len(done.stdout)

    front = packed(image[:a] + bytes(b - a) + image[b:])
    tail = packed(image[a:b]) if b > a else 0
    return f'{name:9} late {b - a:8} bytes, packed front {front:8} = {front / CARD:5.1f} ms, late {tail:8} = {tail / CARD:5.1f} ms'


def main():
    tree, out, *wanted = sys.argv[1:]
    tree, out = Path(tree).resolve(), Path(out).resolve()
    lists = fronts(tree)
    with ThreadPoolExecutor(4) as pool:
        for line in pool.map(lambda name: link(tree, out, name, *lists[name]), wanted):
            print(line, flush=True)


if __name__ == '__main__':
    main()
